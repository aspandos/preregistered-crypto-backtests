"""Readings, ranks, family ranks, the score, its thresholds and the levels ([riskbrake.readings], [riskbrake.score]).

Day grid: day i = [T0 + i x 24 h, T0 + (i + 1) x 24 h), T0 = 1 Jan 2020 00:00 UTC + the decision hour. Decision j is at
D_j = T0 + j x 24 h and reads days j-7 .. j-1 only:
    1m and 1h bars opened before D_j; metrics snapshots stamped up to D_j - 5 min (a day holds the snapshots stamped
    in it, the last at 23:55); depth points P = X + 00:30 .. X + 24:00 of a day X, so the newest is P = D_j, whose
    window is [P - 30 min, P - 1 min].
Every array below is indexed by j (decisions) or i (days). Nothing at or after D_j enters anything indexed j.
Paper only, not advice.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .data import DAY_MS, HALF_MS, HOUR_MS, M5_MS, MIN_MS, Data, Depth, Grid, ms

READINGS = ("vol", "oi", "crowd", "sell", "thin", "froth", "gap", "xgap")
FAMILIES = {"candles": ("vol",), "futures": ("oi", "crowd", "sell"), "book": ("thin",), "premium": ("froth",),
            "spot": ("gap", "xgap")}
CANDIDATES = ("futures", "book", "premium", "spot")
VERSIONS = ("VOL", "ALL", "EARNED")
FIXED = {"VOL": ("candles",), "ALL": ("candles", "futures", "book", "premium", "spot")}
WIN = 7
VOL_MIN_RETURNS, VOL_MIN_DAYS = 1296, 6
MET_MIN_SNAPS, MET_MIN_DAYS = 259, 6
THIN_MIN_POINTS, THIN_MIN_DAYS = 24, 4
HOURLY_MIN = 151
RANK_DAYS, RANK_MIN = 365, 300
Q_HALF, Q_CASH = 0.80, 0.95


# ---------------------------------------------------------------------------------------------- day aggregates
def _rows(g: Grid, T0: int, n_days: int) -> np.ndarray:
    """The grid's columns cut to days 0 .. n_days-1 from T0: (n_days, per_day, k) views of each column (NaN-padded)."""
    per = DAY_MS // g.step
    i0 = (T0 - g.t0) // g.step
    out = {}
    for c, a in g.cols.items():
        k = a.shape[1]
        buf = np.full((n_days * per, k), np.nan)
        lo, hi = max(i0, 0), min(i0 + n_days * per, a.shape[0])
        if hi > lo:
            buf[lo - i0: hi - i0] = a[lo:hi]
        out[c] = buf.reshape(n_days, per, k)
    return out


@dataclass
class DayAgg:
    T0: int
    n: int
    dv: np.ndarray            # (n, k) sum of squared 1m log returns inside the day
    nret: np.ndarray          # (n, k) number of those returns
    last_close: np.ndarray    # (n, k) the perp's last 1m close of the day
    met_sum: dict             # oi, crowd, taker -> (n, k) sum of ln(value) over the day's snapshots
    met_cnt: dict             # -> (n, k) number of those snapshots
    froth_sum: np.ndarray
    froth_cnt: np.ndarray
    gap_sum: np.ndarray
    gap_cnt: np.ndarray
    xgap_sum: np.ndarray
    xgap_cnt: np.ndarray
    thin_day: np.ndarray      # (n, k) median d1 / last close; NaN where under 24 points or no close
    thin_pts: np.ndarray      # (n, k) points with a d1


