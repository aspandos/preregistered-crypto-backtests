"""Phase 2 model and picks (pumps/preregistration.toml [label], [inputs], [model], [alerts]).

The house GBT (lmap.trendml.gbt, unchanged) on a 0/1 pump label, refit each 1 Jan on every eligible coin-hour before it
(every 4th hour, purged: a row h enters a fit with cutoff c only if h + 24 <= c, so its label window has ended).
Each day at 00:00 UTC the eligible coins are ranked by score; the top K are that day's picks.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..movers.data import Panel
from ..trendml.gbt import GBT
from .features import FEATURES, Feat

INPUTS = [f for f in FEATURES if f not in ("hour", "weekday")]
GBT_CFG = {"max_depth": 3, "n_trees": 200, "learning_rate": 0.05, "subsample": 0.5, "min_leaf": 200, "n_bins": 32,
           "seed": 0}
FIRST_FIT = "2020-12-01"
PURGE_H = 24
FIT_EVERY_H = 4
KS = (10, 20, 50)
LABELS = (0.30, 0.50, 1.00)
MODELS = {"M50": 0.50, "M30": 0.30}


def design(F: Feat, r: np.ndarray, c: np.ndarray) -> np.ndarray:
    return np.column_stack([F.X[k][r, c].astype(float) for k in INPUTS])


def fit_cells(elig: np.ndarray, Y: np.ndarray, first_h: int, cutoff_h: int) -> tuple[np.ndarray, np.ndarray]:
    """Eligible coin-hours with a finite label at h = first_h, first_h + 4, ..., with h + PURGE_H <= cutoff_h."""
    hs = np.arange(first_h, max(cutoff_h - PURGE_H + 1, first_h), FIT_EVERY_H)
    hs = hs[hs + PURGE_H <= cutoff_h]
    m = elig[hs] & np.isfinite(Y[hs])
    rr, cc = np.where(m)
    return hs[rr], cc


def fit(F: Feat, elig: np.ndarray, Y: np.ndarray, X: float, first_h: int, cutoff_h: int,
        cfg: dict | None = None) -> tuple[GBT, dict]:
    r, c = fit_cells(elig, Y, first_h, cutoff_h)
    y = (Y[r, c] >= X).astype(float)
    g = GBT(**(cfg or GBT_CFG)).fit(design(F, r, c), y)
    info = {"cutoff_h": int(cutoff_h), "rows": int(r.size), "positives": int(y.sum()), "last_row_h": int(r.max()),
            "importances": g.importances(INPUTS)}
    return g, info


def day_hours(p: Panel, first_day: str, last_day: str) -> np.ndarray:
    """00:00 UTC decision hours from first_day to last_day (inclusive), inside the panel."""
    a, b = p.index(first_day), p.index(last_day)
    return np.arange(a, min(b, p.n - 1) + 1, 24)


@dataclass
class Scores:
    hours: np.ndarray                    # decision hours (00:00 UTC)
    cols: list                           # per hour: eligible columns
    score: list                          # per hour: score per eligible column
    fits: list = field(default_factory=list)


def score_hours(g, F: Feat, elig: np.ndarray, hours: np.ndarray) -> tuple[list, list]:
    cols, sc = [], []
    for h in hours:
        c = np.where(elig[h])[0]
        cols.append(c)
        sc.append(g.predict(design(F, np.full(c.size, h), c)) if c.size else np.zeros(0))
    return cols, sc


def walk_forward(p: Panel, F: Feat, elig: np.ndarray, Y: np.ndarray, X: float, years: list[int], last_day: str,
                 cfg: dict | None = None, log=print) -> Scores:
    """Refit on 1 Jan of each year on every row before it; score that year's 00:00 rows."""
    first_h = p.index(FIRST_FIT)
    hours, cols, score, fits = [], [], [], []
    for y in years:
        cutoff = p.index(f"{y}-01-01")
        g, info = fit(F, elig, Y, X, first_h, cutoff, cfg)
        info["year"] = y
        fits.append(info)
        end = f"{y}-12-31" if f"{y}-12-31" < last_day else last_day
        hs = day_hours(p, f"{y}-01-01", end)
        c, s = score_hours(g, F, elig, hs)
        hours.append(hs)
        cols += c
        score += s
        log(f"  fit {y}: {info['rows']:,} rows, {info['positives']:,} positives")
    return Scores(np.concatenate(hours) if hours else np.zeros(0, int), cols, score, fits)


