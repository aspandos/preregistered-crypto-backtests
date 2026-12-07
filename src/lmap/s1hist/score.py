"""Scoring per s1hist/preregistration.toml [s1hist.scoring], and the pass bar once it is agreed."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from .data import MIN_MS, Minutes
from .engine import Costs, Variant, equity, max_drawdown, simulate

CAPITAL = 10_000.0
BLOCK_DAYS = 7
REPS = 2000
N_TESTS = 6
INTERVAL = 1 - 0.05 / N_TESTS
MDE_FACTOR = NormalDist().inv_cdf(1 - 0.05 / (2 * N_TESTS)) + NormalDist().inv_cdf(0.80)
MIN_TEST_TRADES = 30
DAY_MS = 86_400_000
SENSITIVITY = {"slip_0bp": (Costs(slip_bps=0.0), True), "slip_2bp": (Costs(slip_bps=2.0), True),
               "fee_0.04%": (Costs(fee=0.0004), True), "target_first": (Costs(), False)}


def variants(prereg: dict) -> list[Variant]:
    out = []
    for name, v in prereg["s1hist"]["variants"].items():
        others = ()
        if name.startswith("V3"):
            others = ("eth", "sol")
        elif name.startswith("V4"):
            others = ("spot",)
        out.append(Variant(name, float(v["z_min"]), float(v["take_profit"]), float(v["stop_loss"]),
                           int(v["hold_min"]), others))
    return out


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


def period_bounds(m: Minutes, period: tuple[str, str]) -> tuple[int, int]:
    """First and last 1m bar index of the period (00:00 of the first day .. 23:59 of the last)."""
    return m.index(period[0]), m.index(period[1]) + 1439


def score_variant(m: Minutes, v: Variant, z: dict, period: tuple[str, str], c: Costs = Costs(),
                  sensitivity: bool = True) -> tuple[dict, pd.DataFrame]:
    lo, hi = period_bounds(m, period)
    trades, counts = simulate(m, v, z, lo, hi, c)
    cols = ["t", "e", "x_end", "dir", "reason", "both", "raw_exit", "net", "gross", "fund", "cost", "twin", "bracket_twin"]
    t = pd.DataFrame(trades, columns=cols)
    day0 = (m.t0 + lo * MIN_MS) // DAY_MS
    n_days = ((m.t0 + hi * MIN_MS) // DAY_MS) - day0 + 1
    day_net, day_diff, day_n = np.zeros(n_days), np.zeros(n_days), np.zeros(n_days)
    if len(t):
        k = ((m.t0 + t["e"].to_numpy() * MIN_MS) // DAY_MS - day0).astype(int)
        np.add.at(day_net, k, t["net"].to_numpy())
        np.add.at(day_diff, k, (t["net"] - t["twin"]).to_numpy())
        np.add.at(day_n, k, 1)
    eq = equity(m, trades, c, lo, hi, CAPITAL)
    bp = 1e4
    bs_net, bs_diff = block_bootstrap(day_net, day_n), block_bootstrap(day_diff, day_n)
    n = len(t)
    mean = lambda col: float(t[col].mean() * bp) if n else np.nan
    share = lambda mask: float(mask.mean()) if n else np.nan
    res = {
        "variant": v.name, "params": {"z_min": v.z_min, "tp": v.tp, "sl": v.sl, "hold_min": v.hold, "others": list(v.others)},
        "trades": n, **counts, "trades_per_day": n / n_days,
        "mean_net_bp": mean("net"), "ci_net_bp": [bs_net["lo"] * bp, bs_net["hi"] * bp],
        "mean_twin_bp": mean("twin"),
        "mean_rule_minus_twin_bp": float((t["net"] - t["twin"]).mean() * bp) if n else np.nan,
        "ci_rule_minus_twin_bp": [bs_diff["lo"] * bp, bs_diff["hi"] * bp],
        "mean_bracket_twin_bp": mean("bracket_twin"),
        "mean_gross_bp": mean("gross"), "mean_cost_bp": mean("cost"), "mean_funding_bp": mean("fund"),
        "sd_net_bp": float(t["net"].std(ddof=1) * bp) if n > 1 else np.nan,
        "hit_rate": share(t["net"] > 0), "long_share": share(t["dir"] > 0),
        "exit_share": {r: share(t["reason"] == r) for r in ("tp", "sl", "time", "time_gap", "time_period_end")},
        "stop_and_target_same_bar_share": share(t["both"].astype(bool)),
        "mean_hold_min": float((t["x_end"] - t["e"]).mean()) if n else np.nan,
        "total_net_usdt": float(t["net"].sum() * CAPITAL),
        "max_drawdown_usdt": max_drawdown(eq),
        "se_boot_bp": bs_net["se"] * bp,
    }
    res["max_drawdown_frac"] = res["max_drawdown_usdt"] / CAPITAL
    res["mde80_net_bp"] = MDE_FACTOR * res["se_boot_bp"]
    if n:
        dates = pd.to_datetime(m.t0 + t["e"].to_numpy() * MIN_MS, unit="ms", utc=True)
        usdt = pd.Series(t["net"].to_numpy() * CAPITAL, index=dates)
        res["per_year_usdt"] = {str(y): float(x) for y, x in usdt.groupby(dates.year).sum().items()}
        mon = usdt.groupby(dates.strftime("%Y-%m")).sum()
        res["worst_month"] = [str(mon.idxmin()), float(mon.min())]
        res["months_positive"] = f"{int((mon > 0).sum())} of {len(mon)}"
    if sensitivity:
        res["sensitivity_mean_net_bp"] = {}
        for k, (cc, stop_first) in SENSITIVITY.items():
            tr2, _ = simulate(m, v, z, lo, hi, cc, stop_first)
            res["sensitivity_mean_net_bp"][k] = float(np.mean([x["net"] for x in tr2]) * bp) if tr2 else np.nan
    return res, t


def verdict(test: dict, train: dict, drawdown_limit: float | None, years: list[str]) -> dict:
    """[s1hist.pass_bar] (binding only after the owner's yes, recorded under [amendments])."""
    checks = {
        "1_test_net_ci_above_0": bool(test["mean_net_bp"] > 0 and test["ci_net_bp"][0] > 0),
        "2_rule_minus_twin_ci_above_0": bool(test["ci_rule_minus_twin_bp"][0] > 0),
        "3_each_test_year_positive": bool(all(test.get("per_year_usdt", {}).get(y, 0.0) > 0 for y in years)),
        "4_train_mean_net_above_0": bool(train["mean_net_bp"] > 0),
    }
    if drawdown_limit is not None:
        checks["5_test_drawdown_below_limit"] = bool(test["max_drawdown_frac"] < drawdown_limit)
    if test["trades"] < MIN_TEST_TRADES:
        v = "inconclusive"
    elif not test["mean_net_bp"] > 0:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks, "min_test_trades": MIN_TEST_TRADES}
