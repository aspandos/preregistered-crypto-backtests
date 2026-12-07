"""Scoring shared by every crowd variant ([crowd.scoring]) and the verdict ([crowd.pass_bar])."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..patterns.score import block_bootstrap

VARIANTS_COUNTED = 8
INTERVAL = 1 - 0.05 / VARIANTS_COUNTED     # 99.375%, Bonferroni over the 8 counted variants
BLOCK_DAYS = 30
REPS = 10_000
MIN_TRADES = 30
BP = 1e4
COLUMNS = ["day", "dir", "net", "gross", "cost", "fund", "twin_dir", "twin_time", "entry_ms", "hold_h"]


def _ci(day_v: np.ndarray, day_n: np.ndarray, reps: int, interval: float) -> list:
    lo, hi = block_bootstrap(day_v, day_n, reps=reps, block=BLOCK_DAYS, seed=0, interval=interval)
    return [lo * BP, hi * BP]


def summarize(t: pd.DataFrame, n_days: int, eq: np.ndarray, capital: float, notional: float,
              reps: int = REPS, interval: float = INTERVAL) -> dict:
    """t: one row per trade (COLUMNS); day = entry day index inside the period (0 .. n_days - 1).
    Net, gross, cost, funding and the twins are fractions of the trade's notional."""
    day_net, day_dd, day_dt, day_n = (np.zeros(n_days) for _ in range(4))
    if len(t):
        k = t["day"].to_numpy(int)
        np.add.at(day_net, k, t["net"].to_numpy())
        np.add.at(day_dd, k, (t["net"] - t["twin_dir"]).to_numpy())
        np.add.at(day_dt, k, (t["net"] - t["twin_time"]).fillna(0).to_numpy())
        np.add.at(day_n, k, 1)
    mean = lambda col: float(col.mean() * BP) if len(t) else np.nan
    dd = float(np.max(np.maximum.accumulate(eq) - eq)) if eq.size else 0.0
    res = {
        "trades": int(len(t)),
        "mean_net_bp": mean(t["net"]),
        "ci_net_bp": _ci(day_net, day_n, reps, interval),
        "mean_twin_dir_bp": mean(t["twin_dir"]),
        "mean_rule_minus_twin_dir_bp": mean(t["net"] - t["twin_dir"]),
        "ci_rule_minus_twin_dir_bp": _ci(day_dd, day_n, reps, interval),
        "mean_twin_time_bp": mean(t["twin_time"]),
        "mean_rule_minus_twin_time_bp": mean(t["net"] - t["twin_time"]),
        "ci_rule_minus_twin_time_bp": _ci(day_dt, day_n, reps, interval),
        "twin_time_missing": int(t["twin_time"].isna().sum()) if len(t) else 0,
        "mean_gross_bp": mean(t["gross"]), "mean_cost_bp": mean(t["cost"]), "mean_funding_bp": mean(t["fund"]),
        "sd_net_bp": float(t["net"].std(ddof=1) * BP) if len(t) > 1 else np.nan,
        "hit_rate": float((t["net"] > 0).mean()) if len(t) else np.nan,
        "long_share": float((t["dir"] > 0).mean()) if len(t) else np.nan,
        "mean_hold_h": float(t["hold_h"].mean()) if len(t) else np.nan,
        "total_net_usdt": float(t["net"].sum() * notional),
        "capital_usdt": capital, "notional_usdt": notional,
        "max_drawdown_usdt": dd, "max_drawdown_frac": dd / capital,
    }
    res["min_detectable_net_bp"] = 2.5 * res["sd_net_bp"] / np.sqrt(len(t)) if len(t) > 1 else np.nan
    res["per_year_usdt"], res["worst_month"], res["months_positive"] = {}, None, None
    if len(t):
        dates = pd.to_datetime(t["entry_ms"].to_numpy(np.int64), unit="ms", utc=True)
        usdt = pd.Series(t["net"].to_numpy() * notional, index=dates)
        res["per_year_usdt"] = {str(y): float(v) for y, v in usdt.groupby(dates.year).sum().items()}
        mon = usdt.groupby(dates.strftime("%Y-%m")).sum()
        res["worst_month"] = [str(mon.idxmin()), float(mon.min())]
        res["months_positive"] = f"{int((mon > 0).sum())} of {len(mon)} months with a trade"
        res["per_side"] = {
            ("long" if s > 0 else "short"): {"trades": int((t["dir"] == s).sum()),
                                             "mean_net_bp": float(t.loc[t["dir"] == s, "net"].mean() * BP),
                                             "mean_rule_minus_twin_time_bp": float((t.loc[t["dir"] == s, "net"] - t.loc[t["dir"] == s, "twin_time"]).mean() * BP)}
            for s in (1, -1) if (t["dir"] == s).any()}
        res["first_entry_utc"] = str(dates.min())
    return res


def verdict(test: dict, train: dict, drawdown_limit: float | None, years: list[str]) -> dict:
    """[crowd.pass_bar]: pass needs every check; fail = at least 30 test trades and a mean net <= 0; anything else
    (fewer than 30 trades, or a positive mean that misses a check) is inconclusive. drawdown_limit None = the
    drawdown is reported, not scored."""
    lo = lambda k: test[k][0] if test[k] and test[k][0] is not None else np.nan
    checks = {
        "1_test_net_ci_above_0": bool(test["mean_net_bp"] > 0 and lo("ci_net_bp") > 0),
        "2_rule_minus_direction_twin_ci_above_0": bool(lo("ci_rule_minus_twin_dir_bp") > 0),
        "3_rule_minus_timing_twin_ci_above_0": bool(lo("ci_rule_minus_twin_time_bp") > 0),
        "4_each_test_year_positive": bool(all(test.get("per_year_usdt", {}).get(y, 0.0) > 0 for y in years)),
        "5_train_mean_net_above_0": bool(train["mean_net_bp"] > 0),
    }
    if drawdown_limit is not None:
        checks["6_test_drawdown_below_limit"] = bool(test["max_drawdown_frac"] < drawdown_limit)
    checks["7_at_least_30_test_trades"] = bool(test["trades"] >= MIN_TRADES)
    if test["trades"] >= MIN_TRADES and not test["mean_net_bp"] > 0:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks}
