"""volbot3 fits ([volbot3] model): volbot's walk-forward for any input list.

base uses lmap.volbot.model.walk_forward itself. That function names the importances with volbot's 21 inputs, so the
metrics model (31 inputs) goes through this copy, which differs only in taking the names: the same fit mask
(lmap.volbot.model.fit_mask, purge 24 h), the same GBT and FIXED, the same segments. tests/test_volbot3.py checks that
with volbot's 21 inputs it gives the same predictions as volbot's own.
"""
from __future__ import annotations

import numpy as np

from ..trendml.gbt import GBT
from ..volbot import model as M
from ..volbot.features import Rows

CHOSEN = "d3_t300"


def chosen_cfg() -> dict:
    return next(c for c in M.GRID if M.cfg_name(c) == CHOSEN)


def walk_forward(rows: Rows, cfg: dict, segments: list, first_T: int, names: list[str],
                 fixed: dict | None = None) -> tuple[np.ndarray, list]:
    assert rows.X.shape[1] == len(names)
    zhat = np.full(rows.T.size, np.nan)
    fits = []
    for cutoff, a, b in segments:
        m = M.fit_mask(rows, first_T, cutoff)
        g = GBT(**cfg, **(fixed or M.FIXED)).fit(rows.X[m], rows.z[m])
        sel = (rows.T >= a) & (rows.T < b)
        zhat[sel] = g.predict(rows.X[sel])
        fits.append({"cutoff_T": int(cutoff), "fit_rows": int(m.sum()), "predict_rows": int(sel.sum()),
                     "fit_pred_sd": g.fit_pred_sd, "importances": g.importances(names)})
    return zhat, fits
