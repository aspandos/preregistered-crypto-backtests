"""volbot3 books ([volbot3.rules], [volbot3.book], [volbot3.costs], [volbot3.baseline]).

The walk is volbot's D_hold walk (lmap.volbot.book.run_book) with the book filter and a per-row slippage override.
Signals are taken in time order, then by coin column (the rows' order). A signal is skipped, and counted, in this
order: the coin is held; the 4 h exit would need a bar after the loaded data; for book and all, the trade side's book
isn't valid (no book) or is thin. A skipped signal holds nothing, so the coin stays free for the next hour. A trade is
volbot's (lmap.volbot.book._one: lmap.movers.engine.trade with D_hold's 4 h time exit and gap exit) with its
random-direction twin (the mean of the long and the short version) and, unless switched off, the timing twin: the same
coin, direction and exit rule at a random row hour of the same UTC day among the rows given (the covered rows), seed 0.
Without a filter or a slippage override the walk equals volbot's trade by trade (tests/test_volbot3.py).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS, Panel
from ..volbot import book as VB
from ..volbot.features import HOLD_H, NOTIONAL, SLIP_FLOOR, Rows
from .inputs import SKIP_NO_BOOK, SKIP_THIN, trade_side_d1

COLS = ["symbol", "j", "T", "d", "reason", "gross", "fee", "slip", "fund", "net", "twin", "timing", "n_fund",
        "two_sided", "s", "xb", "moment", "top20", "k", "key"]
BOOK_COST_IMPACT = 0.5 * 0.01           # half of 1% per 1% depth used: 0.0002 + 0.5 x (1000 / D1) x 0.01 a side


def book_cost_slip(rows: Rows, d: np.ndarray, B: np.ndarray) -> tuple[np.ndarray, int]:
    """[volbot3.book] book-cost read: per side 0.0002 + 0.5 x (1000 / D1) x 0.01 with the trade side's D1, in place of
    the movers model. A signal without a valid D1 keeps the movers slippage (counted)."""
    D1 = trade_side_d1(d, B)
    ok = np.isfinite(D1) & (D1 > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        s = np.where(ok, SLIP_FLOOR + BOOK_COST_IMPACT * NOTIONAL / D1, rows.slip(1.0))
    return s, int(((d != 0) & ~ok).sum())


def run_book(p: Panel, rows: Rows, d: np.ndarray, skip: np.ndarray | None = None, costs: VB.Costs = VB.BASE,
             slip: np.ndarray | None = None, timing: bool = True, seed: int = 0,
             would_be: bool = False, caused: dict | None = None) -> tuple[pd.DataFrame, dict, dict]:
    """All trades of one version over the given rows (the covered rows of the period), in time order.
    skip: per row 0 / SKIP_NO_BOOK / SKIP_THIN (book and all); slip: per-row slippage replacing the movers model.
    caused: {"frozen": rows, "stuck": rows}, per row a no-book skip caused by amendment a2 or a3 (counted as
    skipped_no_book_frozen and skipped_no_book_stuck, parts of skipped_no_book).
    Returns the trades, the counts and, for the book check, the signals it saw and (would_be) the trades the skipped
    signals would have been, had they been taken (computed without holding the coin)."""
    s_row = rows.slip(costs.slip_mult) if slip is None else np.asarray(slip, float)
    busy = np.full(rows.n_symbols, -1, np.int64)
    keys = rows.key()
    day = ((p.t0 // HOUR_MS) + rows.T) // 24
    rng = np.random.default_rng(seed)
    counts = {"signals": int((d != 0).sum()), "skipped_held": 0, "skipped_period_end": 0, "skipped_no_book": 0,
              "skipped_thin": 0, "skipped_entry_missing": 0, "skipped_no_book_frozen": 0, "skipped_no_book_stuck": 0}
    caused = caused or {}
    assert set(caused) <= {"frozen", "stuck"}, caused.keys()
    checked, would = [], []
    pool: dict = {}
    if timing:
        for i in range(rows.T.size):
            pool.setdefault((int(rows.j[i]), int(day[i])), []).append(i)
    out = []
    for i in np.nonzero(d)[0]:
        j, T, di = int(rows.j[i]), int(rows.T[i]), int(d[i])
        if T <= busy[j]:
            counts["skipped_held"] += 1
            continue
        if T + HOLD_H >= p.n:
            counts["skipped_period_end"] += 1
            continue
        if skip is not None:
            code = int(skip[i])
            checked.append((i, code))
            if code in (SKIP_NO_BOOK, SKIP_THIN):
                counts["skipped_no_book" if code == SKIP_NO_BOOK else "skipped_thin"] += 1
                if code == SKIP_NO_BOOK:
                    for name, arr in caused.items():
                        counts[f"skipped_no_book_{name}"] += int(bool(arr[i]))
                if would_be:
                    w = VB._one(p, "D_hold", j, T, di, float(rows.k[i]), float(s_row[i]), costs.fee)
                    if w is not None:
                        would.append({"T": T, "code": code, "gross": w["gross"], "fee": w["fee"], "slip": w["slip"],
                                      "fund": w["fund"], "net": w["net"]})
                continue
        t = VB._one(p, "D_hold", j, T, di, float(rows.k[i]), float(s_row[i]), costs.fee)
        if t is None:
            counts["skipped_entry_missing"] += 1
            continue
        busy[j] = t["xb"]
        a = VB._one(p, "D_hold", j, T, 1, float(rows.k[i]), float(s_row[i]), costs.fee)
        b = VB._one(p, "D_hold", j, T, -1, float(rows.k[i]), float(s_row[i]), costs.fee)
        t["twin"] = 0.5 * (a["net"] + b["net"])
        if timing:
            cand = pool[(j, int(day[i]))]
            i2 = cand[int(rng.integers(len(cand)))]
            t2 = VB._one(p, "D_hold", j, int(rows.T[i2]), di, float(rows.k[i2]), float(s_row[i2]), costs.fee)
            t["timing"] = t2["net"] if t2 is not None else np.nan
        t.update({"key": int(keys[i]), "moment": bool(rows.moment[i]), "top20": bool(rows.top20[i]),
                  "symbol": p.symbols[j], "k": float(rows.k[i])})
        out.append(t)
    df = pd.DataFrame([{c: t.get(c, np.nan) for c in COLS} for t in out], columns=COLS)
    if len(df):
        df["time"] = pd.to_datetime(p.t0 + df["T"].astype("int64") * HOUR_MS, unit="ms", utc=True)
    ci = np.array([c[0] for c in checked], np.int64)
    extra = {"checked": pd.DataFrame({"T": rows.T[ci], "code": np.array([c[1] for c in checked], np.int8),
                                      "moment": rows.moment[ci], "top20": rows.top20[ci]}),
             "would_be": pd.DataFrame(would, columns=["T", "code", "gross", "fee", "slip", "fund", "net"])}
    return df, counts, extra
