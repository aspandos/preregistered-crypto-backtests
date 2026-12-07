"""Binance Vision metrics (5m snapshots) for the crowd study: open interest and the top-trader long/short ratio.

Zips are read in memory, never extracted, and only files dated up to last_day are opened, so a train run holds no
later snapshot. A value used for a decision at time T is the snapshot stamped T - 5 min, the rule lmap.extra uses
for the map's long/short control; nothing stamped later is read for T. A missing snapshot gives NaN and the trade
is skipped (counted).
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..extra import LS_COL, ls_z_series
from ..load import BAR_MS, read_zip_csv

DAY_MS = 86_400_000
OI_COL = "sum_open_interest"


def _files(folder: Path, last_day: str) -> list:
    out = []
    for p in sorted(folder.glob("*-metrics-*.zip")):
        m = re.search(r"-metrics-(\d{4}-\d\d-\d\d)\.zip$", p.name)
        if m and m.group(1) <= last_day:
            out.append(p)
    return out


def read(folder: Path, last_day: str) -> tuple[pd.DataFrame, dict]:
    """Snapshots by time (ms): columns oi and ls. Off-grid rows dropped, duplicates collapsed (conflicts counted)."""
    frames = []
    for p in _files(folder, last_day):
        d = read_zip_csv(p)
        t = pd.to_datetime(d["create_time"], format="%Y-%m-%d %H:%M:%S", utc=True)
        frames.append(pd.DataFrame({"t": t, "oi": pd.to_numeric(d[OI_COL], errors="coerce"),
                                    "ls": pd.to_numeric(d[LS_COL], errors="coerce")}))
    if not frames:
        return pd.DataFrame(columns=["oi", "ls"], dtype=float), {"files": 0}
    df = pd.concat(frames, ignore_index=True)
    n = len(df)
    ms = (df["t"] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)
    end = int(pd.Timestamp(last_day, tz="UTC").value // 10**6) + DAY_MS - 1
    df = df.assign(ms=ms)[(ms % BAR_MS == 0) & (ms <= end)]
    g = df.groupby("ms")
    conflicting = int(((g["oi"].nunique() > 1) | (g["ls"].nunique() > 1)).sum())
    out = g[["oi", "ls"]].last().sort_index()
    out["oi"] = out["oi"].where(out["oi"] > 0)
    out["ls"] = out["ls"].where(out["ls"] > 0)
    qa = {"files": len(frames), "rows": n, "unique_snapshots": int(len(out)), "conflicting_duplicates": conflicting,
          "first_ms": int(out.index.min()), "last_ms": int(out.index.max())}
    return out, qa


class Metrics:
    """Values at decision times T, from snapshots stamped T - 5 min (and T - 5 min - 24 h for the OI change)."""

    def __init__(self, snaps: pd.DataFrame, qa: dict | None = None):
        self.snaps = snaps
        self.qa = qa or {}
        self.oi = snaps["oi"].dropna() if len(snaps) else pd.Series(dtype=float)
        ls = snaps["ls"].dropna() if len(snaps) else pd.Series(dtype=float)
        self.ls_z = ls_z_series(ls) if len(ls) else pd.Series(dtype=float)

    def oi_change(self, T: np.ndarray) -> np.ndarray:
        """ln(OI at T - 5m / OI at T - 5m - 24 h); NaN if either snapshot is missing."""
        T = np.asarray(T, dtype=np.int64)
        now = self.oi.reindex(T - BAR_MS).to_numpy(float)
        then = self.oi.reindex(T - BAR_MS - DAY_MS).to_numpy(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.log(now / then)

    def ls_lean(self, T: np.ndarray) -> np.ndarray:
        """z of ln(top-trader long/short ratio) at the snapshot stamped T - 5m, over the 30 days ending there
        (lmap.extra.ls_z_series: at least 80% of the 8,640 snapshots present); NaN if missing."""
        T = np.asarray(T, dtype=np.int64)
        return self.ls_z.reindex(T - BAR_MS).to_numpy(float)
