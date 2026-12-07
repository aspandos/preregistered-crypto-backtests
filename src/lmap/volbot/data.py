"""volbot data ([volbot.data]): the movers panel plus each bar's taker-buy quote volume.

The same Vision monthly zips as lmap.movers.data (data/raw/movers_k1h, data/raw/movers_funding), read in memory,
never extracted, with the same rules: zero-trade rows are missing, off-grid and duplicate rows are dropped, and
`load(last_day)` keeps nothing after last_day 23:59:59 UTC. The only addition is TB, the taker-buy quote volume.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..load import KLINE_COLS, _ms, read_zip_csv
from ..movers.data import (DAY_MS, F_DIR, GRID_START, HOUR_MS, K_DIR, Panel, _files, ms, read_funding_zip,
                           universe_symbols)

COLS = ("open", "high", "low", "close", "quote_volume", "taker_buy_quote_volume")


@dataclass
class Data:
    p: Panel                   # the movers panel (O, H, L, C, QV, funding), unchanged layout
    TB: np.ndarray             # (hours, symbols) taker-buy quote volume; NaN where the bar is missing


def _frame_to_cols(df: pd.DataFrame, t0: int, end_ms: int) -> tuple[np.ndarray, dict, dict]:
    df = df.copy()
    df["open_time"] = _ms(df["open_time"])
    qa = {"rows": int(len(df)), "off_grid": int((df["open_time"] % HOUR_MS != 0).sum())}
    df = df[(df["open_time"] % HOUR_MS == 0) & (df["open_time"] >= t0) & (df["open_time"] <= end_ms)]
    qa["duplicates"] = int(df["open_time"].duplicated().sum())
    df = df.drop_duplicates("open_time", keep="last")
    zero = df["count"].astype(float) <= 0
    qa["zero_trade_rows"] = int(zero.sum())
    df = df[~zero]
    idx = ((df["open_time"].to_numpy(np.int64) - t0) // HOUR_MS).astype(np.int64)
    return idx, {c: df[c].astype(float).to_numpy() for c in COLS}, qa


def _funding(paths: list, t0: int, end_ms: int) -> tuple[np.ndarray, np.ndarray]:
    ff = [read_funding_zip(p) for p in paths]
    if not ff:
        return np.zeros(0, np.int64), np.zeros(0)
    fu = pd.concat(ff, ignore_index=True)
    fu["t"] = (fu["t"] + 30_000) // 60_000 * 60_000
    fu = fu.drop_duplicates("t", keep="last").sort_values("t")
    fu = fu[(fu["t"] >= t0) & (fu["t"] <= end_ms)]
    return fu["t"].to_numpy(np.int64), fu["rate"].to_numpy(float)


def _load_symbol(sym: str, last_month: str, t0: int, end_ms: int):
    frames = [read_zip_csv(p, KLINE_COLS) for p in _files(K_DIR, sym, "1h", last_month)]
    if not frames:
        return sym, None, None, {"files": 0}
    idx, cols, qa = _frame_to_cols(pd.concat(frames, ignore_index=True), t0, end_ms)
    qa["files"] = len(frames)
    fund = _funding(_files(F_DIR, sym, "fundingRate", last_month), t0, end_ms)
    qa["funding_rows"] = int(fund[0].size)
    return sym, (idx, cols), fund, qa


def assemble(loaded: dict, t0: int, n: int, grid: list) -> Data:
    """loaded: symbol -> ((idx, cols), (f_t, f_rate), qa). Columns in name order (the movers convention)."""
    keep = sorted(loaded)
    arr = {c: np.full((n, len(keep)), np.nan) for c in COLS}
    f_t, f_rate, per = [], [], {}
    for j, sym in enumerate(keep):
        (idx, cols), fund, qa = loaded[sym]
        for c in COLS:
            arr[c][idx, j] = cols[c]
        f_t.append(fund[0])
        f_rate.append(fund[1])
        per[sym] = qa
    C = arr["close"]
    qa = {"grid": grid, "hours": int(n), "symbols_with_files": len(keep), "bars": int(np.isfinite(C).sum()),
          "zero_trade_rows": int(sum(q.get("zero_trade_rows", 0) for q in per.values())),
          "off_grid_rows": int(sum(q.get("off_grid", 0) for q in per.values())),
          "duplicate_rows": int(sum(q.get("duplicates", 0) for q in per.values())),
          "funding_rows": int(sum(q.get("funding_rows", 0) for q in per.values())),
          "taker_buy_missing_on_existing_bars": int((np.isfinite(C) & ~np.isfinite(arr["taker_buy_quote_volume"])).sum())}
    p = Panel(t0, keep, arr["open"], arr["high"], arr["low"], C, arr["quote_volume"], f_t, f_rate, qa)
    return Data(p, arr["taker_buy_quote_volume"])


def load(last_day: str, symbols: list | None = None, workers: int = 4) -> Data:
    """1h bars from GRID_START 00:00 through last_day 23:00 UTC (bar starts), funding settled up to last_day 23:59:59."""
    t0, end_ms = ms(GRID_START), ms(last_day) + DAY_MS - 1
    n = (end_ms - t0) // HOUR_MS + 1
    syms = symbols if symbols is not None else universe_symbols()
    loaded = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for sym, bars, fund, qa in ex.map(lambda s: _load_symbol(s, last_day[:7], t0, end_ms), syms):
            if bars is not None:
                loaded[sym] = (bars, fund, qa)
    d = assemble(loaded, t0, n, [GRID_START, last_day])
    d.p.qa["symbols_requested"] = len(syms)
    return d