def day_aggregates(d: Data, offset_h: int = 0, first_day: str = "2020-01-01") -> DayAgg:
    T0 = ms(first_day) + offset_h * HOUR_MS
    end = ms(d.last_day) + DAY_MS
    n = int((end - T0) // DAY_MS)                # whole days that end by the last day's 24:00
    k = d.k1m.cols["close"].shape[1]
    # 1m: returns between consecutive bars inside the day, both with trades
    c = _rows(d.k1m, T0, n)["close"]
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(c[:, 1:, :] / c[:, :-1, :])
    ok = np.isfinite(r)
    dv = np.where(ok, r * r, 0.0).sum(axis=1)
    nret = ok.sum(axis=1)
    fin = np.isfinite(c)
    li = np.where(fin, np.arange(c.shape[1])[None, :, None], -1).max(axis=1)
    last_close = np.take_along_axis(c, np.maximum(li, 0)[:, None, :], axis=1)[:, 0, :]
    last_close = np.where(li >= 0, last_close, np.nan)
    del c, r, ok, fin
    # metrics: a day holds the snapshots stamped in it (00:00 .. 23:55)
    mr = _rows(d.metrics, T0, n)
    met_sum, met_cnt = {}, {}
    for key in ("oi", "crowd", "taker"):
        v = mr[key]
        g = np.isfinite(v) & (v > 0)
        met_sum[key] = np.where(g, np.log(np.where(g, v, 1.0)), 0.0).sum(axis=1)
        met_cnt[key] = g.sum(axis=1)
    # hourly: bars opened in the day
    pr = _rows(d.premium, T0, n)["close"]
    mk = _rows(d.mark, T0, n)["close"]
    ix = _rows(d.index, T0, n)["close"]
    sp = _rows(d.spot, T0, n)["close"]
    fo = np.isfinite(pr)
    froth_sum, froth_cnt = np.where(fo, pr, 0.0).sum(axis=1), fo.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        ga = np.abs(np.log(mk / sp))
        xg = np.abs(np.log(sp / ix))
    go, xo = np.isfinite(ga), np.isfinite(xg)
    gap_sum, gap_cnt = np.where(go, ga, 0.0).sum(axis=1), go.sum(axis=1)
    xgap_sum, xgap_cnt = np.where(xo, xg, 0.0).sum(axis=1), xo.sum(axis=1)
    thin_day, thin_pts = depth_days(d.depth, T0, n, last_close, list(d.depth.t))
    return DayAgg(T0, n, dv, nret, last_close, met_sum, met_cnt, froth_sum, froth_cnt, gap_sum, gap_cnt,
                  xgap_sum, xgap_cnt, thin_day, thin_pts)


def depth_days(dp: Depth, T0: int, n: int, last_close: np.ndarray, symbols: list) -> tuple[np.ndarray, np.ndarray]:
    """Day value of the thin reading: the median d1 of the day's points P = X + 00:30 .. X + 24:00 (24 or more of
    the 48 with a d1) divided by the perp's last 1m close of the day."""
    k = len(symbols)
    day_val, pts = np.full((n, k), np.nan), np.zeros((n, k), np.int64)
    for j, s in enumerate(symbols):
        t, v = dp.t[s], dp.d1[s]
        good = np.isfinite(v) & (t % HALF_MS == 0)
        t, v = t[good], v[good]
        i = (t - T0 - 1) // DAY_MS                 # P in (X, X + 24 h] belongs to day X
        inr = (i >= 0) & (i < n)
        i, v = i[inr], v[inr]
        if not i.size:
            continue
        o = np.lexsort((v, i))
        i, v = i[o], v[o]
        u, start, cnt = np.unique(i, return_index=True, return_counts=True)
        med = np.array([np.median(v[a:a + c]) for a, c in zip(start, cnt)])
        pts[u, j] = cnt
        ok = cnt >= THIN_MIN_POINTS
        with np.errstate(invalid="ignore", divide="ignore"):
            day_val[u[ok], j] = med[ok] / last_close[u[ok], j]
    return day_val, pts


# ---------------------------------------------------------------------------------------------- readings
def _win(a: np.ndarray) -> np.ndarray:
    """(n+1, ...) sums over days j-7 .. j-1 for decision j (NaN-free inputs); rows j < 7 are partial and masked."""
    cs = np.concatenate([np.zeros((1,) + a.shape[1:]), np.cumsum(a, axis=0)], axis=0)
    out = np.zeros_like(cs)
    out[WIN:] = cs[WIN:] - cs[:-WIN]
    return out


def readings(a: DayAgg) -> dict:
    """reading -> (n+1, k) values at decisions j = 0 .. n (NaN where the data rule fails or j < 7)."""
    n = a.n
    early = np.arange(n + 1) < WIN
    out = {}
    # vol: sqrt(mean of DV over the valid days of the 7), at least 6 valid days
    vd = a.nret >= VOL_MIN_RETURNS
    s = _win(np.where(vd, a.dv, 0.0))
    c = _win(vd.astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        out["vol"] = np.where((c >= VOL_MIN_DAYS) & ~early[:, None], np.sqrt(s / c), np.nan)
    # futures: mean of ln over the window's snapshots; at least 6 days with 259 or more
    for name, key, sign in (("oi", "oi", 1.0), ("crowd", "crowd", 1.0), ("sell", "taker", -1.0)):
        s = _win(a.met_sum[key])
        c = _win(a.met_cnt[key].astype(float))
        days = _win((a.met_cnt[key] >= MET_MIN_SNAPS).astype(float))
        with np.errstate(invalid="ignore", divide="ignore"):
            out[name] = np.where((days >= MET_MIN_DAYS) & (c > 0) & ~early[:, None], sign * s / c, np.nan)
    # thin: minus ln(median of the valid day values of the 7), at least 4 valid days
    k = a.thin_day.shape[1]
    thin = np.full((n + 1, k), np.nan)
    if n >= WIN:
        W = sliding_window_view(a.thin_day, WIN, axis=0)          # (n-6, k, 7): days j-7 .. j-1 for j = 7 .. n
        cnt = np.isfinite(W).sum(axis=-1)
        with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(W, axis=-1)
            thin[WIN:] = np.where(cnt >= THIN_MIN_DAYS, -np.log(med), np.nan)
    out["thin"] = thin
    # hourly: means over the bars opened in [D - 7 d, D), at least 151 of 168
    for name, sm, cn in (("froth", a.froth_sum, a.froth_cnt), ("gap", a.gap_sum, a.gap_cnt),
                         ("xgap", a.xgap_sum, a.xgap_cnt)):
        s = _win(sm)
        c = _win(cn.astype(float))
        with np.errstate(invalid="ignore", divide="ignore"):
            out[name] = np.where((c >= HOURLY_MIN) & ~early[:, None], s / c, np.nan)
    return out


# ---------------------------------------------------------------------------------------------- ranks and score
def trailing(x: np.ndarray, days: int = RANK_DAYS) -> np.ndarray:
    """(m, days) windows of x[j - days .. j - 1] for each j (NaN before the start)."""
    pad = np.concatenate([np.full(days, np.nan), np.asarray(x, float)])
    return sliding_window_view(pad, days)[: len(x)]


def rank(x: np.ndarray) -> np.ndarray:
    """p(j) = (# valid past values below x[j] + half the # equal) / # valid, over the 365 days before j; needs x[j]
    and at least 300 valid past values."""
    W = trailing(x)
    valid = np.isfinite(W)
    nv = valid.sum(axis=1)
    xj = np.asarray(x, float)[:, None]
    below = (valid & (W < xj)).sum(axis=1)
    eq = (valid & (W == xj)).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        p = (below + 0.5 * eq) / nv
    return np.where(np.isfinite(x) & (nv >= RANK_MIN), p, np.nan)


def _nanmean_rows(cols: list) -> np.ndarray:
    a = np.column_stack(cols)
    n = np.isfinite(a).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, np.nansum(a, axis=1) / np.maximum(n, 1), np.nan)


@dataclass
class Ranks:
    coin: dict                # reading -> (m, k) per-coin ranks
    book: dict                # reading -> (m,) book-level ranks
    family: dict              # family -> (m,) P_f
    in_score: dict            # family -> (m,) bool


def ranks(rd: dict) -> Ranks:
    coin = {r: np.column_stack([rank(rd[r][:, i]) for i in range(rd[r].shape[1])]) for r in READINGS}
    book = {r: _nanmean_rows([coin[r][:, i] for i in range(coin[r].shape[1])]) for r in READINGS}
    family = {f: _nanmean_rows([book[r] for r in rs]) for f, rs in FAMILIES.items()}
    in_score = {}
    for f, p in family.items():
        past = np.isfinite(trailing(p)).sum(axis=1)
        in_score[f] = np.isfinite(p) & (past >= RANK_MIN)
    return Ranks(coin, book, family, in_score)


def score_series(rk: Ranks, fams: frozenset) -> np.ndarray:
    """S_F(d): the mean of P_f(d) over the families f in F that exist at d."""
    if not fams:
        return np.full(next(iter(rk.family.values())).size, np.nan)
    return _nanmean_rows([rk.family[f] for f in sorted(fams)])


@dataclass
class Levels:
    S: np.ndarray             # (m,) S(D) with the families in the score at D
    q80: np.ndarray
    q95: np.ndarray
    fams: list                # (m,) the families in the score at D (tuples)
    raw: np.ndarray           # L*(D), NaN before the first computed level
    carried: np.ndarray       # bool: L* carried from the day before
    L: np.ndarray             # applied level, NaN until 7 raw levels exist


def levels(rk: Ranks, version_fams) -> Levels:
    """version_fams: a tuple of families, or a function j -> tuple (EARNED's families for D_j's year)."""
    m = next(iter(rk.family.values())).size
    S, q80, q95 = np.full(m, np.nan), np.full(m, np.nan), np.full(m, np.nan)
    fams = [()] * m
    cache = {}
    for j in range(m):
        vf = version_fams(j) if callable(version_fams) else version_fams
        F = frozenset(f for f in vf if rk.in_score[f][j])
        fams[j] = tuple(sorted(F))
        if not F:
            continue
        if F not in cache:
            ser = score_series(rk, F)
            cache[F] = (ser, trailing(ser))
        ser, W = cache[F]
        S[j] = ser[j]
        past = W[j][np.isfinite(W[j])]
        if past.size >= RANK_MIN:
            q80[j], q95[j] = np.quantile(past, Q_HALF), np.quantile(past, Q_CASH)
    raw, carried = raw_levels(S, q80, q95)
    return Levels(S, q80, q95, fams, raw, carried, applied(raw))


def raw_levels(S: np.ndarray, q80: np.ndarray, q95: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """L*(D) = 0 above q95, 0.5 above q80, else 1; carried from the day before where it can't be computed; NaN
    before the first computed level."""
    m = S.size
    raw, carried = np.full(m, np.nan), np.zeros(m, bool)
    for j in range(m):
        if np.isfinite(S[j]) and np.isfinite(q80[j]) and np.isfinite(q95[j]):
            raw[j] = 0.0 if S[j] > q95[j] else (0.5 if S[j] > q80[j] else 1.0)
        elif j and np.isfinite(raw[j - 1]):
            raw[j], carried[j] = raw[j - 1], True
    return raw, carried


def applied(raw: np.ndarray) -> np.ndarray:
    """L(D) = the lowest raw level of D-6 .. D; NaN until 7 raw levels exist."""
    m = raw.size
    L = np.full(m, np.nan)
    if m >= WIN:
        W = sliding_window_view(raw, WIN)                       # raw[j-6 .. j] for j = 6 .. m-1
        ok = np.isfinite(W).all(axis=1)
        L[WIN - 1:] = np.where(ok, np.min(np.where(np.isfinite(W), W, 9.0), axis=1), np.nan)
    return L
