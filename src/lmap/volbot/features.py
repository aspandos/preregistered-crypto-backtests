"""volbot rows, inputs and target ([volbot.universe], [volbot.features], [volbot.model] target, [volbot.costs]).

Decision hour T reads rows < T of the panel (bars that closed at or before T) and funding settled strictly before T.
The target reads O[T], O[T + 4] and the funding settled in (T, T + 4 h]; it is never an input.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS
from .data import Data

MIN_BARS_30D, WIN_30D = 680, 720
WIN_7D, MIN_RET_7D = 168, 150
MIN_V7 = 20_000_000.0
STABLE_BAND = (0.98, 1.02)
TOP_N = 20
MOMENT_VOL, MOMENT_VOLUME = 2.0, 4.0
HOLD_H = 4
Z_CLIP = 5.0
SLIP_FLOOR = 0.0002
NOTIONAL = 1000.0
BTC = "BTCUSDT"
FEATURES = ["r1", "r4", "r24", "r72", "log_sigma", "rv4", "rv24", "vsurge1", "vsurge4", "tb1", "tb4",
            "fund_last_bp", "fund_change_bp", "dist_hi7", "dist_lo7", "btc_r1", "btc_r4", "hour", "moment", "top20",
            "log_v7"]


@dataclass
class Rows:
    T: np.ndarray              # decision hour (panel row index), sorted by T then j
    j: np.ndarray              # panel column
    X: np.ndarray              # (rows, len(FEATURES))
    y: np.ndarray              # 4 h log return of a long after funding; NaN without O[T + 4] or O[T]
    z: np.ndarray              # clip(y / (2 s), -5, 5)
    s: np.ndarray              # sigma_h, hourly volatility over 168 h
    k: np.ndarray              # s / BTC's sigma_h (1 where BTC's is missing), the E bracket scale
    sigma24: np.ndarray        # the movers 24 h volatility, for slippage
    v7: np.ndarray             # mean daily quote volume over 168 h
    moment: np.ndarray         # bool
    top20: np.ndarray          # bool
    n_symbols: int = 0
    qa: dict = field(default_factory=dict)

    def slip(self, mult: float = 1.0) -> np.ndarray:
        return mult * (SLIP_FLOOR + self.sigma24 * np.sqrt(NOTIONAL / self.v7))

    def key(self) -> np.ndarray:
        return self.T.astype(np.int64) * self.n_symbols + self.j

    def select(self, m: np.ndarray) -> "Rows":
        return Rows(self.T[m], self.j[m], self.X[m], self.y[m], self.z[m], self.s[m], self.k[m], self.sigma24[m],
                    self.v7[m], self.moment[m], self.top20[m], self.n_symbols, dict(self.qa))


def _csum(a: np.ndarray) -> np.ndarray:
    """CS[k] = sum of the finite values of a[0:k] (a leading zero row), so sum over rows [a, b) = CS[b] - CS[a]."""
    out = np.zeros((a.shape[0] + 1,) + a.shape[1:])
    np.cumsum(np.where(np.isfinite(a), a, 0.0), axis=0, out=out[1:])
    return out


def _win(CS: np.ndarray, w: int) -> np.ndarray:
    """(n, S): the sum over rows [T - w, T) for each T; NaN for T < w (incomplete window)."""
    n = CS.shape[0] - 1
    out = np.full((n,) + CS.shape[1:], np.nan)
    if n > w:
        out[w:] = CS[w:n] - CS[:n - w]
    return out


def _lag(a: np.ndarray, k: int) -> np.ndarray:
    out = np.full(a.shape, np.nan)
    out[k:] = a[:-k]
    return out


def universe(d: Data) -> dict:
    """(n, S) matrices at decision hour T: liquid, sigma_h, V7, mean hourly QV, the moment and top-20 flags."""
    p = d.p
    C, QV = p.C, p.QV
    n, S = C.shape
    exists = np.isfinite(C).astype(float)
    lc = np.log(C)
    r = np.full(C.shape, np.nan)
    r[1:] = lc[1:] - lc[:-1]
    CS_r2, CN_r = _csum(r ** 2), _csum(np.isfinite(r).astype(float))
    CN_bar = _csum(exists)
    CS_qv = _csum(np.where(exists > 0, QV, np.nan))
    outside = (exists > 0) & ((C < STABLE_BAND[0]) | (C > STABLE_BAND[1]))
    n720 = _win(CN_bar, WIN_30D)
    n168 = _win(CN_bar, WIN_7D)
    with np.errstate(invalid="ignore", divide="ignore"):
        cnt7 = _win(CN_r, WIN_7D)
        sigma = np.sqrt(_win(CS_r2, WIN_7D) / cnt7)
        sigma[~(cnt7 >= MIN_RET_7D) | ~(sigma > 0)] = np.nan
        qv7 = _win(CS_qv, WIN_7D)
        mean_qv = qv7 / np.maximum(n168, 1.0)
        v7 = mean_qv * 24.0
        stable = (n168 > 0) & (_win(_csum(outside.astype(float)), WIN_7D) == 0)
        last_bar = np.isfinite(_lag(C, 1))
        liquid = (n720 >= MIN_BARS_30D) & (v7 >= MIN_V7) & ~stable & last_bar & np.isfinite(sigma)
        cnt4 = _win(CN_r, 4)
        rv4 = np.sqrt(_win(CS_r2, 4) / cnt4)
        rv4[~(cnt4 >= 3)] = np.nan
        qv_last = _lag(QV, 1)
        moment = liquid & ((rv4 >= MOMENT_VOL * sigma) | (qv_last >= MOMENT_VOLUME * mean_qv))
    # the day's 20 most volatile liquid coins, ranked at 00:00 UTC (ties by name: columns are in name order)
    hour0 = (p.t0 // HOUR_MS) % 24
    top_day = np.zeros((n, S), bool)
    for T0 in range((24 - hour0) % 24, n, 24):
        cand = np.where(liquid[T0])[0]
        if cand.size:
            pick = cand[np.argsort(-sigma[T0, cand], kind="stable")][:TOP_N]
            top_day[T0:T0 + 24, pick] = True
    top20 = top_day & liquid
    return {"liquid": liquid, "sigma": sigma, "v7": v7, "mean_qv": mean_qv, "moment": moment, "top20": top20,
            "CS_r2": CS_r2, "CN_r": CN_r, "CS_qv": CS_qv, "lc": lc}


def _funding_at(p, j: int, times: np.ndarray, hold_ms: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For decision times of one symbol: the last and previous rate settled strictly before T, and the sum of the
    rates settled in (T, T + hold]."""
    ft, fr = p.f_t[j], p.f_rate[j]
    last = np.full(times.size, np.nan)
    prev = np.full(times.size, np.nan)
    fwd = np.zeros(times.size)
    if ft.size:
        k = np.searchsorted(ft, times, side="left")
        ok1, ok2 = k >= 1, k >= 2
        last[ok1] = fr[k[ok1] - 1]
        prev[ok2] = fr[k[ok2] - 2]
        cum = np.concatenate([[0.0], np.cumsum(fr)])
        a = np.searchsorted(ft, times, side="right")
        b = np.searchsorted(ft, times + hold_ms, side="right")
        fwd = cum[b] - cum[a]
    return last, prev, fwd


