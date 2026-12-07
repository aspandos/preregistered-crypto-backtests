"""The funding-drop signal and the funding exit (fundchg/preregistration.toml [signal], [exits]).

Everything at a settlement T uses rates settled at or before T only. A rate settled at T is known at T, and the
trade fills at the open of the 1h bar that starts at T + 1 h.
"""
from __future__ import annotations

import numpy as np

from ..crowd.signals import stats

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
REF_DAYS = 90            # reference: the changes at the settlements in [T - 90 d, T), T excluded
MIN_REF = 200
Q_DROP = 0.05


def changes(f_t: np.ndarray, f_rate: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """rate8 (the settled rate scaled to an 8 h interval, lmap.crowd.signals.stats) and its change from the previous
    settlement, d[i] = rate8[i] - rate8[i - 1] (NaN for the first)."""
    r8 = stats(f_t, f_rate)["rate8"]
    d = np.full(r8.size, np.nan)
    if r8.size > 1:
        d[1:] = np.diff(r8)
    return r8, d


SD_FLOOR = 1e-6          # rate8 units; keeps the scaled drop finite on a coin whose funding never moved


def drops(f_t: np.ndarray, r8: np.ndarray, d: np.ndarray, ref_days: int = REF_DAYS, min_ref: int = MIN_REF,
          q: float = Q_DROP) -> tuple[np.ndarray, np.ndarray]:
    """Settlements i with a sharp drop: d[i] below the q quantile (numpy linear) of the reference changes (at least
    min_ref of them), d[i] < 0 and the settled rate itself below zero (funding is negative after the drop).
    Returns the indices and each drop scaled by the reference spread, z = d[i] / max(sd(ref), SD_FLOOR), which only
    orders signals that compete for the same free slot (most negative first)."""
    f_t = np.asarray(f_t, dtype=np.int64)
    cand = np.flatnonzero(np.isfinite(d) & (d < 0) & (r8 < 0))
    out, zs = [], []
    if cand.size:
        j0 = np.searchsorted(f_t, f_t[cand] - ref_days * DAY_MS, side="left")
        for i, a in zip(cand, j0):
            ref = d[a:i]
            ref = ref[np.isfinite(ref)]
            if ref.size >= min_ref and d[i] < np.quantile(ref, q):
                out.append(i)
                zs.append(d[i] / max(float(np.std(ref)), SD_FLOOR))
    return np.asarray(out, dtype=np.int64), np.asarray(zs, dtype=float)


def flip_exit(f_t: np.ndarray, d: np.ndarray, i: int, horizon_ms: int) -> int | None:
    """Time of the first settlement after f_t[i] at which funding stopped falling or turned up (change >= 0), if it
    comes within horizon_ms of f_t[i]; else None."""
    later = np.flatnonzero((f_t > f_t[i]) & (f_t <= f_t[i] + horizon_ms) & np.isfinite(d) & (d >= 0))
    return int(f_t[later[0]]) if later.size else None
