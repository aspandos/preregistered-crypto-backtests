"""Scoring per movers/preregistration.toml [movers.scoring], and the pass bar once it is agreed."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from .data import DAY_MS, HOUR_MS, Panel
from .engine import NOTIONAL, Costs, Variant, features, decision_hours, run_variant

BLOCK_DAYS = 7
REPS = 2000
N_TESTS = 8
INTERVAL = 1 - 0.05 / N_TESTS
MDE_FACTOR = NormalDist().inv_cdf(1 - 0.05 / (2 * N_TESTS)) + NormalDist().inv_cdf(0.80)
MIN_TEST_TRADES = 30
SENSITIVITY = {"slip_x0": Costs(slip_mult=0.0), "slip_x0.5": Costs(slip_mult=0.5), "slip_x2": Costs(slip_mult=2.0),
               "fee_0.04%": Costs(fee=0.0004)}
R24_BUCKETS = [(0.0, 0.10), (0.10, 0.20), (0.20, 0.40), (0.40, np.inf)]


def variants(prereg: dict) -> list[Variant]:
    return [Variant(name, v["direction"] == "momentum", int(v["K"]), int(v["hold_h"]), float(v["stop_sigma"]))
            for name, v in prereg["movers"]["variants"].items()]


def capital(v: Variant) -> float:
    return NOTIONAL * 2 * v.K * (v.hold // 24)


def block_bootstrap(day_net: np.ndarray, day_n: np.ndarray, reps: int = REPS, block: int = BLOCK_DAYS,
                    seed: int = 0, interval: float = INTERVAL) -> dict:
    """Moving-block bootstrap over calendar days of sum(net) / number of trades (the day-trade algorithm)."""
    n = day_net.size
    if day_n.sum() == 0 or n < block:
        return {"lo": np.nan, "hi": np.nan, "se": np.nan}
    rng = np.random.default_rng(seed)
    n_blocks = -(-n // block)
    starts = rng.integers(0, n - block + 1, size=(reps, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)).reshape(reps, -1)[:, :n]
    num, den = day_net[idx].sum(axis=1), day_n[idx].sum(axis=1)
    stat = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
    a = (1 - interval) / 2
    return {"lo": float(np.nanquantile(stat, a)), "hi": float(np.nanquantile(stat, 1 - a)),
            "se": float(np.nanstd(stat, ddof=1))}


def equity_drawdown(p: Panel, trades: list, period: tuple[str, str], cap: float) -> float:
    """Largest fall of equity from its running peak; equity = capital + realized + open positions marked hourly."""
    lo, hi = p.index(period[0]), p.index(period[1]) + 23
    delta = np.zeros(hi - lo + 2)
    for t in trades:
        v = t["path"]
        dv = np.diff(np.concatenate([[0.0], v]))
        k = np.arange(t["T"], t["T"] + v.size) - lo
        np.add.at(delta, np.clip(k, 0, delta.size - 1), dv)
    eq = cap + np.cumsum(delta)
    eq = np.concatenate([[cap], eq])
    return float(np.max(np.maximum.accumulate(eq) - eq))


def _frame(trades: list, p: Panel) -> pd.DataFrame:
    cols = ["symbol", "j", "T", "d", "leg", "reason", "r24", "sigma", "v7", "qv24", "s", "gross", "fee", "slip", "fund",
            "net", "twin", "n_fund", "fund_missing", "xb"]
    t = pd.DataFrame([{k: x[k] for k in cols} for x in trades], columns=cols)
    t["date"] = pd.to_datetime(p.t0 + t["T"].astype("int64") * HOUR_MS, unit="ms", utc=True)
    return t


def _rolled(t: pd.DataFrame, hold: int) -> pd.Series:
    """True where the same symbol and direction is opened again at this trade's time exit (a roll)."""
    nxt = set(zip(t["j"], t["d"], t["T"]))
    return pd.Series([(r.reason == "time") and ((r.j, r.d, r.T + hold) in nxt) for r in t.itertuples()], index=t.index)


