"""Scoring per trendml/preregistration.toml [trendml.scoring] and the pass bar ([trendml.pass_bar]) once agreed."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from ..movers.score import block_bootstrap
from .book import CAPITAL, max_drawdown
from .data import Study

BLOCK_WEEKS = 4
REPS = 2000
N_TESTS = 4
INTERVAL = 1 - 0.05 / N_TESTS
MDE_FACTOR = NormalDist().inv_cdf(1 - 0.05 / (2 * N_TESTS)) + NormalDist().inv_cdf(0.80)
MIN_WEEKS = 30
DD_REPORTED = 0.20
BP = 1e4


def _boot(x: np.ndarray) -> dict:
    return block_bootstrap(np.asarray(x, float), np.ones(len(x)), REPS, BLOCK_WEEKS, 0, INTERVAL)


def summarize(st: Study, b: dict, full: bool = True) -> dict:
    days = b["days"]
    W = len(days)
    if W == 0:
        return {"weeks": 0}
    net = b["net"]
    bs = _boot(net)
    sd = float(np.std(net, ddof=1)) if W > 1 else float("nan")
    res = {"weeks": W, "first_week": st.date(days[0]), "last_week": st.date(days[-1]),
           "weeks_with_position": int((b["positions"] > 0).sum()),
           "mean_net_bp": float(net.mean() * BP), "ci_net_bp": [bs["lo"] * BP, bs["hi"] * BP],
           "sharpe_ann": float(net.mean() / sd * np.sqrt(52)) if sd > 0 else float("nan"),
           "ann_net_pct": float(net.mean() * 52 * 100), "total_net_usdt": float(net.sum() * CAPITAL)}
    if "equity" in b:
        dd = max_drawdown(b["equity"])
        res["max_drawdown_usdt"] = dd
        res["max_drawdown_frac"] = dd / CAPITAL
    if not full:
        return res
    bd, bt = _boot(b["diff_dir"]), _boot(b["diff_time"])
    res.update({
        "se_boot_bp": bs["se"] * BP, "mde80_net_bp": MDE_FACTOR * bs["se"] * BP,
        "mde80_sharpe_ann": float(MDE_FACTOR * bs["se"] / sd * np.sqrt(52)) if sd > 0 else float("nan"),
        "sd_net_bp": sd * BP,
        "mean_gross_bp": float(b["gross"].mean() * BP), "mean_price_bp": float(b["price"].mean() * BP),
        "mean_fund_bp": float(b["fund"].mean() * BP), "mean_cost_bp": float(b["cost"].mean() * BP),
        "mean_rule_minus_dir_twin_bp": float(b["diff_dir"].mean() * BP),
        "ci_rule_minus_dir_twin_bp": [bd["lo"] * BP, bd["hi"] * BP],
        "mean_rule_minus_time_twin_bp": float(b["diff_time"].mean() * BP),
        "ci_rule_minus_time_twin_bp": [bt["lo"] * BP, bt["hi"] * BP],
        "win_rate_weeks": float((net > 0).mean()),
        "mean_turnover_pct": float(b["turnover"].mean() * 100),
        "mean_gross_exposure_pct": float(b["gross_exposure"].mean() * 100),
        "mean_long_exposure_pct": float(b["long_exposure"].mean() * 100),
        "mean_short_exposure_pct": float(b["short_exposure"].mean() * 100),
        "universe_per_week": {"min": int(b["universe"].min()), "median": float(np.median(b["universe"])),
                              "max": int(b["universe"].max())},
        "skipped_entries": int(b["skipped"].sum()), "gap_exits": int(b["gap_exits"].sum()),
        "funding_missing_position_weeks": int(b["funding_missing"].sum()),
        "position_weeks": int(b["positions"].sum()),
        "symbols_traded": int((b["N"] != 0).any(axis=0).sum()),
    })
    dates = pd.to_datetime([st.date(m) for m in days])
    s = pd.Series(net * CAPITAL, index=dates)
    res["per_year"] = {str(y): {"net_usdt": float(v.sum()), "weeks": int(v.size), "mean_net_bp": float(v.mean() / CAPITAL * BP)}
                       for y, v in s.groupby(s.index.year)}
    mon = s.groupby(s.index.strftime("%Y-%m")).sum()
    res["per_month_usdt"] = {k: float(v) for k, v in mon.items()}
    res["worst_month"] = [str(mon.idxmin()), float(mon.min())]
    res["months_positive"] = f"{int((mon > 0).sum())} of {len(mon)}"
    return res


def verdict(test: dict, train: dict, val: dict, is_ml: bool, gate_ok: bool | None, base_test_mean: float | None,
            years: list, dd_limit: float | None = None) -> dict:
    """[trendml.pass_bar]; dd_limit None = drawdown reported, not scored."""
    if not test.get("weeks"):
        return {"verdict": "inconclusive", "checks": {}}
    checks = {
        "1_test_net_ci_above_0": bool(test["mean_net_bp"] > 0 and test["ci_net_bp"][0] > 0),
        "2_rule_minus_dir_twin_ci_above_0": bool(test["ci_rule_minus_dir_twin_bp"][0] > 0),
        "3_rule_minus_time_twin_ci_above_0": bool(test["ci_rule_minus_time_twin_bp"][0] > 0),
        "4_each_test_year_positive": bool(all(test.get("per_year", {}).get(y, {}).get("net_usdt", 0.0) > 0 for y in years)),
        "5_train_and_validation_mean_above_0": bool(train.get("mean_net_bp", np.nan) > 0 and val.get("mean_net_bp", np.nan) > 0),
    }
    if is_ml:
        checks["6_ml_gate_and_above_baseline_on_test"] = bool(gate_ok and base_test_mean is not None
                                                             and test["mean_net_bp"] > base_test_mean)
    if dd_limit is not None:
        checks["dd_test_drawdown_below_limit"] = bool(test.get("max_drawdown_frac", np.inf) < dd_limit)
    checks["7_at_least_30_weeks_with_position"] = bool(test["weeks_with_position"] >= MIN_WEEKS)
    reported = {"drawdown_below_20pct_not_scored": bool(test.get("max_drawdown_frac", np.inf) < DD_REPORTED)}
    if is_ml and not gate_ok:
        v = "not counted"
    elif test["weeks_with_position"] < MIN_WEEKS:
        v = "inconclusive"
    elif not test["mean_net_bp"] > 0:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks, "reported": reported}
