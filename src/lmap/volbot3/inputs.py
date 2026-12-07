"""volbot3 inputs, book values and coverage at decision hour T ([volbot3.inputs], [volbot3.book], [volbot3.coverage]).

Lags (T is the decision hour, a row index of the movers panel; t_T = t0 + T h):
- metrics: the value "at T" is the snapshot stamped exactly t_T - 5 min; OIV(T - 65 min) is the value at T - 1 and
  OIV(T - 24 h - 5 min) the value at T - 24, all minute-55 stamps. Nothing stamped later than t_T - 5 min is read.
- premium: P(h) = 1e4 x close of the 1h bar starting at row h; prem_1 = P(T - 1) (closed by T), prem_8 the mean of
  P(T - 8) .. P(T - 1) with at least 6 of the 8.
- book: D_p(t) is the median of the snapshots stamped in [t - 30 min, t - 1 min] (lmap.volbot3.cache), valid with at
  least 30; at T, D = D_p(t_T); the usual level U_p = the median of the valid D_p(t_T - 30 min x j), j = 1 .. 48, valid
  with at least 36. The j = 1 window ends at t_T - 31 min, so it never overlaps the window at T.
A ratio or level <= 0 is NaN; a missing value is NaN (the house GBT's own bin).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from ..movers.data import DAY_MS, HOUR_MS, local_symbol
from ..volbot import features as Fe
from . import cache as Ca

INPUTS = ["oi_1h", "oi_24h", "oi_lev", "tt_ls", "tt_ls_24h", "al_ls", "btc_oi_24h", "prem_1", "prem_8", "btc_prem_1"]
ALL_FEATURES = Fe.FEATURES + INPUTS
PREM_N, PREM_MIN = 8, 6
BOOK_MIN_SNAPS, USUAL_N, USUAL_MIN = 30, 48, 36
FACTOR = 0.5
FACTORS_REPORTED = {"factor_1/3": 1.0 / 3.0, "factor_2/3": 2.0 / 3.0}
BOOK_COLS = ("D_ask1", "D_ask2", "D_bid1", "D_bid2", "U_ask1", "U_ask2", "U_bid1", "U_bid2")
SKIP_NONE, SKIP_NO_BOOK, SKIP_THIN = 0, 1, 2
BTC = Fe.BTC


def pos(x: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore"):
        return np.where(np.isfinite(x) & (x > 0), x, np.nan)


def at_stamp(t: np.ndarray, v: np.ndarray, t0: int, n: int, lag_ms: int) -> np.ndarray:
    """(n,): the value stamped exactly t0 + h hours - lag_ms; NaN where there is none. A stamp given twice keeps its
    last occurrence (files in date order)."""
    out = np.full(n, np.nan)
    t, v = np.asarray(t, np.int64), np.asarray(v, float)
    order = np.argsort(t, kind="stable")
    t, v = t[order], v[order]
    last = np.r_[t[1:] != t[:-1], True] if t.size else np.zeros(0, bool)
    t, v = t[last], v[last]
    k = t - (t0 - lag_ms)
    ok = k % HOUR_MS == 0
    h = k // HOUR_MS
    ok &= (h >= 0) & (h < n)
    out[h[ok]] = v[ok]
    return out


def lagged(a: np.ndarray, T: np.ndarray, k: int) -> np.ndarray:
    i = T - k
    return np.where(i >= 0, a[np.maximum(i, 0)], np.nan)


class Source:
    """Per-symbol arrays for one run. files: dataset -> symbol -> sorted dates ('YYYY-MM-DD', or 'YYYY-MM' for
    premium) of the verified files dated up to the run's last day (the coverage reads these names only). Arrays come
    from memory (tests) or from the cache through a loader."""

    def __init__(self, files: dict, mem: dict | None = None, loader: Callable | None = None):
        self.files = files
        self._mem = mem or {}
        self._loader = loader

    def get(self, ds: str, sym: str) -> dict | None:
        if sym in self._mem.get(ds, {}):
            return self._mem[ds][sym]
        if self._loader is None or sym not in self.files.get(ds, {}):
            return None
        a = self._loader(ds, sym)
        return a or None

    @classmethod
    def from_cache(cls, symbols: list[str], last_day: str, mode: str | None, levels: list | None,
                   datasets=("metrics", "premium", "book"), raw_root=None, cache_root=None) -> "Source":
        from ..config import RAW
        from .files import by_symbol, listing
        raw_root = raw_root or RAW
        cache_root = cache_root or Ca.CACHE_DIR
        lst = {ds: by_symbol(listing(ds, last_day, raw_root), symbols) for ds in datasets}
        files = {ds: {s: [f[0] for f in v] for s, v in lst[ds].items()} for ds in datasets}
        end = int(pd.Timestamp(last_day, tz="UTC").value // 10**6) + DAY_MS - 1

        def loader(ds, sym):
            a = Ca.load_coin(ds, local_symbol(sym), lst[ds][sym], mode, levels, cache_root)
            if not a:
                return a
            # nothing stamped after the last day (a monthly premium file or a day file's next-midnight stamp); a
            # half-hour point at the next midnight holds snapshots of the last day's final half hour only
            keep = a["t"] <= (end + 1 if ds == "book" else end)
            return {k: v[keep] for k, v in a.items()}

        return cls(files, loader=loader)


# ---------------------------------------------------------------------------------------------- the 10 inputs
def _metrics_hourly(src: Source, sym: str, t0: int, n: int):
    a = src.get("metrics", sym)
    if not a or not len(a["t"]):
        return None
    return tuple(pos(at_stamp(a["t"], a[c], t0, n, Ca.METRIC_LAG_MS)) for c in ("oiv", "tt", "al"))


def _premium_hourly(src: Source, sym: str, t0: int, n: int):
    a = src.get("premium", sym)
    if not a or not len(a["t"]):
        return None
    return 1e4 * at_stamp(a["t"], a["close"], t0, n, 0)


def _window_mean(P: np.ndarray, T: np.ndarray, w: int, min_n: int) -> np.ndarray:
    """Mean of P[T - w] .. P[T - 1] with at least min_n finite values."""
    fin = np.isfinite(P)
    cs = np.concatenate([[0.0], np.cumsum(np.where(fin, P, 0.0))])
    cn = np.concatenate([[0], np.cumsum(fin)])
    a = np.maximum(T - w, 0)
    s, c = cs[T] - cs[a], cn[T] - cn[a]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((c >= min_n) & (T - w >= 0), s / np.maximum(c, 1), np.nan)


def metrics_inputs(rows: Fe.Rows, src: Source, t0: int, n: int, symbols: list[str]) -> np.ndarray:
    """(rows, 10) in INPUTS order."""
    F = {f: i for i, f in enumerate(INPUTS)}
    X = np.full((rows.T.size, len(INPUTS)), np.nan)
    T, j = rows.T.astype(np.int64), rows.j
    with np.errstate(invalid="ignore", divide="ignore"):
        bm = _metrics_hourly(src, BTC, t0, n) if BTC in symbols else None
        if bm is not None:
            oiv = bm[0]
            X[:, F["btc_oi_24h"]] = np.log(oiv[T] / lagged(oiv, T, 24))
        bp = _premium_hourly(src, BTC, t0, n) if BTC in symbols else None
        if bp is not None:
            X[:, F["btc_prem_1"]] = lagged(bp, T, 1)
        order = np.argsort(j, kind="stable")
        bounds = np.searchsorted(j[order], np.arange(len(symbols) + 1))
        for jj in range(len(symbols)):
            idx = order[bounds[jj]:bounds[jj + 1]]
            if not idx.size:
                continue
            Ti = T[idx]
            m = _metrics_hourly(src, symbols[jj], t0, n)
            if m is not None:
                oiv, tt, al = m
                X[idx, F["oi_1h"]] = np.log(oiv[Ti] / lagged(oiv, Ti, 1))
                X[idx, F["oi_24h"]] = np.log(oiv[Ti] / lagged(oiv, Ti, 24))
                X[idx, F["oi_lev"]] = np.log(oiv[Ti] / pos(rows.v7[idx]))
                X[idx, F["tt_ls"]] = np.log(tt[Ti])
                X[idx, F["tt_ls_24h"]] = np.log(tt[Ti]) - np.log(lagged(tt, Ti, 24))
                X[idx, F["al_ls"]] = np.log(al[Ti])
            P = _premium_hourly(src, symbols[jj], t0, n)
            if P is not None:
                X[idx, F["prem_1"]] = lagged(P, Ti, 1)
                X[idx, F["prem_8"]] = _window_mean(P, Ti, PREM_N, PREM_MIN)
    X[~np.isfinite(X)] = np.nan
    return X


def with_inputs(rows: Fe.Rows, X10: np.ndarray) -> Fe.Rows:
    """volbot's rows with the 10 inputs appended (31 columns, ALL_FEATURES order)."""
    return Fe.Rows(rows.T, rows.j, np.hstack([rows.X, X10]), rows.y, rows.z, rows.s, rows.k, rows.sigma24, rows.v7,
                   rows.moment, rows.top20, rows.n_symbols, dict(rows.qa))