def _stats(t: pd.DataFrame) -> dict:
    bp = 1e4
    n = len(t)
    if not n:
        return {"trades": 0}
    win, loss = t.loc[t["net"] > 0, "net"], t.loc[t["net"] <= 0, "net"]
    mw, ml = (float(win.mean()) if len(win) else 0.0), (float(-loss.mean()) if len(loss) else 0.0)
    return {"trades": n, "mean_net_bp": float(t["net"].mean() * bp), "mean_gross_bp": float(t["gross"].mean() * bp),
            "mean_fund_bp": float(t["fund"].mean() * bp), "mean_fee_bp": float(t["fee"].mean() * bp),
            "mean_slip_bp": float(t["slip"].mean() * bp), "mean_twin_bp": float(t["twin"].mean() * bp),
            "win_rate": float((t["net"] > 0).mean()),
            "break_even_win_rate": float(ml / (mw + ml)) if (mw + ml) > 0 else np.nan}


def score_variant(p: Panel, v: Variant, period: tuple[str, str], feats: dict, twin_cache: dict,
                  sensitivity: bool = True) -> tuple[dict, pd.DataFrame]:
    trades, counts = run_variant(p, v, period, Costs(), feats, twin_cache, path=True)
    t = _frame(trades, p)
    bp = 1e4
    days = decision_hours(p, period, v.hold)
    n_days = len(days)
    day_net, day_diff, day_n = np.zeros(n_days), np.zeros(n_days), np.zeros(n_days)
    if len(t):
        k = ((t["T"].to_numpy() - days[0]) // 24).astype(int)
        np.add.at(day_net, k, t["net"].to_numpy())
        np.add.at(day_diff, k, (t["net"] - t["twin"]).to_numpy())
        np.add.at(day_n, k, 1)
    bs_net, bs_diff = block_bootstrap(day_net, day_n), block_bootstrap(day_diff, day_n)
    cap = capital(v)
    n = len(t)
    elig = counts.pop("eligible")
    res = {"variant": v.name, "params": {"momentum": v.momentum, "K": v.K, "hold_h": v.hold, "stop_sigma": v.stop},
           "capital_usdt": cap, **counts, "decision_days": n_days,
           "eligible_per_day": {"min": int(min(elig)), "median": float(np.median(elig)), "max": int(max(elig))} if elig else None,
           **_stats(t)}
    if not n:
        return res, t
    res.update({
        "ci_net_bp": [bs_net["lo"] * bp, bs_net["hi"] * bp],
        "mean_rule_minus_twin_bp": float((t["net"] - t["twin"]).mean() * bp),
        "ci_rule_minus_twin_bp": [bs_diff["lo"] * bp, bs_diff["hi"] * bp],
        "sd_net_bp": float(t["net"].std(ddof=1) * bp) if n > 1 else np.nan,
        "se_boot_bp": bs_net["se"] * bp, "mde80_net_bp": MDE_FACTOR * bs_net["se"] * bp,
        "exit_share": {r: float((t["reason"] == r).mean()) for r in ("time", "stop", "gap")},
        "funding_missing_trades": int(t["fund_missing"].sum()),
        "funding_total_share_of_gross_total": float(t["fund"].sum() / abs(t["gross"].sum())) if t["gross"].sum() else np.nan,
        "long_share": float((t["d"] > 0).mean()),
        "total_net_usdt": float(t["net"].sum() * NOTIONAL),
        "max_drawdown_usdt": equity_drawdown(p, trades, period, cap),
    })
    res["max_drawdown_frac"] = res["max_drawdown_usdt"] / cap
    usdt = pd.Series(t["net"].to_numpy() * NOTIONAL, index=t["date"])
    yr = t.groupby(t["date"].dt.year)["net"]
    res["per_year"] = {str(y): {"net_usdt": float(s.sum() * NOTIONAL), "trades": int(s.size), "mean_net_bp": float(s.mean() * bp)}
                       for y, s in yr}
    res["per_year_usdt"] = {k: x["net_usdt"] for k, x in res["per_year"].items()}
    mon = t.groupby(t["date"].dt.strftime("%Y-%m"))["net"]
    res["per_month"] = {m: {"net_usdt": float(s.sum() * NOTIONAL), "trades": int(s.size), "mean_net_bp": float(s.mean() * bp)}
                        for m, s in mon}
    ms_ = usdt.groupby(t["date"].dt.strftime("%Y-%m").to_numpy()).sum()
    res["worst_month"] = [str(ms_.idxmin()), float(ms_.min())]
    res["months_positive"] = f"{int((ms_ > 0).sum())} of {len(ms_)}"
    res["legs"] = {leg: _stats(t[t["leg"] == leg]) for leg in ("gainer", "loser")}
    tert = np.nanquantile(t["v7"], [1 / 3, 2 / 3])
    liq = np.digitize(t["v7"], tert)
    res["by_liquidity_tercile"] = {"cutoffs_usdt_per_day": [float(x) for x in tert],
                                   **{name: _stats(t[liq == i]) for i, name in enumerate(("low", "mid", "high"))}}
    ar = t["r24"].abs()
    res["by_abs_r24"] = {f"{a:.0%}-{b:.0%}" if np.isfinite(b) else f">={a:.0%}": _stats(t[(ar >= a) & (ar < b)])
                         for a, b in R24_BUCKETS}
    rolled = _rolled(t, v.hold)
    nxt_cost = {(r.j, r.d, r.T): r.fee / 2 + r.slip / 2 for r in t.itertuples()}
    waived = sum(r.fee / 2 + r.slip / 2 + nxt_cost[(r.j, r.d, r.T + v.hold)] for r, roll in zip(t.itertuples(), rolled) if roll)
    res["rolls"] = {"share": float(rolled.mean()), "mean_net_bp_rolls_merged": float((t["net"].sum() + waived) / n * bp)}
    res["slippage_bp_per_side"] = {"median": float(t["s"].median() * bp), "p90": float(t["s"].quantile(0.9) * bp),
                                   "max": float(t["s"].max() * bp)}
    res["gap_or_delisting_exits"] = int((t["reason"] == "gap").sum())
    res["symbols_traded"] = int(t["symbol"].nunique())
    if sensitivity:
        res["sensitivity_mean_net_bp"] = {}
        for name, cc in SENSITIVITY.items():
            tr2, _ = run_variant(p, v, period, cc, feats, None, path=False)
            res["sensitivity_mean_net_bp"][name] = float(np.mean([x["net"] for x in tr2]) * bp) if tr2 else np.nan
    return res, t


def all_features(p: Panel, period: tuple[str, str]) -> dict:
    hours = sorted({T for h in (24, 72) for T in decision_hours(p, period, h)})
    return {T: features(p, T) for T in hours}


def verdict(test: dict, train: dict, drawdown_limit: float | None, years: list[str],
            reported_drawdown_limit: float | None = None) -> dict:
    """[movers.pass_bar] as agreed in amendment 1: checks 1-4 and 6 decide. With drawdown_limit None the drawdown
    check isn't scored; with reported_drawdown_limit it is still computed and returned under "reported"."""
    if not test.get("trades"):
        return {"verdict": "inconclusive", "checks": {}, "min_test_trades": MIN_TEST_TRADES}
    reported = {}
    if reported_drawdown_limit is not None:
        reported["5_test_drawdown_below_limit_not_scored"] = bool(test["max_drawdown_frac"] < reported_drawdown_limit)
    checks = {
        "1_test_net_ci_above_0": bool(test["mean_net_bp"] > 0 and test["ci_net_bp"][0] > 0),
        "2_rule_minus_twin_ci_above_0": bool(test["ci_rule_minus_twin_bp"][0] > 0),
        "3_each_test_year_positive": bool(all(test.get("per_year_usdt", {}).get(y, 0.0) > 0 for y in years)),
        "4_train_mean_net_above_0": bool(train.get("mean_net_bp", np.nan) > 0),
    }
    if drawdown_limit is not None:
        checks["5_test_drawdown_below_limit"] = bool(test["max_drawdown_frac"] < drawdown_limit)
    checks["6_at_least_30_test_trades"] = bool(test["trades"] >= MIN_TEST_TRADES)
    if test["trades"] < MIN_TEST_TRADES:
        v = "inconclusive"
    elif not test["mean_net_bp"] > 0:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks, "reported": reported, "min_test_trades": MIN_TEST_TRADES}
