"""Summaries and the weekly block bootstrap (fundcarry/preregistration.toml [scoring])."""
from __future__ import annotations

import math
import time

import numpy as np
import pandas as pd

DAY_MS = 86_400_000
BAR_MS = 300_000
Z_MDE = 2.2414 + 0.8416          # z(1 - 0.05/4) + z(0.80)


def utc(x: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(x) / 1000))


def nav_summary(t: np.ndarray, nav: np.ndarray, cap: float, bar_ms: int = BAR_MS) -> dict:
    """Calendar years, CAGR, worst month and max drawdown of one book (the carry study's formulas)."""
    s = pd.Series(nav, index=pd.to_datetime(t, unit="ms", utc=True))

    def period(freq: str) -> pd.Series:
        last = s.resample(freq).last().dropna()
        base = last.shift(1)
        base.iloc[0] = cap
        return last / base - 1

    years, months = period("YE"), period("ME")
    peak = np.maximum.accumulate(nav)
    dd = 1 - nav / peak
    days = (t[-1] + bar_ms - t[0]) / DAY_MS
    return {"start": utc(t[0]), "end": utc(t[-1] + bar_ms), "days": round(days, 2), "nav_end": float(nav[-1]),
            "total_return": float(nav[-1] / cap - 1),
            "cagr": float((nav[-1] / cap) ** (365.25 / days) - 1) if nav[-1] > 0 else None,
            "years": {str(k.year): float(v) for k, v in years.items()},
            "worst_month": {"month": months.idxmin().strftime("%Y-%m"), "return": float(months.min())},
            "max_drawdown": float(dd.max()), "max_drawdown_at": utc(t[int(dd.argmax())])}


def block_bootstrap(x: np.ndarray, block: int = 8, reps: int = 10_000, seed: int = 0, level: float = 0.975) -> dict:
    """Moving-block bootstrap of the mean of a weekly series: blocks of `block` consecutive weeks drawn with
    replacement, joined and cut to the series length."""
    x = np.asarray(x, float)
    n = x.size
    if n < 2:
        return {"n": int(n), "mean": float(x.mean()) if n else None}
    b = max(1, min(block, n))
    nb = math.ceil(n / b)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n - b + 1, size=(reps, nb))
    idx = (starts[:, :, None] + np.arange(b)[None, None, :]).reshape(reps, -1)[:, :n]
    means = x[idx].mean(axis=1)
    a = (1 - level) / 2
    se = float(means.std(ddof=1))
    return {"n": int(n), "block_weeks": int(b), "mean": float(x.mean()), "lo": float(np.quantile(means, a)),
            "hi": float(np.quantile(means, 1 - a)), "se": se, "mde80": Z_MDE * se, "level": level,
            "mean_annualized_simple": float(x.mean() * 365.25 / 7)}


def weekly_returns(nav: np.ndarray, i0: int, ks: list[int]) -> np.ndarray:
    """Returns between consecutive decision bars ks (NAV after the trades at each)."""
    v = np.array([nav[k - i0] for k in ks], float)
    return v[1:] / v[:-1] - 1
