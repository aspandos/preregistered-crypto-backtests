"""Pump-study inputs, labels and events (pumps/anatomy_plan.toml [eligible], [features], [pump]).

Every input at decision hour h (the start of 1h bar h) reads panel rows < h, i.e. bars that closed at or before the
start of bar h, and funding settled strictly before the time of h. Labels and event paths read rows >= h and are
never inputs. Arrays are (hours, symbols) like the panel; row h is the bar that starts at t0 + h hours (UTC).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..crowd.signals import stats as funding_stats
from ..movers.data import HOUR_MS, Panel

DAY_MS = 24 * HOUR_MS
STABLE_BAND = (0.98, 1.02)
MIN_BARS_7D = 150
MIN_BARS_30D = 600
V7_FLOOR = 1_000_000.0
REFRACTORY_H = 168
STALE_FUNDING_H = 24
BTC = "BTCUSDT"
FEATURES = ["log_v7", "v7_rank", "vol_1_7", "vol_7_30", "rv24", "rv7", "rv30", "cmp_24_7", "cmp_7_30", "range7",
            "r24", "r7d", "dist_lo30", "dist_hi30", "dist_ath", "age_days", "f_last8", "f_mean7", "f_chg24", "f_int",
            "btc_r24", "btc_r7d", "breadth", "hour", "weekday"]


# ---------------------------------------------------------------------------------------------- window helpers
def csum(a: np.ndarray) -> np.ndarray:
    """CS[k] = sum of the finite values of a[0:k] (a leading zero row), so the sum over rows [a, b) = CS[b] - CS[a]."""
    a = np.asarray(a, float)
    out = np.zeros((a.shape[0] + 1,) + a.shape[1:])
    np.cumsum(np.where(np.isfinite(a), a, 0.0), axis=0, out=out[1:])
    return out


def win(CS: np.ndarray, w: int) -> np.ndarray:
    """out[h] = the sum over rows [h - w, h); NaN for h < w (incomplete window)."""
    n = CS.shape[0] - 1
    out = np.full((n,) + CS.shape[1:], np.nan)
    if n >= w:
        out[w:] = CS[w:n] - CS[:n - w]
    return out


def lag(a: np.ndarray, k: int) -> np.ndarray:
    """out[h] = a[h - k]; NaN for h < k."""
    a = np.asarray(a, float)
    out = np.full(a.shape, np.nan)
    if k < a.shape[0]:
        out[k:] = a[:a.shape[0] - k]
    return out


def roll_prev(a: np.ndarray, w: int, how: str) -> np.ndarray:
    """out[h] = max or min of the finite values in rows [h - w, h); NaN if there is none."""
    r = pd.DataFrame(np.asarray(a, float)).rolling(w, min_periods=1)
    r = (r.max() if how == "max" else r.min()).to_numpy()
    return lag(r, 1)


def fwd_max(a: np.ndarray, w: int) -> np.ndarray:
    """out[h] = max of the finite values in rows [h, h + w); NaN when h + w > n (the window leaves the panel) or
    when the window has no finite value. A label, never an input."""
    a = np.asarray(a, float)
    n = a.shape[0]
    r = pd.DataFrame(a).rolling(w, min_periods=1).max().to_numpy()
    out = np.full(a.shape, np.nan)
    if n >= w:
        out[:n - w + 1] = r[w - 1:]
    return out


def fwd_min(a: np.ndarray, w: int) -> np.ndarray:
    """out[h] = min of the finite values in rows [h, h + w); NaN as fwd_max. A label, never an input."""
    return -fwd_max(-np.asarray(a, float), w)


# ---------------------------------------------------------------------------------------------- features
@dataclass
class Feat:
    X: dict                       # name -> (hours, symbols) float32
    elig_base: np.ndarray         # bool: bar h-1, >= 150 of 168 bars, not stable (no volume floor)
    v7: np.ndarray                # USDT a day over [h - 168, h)
    first_row: np.ndarray         # per symbol: the first row with a bar
    censored: np.ndarray          # per symbol: first bar in the panel's first 7 days (listed earlier)
    qa: dict = field(default_factory=dict)

    def elig(self, floor: float = V7_FLOOR) -> np.ndarray:
        return self.elig_base & (self.v7 >= floor)


def funding_features(p: Panel, n: int) -> dict:
    """f_last8, f_mean7, f_chg24, f_int per (hour, symbol), from settlements strictly before the time of each hour.
    f_last8 is NaN when the last settlement is more than 24 h old."""
    S = len(p.symbols)
    T = p.t0 + np.arange(n, dtype=np.int64) * HOUR_MS
    out = {k: np.full((n, S), np.nan) for k in ("f_last8", "f_mean7", "f_chg24", "f_int")}
    for j in range(S):
        ft, fr = np.asarray(p.f_t[j], np.int64), np.asarray(p.f_rate[j], float)
        if ft.size == 0:
            continue
        r8 = funding_stats(ft, fr)["rate8"]
        i = np.searchsorted(ft, T, side="left") - 1            # last settlement strictly before T
        ok = (i >= 0)
        ok &= np.where(ok, T - ft[np.maximum(i, 0)] <= STALE_FUNDING_H * HOUR_MS, False)
        last = np.where(ok, r8[np.maximum(i, 0)], np.nan)
        out["f_last8"][:, j] = last
        lo = np.searchsorted(ft, T - 7 * DAY_MS, side="left")
        hi = i + 1
        cnt = hi - lo
        cs = np.concatenate([[0.0], np.cumsum(r8)])
        with np.errstate(invalid="ignore", divide="ignore"):
            out["f_mean7"][:, j] = np.where(cnt > 0, (cs[np.maximum(hi, 0)] - cs[np.minimum(lo, hi.clip(0))]) /
                                            np.maximum(cnt, 1), np.nan)
        i24 = np.searchsorted(ft, T - DAY_MS, side="left") - 1
        out["f_chg24"][:, j] = np.where(ok & (i24 >= 0), last - r8[np.maximum(i24, 0)], np.nan)
        out["f_int"][:, j] = np.where(ok & (i >= 1), (ft[np.maximum(i, 0)] - ft[np.maximum(i - 1, 0)]) / HOUR_MS,
                                      np.nan)
    return out


def build(p: Panel) -> Feat:
    """Every input of [features] for every (hour, symbol). Reads rows < h only."""
    C, H, L, QV = p.C, p.H, p.L, p.QV
    n, S = C.shape
    present = np.isfinite(C).astype(float)
    n7 = win(csum(present), 168)
    n30 = win(csum(present), 720)
    CQ = csum(QV)
    with np.errstate(invalid="ignore", divide="ignore"):
        v7 = win(CQ, 168) * 168.0 / np.maximum(n7, 1) / 7.0
        v30 = np.where(n30 >= MIN_BARS_30D, win(CQ, 720) * 720.0 / np.maximum(n30, 1) / 30.0, np.nan)
        outside = (present > 0) & ((C < STABLE_BAND[0]) | (C > STABLE_BAND[1]))
        n_out = win(csum(outside.astype(float)), 168)
        stable = (n7 > 0) & (n_out == 0)
        elig_base = (lag(present, 1) > 0) & (n7 >= MIN_BARS_7D) & ~stable & (v7 > 0)

        lr = np.full(C.shape, np.nan)
        lr[1:] = np.log(C[1:] / C[:-1])
        sq = lr ** 2
        fin = np.isfinite(lr).astype(float)
        CSQ, CF = csum(sq), csum(fin)

        def rv(w, min_n):
            k = win(CF, w)
            return np.where(k >= min_n, np.sqrt(win(CSQ, w) * 24.0 / np.maximum(k, 1)), np.nan)

        rv24, rv7, rv30 = rv(24, 1), rv(168, 1), rv(720, MIN_BARS_30D)
        c1 = lag(C, 1)
        X = {
            "log_v7": np.log10(np.where(v7 > 0, v7, np.nan)),
            "vol_1_7": win(CQ, 24) / np.where(v7 > 0, v7, np.nan),
            "vol_7_30": v7 / v30,
            "rv24": rv24, "rv7": rv7, "rv30": rv30,
            "cmp_24_7": rv24 / rv7, "cmp_7_30": rv7 / rv30,
            "range7": roll_prev(H, 168, "max") / roll_prev(L, 168, "min") - 1.0,
            "r24": c1 / lag(C, 25) - 1.0,
            "r7d": c1 / lag(C, 169) - 1.0,
            "dist_lo30": c1 / roll_prev(L, 720, "min") - 1.0,
            "dist_hi30": c1 / roll_prev(H, 720, "max") - 1.0,
            "dist_ath": c1 / lag(np.fmax.accumulate(H, axis=0), 1) - 1.0,
        }
    any_bar = np.isfinite(C).any(axis=0)
    first_row = np.where(any_bar, np.argmax(np.isfinite(C), axis=0), n)
    censored = first_row < 168
    hrs = np.arange(n)[:, None]
    X["age_days"] = np.where(censored[None, :], np.nan, (hrs - first_row[None, :]) / 24.0) * np.ones((1, S))
    X["age_days"] = np.where(X["age_days"] >= 0, X["age_days"], np.nan)
    X.update(funding_features(p, n))
    elig = elig_base & (v7 >= V7_FLOOR)
    vv = np.where(elig, v7, -np.inf)
    order = np.argsort(-vv, axis=1, kind="stable")
    rank = np.empty((n, S))
    rank[np.arange(n)[:, None], order] = np.arange(1, S + 1)[None, :]
    X["v7_rank"] = np.where(elig, rank, np.nan)
    if BTC in p.symbols:
        b = p.symbols.index(BTC)
        X["btc_r24"] = np.repeat(X["r24"][:, b:b + 1], S, axis=1)
        X["btc_r7d"] = np.repeat(X["r7d"][:, b:b + 1], S, axis=1)
    else:
        X["btc_r24"] = np.full((n, S), np.nan)
        X["btc_r7d"] = np.full((n, S), np.nan)
    r24 = X["r24"]
    with np.errstate(invalid="ignore", divide="ignore"):
        den = (elig & np.isfinite(r24)).sum(axis=1)
        br = np.where(den > 0, (elig & (r24 > 0)).sum(axis=1) / np.maximum(den, 1), np.nan)
    X["breadth"] = np.repeat(br[:, None], S, axis=1)
    t_ms = p.t0 + np.arange(n, dtype=np.int64) * HOUR_MS
    hour = (t_ms // HOUR_MS) % 24
    weekday = ((t_ms // DAY_MS) + 3) % 7                  # 1970-01-01 was a Thursday; 0 = Monday
    X["hour"] = np.repeat(hour[:, None].astype(float), S, axis=1)
    X["weekday"] = np.repeat(weekday[:, None].astype(float), S, axis=1)
    X = {k: X[k].astype(np.float32) for k in FEATURES}
    qa = {"hours": int(n), "symbols": int(S), "censored_symbols": int(censored.sum()),
          "eligible_coin_hours_1M": int(elig.sum())}
    return Feat(X, elig_base, v7, first_row, censored, qa)


# ---------------------------------------------------------------------------------------------- labels and events
def label_ret(C: np.ndarray, w: int = 24) -> np.ndarray:
    """max over k in [h, h + w) of C[k] / C[h - 1] - 1: how far the price closed above the last known close within
    the next w hours. A label; NaN where the window leaves the panel or C[h - 1] is missing."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return fwd_max(C, w) / lag(C, 1) - 1.0


