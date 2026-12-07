"""Trend + ML study data, as fixed in trendml/preregistration.toml ([trendml.data], [trendml.universe],
[trendml.ml] features and target, [trendml.fills]).

Built from the movers 1h panel (lmap.movers.data.load, imported unchanged): daily closes and volumes, eligibility
and the liquidity ranking at every day boundary, the 15 ML features, and the unit return of a one-week long that
fills at 01:00 of day d and exits at 01:00 of day d + 7 (gap exits and funding included).

Index convention: day d is the UTC day that starts at t0 + d days. Boundary m is 00:00 of day m. Cb[m] is the close
of the last existing 1h bar in [m - 24 h, m), i.e. of day m - 1; Qb[m] is day m - 1's quote volume. A decision on
day m reads rows <= m of the boundary arrays only, so it uses no bar that starts at or after 00:00 of day m.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..movers.data import DAY_MS, HOUR_MS, Panel, ms

TOP_N = 50
MIN_LIQ = 10_000_000.0
MIN_DAYS_OF_91 = 80
STABLE_BAND = (0.98, 1.02)
LOOKBACKS = (7, 28, 84)
FEATURE_LAGS = (1, 7, 14, 28, 84)
HOLD_DAYS = 7
FILL_HOUR = 1
WINSOR = 5.0
FEATURES = ["z1", "z7", "z14", "z28", "z84", "dd84", "vol_ratio", "log_sigma", "fund7", "fund1", "vol_surge",
            "log_liq", "rel28", "mkt28", "mkt7"]


def _roll(a: np.ndarray, w: int) -> tuple[np.ndarray, np.ndarray]:
    """Sum and count of the finite values of a over rows [t - w + 1, t]; NaN / 0 where the window isn't complete."""
    f = np.isfinite(a)
    cs = np.vstack([np.zeros((1, a.shape[1])), np.cumsum(np.where(f, a, 0.0), axis=0)])
    cc = np.vstack([np.zeros((1, a.shape[1]), np.int64), np.cumsum(f, axis=0)])
    s = np.full(a.shape, np.nan)
    c = np.zeros(a.shape, np.int64)
    if a.shape[0] >= w:
        s[w - 1:] = cs[w:] - cs[:-w]
        c[w - 1:] = cc[w:] - cc[:-w]
    return s, c


def _last_finite(a3: np.ndarray) -> np.ndarray:
    """(days, 24, S) -> (days, S): the last finite value of each day, NaN if none."""
    m = np.isfinite(a3)
    k = a3.shape[1] - 1 - m[:, ::-1, :].argmax(axis=1)
    v = np.take_along_axis(a3, k[:, None, :], axis=1)[:, 0, :]
    v[~m.any(axis=1)] = np.nan
    return v


def _lag(a: np.ndarray, L: int) -> np.ndarray:
    out = np.full(a.shape, np.nan)
    if L < a.shape[0]:
        out[L:] = a[:-L]
    return out


