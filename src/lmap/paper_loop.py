"""Two statistics the per-second S1 backtest (lmap.s1sec) shares with the paper tests: a block-bootstrap interval of
the mean and the drawdown. The paper tests themselves are not part of this copy."""
from __future__ import annotations

import math

BLOCK = 10
REPS = 2000


def _block_ci(x, rng) -> tuple[float, float]:
    import numpy as np

    n = len(x)
    if n < 2:
        return float("nan"), float("nan")
    b = min(BLOCK, n)
    starts = np.arange(n - b + 1)
    k = math.ceil(n / b)
    means = np.empty(REPS)
    for i in range(REPS):
        idx = (rng.choice(starts, k)[:, None] + np.arange(b)).ravel()[:n]
        means[i] = x[idx].mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def drawdown(net_usdt, limit: float) -> tuple[float, int | None]:
    """Largest loss from the running peak (the peak starts at 0) and the trade (1-based) where it first reached limit."""
    import numpy as np

    cum = np.concatenate([[0.0], np.cumsum(np.asarray(net_usdt, dtype=float))])
    dd = np.maximum.accumulate(cum) - cum
    hit = np.flatnonzero(dd >= limit)
    return float(dd.max()), (int(hit[0]) if len(hit) else None)