MODELS_D = {"D30": 0.30, "D50": 0.50}       # pumps/watchlist.toml [models]: dump label D_X = label_drop >= X


def walk_forward_hourly(p: Panel, F: Feat, elig: np.ndarray, Y: np.ndarray, X: float, years: list[int],
                        last_day: str, cfg: dict | None = None, log=print, chunk: int = 720) -> tuple[np.ndarray, list]:
    """walk_forward, scoring every hour of each year (pumps/watchlist.toml [models] scores). A[h, j] is the score of
    the model fitted on 1 Jan of h's year; NaN outside the scored hours or where the coin isn't eligible. The 00:00
    rows equal walk_forward's scores (the GBT scores each row on its own)."""
    first_h = p.index(FIRST_FIT)
    A = np.full(p.C.shape, np.nan)
    fits = []
    for y in years:
        cutoff = p.index(f"{y}-01-01")
        g, info = fit(F, elig, Y, X, first_h, cutoff, cfg)
        info["year"] = y
        fits.append(info)
        end = f"{y}-12-31" if f"{y}-12-31" < last_day else last_day
        h1 = min(p.index(end) + 24, p.n)
        for a in range(cutoff, h1, chunk):
            b = min(a + chunk, h1)
            r, c = np.where(elig[a:b])
            if r.size:
                A[a + r, c] = g.predict(design(F, a + r, c))
        log(f"  fit {y}: {info['rows']:,} rows, {info['positives']:,} positives; scored hours {cutoff}..{h1 - 1}")
    return A, fits


def daily_scores(A: np.ndarray, elig: np.ndarray, hours: np.ndarray) -> Scores:
    """The 00:00 lists from an hourly score array: eligible columns and their scores at each decision hour."""
    cols = [np.where(elig[h] & ~np.isnan(A[h]))[0] for h in hours]
    return Scores(np.asarray(hours), cols, [A[h, c] for h, c in zip(hours, cols)])


def feature_scores(F: Feat, elig: np.ndarray, hours: np.ndarray, name: str = "rv24") -> Scores:
    """The contrast: rank by one input (higher first)."""
    cols, sc = [], []
    for h in hours:
        c = np.where(elig[h])[0]
        v = F.X[name][h, c].astype(float)
        cols.append(c)
        sc.append(np.where(np.isfinite(v), v, -np.inf))
    return Scores(np.asarray(hours), cols, sc)


def top_k(cols: np.ndarray, score: np.ndarray, K: int) -> np.ndarray:
    """The K highest scores; ties by column (symbol name order)."""
    order = np.lexsort((cols, -score))
    return cols[order[:K]]


def precision(S: Scores, Y: np.ndarray, K: int, X: float) -> dict:
    """Per day: hits among the top K and among all eligible coins (labels Y_X); daily arrays for the bootstrap."""
    n = len(S.hours)
    a_hit, a_n, b_hit, b_n = (np.zeros(n) for _ in range(4))
    for i, h in enumerate(S.hours):
        c = S.cols[i]
        if c.size == 0:
            continue
        top = top_k(c, S.score[i], K)
        ya, yb = Y[h, top], Y[h, c]
        fa, fb = np.isfinite(ya), np.isfinite(yb)
        a_hit[i], a_n[i] = np.sum(ya[fa] >= X), fa.sum()
        b_hit[i], b_n[i] = np.sum(yb[fb] >= X), fb.sum()
    return {"a_hit": a_hit, "a_n": a_n, "b_hit": b_hit, "b_n": b_n}
