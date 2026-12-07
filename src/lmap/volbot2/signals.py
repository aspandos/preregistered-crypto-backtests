"""volbot2 candidates and signals (volbot2/preregistration.toml [volbot2.versions]).

Everything at decision hour T reads only volbot's rows at T (whose inputs use bars < T) and, for BTC and ETH, bars
< T of their own columns. The 12 h and 24 h targets read O[T + H] and the funding settled in (T, T + H]; they are
never inputs.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

import numpy as np

from ..movers.data import HOUR_MS, Panel
from ..volbot import features as Fe
from ..volbot.book import BASE
from ..volbot.data import Data

MKT_COINS = ("BTCUSDT", "ETHUSDT")
MKT_MIN_ROWS = 10
STRONG_MULTIPLE = 2.0
HOLDS = (12, 24)


@dataclass
class Cand:
    """Hours and coins a version may trade, sorted by T then column; slip is the base movers slippage per side."""
    T: np.ndarray
    j: np.ndarray
    slip: np.ndarray
    moment: np.ndarray
    top20: np.ndarray
    n_symbols: int
    kind: str                                   # "xs" or "mkt"
    extra: dict = field(default_factory=dict)   # per-candidate arrays kept for the trade file (m, cost, zbar)

    def day(self, t0: int) -> np.ndarray:
        return ((t0 // HOUR_MS) + self.T) // 24


def xs_cand(rows: Fe.Rows) -> Cand:
    return Cand(rows.T, rows.j, rows.slip(1.0), rows.moment, rows.top20, rows.n_symbols, "xs")


def round_trip_cost(slip: np.ndarray, fee: float = BASE.fee) -> np.ndarray:
    return 2.0 * fee + 2.0 * slip


def _sign_rule(m: np.ndarray, c: np.ndarray, strict: bool = True) -> np.ndarray:
    d = np.zeros(m.size, np.int8)
    with np.errstate(invalid="ignore"):
        if strict:
            d[m > c] = 1
            d[-m > c] = -1
        else:
            d[m >= c] = 1
            d[-m >= c] = -1
    return d


def strong_signals(rows: Fe.Rows, zhat: np.ndarray, multiple: float = STRONG_MULTIPLE) -> np.ndarray:
    """xs_strong: |m| >= multiple x (2 fee + 2 slippage), m = z_hat x 2 s; NaN predictions give 0."""
    return _sign_rule(zhat * 2.0 * rows.s, multiple * round_trip_cost(rows.slip(1.0)), strict=False)


def horizon_scale(H: int) -> float:
    """2 sqrt(H / 4): the target scale in units of sigma_h, so that z_H has the 4 h target's spread on a random walk."""
    return 2.0 * np.sqrt(H / 4.0)


def horizon_signals(rows: Fe.Rows, zhat: np.ndarray, H: int) -> np.ndarray:
    """xs_hold12 / xs_hold24: |m_H| > 2 fee + 2 slippage, m_H = z_H_hat x 2 s sqrt(H / 4)."""
    return _sign_rule(zhat * horizon_scale(H) * rows.s, round_trip_cost(rows.slip(1.0)))


def horizon_rows(d: Data, rows: Fe.Rows, H: int) -> Fe.Rows:
    """The same rows with the H-hour target: y_H = ln(O[T+H] / O[T]) - funding settled in (T, T + H],
    z_H = clip(y_H / (2 s sqrt(H/4)), -5, 5). H = 4 gives volbot's own y and z."""
    p = d.p
    n, S = p.O.shape
    Ti, ji = rows.T, rows.j
    times = p.t0 + Ti.astype(np.int64) * HOUR_MS
    f_fwd = np.zeros(Ti.size)
    order = np.argsort(ji, kind="stable")
    bounds = np.searchsorted(ji[order], np.arange(S + 1))
    for jj in range(S):
        idx = order[bounds[jj]:bounds[jj + 1]]
        if idx.size:
            f_fwd[idx] = Fe._funding_at(p, jj, times[idx], H * HOUR_MS)[2]
    Tx = Ti + H
    with np.errstate(invalid="ignore", divide="ignore"):
        ox = np.where(Tx < n, p.O[np.minimum(Tx, n - 1), ji], np.nan)
        y = np.log(ox / p.O[Ti, ji]) - f_fwd
        z = np.clip(y / (horizon_scale(H) * rows.s), -Fe.Z_CLIP, Fe.Z_CLIP)
    y[~np.isfinite(y)] = np.nan
    z[~np.isfinite(y)] = np.nan
    return dataclasses.replace(rows, y=y, z=z, qa={**rows.qa, "horizon_h": H,
                                                   "rows_with_target": int(np.isfinite(z).sum())})


def _sub_data(d: Data, cols: list[int]) -> Data:
    p = d.p
    sp = Panel(p.t0, [p.symbols[j] for j in cols], p.O[:, cols], p.H[:, cols], p.L[:, cols], p.C[:, cols],
               p.QV[:, cols], [p.f_t[j] for j in cols], [p.f_rate[j] for j in cols], {})
    return Data(sp, d.TB[:, cols])


