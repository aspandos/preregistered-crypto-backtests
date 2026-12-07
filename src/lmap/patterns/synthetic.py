"""Synthetic markets for the pattern backtest: random walks, a planted pattern effect, and the power check.

No BTC data is read here. `flat_gbm` builds a 5m random walk on the same grid layout as the real loader
(t0 at a UTC midnight, funding every 8 h). `plant` walks forward through the timeframe bars and, each time one
family fires on the prices so far, adds a drift in the signal's direction to the next HOLD timeframe bars, so the
planted effect only touches prices after the decision.
"""
from __future__ import annotations

import numpy as np

from ..daytrade.data import BAR_MS, DAY_MS, epoch_day
from .detect import W, classify, extrema
from .engine import HOLD, Flat

BARS_DAY = DAY_MS // BAR_MS
DAY0 = epoch_day("2024-01-01")


def flat_gbm(n_days: int, vol_5m: float, seed: int = 0, rate: float = 0.0, log_ret: np.ndarray | None = None) -> Flat:
    rng = np.random.default_rng(seed)
    n = n_days * BARS_DAY
    r = rng.normal(0, vol_5m, n) if log_ret is None else log_ret
    c = 30_000 * np.exp(np.cumsum(r))
    o = np.concatenate([[30_000.0], c[:-1]])
    t0 = DAY0 * DAY_MS
    f_t = np.array([t0 + d * DAY_MS + h * 3_600_000 for d in range(n_days) for h in (0, 8, 16)], dtype=np.int64)
    return Flat(t0, o, c, o.copy(), f_t, np.full(f_t.size, rate), {"synthetic": True})


def plant(n_days: int, vol_5m: float, family: str, n_tf: int, drift_per_tf_bar: float, seed: int = 0) -> Flat:
    """A random walk in which every `family` signal is followed by HOLD timeframe bars of drift in its direction."""
    rng = np.random.default_rng(seed)
    r = rng.normal(0, vol_5m, n_days * BARS_DAY)
    k = r.size // n_tf
    base = np.cumsum(r.reshape(k, n_tf).sum(axis=1))          # log close of each timeframe bar, before planting
    drift = np.zeros(k + HOLD + 1)
    run, logc = 0.0, np.empty(k)
    for j in range(k):
        run += drift[j]
        logc[j] = base[j] + run
        if j >= W - 1:
            p = 30_000 * np.exp(logc[j - W + 1:j + 1])
            hit = classify(p, extrema(p)).get(family)
            if hit:
                drift[j + 1:j + 1 + HOLD] += hit[0] * drift_per_tf_bar
    r = r + np.repeat(drift[:k] / n_tf, n_tf)
    return flat_gbm(n_days, vol_5m, log_ret=r)


def cv_floor_share(n_windows: int = 400, seed: int = 0) -> dict:
    """LMW's leave-one-out CV bandwidth on noise-free random-walk windows of 38 closes: how often it hits the floor."""
    rng = np.random.default_rng(seed)
    t = np.arange(W, dtype=float)
    grid = np.round(np.arange(0.2, 15.01, 0.1), 2)
    ws = []
    for h in grid:
        w = np.exp(-0.5 * ((t[:, None] - t[None, :]) / h) ** 2)
        np.fill_diagonal(w, 0.0)
        ws.append(w / w.sum(axis=1, keepdims=True))
    ws = np.stack(ws)
    best = []
    for _ in range(n_windows):
        p = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, W)))
        cv = ((p[None, :] - ws @ p) ** 2).mean(axis=1)
        best.append(grid[int(np.argmin(cv))])
    best = np.array(best)
    return {"share_at_floor": float(np.mean(best == grid[0])), "h_star_median": float(np.median(best)),
            "h_star_p90": float(np.quantile(best, 0.9))}


def mean_extrema(n_windows: int = 2000, seed: int = 0) -> float:
    """Mean number of smoothed extrema dated 0..34 per window, at the fixed bandwidth."""
    rng = np.random.default_rng(seed)
    n = []
    for _ in range(n_windows):
        p = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, W)))
        n.append(sum(1 for e in extrema(p) if e[0] <= W - 4))
    return float(np.mean(n))


def power_check(seeds: int = 20) -> dict:
    """Trades and minimum detectable edge per test on random walks of the test and train lengths."""
    from .detect import FAMILIES, signals
    from .engine import TIMEFRAMES, Costs, price
    from .score import make_trades

    out = {}
    for label, n_days, dvol in (("test_669d_2.3pct", 669, 0.023), ("train_1492d_4.2pct", 1492, 0.042)):
        v5 = dvol / np.sqrt(BARS_DAY)
        res = {}
        for tf, n in TIMEFRAMES.items():
            for fam in FAMILIES:
                res[f"{fam}_{tf}"] = {"trades": [], "net": []}
        for seed in range(seeds):
            f = flat_gbm(n_days + 40, v5, seed=seed)
            lo = 40 * BARS_DAY
            for tf, n in TIMEFRAMES.items():
                sig = signals(f.tf_closes(n))
                for fam in FAMILIES:
                    tr, _ = make_trades(f, sig[fam], n, (lo, f.C.size - 1))
                    res[f"{fam}_{tf}"]["trades"].append(len(tr))
                    res[f"{fam}_{tf}"]["net"] += [price(f, s, e, x, Costs())["net"] for s, e, x, *_ in tr]
        for k, v in res.items():
            mt = float(np.mean(v["trades"]))
            sd = float(np.std(v["net"], ddof=1) * 1e4) if len(v["net"]) > 1 else float("nan")
            res[k] = {"trades_mean": mt, "trades_p10_p90": [float(np.quantile(v["trades"], q)) for q in (0.1, 0.9)],
                      "sd_net_bp": sd, "mde_bp": 2.5 * sd / np.sqrt(max(mt, 1.0))}
        out[label] = res
    return out
