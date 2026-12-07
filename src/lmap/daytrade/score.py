"""Scoring per daytrade/preregistration.toml [daytrade.scoring] and the pass bar once it is agreed."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import BARS, DAY_MS, Market
from .engine import Costs, equity, max_drawdown, price, twin
from .rules import RULES

CAPITAL = 10_000.0
BLOCK_DAYS = 7
REPS = 2000
INTERVAL = 0.9875
SENSITIVITY = {"slip_0bp": Costs(slip_bps=0.0), "slip_2bp": Costs(slip_bps=2.0), "fee_0.04%": Costs(fee=0.0004)}


def block_bootstrap(day_net: np.ndarray, day_n: np.ndarray, reps: int = REPS, block: int = BLOCK_DAYS,
                    seed: int = 0, interval: float = INTERVAL) -> tuple[float, float]:
    """Moving-block bootstrap over calendar days of sum(net) / number of trades."""
    n = day_net.size
    if day_n.sum() == 0 or n < block:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    n_blocks = -(-n // block)
    starts = rng.integers(0, n - block + 1, size=(reps, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)).reshape(reps, -1)[:, :n]
    num, den = day_net[idx].sum(axis=1), day_n[idx].sum(axis=1)
    stat = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
    a = (1 - interval) / 2
    return (float(np.nanquantile(stat, a)), float(np.nanquantile(stat, 1 - a)))


def _dates(m: Market, d: np.ndarray) -> pd.DatetimeIndex:
    return pd.to_datetime((m.day0 + d) * DAY_MS, unit="ms", utc=True)


def score_rule(m: Market, rule: str, period_days: tuple[int, int], c: Costs = Costs()) -> dict:
    d_lo, d_hi = period_days
    trades, skips = RULES[rule](m, range(d_lo, d_hi + 1))
    stats: dict = {}
    rows = []
    for d, s, e, x in trades:
        p = price(m, d, s, e, x, c, stats)
        rows.append({"d": d, "dir": s, "e": e, "x": x, "net": p["net"], "gross": p["gross"], "cost": p["cost"],
                     "fund": p["fund"], "twin": twin(m, rule, d, e, x, c, period_days)})
    t = pd.DataFrame(rows, columns=["d", "dir", "e", "x", "net", "gross", "cost", "fund", "twin"])
    n_days = d_hi - d_lo + 1
    day_net, day_diff, day_n = np.zeros(n_days), np.zeros(n_days), np.zeros(n_days)
    if len(t):
        k = t["d"].to_numpy() - d_lo
        np.add.at(day_net, k, t["net"].to_numpy())
        np.add.at(day_diff, k, (t["net"] - t["twin"]).fillna(0).to_numpy())
        np.add.at(day_n, k, 1)
    eq = equity(m, trades, c, period_days, CAPITAL)
    bp = 1e4
    res = {
        "rule": rule, "trades": int(len(t)), **skips, **stats,
        "mean_net_bp": float(t["net"].mean() * bp) if len(t) else np.nan,
        "ci_net_bp": [x * bp for x in block_bootstrap(day_net, day_n)],
        "mean_twin_bp": float(t["twin"].mean() * bp) if len(t) else np.nan,
        "mean_rule_minus_twin_bp": float((t["net"] - t["twin"]).mean() * bp) if len(t) else np.nan,
        "ci_rule_minus_twin_bp": [x * bp for x in block_bootstrap(day_diff, day_n)],
        "mean_gross_bp": float(t["gross"].mean() * bp) if len(t) else np.nan,
        "mean_cost_bp": float(t["cost"].mean() * bp) if len(t) else np.nan,
        "mean_funding_bp": float(t["fund"].mean() * bp) if len(t) else np.nan,
        "sd_net_bp": float(t["net"].std(ddof=1) * bp) if len(t) > 1 else np.nan,
        "hit_rate": float((t["net"] > 0).mean()) if len(t) else np.nan,
        "long_share": float((t["dir"] > 0).mean()) if len(t) else np.nan,
        "mean_hold_min": float(((t["x"] - t["e"] + 1) * 5).mean()) if len(t) else np.nan,
        "total_net_usdt": float(t["net"].sum() * CAPITAL),
        "max_drawdown_usdt": max_drawdown(eq),
    }
    res["max_drawdown_frac"] = res["max_drawdown_usdt"] / CAPITAL
    res["min_detectable_net_bp"] = 2.5 * res["sd_net_bp"] / np.sqrt(len(t)) if len(t) > 1 else np.nan
    if len(t):
        dates = _dates(m, t["d"].to_numpy())
        usdt = t["net"].to_numpy() * CAPITAL
        res["per_year_usdt"] = {str(y): float(v) for y, v in pd.Series(usdt, index=dates).groupby(dates.year).sum().items()}
        mon = pd.Series(usdt, index=dates).groupby(dates.strftime("%Y-%m")).sum()
        res["worst_month"] = [str(mon.idxmin()), float(mon.min())]
        res["months_positive"] = f"{int((mon > 0).sum())} of {len(mon)}"
    res["sensitivity_mean_net_bp"] = {
        k: float(np.mean([price(m, d, s, e, x, cc)["net"] for d, s, e, x in trades]) * bp) if trades else np.nan
        for k, cc in SENSITIVITY.items()}
    return res


def verdict(test: dict, train: dict, drawdown_limit: float | None, years: list[str]) -> dict:
    """The pass bar of [daytrade.pass_bar] (CRITERIA.md section 5 once agreed). drawdown_limit None = no limit."""
    lo = test["ci_net_bp"][0]
    checks = {
        "1_test_net_ci_above_0": bool(test["mean_net_bp"] > 0 and lo > 0),
        "2_rule_minus_twin_ci_above_0": bool(test["ci_rule_minus_twin_bp"][0] > 0),
        "3_each_test_year_positive": bool(all(test.get("per_year_usdt", {}).get(y, 0.0) > 0 for y in years)),
        "4_train_mean_net_above_0": bool(train["mean_net_bp"] > 0),
    }
    if drawdown_limit is not None:
        checks["5_test_drawdown_below_limit"] = bool(test["max_drawdown_frac"] < drawdown_limit)
    if not test["trades"] or not test["mean_net_bp"] > 0:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks}
