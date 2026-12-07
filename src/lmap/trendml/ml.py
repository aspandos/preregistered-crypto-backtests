"""ML fits and predictions, as fixed in trendml/preregistration.toml [trendml.ml], [trendml.ml.walk_forward] and
[trendml.ml.selection]: expanding window from the first sample day, purged (a sample at day t enters a fit with
cutoff X only if t + 8 days <= X), refit once a year at 1 Jan."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import FEATURES, Study, Table
from .gbt import GBT

GRID = [{"max_depth": 2, "n_trees": 100}, {"max_depth": 2, "n_trees": 300},
        {"max_depth": 3, "n_trees": 100}, {"max_depth": 3, "n_trees": 300}]
FIXED = {"learning_rate": 0.05, "subsample": 0.5, "min_leaf": 500, "n_bins": 32, "seed": 0}
PURGE_DAYS = 8


def cfg_name(cfg: dict) -> str:
    return f"d{cfg['max_depth']}_t{cfg['n_trees']}"


def fit_mask(tab: Table, first_day: int, cutoff_day: int) -> np.ndarray:
    return (tab.day >= first_day) & (tab.day + PURGE_DAYS <= cutoff_day) & np.isfinite(tab.y)


@dataclass
class Prediction:
    P: np.ndarray              # (D, S) prediction for (day, coin) rows of the table; NaN elsewhere
    SD: np.ndarray             # (D,) sd of the in-sample predictions of the model used on that day
    fits: list                 # per segment: cutoff day, rows, sd, importances


def walk_forward(st: Study, tab: Table, cfg: dict, segments: list, first_day: int) -> Prediction:
    """segments: (cutoff_day, predict_from_day, predict_to_day_exclusive)."""
    P = np.full((st.D, len(st.p.symbols)), np.nan)
    SD = np.full(st.D, np.nan)
    fits = []
    for cutoff, a, b in segments:
        mask = fit_mask(tab, first_day, cutoff)
        g = GBT(**cfg, **FIXED).fit(tab.X[mask], tab.y[mask])
        sel = (tab.day >= a) & (tab.day < b)
        P[tab.day[sel], tab.col[sel]] = g.predict(tab.X[sel])
        SD[a:min(b, st.D)] = g.fit_pred_sd
        fits.append({"cutoff": st.date(cutoff), "fit_rows": int(mask.sum()),
                     "fit_days": [st.date(int(tab.day[mask].min())), st.date(int(tab.day[mask].max()))] if mask.any() else None,
                     "fit_pred_sd": g.fit_pred_sd, "predict": [st.date(a), st.date(b - 1)],
                     "importances": g.importances(FEATURES)})
    return Prediction(P, SD, fits)


def correlation(pred: Prediction, tab: Table, a: int, last_day: int) -> dict:
    """Pooled Pearson correlation of prediction and target over the table rows with day in [a, last_day], a finite
    target and a prediction; last_day = the period's last day - 7, so every target window lies in the period."""
    sel = (tab.day >= a) & (tab.day <= last_day) & np.isfinite(tab.y)
    p = pred.P[tab.day[sel], tab.col[sel]]
    ok = np.isfinite(p)
    y, p = tab.y[sel][ok], p[ok]
    r = float(np.corrcoef(p, y)[0, 1]) if p.size > 2 and p.std() > 0 and y.std() > 0 else float("nan")
    return {"corr": r, "rows": int(p.size)}


def choose(corrs: dict) -> str:
    """[trendml.ml.selection]: the highest 2024 correlation; ties (and NaN) to the smaller model, i.e. the earlier
    GRID entry (GRID is ordered by depth, then trees)."""
    best, best_r = None, -np.inf
    for cfg in GRID:
        r = corrs[cfg_name(cfg)]
        if r is not None and np.isfinite(r) and r > best_r:
            best, best_r = cfg_name(cfg), r
    return best if best is not None else cfg_name(GRID[0])
