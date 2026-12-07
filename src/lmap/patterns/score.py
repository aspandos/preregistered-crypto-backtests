"""Trades, scoring and the verdict per patterns/preregistration.toml ([patterns.scoring], [patterns.pass_bar])."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..daytrade.data import BAR_MS, DAY_MS
from .detect import FAMILIES, signals
from .engine import HOLD, TIMEFRAMES, Costs, Flat, direction_twin, equity, max_drawdown, price, timing_twin

CAPITAL = 10_000.0
BLOCK_DAYS = 30
REPS = 10_000
TESTS = len(FAMILIES) * len(TIMEFRAMES)            # 8
INTERVAL = 1 - 0.05 / TESTS                        # 99.375%
MIN_TRADES = 30
SENSITIVITY = {"slip_0bp": Costs(slip_bps=0.0), "slip_2bp": Costs(slip_bps=2.0), "fee_0.04%": Costs(fee=0.0004)}
BARS_PER_DAY = DAY_MS // BAR_MS


def period_bars(f: Flat, period: tuple[str, str]) -> tuple[int, int]:
    """First and last 5m bar of the period (from its first day 00:00 to its last day 23:55 UTC)."""
    lo = f.bar_index(int(pd.Timestamp(period[0], tz="UTC").value // 10**6))
    hi = f.bar_index(int(pd.Timestamp(period[1], tz="UTC").value // 10**6)) + BARS_PER_DAY - 1
    return lo, min(hi, f.C.size - 1)


def all_signals(f: Flat) -> dict[str, dict]:
    return {tf: signals(f.tf_closes(n)) for tf, n in TIMEFRAMES.items()}


def make_trades(f: Flat, sig: list, n: int, pb: tuple[int, int]) -> tuple[list, dict]:
    """One position per test: a detection at window end j enters at the open of timeframe bar j + 1 and exits at
    the close of bar j + HOLD. Entries before the period, while a position is open, or whose exit would fall after
    the period's last bar are skipped (counted)."""
    lo, hi = pb
    trades, last_x = [], -1
    skips = {"skipped_position_open": 0, "skipped_exit_after_period": 0, "skipped_missing_bar": 0}
    for j, s, typ in sig:
        e, x = (j + 1) * n, (j + 1 + HOLD) * n - 1
        if e < lo:
            continue
        if e > hi:
            break
        if x > hi:
            skips["skipped_exit_after_period"] += 1
            continue
        if e <= last_x:
            skips["skipped_position_open"] += 1
            continue
        if not (np.isfinite(f.O[e]) and np.isfinite(f.C[x])):
            skips["skipped_missing_bar"] += 1
            continue
        trades.append((s, e, x, typ, j))
        last_x = x
    return trades, skips


