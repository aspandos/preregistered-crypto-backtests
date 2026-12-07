"""volbot fits ([volbot.model]): the house GBT (lmap.trendml.gbt, unchanged), expanding window from 1 Dec 2020,
purged (a row at T enters a fit with cutoff X only if T + 24 h <= X), refit each 1 Jan; selection by 2024
correlation, ties to the smaller model."""
from __future__ import annotations

import numpy as np

from ..trendml.gbt import GBT
from .features import FEATURES, Rows

GRID = [{"max_depth": 2, "n_trees": 100}, {"max_depth": 2, "n_trees": 300},
        {"max_depth": 3, "n_trees": 100}, {"max_depth": 3, "n_trees": 300}]
FIXED = {"learning_rate": 0.05, "subsample": 0.5, "min_leaf": 2000, "n_bins": 32, "seed": 0}
PURGE_H = 24


def cfg_name(cfg: dict) -> str:
    return f"d{cfg['max_depth']}_t{cfg['n_trees']}"


def fit_mask(rows: Rows, first_T: int, cutoff_T: int) -> np.ndarray:
    return (rows.T >= first_T) & (rows.T + PURGE_H <= cutoff_T) & np.isfinite(rows.z)


def walk_forward(rows: Rows, cfg: dict, segments: list, first_T: int, fixed: dict | None = None) -> tuple[np.ndarray, list]:
    """segments: (cutoff_T, predict_from_T, predict_to_T_exclusive). Returns z_hat per row (NaN where not
    predicted) and per-fit info."""
    zhat = np.full(rows.T.size, np.nan)
    fits = []
    for cutoff, a, b in segments:
        m = fit_mask(rows, first_T, cutoff)
        g = GBT(**cfg, **(fixed or FIXED)).fit(rows.X[m], rows.z[m])
        sel = (rows.T >= a) & (rows.T < b)
        zhat[sel] = g.predict(rows.X[sel])
        fits.append({"cutoff_T": int(cutoff), "fit_rows": int(m.sum()), "predict_rows": int(sel.sum()),
                     "fit_pred_sd": g.fit_pred_sd, "importances": g.importances(FEATURES)})
    return zhat, fits


def correlation(zhat: np.ndarray, z: np.ndarray) -> dict:
    ok = np.isfinite(zhat) & np.isfinite(z)
    a, b = zhat[ok], z[ok]
    r = float(np.corrcoef(a, b)[0, 1]) if a.size > 2 and a.std() > 0 and b.std() > 0 else float("nan")
    return {"corr": r, "rows": int(a.size)}


def choose(corrs: dict) -> str:
    best, best_r = None, -np.inf
    for cfg in GRID:
        r = corrs.get(cfg_name(cfg))
        if r is not None and np.isfinite(r) and r > best_r + 1e-12:
            best, best_r = cfg_name(cfg), r
    return best if best is not None else cfg_name(GRID[0])