def coin_inputs(d: Data, coins=MKT_COINS) -> dict:
    """Per coin, (n,) arrays at decision hour T from bars < T: sigma_h, V7, sigma24 and the base slippage, as volbot
    computes them (lmap.volbot.features.universe on those columns alone; each is a per-column quantity)."""
    p = d.p
    cols = [p.symbols.index(c) for c in coins if c in p.symbols]
    sub = _sub_data(d, cols)
    u = Fe.universe(sub)
    n = p.n
    out = {}
    for k, j in enumerate(cols):
        CS, CN = u["CS_r2"][:, k], u["CN_r"][:, k]
        sig24 = np.full(n, np.nan)
        T = np.arange(24, n)
        with np.errstate(invalid="ignore", divide="ignore"):
            sig24[24:] = np.sqrt((CS[T] - CS[T - 24]) * 24.0 / np.maximum(CN[T] - CN[T - 24], 1.0))
            v7 = u["v7"][:, k]
            slip = Fe.SLIP_FLOOR + sig24 * np.sqrt(Fe.NOTIONAL / v7)
        last_bar = np.zeros(n, bool)
        last_bar[1:] = np.isfinite(p.C[:-1, j])
        s = u["sigma"][:, k]
        ok = last_bar & np.isfinite(s) & (s > 0) & np.isfinite(v7) & (v7 > 0) & np.isfinite(slip)
        out[p.symbols[j]] = {"j": j, "s": s, "v7": v7, "sigma24": sig24, "slip": slip, "ok": ok}
    return out


def hour_mean(rows: Fe.Rows, zhat: np.ndarray, n: int, min_rows: int = MKT_MIN_ROWS) -> tuple[np.ndarray, np.ndarray]:
    """Zbar(T): the mean of z_hat over hour T's rows with a prediction (NaN with fewer than min_rows); and the count."""
    ok = np.isfinite(zhat)
    cnt = np.bincount(rows.T[ok], minlength=n).astype(float)[:n]
    tot = np.bincount(rows.T[ok], weights=zhat[ok], minlength=n)[:n]
    with np.errstate(invalid="ignore", divide="ignore"):
        zbar = np.where(cnt >= min_rows, tot / np.maximum(cnt, 1.0), np.nan)
    return zbar, cnt


def market(d: Data, rows: Fe.Rows, zhat: np.ndarray, T_from: int, T_to: int, coins=MKT_COINS,
           min_rows: int = MKT_MIN_ROWS) -> tuple[Cand, np.ndarray, dict]:
    """mkt_taker / mkt_maker: candidates (T, coin) for T in [T_from, T_to) where the coin's inputs exist, and the
    signal m_c = Zbar x 2 s_c traded when |m_c| > 2 fee + 2 slippage."""
    n = d.p.n
    zbar, cnt = hour_mean(rows, zhat, n, min_rows)
    ci = coin_inputs(d, coins)
    T_all, j_all, slip_all, m_all, z_all = [], [], [], [], []
    hours = np.arange(T_from, min(T_to, n))
    for c in coins:
        if c not in ci:
            continue
        x = ci[c]
        keep = hours[x["ok"][hours]]
        T_all.append(keep)
        j_all.append(np.full(keep.size, x["j"], np.int64))
        slip_all.append(x["slip"][keep])
        m_all.append(zbar[keep] * 2.0 * x["s"][keep])
        z_all.append(zbar[keep])
    T = np.concatenate(T_all) if T_all else np.zeros(0, np.int64)
    j = np.concatenate(j_all) if j_all else np.zeros(0, np.int64)
    o = np.lexsort((j, T))
    T, j = T[o].astype(np.int64), j[o]
    slip = np.concatenate(slip_all)[o] if slip_all else np.zeros(0)
    m = np.concatenate(m_all)[o] if m_all else np.zeros(0)
    zb = np.concatenate(z_all)[o] if z_all else np.zeros(0)
    cost = round_trip_cost(slip)
    sig = _sign_rule(m, cost)
    cand = Cand(T, j, slip, np.zeros(T.size, bool), np.zeros(T.size, bool), d.p.O.shape[1], "mkt",
                {"m": m, "cost": cost, "zbar": zb})
    in_span = (np.arange(n) >= T_from) & (np.arange(n) < T_to)
    info = {"hours": int(in_span.sum()), "hours_with_zbar": int(np.isfinite(zbar[in_span]).sum()),
            "rows_per_hour_median": float(np.median(cnt[in_span])) if in_span.any() else None,
            "candidates": int(T.size), "signals": int((sig != 0).sum()), "long": int((sig > 0).sum()),
            "short": int((sig < 0).sum()),
            "zbar_sd": float(np.nanstd(zbar[in_span])) if np.isfinite(zbar[in_span]).any() else None}
    return cand, sig, info