# ---------------------------------------------------------------------------------------------- the book
RULES = ("registered", "no_stuck", "kept")


def book_grid(a: dict, t0: int, n: int, rule: str = "registered") -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """(2n, 4) medians and counts and (2n, 2) stuck counts (asks, bids) on the half-hour grid t = t0 + k x 30 min
    (k = 2T is the window at hour T). rule: "registered" (amendments a2 and a3), "no_stuck" (a2 only, to count a3's
    no-book skips) or "kept" (no fault rule: the counts with frozen sides kept and medians replaced by 1, so only which
    D and U would be valid can be read from it, never a value; to count a2's no-book skips)."""
    assert rule in RULES, rule
    med = np.full((2 * n, 4), np.nan)
    cnt = np.zeros((2 * n, 4), np.int64)
    k = np.asarray(a["t"], np.int64) - t0
    ok = k % Ca.HALF_MS == 0
    kk = k // Ca.HALF_MS
    ok &= (kk >= 0) & (kk < 2 * n)
    med[kk[ok]] = 1.0 if rule == "kept" else a["med"][ok]
    cnt[kk[ok]] = a["cnt_kept" if rule == "kept" else "cnt"][ok]
    if rule != "registered":
        return med, cnt, None
    stuck = np.zeros((2 * n, 2), np.int64)
    stuck[kk[ok]] = a["stuck"][ok]
    return med, cnt, stuck


