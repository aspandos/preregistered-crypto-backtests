"""Funding statistics and the extreme-funding signal (crowd/preregistration.toml [crowd.signal]).

Everything at a settlement time T uses rates settled at or before T only. The rate settled at T is known at T, so
the earliest fill is the open of the 5m bar that starts at T + 5 min (the first bar starting after T).
"""
from __future__ import annotations

import numpy as np

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
REF_DAYS = 90          # reference window: the statistic at the settlements in [T - 90 d, T)
MIN_REF = 200          # at least 200 reference values (90 d x 3 settlements = 270 at 8 h)
Q_HI, Q_LO = 0.95, 0.05


def stats(f_t: np.ndarray, f_rate: np.ndarray) -> dict[str, np.ndarray]:
    """Per settlement i (time f_t[i]):
    rate8  the settled rate scaled to an 8 h interval: rate x 8 h / min(time since the previous settlement, 8 h)
    sum1d  the sum of the rates settled in (T - 24 h, T]
    sum7d  the sum of the rates settled in (T - 7 d, T]"""
    f_t = np.asarray(f_t, dtype=np.int64)
    f_rate = np.asarray(f_rate, dtype=float)
    dt = np.diff(f_t, prepend=f_t[0] - 8 * HOUR_MS) if f_t.size else np.zeros(0)
    rate8 = f_rate * 8 * HOUR_MS / np.minimum(np.maximum(dt, 1), 8 * HOUR_MS)
    cs = np.concatenate([[0.0], np.cumsum(f_rate)])
    hi = np.arange(1, f_t.size + 1)
    out = {"rate8": rate8}
    for name, w in (("sum1d", DAY_MS), ("sum7d", 7 * DAY_MS)):
        lo = np.searchsorted(f_t, f_t - w, side="right")
        out[name] = cs[hi] - cs[lo]
    return out


def extremes(f_t: np.ndarray, x: np.ndarray, ref_days: int = REF_DAYS, min_ref: int = MIN_REF,
             q_hi: float = Q_HI, q_lo: float = Q_LO) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """side[i] = -1 (crowded long: fade with a short) if x[i] > the q_hi quantile of the reference values and x[i] > 0;
    +1 (crowded short: fade with a long) if x[i] < the q_lo quantile and x[i] < 0; 0 otherwise or in warm-up.
    The reference values are x[j] for the settlements j with f_t[j] in [f_t[i] - ref_days, f_t[i]) (T excluded).
    Quantiles: numpy's default (linear). Returns side, the high and the low threshold (NaN in warm-up)."""
    f_t = np.asarray(f_t, dtype=np.int64)
    n = f_t.size
    side = np.zeros(n, dtype=np.int64)
    qh, ql = np.full(n, np.nan), np.full(n, np.nan)
    j0 = np.searchsorted(f_t, f_t - ref_days * DAY_MS, side="left")
    for i in range(n):
        ref = x[j0[i]:i]
        ref = ref[np.isfinite(ref)]
        if ref.size < min_ref or not np.isfinite(x[i]):
            continue
        qh[i], ql[i] = np.quantile(ref, q_hi), np.quantile(ref, q_lo)
        if x[i] > qh[i] and x[i] > 0:
            side[i] = -1
        elif x[i] < ql[i] and x[i] < 0:
            side[i] = 1
    return side, qh, ql