@dataclass
class Study:
    p: Panel
    D: int                     # days on the grid
    weekday: np.ndarray        # (D,) Monday = 0
    Cb: np.ndarray             # (D + 1, S) close at boundary m
    Qb: np.ndarray             # (D + 1, S) quote volume of day m - 1 (0 if no bar, NaN at m = 0)
    X: dict                    # L -> (D + 1, S) ln(Cb[m] / Cb[m - L])
    sig_d: np.ndarray          # (D + 1, S) daily volatility from the 28 returns ending at m (NaN if < 20)
    sig7: np.ndarray           # (D + 1, S) the same over 7 returns (NaN if < 5)
    liq: np.ndarray            # (D + 1, S) median of the last 28 daily quote volumes
    vol7: np.ndarray
    vol28: np.ndarray
    dd84: np.ndarray
    fund7: np.ndarray
    fund1: np.ndarray
    elig: np.ndarray           # (D + 1, S) bool
    order: list                # order[m]: eligible columns by liq descending, ties by name (column order)
    PR: np.ndarray             # (D, S) price return of a long filled at 01:00 of day d, out at 01:00 of day d + 7
    GF: np.ndarray             # (D, S) funding return of that long (minus the sum of rate x P_F / P0)
    GAP: np.ndarray            # (D, S) bool, exited at the last close before a missing exit bar
    OK: np.ndarray             # (D, S) bool, the entry bar exists
    NF: np.ndarray             # (D, S) funding settlements inside the hold

    @property
    def sig_ann(self) -> np.ndarray:
        return self.sig_d * np.sqrt(365.0)

    def day(self, ts: str) -> int:
        return int((ms(ts) - self.p.t0) // DAY_MS)

    def date(self, d: int) -> str:
        import pandas as pd
        return pd.Timestamp(self.p.t0 + int(d) * DAY_MS, unit="ms", tz="UTC").strftime("%Y-%m-%d")

    def universe(self, m: int, top_n: int = TOP_N) -> np.ndarray:
        return self.order[m][:top_n]

    def decision_days(self, start: str, end: str, weekday: int = 0, first: str | None = None) -> np.ndarray:
        """Decision days of a period ([trendml.periods] week_rule): the weekday, on or after start (and first),
        with the exit fill (day m + 7, 01:00) at or before 23:00 of end."""
        lo = max(self.day(start), self.day(first) if first else 0)
        hi = self.day(end) - HOLD_DAYS
        ds = np.arange(lo, min(hi, self.D - HOLD_DAYS - 1) + 1)
        return ds[self.weekday[ds] == weekday]


def unit_returns(p: Panel, h0: np.ndarray, h1: np.ndarray):
    """Long unit returns for entries at row h0 and exits at row h1 ([trendml.fills]). Undefined (NaN, OK False)
    where the entry bar is missing or the exit row is beyond the loaded data."""
    K, S, n = h0.size, len(p.symbols), p.n
    PR, GF = np.full((K, S), np.nan), np.full((K, S), np.nan)
    GAP, OK = np.zeros((K, S), bool), np.zeros((K, S), bool)
    NF = np.zeros((K, S), np.int64)
    t_entry = p.t0 + h0.astype(np.int64) * HOUR_MS
    inside = (h1 < n) & (h0 < n)
    h0c, h1c = np.minimum(h0, n - 1), np.minimum(h1, n - 1)
    for j in range(S):
        Cj, Oj = p.C[:, j], p.O[:, j]
        fin = np.flatnonzero(np.isfinite(Cj))
        if fin.size == 0:
            continue
        P0 = np.where(inside, Oj[h0c], np.nan)
        ok = np.isfinite(P0)
        P1 = np.where(inside, Oj[h1c], np.nan)
        k = np.searchsorted(fin, h1c, side="left") - 1
        last = fin[np.maximum(k, 0)]
        gap = ok & ~np.isfinite(P1)
        Px = np.where(gap, Cj[last], P1)
        t_exit = np.where(gap, p.t0 + (last.astype(np.int64) + 1) * HOUR_MS, p.t0 + h1.astype(np.int64) * HOUR_MS)
        ft, fr = p.f_t[j], p.f_rate[j]
        if ft.size:
            frow = (ft - p.t0) // HOUR_MS
            PF = Oj[np.clip(frow, 0, n - 1)].copy()
            miss = ~np.isfinite(PF) | (frow < 0) | (frow >= n)
            if miss.any():
                kk = np.searchsorted(fin, frow[miss], side="left") - 1
                PF[miss] = np.where(kk >= 0, Cj[fin[np.maximum(kk, 0)]], np.nan)
            v = fr * PF
            v = np.where(np.isfinite(v), v, 0.0)
            cv = np.concatenate([[0.0], np.cumsum(v)])
            a = np.searchsorted(ft, t_entry, side="right")
            b = np.searchsorted(ft, t_exit, side="right")
            fsum, nf = cv[b] - cv[a], b - a
        else:
            fsum, nf = np.zeros(K), np.zeros(K, np.int64)
        PR[ok, j] = (Px / P0 - 1.0)[ok]
        GF[ok, j] = (-fsum / P0)[ok]
        GAP[:, j] = gap
        OK[:, j] = ok
        NF[ok, j] = nf[ok]
    return PR, GF, GAP, OK, NF


def _funding_sums(p: Panel, bounds_ms: np.ndarray, window_ms: int) -> np.ndarray:
    """(len(bounds), S): sum of the rates settled in (b - window, b] for each boundary b."""
    out = np.zeros((bounds_ms.size, len(p.symbols)))
    for j, (ft, fr) in enumerate(zip(p.f_t, p.f_rate)):
        if ft.size:
            cs = np.concatenate([[0.0], np.cumsum(fr)])
            out[:, j] = cs[np.searchsorted(ft, bounds_ms, side="right")] - cs[np.searchsorted(ft, bounds_ms - window_ms, side="right")]
    return out


def build(p: Panel) -> Study:
    if p.n % 24:
        raise ValueError("the panel must cover whole UTC days")
    D, S = p.n // 24, len(p.symbols)
    import pandas as pd
    wd0 = pd.Timestamp(p.t0, unit="ms", tz="UTC").weekday()
    weekday = (wd0 + np.arange(D)) % 7
    Cd = _last_finite(p.C.reshape(D, 24, S))
    Qd = np.nansum(p.QV.reshape(D, 24, S), axis=1)
    nan_row = np.full((1, S), np.nan)
    Cb = np.vstack([nan_row, Cd])
    Qb = np.vstack([nan_row, Qd])
    with np.errstate(invalid="ignore", divide="ignore"):
        logC = np.log(Cb)
        X = {L: logC - _lag(logC, L) for L in sorted(set(LOOKBACKS) | set(FEATURE_LAGS))}
        R = X[1]
        s28, c28 = _roll(R ** 2, 28)
        sig_d = np.where(c28 >= 20, np.sqrt(s28 / np.maximum(c28, 1)), np.nan)
        s7, c7 = _roll(R ** 2, 7)
        sig7 = np.where(c7 >= 5, np.sqrt(s7 / np.maximum(c7, 1)), np.nan)
        _, n91 = _roll(Cb, 91)
        out_band = np.isfinite(Cb) & ((Cb < STABLE_BAND[0]) | (Cb > STABLE_BAND[1]))
        n_out, _ = _roll(np.where(np.isfinite(Cb), out_band.astype(float), np.nan), 28)
        _, n_fin28 = _roll(Cb, 28)
        stable = (n_fin28 > 0) & (n_out == 0)
        v7s, v7c = _roll(Qb, 7)
        v28s, v28c = _roll(Qb, 28)
        vol7 = np.where(v7c == 7, v7s / 7.0, np.nan)
        vol28 = np.where(v28c == 28, v28s / 28.0, np.nan)
    liq = np.full(Cb.shape, np.nan)
    dd84 = np.full(Cb.shape, np.nan)
    for m in range(28, D + 1):
        liq[m] = np.median(Qb[m - 27:m + 1], axis=0)
        if m >= 84:
            w = Cb[m - 84:m + 1]
            has = np.isfinite(w).any(axis=0)
            mx = np.full(S, np.nan)
            mx[has] = np.nanmax(w[:, has], axis=0)
            with np.errstate(invalid="ignore", divide="ignore"):
                dd84[m] = logC[m] - np.log(mx)
    bounds = p.t0 + np.arange(D + 1, dtype=np.int64) * DAY_MS
    fund7 = _funding_sums(p, bounds, 7 * DAY_MS)
    fund1 = _funding_sums(p, bounds, DAY_MS)
    elig = (np.isfinite(X[7]) & np.isfinite(X[28]) & np.isfinite(X[84]) & (n91 >= MIN_DAYS_OF_91)
            & np.isfinite(sig_d) & (sig_d > 0) & ~stable & (liq >= MIN_LIQ))
    order = []
    for m in range(D + 1):
        idx = np.flatnonzero(elig[m])
        order.append(idx[np.argsort(-liq[m, idx], kind="stable")])
    d = np.arange(D)
    h0 = d * 24 + FILL_HOUR
    PR, GF, GAP, OK, NF = unit_returns(p, h0, h0 + HOLD_DAYS * 24)
    return Study(p, D, weekday, Cb, Qb, X, sig_d, sig7, liq, vol7, vol28, dd84, fund7, fund1, elig, order,
                 PR, GF, GAP, OK, NF)


@dataclass
class Table:
    day: np.ndarray            # (N,) decision day of the sample
    col: np.ndarray            # (N,) column
    X: np.ndarray              # (N, 15)
    y: np.ndarray              # (N,) winsorized vol-scaled target; NaN where the hold isn't defined


def ml_table(st: Study, first_day: int, top_n: int = TOP_N) -> Table:
    """One row per (day, coin in U(day)) from first_day on, features per [trendml.ml] features, target per
    [trendml.ml] target."""
    days, cols, feats, ys = [], [], [], []
    sq7 = np.sqrt(HOLD_DAYS)
    for m in range(first_day, st.D):
        U = st.universe(m, top_n)
        if U.size == 0:
            continue
        sd = st.sig_d[m, U]
        z = {L: st.X[L][m, U] / (sd * np.sqrt(L)) for L in FEATURE_LAGS}
        mkt28, mkt7 = float(np.median(z[28])), float(np.median(z[7]))
        with np.errstate(invalid="ignore", divide="ignore"):
            f = np.column_stack([
                z[1], z[7], z[14], z[28], z[84], st.dd84[m, U], st.sig7[m, U] / sd, np.log(sd * np.sqrt(365.0)),
                st.fund7[m, U], st.fund1[m, U], np.log(st.vol7[m, U] / st.vol28[m, U]), np.log(st.liq[m, U]),
                z[28] - mkt28, np.full(U.size, mkt28), np.full(U.size, mkt7)])
            g = st.PR[m, U] + st.GF[m, U]
            y = np.clip(g / (sd * sq7), -WINSOR, WINSOR)
        f[~np.isfinite(f)] = np.nan
        days.append(np.full(U.size, m))
        cols.append(U)
        feats.append(f)
        ys.append(y)
    if not days:
        return Table(np.zeros(0, int), np.zeros(0, int), np.zeros((0, len(FEATURES))), np.zeros(0))
    return Table(np.concatenate(days), np.concatenate(cols), np.vstack(feats), np.concatenate(ys))
