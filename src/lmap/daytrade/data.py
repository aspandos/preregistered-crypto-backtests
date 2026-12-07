"""Day-trade backtest data: the perp 5m klines, mark 5m klines and funding already on disk, as per-day matrices.

Raw zips are read in memory with lmap.load's reader, never extracted. `load(last_day)` reads only monthly files
up to that day's month and drops every row after it, so a train run never holds test-period data.
Row d, column k of each matrix is the 5m bar that starts at day d + k * 5 min (UTC); 288 bars a day.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import RAW
from ..load import KLINE_COLS, _ms, read_zip_csv

BAR_MS = 300_000
DAY_MS = 86_400_000
BARS = 288
PERP = ["carry_perp_5m_early", "klines_5m"]
MARK = ["carry_mark_5m_early", "mark_5m"]
FUNDING = ["carry_funding_early", "funding"]
GRID_START = "2020-01-01"


@dataclass
class Market:
    day0: int                 # epoch day (UTC) of row 0
    O: np.ndarray             # perp open, (days, 288)
    C: np.ndarray             # perp close
    V: np.ndarray             # base volume
    QV: np.ndarray            # quote volume
    MO: np.ndarray            # mark-price open
    f_t: np.ndarray           # funding settlement times, ms (minute-rounded)
    f_rate: np.ndarray
    qa: dict = field(default_factory=dict)

    @property
    def n_days(self) -> int:
        return self.O.shape[0]

    def day_index(self, date: str) -> int:
        return int(pd.Timestamp(date, tz="UTC").value // 10**6 // DAY_MS) - self.day0


def epoch_day(date: str) -> int:
    return int(pd.Timestamp(date, tz="UTC").value // 10**6 // DAY_MS)


def _files(folder: str, last_month: str) -> list:
    out = []
    for p in sorted((RAW / folder).glob("*.zip")):
        m = re.search(r"-(\d{4}-\d\d)\.zip$", p.name)
        if m and m.group(1) <= last_month:
            out.append(p)
    return out


def _klines(folders: list[str], last_month: str) -> pd.DataFrame:
    frames = [read_zip_csv(p, KLINE_COLS) for f in folders for p in _files(f, last_month)]
    df = pd.concat(frames, ignore_index=True)
    df["open_time"] = _ms(df["open_time"])
    df = df[df["open_time"] % BAR_MS == 0]
    df = df.drop_duplicates("open_time", keep="last").sort_values("open_time")
    return df.set_index("open_time")


def _matrix(s: pd.Series, grid: np.ndarray, n_days: int) -> np.ndarray:
    return s.astype(float).reindex(grid).to_numpy().reshape(n_days, BARS)


def load(last_day: str) -> Market:
    """Bars from GRID_START 00:00 through last_day 23:55 UTC, and funding settled up to last_day 23:59:59."""
    last_month = last_day[:7]
    d0, d1 = epoch_day(GRID_START), epoch_day(last_day)
    n_days = d1 - d0 + 1
    grid = np.arange(d0 * DAY_MS, (d1 + 1) * DAY_MS, BAR_MS, dtype=np.int64)
    end_ms = int(grid[-1]) + BAR_MS - 1
    kl = _klines(PERP, last_month)
    mk = _klines(MARK, last_month)
    kl, mk = kl[kl.index <= end_ms], mk[mk.index <= end_ms]
    O, C = _matrix(kl["open"], grid, n_days), _matrix(kl["close"], grid, n_days)
    V, QV = _matrix(kl["volume"], grid, n_days), _matrix(kl["quote_volume"], grid, n_days)
    MO = _matrix(mk["open"], grid, n_days)
    fr = [read_zip_csv(p, ["calc_time", "funding_interval_hours", "last_funding_rate"])
          for f in FUNDING for p in _files(f, last_month)]
    fu = pd.concat(fr, ignore_index=True)
    fu["t"] = (_ms(fu["calc_time"]) + 30_000) // 60_000 * 60_000
    fu = fu.drop_duplicates("t", keep="last").sort_values("t")
    fu = fu[(fu["t"] >= grid[0]) & (fu["t"] <= end_ms)]
    qa = {"grid": [GRID_START, last_day], "bars": int(grid.size), "perp_missing": int(np.isnan(C).sum()),
          "mark_missing": int(np.isnan(MO).sum()), "funding_rows": int(len(fu)),
          "last_perp_bar_ms": int(kl.index.max()), "last_funding_ms": int(fu["t"].max())}
    return Market(d0, O, C, V, QV, MO, fu["t"].to_numpy(np.int64), fu["last_funding_rate"].astype(float).to_numpy(), qa)
