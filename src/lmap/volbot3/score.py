"""volbot3 scoring ([volbot3.scoring], [volbot3.gate]): volbot's per-trade statistics (lmap.volbot.score.stats) with
98.75% intervals for 4 versions from the same day-block bootstrap (lmap.movers.score.block_bootstrap: calendar days,
2000 reps, seed 0, 7-day blocks), the gate, each version minus base, and the book filter's skip reads."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS
from ..movers.score import REPS, block_bootstrap
from ..volbot import score as VSc
from ..volbot.score import day_arrays

N_VERSIONS = 4
INTERVAL = 1 - 0.05 / N_VERSIONS
MDE_FACTOR = NormalDist().inv_cdf(1 - 0.05 / (2 * N_VERSIONS)) + NormalDist().inv_cdf(0.80)
BLOCK = 7
MIN_TRADES = 30
BP = 1e4


def stats(t: pd.DataFrame, t0: int, period: tuple[str, str]) -> dict:
    """volbot's statistics, its 97.5% intervals replaced by 98.75% ones (the same draws: same seed, reps, blocks)."""
    res = VSc.stats(t, t0, period, block=BLOCK)
    if not res.get("trades"):
        return res
    dn, dc = day_arrays(t, t0, *period, "net")
    dd, _ = day_arrays(t, t0, *period, lambda x: (x["net"] - x["twin"]).to_numpy())
    bn = block_bootstrap(dn, dc, block=BLOCK, interval=INTERVAL)
    bd = block_bootstrap(dd, dc, block=BLOCK, interval=INTERVAL)
    res.update({"interval": INTERVAL, "ci_net_bp": [bn["lo"] * BP, bn["hi"] * BP],
                "ci_net_minus_twin_bp": [bd["lo"] * BP, bd["hi"] * BP], "se_boot_bp": bn["se"] * BP,
                "mde80_bp": MDE_FACTOR * bn["se"] * BP,
                "mean_cost_bp": float((t["fee"] + t["slip"]).mean() * BP)})
    return res


def sub(t: pd.DataFrame) -> dict:
    out = VSc._sub(t)
    if len(t):
        out.update({"mean_fee_bp": float(t["fee"].mean() * BP), "mean_slip_bp": float(t["slip"].mean() * BP),
                    "mean_fund_bp": float(t["fund"].mean() * BP)})
    return out


def gate(y23: dict, y24: dict, pooled: dict) -> dict:
    """[volbot3.gate], point estimates: >= 30 trades in 2023 and in 2024; mean net > 0 in each; 2023-24 pooled mean
    (version - twin) > 0. Reported with it: whether the pooled net's 98.75% interval is above zero."""
    c1 = y23.get("trades", 0) >= MIN_TRADES and y24.get("trades", 0) >= MIN_TRADES
    c2 = c1 and y23["mean_net_bp"] > 0 and y24["mean_net_bp"] > 0
    c3 = pooled.get("trades", 0) > 0 and pooled["mean_net_minus_twin_bp"] > 0
    lo = pooled.get("ci_net_bp", [np.nan])[0] if pooled.get("trades") else np.nan
    return {"trades_at_least_30_each_year": bool(c1), "net_above_0_each_year": bool(c2),
            "minus_twin_2023_24_above_0": bool(c3), "passed": bool(c1 and c2 and c3),
            "pooled_net_interval_above_0": bool(np.isfinite(lo) and lo > 0)}


def paired_bootstrap(s1: np.ndarray, c1: np.ndarray, s2: np.ndarray, c2: np.ndarray, reps: int = REPS,
                     block: int = BLOCK, seed: int = 0, interval: float = INTERVAL) -> dict:
    """The movers block bootstrap with the same resampled days for two books: sum1 / n1 - sum2 / n2."""
    n = s1.size
    if c1.sum() == 0 or c2.sum() == 0 or n < block:
        return {"lo": np.nan, "hi": np.nan, "se": np.nan}
    rng = np.random.default_rng(seed)
    n_blocks = -(-n // block)
    starts = rng.integers(0, n - block + 1, size=(reps, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)).reshape(reps, -1)[:, :n]
    n1, n2 = c1[idx].sum(axis=1), c2[idx].sum(axis=1)
    ok = (n1 > 0) & (n2 > 0)
    stat = np.where(ok, s1[idx].sum(axis=1) / np.where(ok, n1, 1) - s2[idx].sum(axis=1) / np.where(ok, n2, 1), np.nan)
    a = (1 - interval) / 2
    return {"lo": float(np.nanquantile(stat, a)), "hi": float(np.nanquantile(stat, 1 - a)),
            "se": float(np.nanstd(stat, ddof=1))}


def minus_base(tv: pd.DataFrame, tb: pd.DataFrame, t0: int, period: tuple[str, str]) -> dict:
    """A version minus base on the same coverage and period: mean net and mean gross per trade, with 98.75% intervals
    from the same resampled days."""
    if not len(tv) or not len(tb):
        return {"trades": [int(len(tv)), int(len(tb))]}
    out = {"trades": [int(len(tv)), int(len(tb))]}
    for col in ("net", "gross"):
        s1, c1 = day_arrays(tv, t0, *period, col)
        s2, c2 = day_arrays(tb, t0, *period, col)
        b = paired_bootstrap(s1, c1, s2, c2)
        out[f"{col}_bp"] = float((tv[col].mean() - tb[col].mean()) * BP)
        out[f"ci_{col}_bp"] = [b["lo"] * BP, b["hi"] * BP]
    return out


def _year(t0: int, T: np.ndarray) -> np.ndarray:
    return pd.to_datetime(t0 + np.asarray(T, np.int64) * HOUR_MS, unit="ms", utc=True).year.to_numpy()


def skip_shares(checked: pd.DataFrame, t0: int) -> dict:
    """Of the signals that reached the book check: the thin and no-book shares, by year and slice."""
    def share(c: pd.DataFrame) -> dict:
        n = len(c)
        return {"signals": int(n), "thin_share": float((c["code"] == 2).mean()) if n else None,
                "no_book_share": float((c["code"] == 1).mean()) if n else None}
    if not len(checked):
        return {"all": share(checked)}
    yr = _year(t0, checked["T"])
    out = {"all": share(checked), "by_year": {str(y): share(checked[yr == y]) for y in np.unique(yr)},
           "top20_rows": share(checked[checked["top20"].astype(bool)]),
           "moment_only_rows": share(checked[checked["moment"].astype(bool) & ~checked["top20"].astype(bool)])}
    return out


def would_be(wb: pd.DataFrame) -> dict:
    """The skipped signals' trades had they been taken, thin and no-book apart (per trade, bp)."""
    out = {}
    for code, name in ((2, "thin"), (1, "no_book")):
        w = wb[wb["code"] == code]
        out[name] = {"trades": int(len(w))}
        if len(w):
            out[name].update({k + "_bp": float(w[k].mean() * BP) for k in ("gross", "fee", "slip", "fund", "net")})
            out[name]["cost_bp"] = float((w["fee"] + w["slip"]).mean() * BP)
    return out
