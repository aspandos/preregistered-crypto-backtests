"""volbot3 files ([volbot3.data]): the verified Vision zips of metrics, premium 1h and bookDepth, listed by name and
read in memory.

- Files sit in data/raw/dp_<dataset>/ under their Vision names, the five non-ASCII universe symbols as u_<hex>
  (lmap.movers.data.local_symbol), each with the .zip.ok SHA-256 marker lmap.dataplan writes after the checksum
  matched. A zip without its marker isn't used (not listed, not opened).
- Listing reads directory entries only (names and sizes), never a file's content.
- Every zip is read in memory with lmap.load.read_zip_csv (one CSV member, size-capped, never extracted), and its
  date is checked against the run's last day before it is opened: a run opens no file dated after its last day.
- Untrusted content: unknown or missing columns, unparsable stamps and non-numeric values are dropped and counted,
  never evaluated.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import RAW
from ..load import KLINE_COLS, _ms, read_zip_csv
from ..movers.data import local_symbol

DATASETS = ("metrics", "premium", "book")
FOLDER = {"metrics": "dp_metrics", "premium": "dp_premium_1h", "book": "dp_bookDepth"}
DAILY = {"metrics": True, "premium": False, "book": True}
NAME_RE = {
    "metrics": re.compile(r"^(?P<s>[A-Za-z0-9_]+)-metrics-(?P<d>\d{4}-\d\d-\d\d)\.zip$"),
    "premium": re.compile(r"^(?P<s>[A-Za-z0-9_]+)-1h-(?P<d>\d{4}-\d\d)\.zip$"),
    "book": re.compile(r"^(?P<s>[A-Za-z0-9_]+)-bookDepth-(?P<d>\d{4}-\d\d-\d\d)\.zip$"),
}
# Vision's documented column order, used only when a file has no header row
METRICS_ORDER = ["create_time", "symbol", "sum_open_interest", "sum_open_interest_value",
                 "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio", "count_long_short_ratio",
                 "sum_taker_long_short_vol_ratio"]
METRICS_USED = {"create_time": "t", "sum_open_interest_value": "oiv", "sum_toptrader_long_short_ratio": "tt",
                "count_long_short_ratio": "al"}
BOOK_ORDER = ["timestamp", "percentage", "depth", "notional"]
STAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


class LookaheadError(RuntimeError):
    """A file dated after the run's last day was about to be opened."""


def file_date(ds: str, name: str) -> str | None:
    """'YYYY-MM-DD' (daily) or 'YYYY-MM' (monthly) from a Vision file name; None if the name doesn't fit."""
    m = NAME_RE[ds].match(name)
    return m.group("d") if m else None


def within(ds: str, date: str, last_day: str) -> bool:
    return date <= (last_day if DAILY[ds] else last_day[:7])


def listing(ds: str, last_day: str, root: Path = RAW) -> dict[str, list[tuple[str, str, int]]]:
    """local symbol -> sorted [(date, file name, size)] of the verified zips dated up to last_day. Names only."""
    folder = root / FOLDER[ds]
    out: dict[str, list] = {}
    if not folder.is_dir():
        return out
    entries = {e.name: e for e in os.scandir(folder)}
    for name, e in entries.items():
        m = NAME_RE[ds].match(name)
        if not m or (name + ".ok") not in entries or not within(ds, m.group("d"), last_day):
            continue
        out.setdefault(m.group("s"), []).append((m.group("d"), name, int(e.stat().st_size)))
    for v in out.values():
        v.sort()
    return out


def by_symbol(idx: dict, symbols: list[str]) -> dict[str, list]:
    """The listing keyed by universe symbol (local names mapped back)."""
    return {s: idx[local_symbol(s)] for s in symbols if local_symbol(s) in idx}


def stamp_ms(x: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Epoch ms (int64) and a parsed mask. Numbers are epoch ms or us (lmap.load._ms); text is 'YYYY-MM-DD HH:MM:SS'
    UTC; anything else is unparsed (counted by the caller)."""
    if pd.api.types.is_numeric_dtype(x):
        v = pd.to_numeric(x, errors="coerce")
        ok = np.isfinite(v.to_numpy(float))
        out = np.zeros(len(x), np.int64)
        if ok.any():
            out[ok] = _ms(v[ok].astype("int64")).to_numpy(np.int64)
        return out, ok
    t = pd.to_datetime(pd.Series(x).astype(str), format=STAMP_FORMAT, utc=True, errors="coerce")
    ok = ~t.isna().to_numpy()
    out = np.zeros(len(x), np.int64)
    if ok.any():
        out[ok] = ((t[ok] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)).to_numpy(np.int64)
    return out, ok


def _guard(ds: str, path: Path, last_day: str) -> None:
    d = file_date(ds, path.name)
    if d is None or not within(ds, d, last_day):
        raise LookaheadError(f"{path.name}: not a {ds} file dated up to {last_day}")


def _frame(path: Path, order: list[str], need: list[str]) -> tuple[pd.DataFrame, bool]:
    """The CSV with its header if it has one (columns by name), else with Vision's documented order. A header that
    lacks a needed column is an error (never renamed by position)."""
    df = read_zip_csv(path)
    if all(c in df.columns for c in need):
        return df, True
    if str(df.columns[0]).strip()[:1].isdigit():          # no header row: the first data row was read as one
        return read_zip_csv(path, order), False
    raise ValueError(f"{path.name}: header {list(df.columns)} lacks {[c for c in need if c not in df.columns]}")


def read_metrics(path: Path, last_day: str) -> tuple[pd.DataFrame, dict]:
    """Columns t (ms), oiv, tt, al; rows with an unparsed stamp dropped."""
    _guard("metrics", path, last_day)
    df, header = _frame(path, METRICS_ORDER, list(METRICS_USED))
    t, ok = stamp_ms(df["create_time"])
    out = pd.DataFrame({"t": t[ok]})
    for c, k in METRICS_USED.items():
        if k != "t":
            out[k] = pd.to_numeric(df[c], errors="coerce").to_numpy(float)[ok]
    return out, {"rows": int(len(df)), "unparsed": int((~ok).sum()), "header": header}


def read_premium(path: Path, last_day: str) -> tuple[pd.DataFrame, dict]:
    """Columns t (bar open, ms) and close (a fraction)."""
    _guard("premium", path, last_day)
    df = read_zip_csv(path, KLINE_COLS)
    t, ok = stamp_ms(df["open_time"])
    out = pd.DataFrame({"t": t[ok], "close": pd.to_numeric(df["close"], errors="coerce").to_numpy(float)[ok]})
    return out, {"rows": int(len(df)), "unparsed": int((~ok).sum())}


def read_book(path: Path, last_day: str) -> tuple[pd.DataFrame, dict]:
    """Columns t (snapshot, ms), pct, depth, notional; rows with an unparsed stamp or percentage dropped."""
    _guard("book", path, last_day)
    df, header = _frame(path, BOOK_ORDER, BOOK_ORDER)
    t, ok = stamp_ms(df["timestamp"])
    pct = pd.to_numeric(df["percentage"], errors="coerce").to_numpy(float)
    ok &= np.isfinite(pct)
    out = pd.DataFrame({"t": t[ok], "pct": pct[ok],
                        "depth": pd.to_numeric(df["depth"], errors="coerce").to_numpy(float)[ok],
                        "notional": pd.to_numeric(df["notional"], errors="coerce").to_numpy(float)[ok]})
    return out, {"rows": int(len(df)), "unparsed": int((~ok).sum()), "header": header}


READERS = {"metrics": read_metrics, "premium": read_premium, "book": read_book}