def label_drop(C: np.ndarray, w: int = 24) -> np.ndarray:
    """1 - min over k in [h, h + w) of C[k] / C[h - 1]: how far the price closed below the last known close within
    the next w hours (pumps/watchlist.toml [dump] label: D_X = label_drop >= X). A label, never an input."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return 1.0 - fwd_min(C, w) / lag(C, 1)


def move24(C: np.ndarray, down: bool = False) -> np.ndarray:
    """The 24 h close-to-close move C[t] / C[t - 24] - 1, sign-flipped for dumps (a -30% close gives +0.30)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        r = C / lag(C, 24) - 1.0
    return -r if down else r


def recent_pump(C: np.ndarray, X: float = 0.30, w: int = REFRACTORY_H) -> np.ndarray:
    """True at (h, j) when some close k in [h - w, h - 1] had C[k] / C[k - 24] - 1 >= X (closes before h only)."""
    with np.errstate(invalid="ignore"):
        hit = (move24(C) >= X).astype(float)
    return roll_prev(hit, w, "max") > 0


@dataclass
class Events:
    t: np.ndarray                 # detection row: the first close at +X over 24 h
    j: np.ndarray
    studied: np.ndarray           # eligible at h_e = t - 23
    repeats: np.ndarray           # later closes at +X within 168 h after t
    X: float

    @property
    def h(self) -> np.ndarray:
        return self.t - 23