def build(d: Data, T_min: int = 0, T_max: int | None = None) -> Rows:
    """All (T, coin) rows with T_min <= T < T_max, their 21 inputs, target and cost inputs."""
    p = d.p
    n, S = p.C.shape
    u = universe(d)
    rows = u["liquid"] & (u["top20"] | u["moment"])
    rows[:max(T_min, WIN_30D)] = False
    if T_max is not None:
        rows[T_max:] = False
    Ti, ji = np.nonzero(rows)
    lc, CS_r2, CN_r, CS_qv = u["lc"], u["CS_r2"], u["CN_r"], u["CS_qv"]
    s = u["sigma"][Ti, ji]
    lc1 = lc[Ti - 1, ji]
    with np.errstate(invalid="ignore", divide="ignore"):
        def ret(k):
            return lc1 - lc[np.maximum(Ti - 1 - k, 0), ji]

        def rv(w, min_n):
            c = CN_r[Ti, ji] - CN_r[Ti - w, ji]
            v = np.sqrt((CS_r2[Ti, ji] - CS_r2[Ti - w, ji]) / c)
            return np.where(c >= min_n, v, np.nan), c

        rv4, _ = rv(4, 3)
        rv24, _ = rv(24, 12)
        c24 = CN_r[Ti, ji] - CN_r[Ti - 24, ji]
        sigma24 = np.sqrt((CS_r2[Ti, ji] - CS_r2[Ti - 24, ji]) * 24.0 / np.maximum(c24, 1.0))
        mqv = u["mean_qv"][Ti, ji]
        qv1 = p.QV[Ti - 1, ji]
        qv4 = CS_qv[Ti, ji] - CS_qv[Ti - 4, ji]
        CS_tb = _csum(np.where(np.isfinite(p.C), d.TB, np.nan))
        tb4 = CS_tb[Ti, ji] - CS_tb[Ti - 4, ji]
        hi = pd.DataFrame(p.H).rolling(WIN_7D, min_periods=MIN_RET_7D).max().to_numpy()
        lo = pd.DataFrame(p.L).rolling(WIN_7D, min_periods=MIN_RET_7D).min().to_numpy()
        X = np.full((Ti.size, len(FEATURES)), np.nan)
        F = {f: i for i, f in enumerate(FEATURES)}
        X[:, F["r1"]] = ret(1) / s
        X[:, F["r4"]] = ret(4) / (2 * s)
        X[:, F["r24"]] = ret(24) / (np.sqrt(24) * s)
        X[:, F["r72"]] = ret(72) / (np.sqrt(72) * s)
        X[:, F["log_sigma"]] = np.log(s)
        X[:, F["rv4"]] = rv4 / s
        X[:, F["rv24"]] = rv24 / s
        X[:, F["vsurge1"]] = np.log(qv1 / mqv)
        X[:, F["vsurge4"]] = np.log(qv4 / (4 * mqv))
        X[:, F["tb1"]] = d.TB[Ti - 1, ji] / qv1 - 0.5
        X[:, F["tb4"]] = tb4 / qv4 - 0.5
        X[:, F["dist_hi7"]] = (lc1 - np.log(hi[Ti - 1, ji])) / s
        X[:, F["dist_lo7"]] = (lc1 - np.log(lo[Ti - 1, ji])) / s
        jb = p.symbols.index(BTC) if BTC in p.symbols else None
        if jb is not None:
            bs = u["sigma"][Ti, jb]
            bl = lc[Ti - 1, jb]
            X[:, F["btc_r1"]] = (bl - lc[Ti - 2, jb]) / bs
            X[:, F["btc_r4"]] = (bl - lc[Ti - 5, jb]) / (2 * bs)
            k_scale = np.where(np.isfinite(bs) & (bs > 0), s / bs, 1.0)
        else:
            k_scale = np.ones(Ti.size)
        X[:, F["hour"]] = ((p.t0 // HOUR_MS) + Ti) % 24
        X[:, F["moment"]] = u["moment"][Ti, ji]
        X[:, F["top20"]] = u["top20"][Ti, ji]
        v7 = u["v7"][Ti, ji]
        X[:, F["log_v7"]] = np.log(v7)
        X[~np.isfinite(X)] = np.nan
        # funding inputs and the target's funding, per symbol
        times = p.t0 + Ti.astype(np.int64) * HOUR_MS
        f_last, f_prev, f_fwd = np.full(Ti.size, np.nan), np.full(Ti.size, np.nan), np.zeros(Ti.size)
        order = np.argsort(ji, kind="stable")
        bounds = np.searchsorted(ji[order], np.arange(S + 1))
        for jj in range(S):
            idx = order[bounds[jj]:bounds[jj + 1]]
            if idx.size:
                f_last[idx], f_prev[idx], f_fwd[idx] = _funding_at(p, jj, times[idx], HOLD_H * HOUR_MS)
        X[:, F["fund_last_bp"]] = f_last * 1e4
        X[:, F["fund_change_bp"]] = (f_last - f_prev) * 1e4
        Tx = Ti + HOLD_H
        ox = np.where(Tx < n, p.O[np.minimum(Tx, n - 1), ji], np.nan)
        y = np.log(ox / p.O[Ti, ji]) - f_fwd
        z = np.clip(y / (2 * s), -Z_CLIP, Z_CLIP)
    y[~np.isfinite(y)] = np.nan
    z[~np.isfinite(y)] = np.nan
    out = Rows(Ti, ji, X, y, z, s, k_scale, sigma24, v7, u["moment"][Ti, ji], u["top20"][Ti, ji], S)
    out.qa = {"rows": int(Ti.size), "moment_rows": int(out.moment.sum()), "top20_rows": int(out.top20.sum()),
              "both": int((out.moment & out.top20).sum()), "rows_with_target": int(np.isfinite(z).sum()),
              "target_clipped": int((np.abs(z) >= Z_CLIP).sum()),
              "feature_missing_share": {f: float(np.isnan(X[:, i]).mean()) for i, f in enumerate(FEATURES)}}
    return out