def stuck_mask(cnt: np.ndarray, stuck: np.ndarray) -> np.ndarray:
    """Amendment a3, (rows, 4) in VALUES order: the side's 1% count of non-frozen snapshots is > 0 and at least half of
    them are stuck (asks for ask1 and ask2, bids for bid1 and bid2)."""
    side = np.column_stack([(cnt[:, 0] > 0) & (stuck[:, 0] >= 0.5 * cnt[:, 0]),
                            (cnt[:, 2] > 0) & (stuck[:, 1] >= 0.5 * cnt[:, 2])])
    return side[:, [0, 0, 1, 1]]


def book_levels(med: np.ndarray, cnt: np.ndarray, stuck: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """D (valid with >= 30 snapshots and, with stuck counts given, the side not stuck: amendment a3) and U (median of
    the 48 half-hour D values before, >= 36 valid) on the grid."""
    ok = cnt >= BOOK_MIN_SNAPS
    if stuck is not None:
        ok &= ~stuck_mask(cnt, stuck)
    D = np.where(ok, med, np.nan)
    U = pd.DataFrame(D).shift(1).rolling(USUAL_N, min_periods=USUAL_MIN).median().to_numpy()
    return D, U


def book_at_rows(rows: Fe.Rows, src: Source, t0: int, n: int, symbols: list[str],
                 mask: np.ndarray | None = None, rule: str = "registered") -> np.ndarray:
    """(rows, 8) in BOOK_COLS order at each row's T (NaN where the coin has no book data or the row isn't masked).
    rule as in book_grid; only "registered" gives the values the versions read."""
    out = np.full((rows.T.size, 8), np.nan)
    m = np.ones(rows.T.size, bool) if mask is None else mask
    for jj in np.unique(rows.j[m]):
        a = src.get("book", symbols[jj])
        if not a or not len(a["t"]):
            continue
        idx = np.nonzero(m & (rows.j == jj))[0]
        D, U = book_levels(*book_grid(a, t0, n, rule))
        k = 2 * rows.T[idx].astype(np.int64)
        out[idx, :4] = D[k]
        out[idx, 4:] = U[k]
    return out


def caused_no_book(d: np.ndarray, B: np.ndarray, B_without: np.ndarray) -> np.ndarray:
    """Per signal: a no-book skip under B that the trade side wouldn't have under B_without (the same book read without
    one fault rule: "no_stuck" for a3's skips against "registered", "kept" for a2's against "no_stuck")."""
    return (book_skip(d, B) == SKIP_NO_BOOK) & (book_skip(d, B_without) != SKIP_NO_BOOK)


def fault_counts(src: Source, symbols: list[str], ranges: dict[str, tuple[int, int]]) -> dict:
    """Amendments a2 and a3 in the report: per range (name -> [start, end) in ms of half-hour points), asks and bids
    apart, the side-snapshots inside the half-hour windows and how many were frozen (the 1% column: a frozen side
    drops both), and the side-windows with any snapshot and how many were stuck (a3's rule)."""
    keys = ("snapshots", "frozen", "windows", "stuck_windows")
    out = {k: {f"{s}_{x}": 0 for s in ("ask", "bid") for x in keys} for k in ranges}
    for s in symbols:
        a = src.get("book", s)
        if not a or not len(a["t"]):
            continue
        t = np.asarray(a["t"], np.int64)
        sm = stuck_mask(a["cnt"], a["stuck"])
        for name, (lo, hi) in ranges.items():
            w = (t >= lo) & (t < hi)
            for side, col in (("ask", 0), ("bid", 2)):
                kept = int(a["cnt_kept"][w, col].sum())
                out[name][f"{side}_snapshots"] += kept
                out[name][f"{side}_frozen"] += kept - int(a["cnt"][w, col].sum())
                out[name][f"{side}_windows"] += int((a["cnt"][w, col] > 0).sum())
                out[name][f"{side}_stuck_windows"] += int(sm[w, col].sum())
    for x in out.values():
        for side in ("ask", "bid"):
            x[f"{side}_frozen_share"] = x[f"{side}_frozen"] / x[f"{side}_snapshots"] if x[f"{side}_snapshots"] else None
            x[f"{side}_stuck_share"] = (x[f"{side}_stuck_windows"] / x[f"{side}_windows"]
                                        if x[f"{side}_windows"] else None)
    return out


def book_skip(d: np.ndarray, B: np.ndarray, factor: float = FACTOR) -> np.ndarray:
    """Per signal: 0 trade, 1 no book (D1, D2, U1 or U2 of the trade side not valid), 2 thin (D1 < f U1 or D2 < f U2).
    The trade side is the asks for a long, the bids for a short."""
    long_ = d > 0
    D1 = np.where(long_, B[:, 0], B[:, 2])
    D2 = np.where(long_, B[:, 1], B[:, 3])
    U1 = np.where(long_, B[:, 4], B[:, 6])
    U2 = np.where(long_, B[:, 5], B[:, 7])
    nb = ~(np.isfinite(D1) & np.isfinite(D2) & np.isfinite(U1) & np.isfinite(U2))
    with np.errstate(invalid="ignore"):
        thin = ~nb & ((D1 < factor * U1) | (D2 < factor * U2))
    code = np.where(nb, SKIP_NO_BOOK, np.where(thin, SKIP_THIN, SKIP_NONE)).astype(np.int8)
    code[d == 0] = SKIP_NONE
    return code


def trade_side_d1(d: np.ndarray, B: np.ndarray) -> np.ndarray:
    return np.where(d > 0, B[:, 0], B[:, 2])


# ---------------------------------------------------------------------------------------------- coverage
def _daynums(dates: list[str]) -> np.ndarray:
    return np.array(dates, dtype="datetime64[D]").astype(np.int64) if dates else np.zeros(0, np.int64)


def _monthnums(months: list[str]) -> np.ndarray:
    return np.array(months, dtype="datetime64[M]").astype(np.int64) if months else np.zeros(0, np.int64)


def coverage(T: np.ndarray, j: np.ndarray, t0: int, symbols: list[str], files: dict, use_book: bool = True) -> np.ndarray:
    """[volbot3.coverage]: the coin has metrics and bookDepth files for T's UTC day and the day before and a premium
    file for T's month, and BTCUSDT has its metrics files for those days and its premium file for that month. With
    use_book False (amendment a1, a partial seen-period bookDepth), the bookDepth part is dropped. File names only."""
    day = (t0 + T.astype(np.int64) * HOUR_MS) // DAY_MS
    month = day.astype("datetime64[D]").astype("datetime64[M]").astype(np.int64)

    def has(ds: str, sym: str, which: np.ndarray, monthly: bool = False) -> np.ndarray:
        dates = files.get(ds, {}).get(sym, [])
        nums = _monthnums(dates) if monthly else _daynums(dates)
        return np.isin(which, nums)

    btc = (has("metrics", BTC, day) & has("metrics", BTC, day - 1) & has("premium", BTC, month, True)
           if BTC in symbols else np.zeros(T.size, bool))
    out = np.zeros(T.size, bool)
    for jj in np.unique(j):
        idx = np.nonzero(j == jj)[0]
        s, dd, mm = symbols[jj], day[idx], month[idx]
        ok = has("metrics", s, dd) & has("metrics", s, dd - 1) & has("premium", s, mm, True)
        if use_book:
            ok &= has("book", s, dd) & has("book", s, dd - 1)
        out[idx] = ok
    return out & btc


def row_keys(d, T_min: int = 0, T_max: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """volbot's row mask (lmap.volbot.features.build: liquid and top-20 or moment, T >= 720) without building any
    input or target; for the load check's coverage share."""
    u = Fe.universe(d)
    rows = u["liquid"] & (u["top20"] | u["moment"])
    rows[:max(T_min, Fe.WIN_30D)] = False
    if T_max is not None:
        rows[T_max:] = False
    return np.nonzero(rows)
