"""The four pre-registered rules (daytrade/preregistration.toml), as trades on the per-day matrices.

A trade is (day row d, direction +1/-1, entry bar e, exit bar x): it fills at the open of bar e and exits at the
close of bar x of the same UTC day, so it is flat by 24:00. Every decision reads only bars that closed at or
before the decision time: a decision at bar boundary b of day d may use C[d, :b] and earlier days, never O[d, b]
or later (O[d, b] is the entry fill price itself).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import BARS, Market

D3_STEP = 48                       # 4 h in 5m bars
D3_WINDOW = 180                    # 30 days of 4 h returns
D3_K = 2.0
D2_LOOKBACK = 14
D2_DECISIONS = np.arange(6, BARS, 6)   # boundaries 00:30, 01:00, ..., 23:30 (bar index of the boundary)


def _ok(*xs) -> bool:
    return all(np.isfinite(x) for x in xs)


def d1_first_last_half_hour(m: Market, days: range) -> tuple[list, dict]:
    trades, skipped = [], 0
    for d in days:
        o, c30, oe, cx = m.O[d, 0], m.C[d, 5], m.O[d, 282], m.C[d, 287]
        if not _ok(o, c30, oe, cx):
            skipped += 1
            continue
        r1 = c30 / o - 1
        if r1 != 0:
            trades.append((d, int(np.sign(r1)), 282, 287))
    return trades, {"skipped_days": skipped}


def d4_monday_long(m: Market, days: range) -> tuple[list, dict]:
    trades, skipped = [], 0
    for d in days:
        if (m.day0 + d + 3) % 7 != 0:          # epoch day 4 (1970-01-05) was a Monday
            continue
        if not _ok(m.O[d, 0], m.C[d, BARS - 1]):
            skipped += 1
            continue
        trades.append((d, 1, 0, BARS - 1))
    return trades, {"skipped_days": skipped}


def d3_signals(m: Market) -> np.ndarray:
    """Direction for each 4 h segment of the grid (n_days, 6); 0 = no position. Uses closes up to the boundary."""
    c = m.C.reshape(-1)
    n_seg = c.size // D3_STEP
    close_at = np.full(n_seg, np.nan)                  # close at boundary j = close of bar j*48 - 1
    close_at[1:] = c[np.arange(1, n_seg) * D3_STEP - 1]
    r = np.full(n_seg, np.nan)
    r[1:] = np.log(close_at[1:] / close_at[:-1])
    sig = pd.Series(r).rolling(D3_WINDOW, min_periods=D3_WINDOW).std(ddof=1).to_numpy()
    s = np.where(np.isfinite(r) & np.isfinite(sig) & (np.abs(r) >= D3_K * sig), -np.sign(r), 0.0)
    return s.reshape(m.n_days, BARS // D3_STEP).astype(int)


def d3_fade_large_4h_move(m: Market, days: range) -> tuple[list, dict]:
    seg = d3_signals(m)
    trades, skipped = [], 0
    for d in days:
        q = 0
        while q < seg.shape[1]:
            s = seg[d, q]
            if s == 0:
                q += 1
                continue
            q_end = q
            while q_end + 1 < seg.shape[1] and seg[d, q_end + 1] == s:
                q_end += 1
            e, x = q * D3_STEP, q_end * D3_STEP + D3_STEP - 1
            if _ok(m.O[d, e], m.C[d, x]):
                trades.append((d, int(s), e, x))
            else:
                skipped += 1
            q = q_end + 1
    return trades, {"skipped_trades": skipped}


def d2_bounds(m: Market) -> tuple[np.ndarray, np.ndarray]:
    """sigma (n_days, 47) from the 14 previous days, and the day's VWAP at each decision boundary."""
    o = m.O[:, 0:1]
    move = np.abs(m.C[:, D2_DECISIONS - 1] / o - 1)                 # move from the open to each boundary
    sigma = np.full_like(move, np.nan)
    for d in range(D2_LOOKBACK, m.n_days):
        w = move[d - D2_LOOKBACK:d]
        sigma[d] = np.where(np.isfinite(w).all(axis=0), w.mean(axis=0), np.nan)
    cq = np.nancumsum(m.QV, axis=1)
    cv = np.nancumsum(m.V, axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        vwap = np.where(cv > 0, cq / cv, np.nan)[:, D2_DECISIONS - 1]   # bars 0..b-1
    return sigma, vwap


def d2_noise_area_momentum(m: Market, days: range) -> tuple[list, dict]:
    sigma, vwap = d2_bounds(m)
    trades, skipped_days, skipped_decisions, skipped_eod = [], 0, 0, 0
    for d in days:
        o = m.O[d, 0]
        pc = m.C[d - 1, BARS - 1] if d > 0 else np.nan
        if not _ok(o, pc):
            skipped_days += 1
            continue
        pos, e = 0, -1
        for i, b in enumerate(D2_DECISIONS):
            p, sg, vw, fill = m.C[d, b - 1], sigma[d, i], vwap[d, i], m.O[d, b]
            if not _ok(p, sg, vw, fill):
                skipped_decisions += 1
                continue
            ub, lb = max(o, pc) * (1 + sg), min(o, pc) * (1 - sg)
            exited = 0
            if pos == 1 and p < max(ub, vw) or pos == -1 and p > min(lb, vw):
                trades.append((d, pos, e, b - 1))
                exited, pos = pos, 0
            if pos == 0:
                want = 1 if p > ub else -1 if p < lb else 0
                if want != 0 and want != exited:
                    pos, e = want, b
        if pos != 0:
            if _ok(m.C[d, BARS - 1]):
                trades.append((d, pos, e, BARS - 1))
            else:
                skipped_eod += 1
    return trades, {"skipped_days": skipped_days, "skipped_decisions": skipped_decisions,
                    "skipped_no_close_bar": skipped_eod}


RULES = {
    "D1_first_last_half_hour": d1_first_last_half_hour,
    "D2_noise_area_momentum": d2_noise_area_momentum,
    "D3_fade_large_4h_move": d3_fade_large_4h_move,
    "D4_monday_long": d4_monday_long,
}