def find_events(C: np.ndarray, elig: np.ndarray, X: float, refractory: int = REFRACTORY_H,
                down: bool = False) -> Events:
    """[pump] event: per coin, the first close t with C[t] / C[t - 24] - 1 >= X; closes in (t, t + refractory] at +X
    are repeats of it. Studied only if the coin is eligible at h_e = t - 23 (inputs from rows < h_e). down=True: the
    [dump] event, the first close at -X (pumps/watchlist.toml)."""
    r = move24(C, down)
    ts, js, st, rp = [], [], [], []
    for j in range(C.shape[1]):
        last = None
        for t in np.where(r[:, j] >= X)[0]:
            if last is not None and t - last <= refractory:
                rp[-1] += 1
                continue
            last = int(t)
            ts.append(last)
            js.append(j)
            st.append(bool(last - 23 >= 0 and elig[last - 23, j]))
            rp.append(0)
    order = np.lexsort((np.asarray(js), np.asarray(ts))) if ts else np.zeros(0, int)
    return Events(np.asarray(ts, np.int64)[order], np.asarray(js, np.int64)[order], np.asarray(st, bool)[order],
                  np.asarray(rp, np.int64)[order], X)


def near_mask(C: np.ndarray, X: float, half: int = REFRACTORY_H, down: bool = False) -> np.ndarray:
    """True at (h, j) when some close t of coin j with C[t] / C[t-24] - 1 >= X (down: <= -X) has |h - (t - 23)| <=
    half."""
    r = move24(C, down)
    ind = np.zeros(C.shape)
    hit = np.where(r >= X)
    d = hit[0] - 23
    ok = d >= 0
    ind[d[ok], hit[1][ok]] = 1.0
    CS = csum(ind)
    n = C.shape[0]
    a = np.clip(np.arange(n) - half, 0, n)
    b = np.clip(np.arange(n) + half + 1, 0, n)
    return (CS[b] - CS[a]) > 0
