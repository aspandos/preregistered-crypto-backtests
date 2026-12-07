"""Checks after the train run, on train data only (no bar after 2024-12-31 is loaded): volbot/checks_train.json.

1. Lookahead by truncation on the real panel: a panel that ends at 2024-07-01 00:00 must give the same rows, the
   same inputs and, where the 4 h window ends before the cut, the same targets as the full panel.
2. Where the correlation comes from: each input's correlation with the target per year; the chosen model's 2024
   correlation by quarter, by slice, across hours (hour means) and within the hour (cross-section).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import ROOT
from ..movers.data import HOUR_MS, Panel, ms
from . import features as Fe
from . import model as M
from .data import Data, load

CHECKS = ROOT / "volbot" / "checks_train.json"
CUT = "2024-07-01"


def run(chosen: dict) -> dict:
    d = load("2024-12-31")
    p = d.p

    def T(s):
        return int((ms(s) - p.t0) // HOUR_MS)

    first = T("2020-12-01")
    full = Fe.build(d, T_min=first)
    cut, tc = T(CUT), p.time(T(CUT))
    pc = Panel(p.t0, p.symbols, p.O[:cut], p.H[:cut], p.L[:cut], p.C[:cut], p.QV[:cut],
               [t[t < tc] for t in p.f_t], [r[t < tc] for t, r in zip(p.f_t, p.f_rate)], {})
    tr = Fe.build(Data(pc, d.TB[:cut]), T_min=first)
    m = full.T < cut
    inside = tr.T + Fe.HOLD_H < cut
    out = {"truncation": {"cut": CUT, "rows_before_cut": int(m.sum()),
                          "same_rows": bool(np.array_equal(full.key()[m], tr.key())),
                          "same_inputs": bool(np.array_equal(full.X[m], tr.X, equal_nan=True)),
                          "same_targets_inside": bool(np.array_equal(full.y[m][inside], tr.y[inside], equal_nan=True))}}
    ts = pd.to_datetime(p.t0 + full.T.astype(np.int64) * HOUR_MS, unit="ms", utc=True)
    yr, qt = ts.year.to_numpy(), ts.quarter.to_numpy()
    uni = {}
    for i, f in enumerate(Fe.FEATURES):
        row = {}
        for y in (2021, 2022, 2023, 2024):
            s = (yr == y) & np.isfinite(full.z) & np.isfinite(full.X[:, i])
            row[str(y)] = float(np.corrcoef(full.X[s, i], full.z[s])[0, 1]) if s.sum() > 100 else None
        uni[f] = row
    out["univariate_corr_by_year"] = uni
    zhat, _ = M.walk_forward(full, chosen, [(T("2024-01-01"), T("2024-01-01"), T("2025-01-01"))], first)
    v = yr == 2024
    out["chosen"] = M.cfg_name(chosen)
    out["corr_2024"] = M.correlation(zhat[v], full.z[v])
    out["corr_2024_by_quarter"] = {f"2024Q{q}": M.correlation(zhat[v & (qt == q)], full.z[v & (qt == q)]) for q in (1, 2, 3, 4)}
    out["corr_2024_top20"] = M.correlation(zhat[v & full.top20], full.z[v & full.top20])
    mo = v & full.moment & ~full.top20
    out["corr_2024_moment_only"] = M.correlation(zhat[mo], full.z[mo])
    df = pd.DataFrame({"T": full.T[v], "z": full.z[v], "zh": zhat[v]}).dropna()
    hm = df.groupby("T")[["z", "zh"]].mean()
    out["corr_2024_hour_means"] = float(np.corrcoef(hm["z"], hm["zh"])[0, 1])
    dz = df["z"] - df.groupby("T")["z"].transform("mean")
    dh = df["zh"] - df.groupby("T")["zh"].transform("mean")
    out["corr_2024_within_hour"] = float(np.corrcoef(dz, dh)[0, 1])
    CHECKS.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