def block_bootstrap(day_net: np.ndarray, day_n: np.ndarray, reps: int = REPS, block: int = BLOCK_DAYS,
                    seed: int = 0, interval: float = INTERVAL) -> tuple[float, float]:
    """Moving-block bootstrap over calendar days of sum(net) / number of trades."""
    n = day_net.size
    if day_n.sum() == 0 or n < block:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    n_blocks = -(-n // block)
    stats = []
    for chunk in range(0, reps, 1000):
        r = min(1000, reps - chunk)
        starts = rng.integers(0, n - block + 1, size=(r, n_blocks))
        idx = (starts[:, :, None] + np.arange(block)).reshape(r, -1)[:, :n]
        num, den = day_net[idx].sum(axis=1), day_n[idx].sum(axis=1)
        stats.append(np.where(den > 0, num / np.where(den > 0, den, 1), np.nan))
    stat = np.concatenate(stats)
    a = (1 - interval) / 2
    return (float(np.nanquantile(stat, a)), float(np.nanquantile(stat, 1 - a)))


def lmw_one_bar(f: Flat, sig: list, n: int, pb: tuple[int, int]) -> dict:
    """Reported, not scored: LMW's conditional return, the next timeframe bar's close-to-close return after every
    detection whose next bar is in the period, signed by the family's direction (gross, no costs)."""
    lo, hi = pb
    c = f.tf_closes(n)
    r = [s * (c[j + 1] / c[j] - 1) for j, s, _ in sig if lo <= (j + 1) * n and (j + 2) * n - 1 <= hi]
    r = np.array([v for v in r if np.isfinite(v)])
    return {"n": int(r.size), "mean_bp": float(r.mean() * 1e4) if r.size else np.nan,
            "sd_bp": float(r.std(ddof=1) * 1e4) if r.size > 1 else np.nan}


def score_test(f: Flat, fam: str, tf: str, pb: tuple[int, int], sig_tf: dict, c: Costs = Costs(),
               timing: dict | None = None) -> dict:
    n = TIMEFRAMES[tf]
    lo, hi = pb
    sig = sig_tf[fam]
    trades, skips = make_trades(f, sig, n, pb)
    timing = timing_twin(f, n, pb, c) if timing is None else timing
    stats: dict = {}
    rows = []
    for s, e, x, typ, j in trades:
        p = price(f, s, e, x, c, stats)
        rows.append({"dir": s, "e": e, "x": x, "type": typ, "net": p["net"], "gross": p["gross"], "cost": p["cost"],
                     "fund": p["fund"], "twin_dir": direction_twin(f, e, x, c), "twin_time": timing[s]})
    t = pd.DataFrame(rows, columns=["dir", "e", "x", "type", "net", "gross", "cost", "fund", "twin_dir", "twin_time"])
    n_days = (hi - lo + 1) // BARS_PER_DAY
    day_net, day_dd, day_dt, day_n = (np.zeros(n_days) for _ in range(4))
    if len(t):
        k = ((t["e"].to_numpy() - lo) // BARS_PER_DAY).astype(int)
        np.add.at(day_net, k, t["net"].to_numpy())
        np.add.at(day_dd, k, (t["net"] - t["twin_dir"]).to_numpy())
        np.add.at(day_dt, k, (t["net"] - t["twin_time"]).fillna(0).to_numpy())
        np.add.at(day_n, k, 1)
    eq = equity(f, [(s, e, x) for s, e, x, *_ in trades], c, pb, CAPITAL)
    bp = 1e4
    mean = lambda col: float(col.mean() * bp) if len(t) else np.nan
    res = {
        "family": fam, "timeframe": tf, "trades": int(len(t)), "detections": len(sig), **skips, **stats,
        "types": {k: int(v) for k, v in t["type"].value_counts().items()} if len(t) else {},
        "mean_net_bp": mean(t["net"]),
        "ci_net_bp": [v * bp for v in block_bootstrap(day_net, day_n)],
        "mean_twin_dir_bp": mean(t["twin_dir"]),
        "mean_rule_minus_twin_dir_bp": mean(t["net"] - t["twin_dir"]),
        "ci_rule_minus_twin_dir_bp": [v * bp for v in block_bootstrap(day_dd, day_n)],
        "twin_time_bp": {"long": timing[1] * bp, "short": timing[-1] * bp},
        "mean_twin_time_bp": mean(t["twin_time"]),
        "mean_rule_minus_twin_time_bp": mean(t["net"] - t["twin_time"]),
        "ci_rule_minus_twin_time_bp": [v * bp for v in block_bootstrap(day_dt, day_n)],
        "mean_gross_bp": mean(t["gross"]), "mean_cost_bp": mean(t["cost"]), "mean_funding_bp": mean(t["fund"]),
        "sd_net_bp": float(t["net"].std(ddof=1) * bp) if len(t) > 1 else np.nan,
        "hit_rate": float((t["net"] > 0).mean()) if len(t) else np.nan,
        "long_share": float((t["dir"] > 0).mean()) if len(t) else np.nan,
        "total_net_usdt": float(t["net"].sum() * CAPITAL),
        "max_drawdown_usdt": max_drawdown(eq),
        "lmw_one_bar": lmw_one_bar(f, sig, n, pb),
    }
    res["max_drawdown_frac"] = res["max_drawdown_usdt"] / CAPITAL
    res["min_detectable_net_bp"] = 2.5 * res["sd_net_bp"] / np.sqrt(len(t)) if len(t) > 1 else np.nan
    res["per_year_usdt"], res["worst_month"], res["months_positive"] = {}, None, None
    if len(t):
        dates = pd.to_datetime(f.t0 + t["e"].to_numpy() * BAR_MS, unit="ms", utc=True)
        usdt = pd.Series(t["net"].to_numpy() * CAPITAL, index=dates)
        res["per_year_usdt"] = {str(y): float(v) for y, v in usdt.groupby(dates.year).sum().items()}
        mon = usdt.groupby(dates.strftime("%Y-%m")).sum()
        res["worst_month"] = [str(mon.idxmin()), float(mon.min())]
        res["months_positive"] = f"{int((mon > 0).sum())} of {len(mon)} months with a trade"
        res["first_trade_utc"] = str(dates.min())
        res["last_exit_utc"] = str(pd.to_datetime(f.t0 + (int(t["x"].max()) + 1) * BAR_MS, unit="ms", utc=True))
    res["sensitivity_mean_net_bp"] = {
        k: float(np.mean([price(f, s, e, x, cc)["net"] for s, e, x, *_ in trades]) * bp) if trades else np.nan
        for k, cc in SENSITIVITY.items()}
    return res


def verdict(test: dict, train: dict, drawdown_limit: float, years: list[str]) -> dict:
    """[patterns.pass_bar]: pass needs all seven checks; fail = at least 30 trades and mean net <= 0;
    anything else (including fewer than 30 trades) is inconclusive."""
    lo = lambda k: test[k][0] if test[k] and test[k][0] is not None else np.nan
    checks = {
        "1_test_net_ci_above_0": bool(test["mean_net_bp"] > 0 and lo("ci_net_bp") > 0),
        "2_rule_minus_direction_twin_ci_above_0": bool(lo("ci_rule_minus_twin_dir_bp") > 0),
        "3_rule_minus_timing_twin_ci_above_0": bool(lo("ci_rule_minus_twin_time_bp") > 0),
        "4_each_test_year_positive": bool(all(test.get("per_year_usdt", {}).get(y, 0.0) > 0 for y in years)),
        "5_train_mean_net_above_0": bool(train["mean_net_bp"] > 0),
        "6_test_drawdown_below_limit": bool(test["max_drawdown_frac"] < drawdown_limit),
        "7_at_least_30_test_trades": bool(test["trades"] >= MIN_TRADES),
    }
    if test["trades"] >= MIN_TRADES and not test["mean_net_bp"] > 0:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks}
