"""Live S1 (paper.py tick(), fills and exits) replayed on trades, without the book condition.

Times are exchange trade times in ms. A decision at whole second S fills at the first trade at or after S + latency;
exits trigger on later trades (target, then stop, then the time stop) and fill at the first trade at or after the
trigger + latency. Trade prices stand in for live's bid and ask; slippage moves every fill against the trade.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import Ticks

WINDOW_S = 60
HIST = 1800


@dataclass(frozen=True)
class Params:
    z_min: float = 3.0
    tp: float = 0.0030
    sl: float = 0.0020
    hold_ms: int = 600_000
    latency_ms: int = 250
    cooldown_ms: int = 60_000
    fee: float = 0.0005
    slip_bps: float = 1.0
    end_margin_ms: int = 660_000       # amendment 1: no signal in the last 11 min of the period

    @property
    def slip(self) -> float:
        return self.slip_bps / 10_000


def per_second(tk: Ticks) -> np.ndarray:
    """Net signed quantity per whole second from start_ms; seconds without a trade are 0."""
    n = (tk.end_ms - tk.start_ms) // 1000
    k = (tk.t - tk.start_ms) // 1000
    return np.bincount(k, weights=tk.q, minlength=n)[:n]


def zscores(net: np.ndarray) -> np.ndarray:
    """z at second i: net60(i) = net over seconds i-60 .. i-1; z = (net60(i) - mean(H)) / std(H, ddof 1),
    H = net60(i-1800 .. i-1). As paper.py's tick(): the history holds the previous 1800 values."""
    c = np.concatenate([[0.0], np.cumsum(net)])
    i = np.arange(net.size)
    net60 = c[i] - c[np.maximum(i - WINDOW_S, 0)]
    prev = pd.Series(net60).shift(1).rolling(HIST, min_periods=HIST)
    mu, sd = prev.mean().to_numpy(), prev.std(ddof=1).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (net60 - mu) / sd
    z[~(sd > 0)] = np.nan
    return z


def first_at(tk: Ticks, ms: int) -> int:
    return int(np.searchsorted(tk.t, ms, side="left"))


def run_exit(tk: Ticks, a: int, s: int, pr: Params) -> tuple[int, str, int]:
    """(trigger tick, reason, exit fill tick) for side s filled at tick a. Fill ticks == len(t) mean no trade left."""
    pe = tk.p[a] * (1 + s * pr.slip)
    n = tk.t.size
    b = first_at(tk, int(tk.t[a]) + pr.hold_ms)               # first trade at or after the time stop
    seg = tk.p[a + 1:min(b, n - 1) + 1]
    move = s * (seg / pe - 1)
    hit = np.flatnonzero((move >= pr.tp) | (move <= -pr.sl))
    if hit.size:
        trig = a + 1 + int(hit[0])
        reason = "tp" if move[hit[0]] >= pr.tp else "sl"
    elif b < n:
        trig, reason = b, "time"
    else:
        trig, reason = n - 1, "period_end"
    x = first_at(tk, int(tk.t[trig]) + pr.latency_ms)
    if x >= n:
        x, reason = n - 1, reason + "_period_end"
    return trig, reason, x


def settle(tk: Ticks, a: int, x: int, trig: int, s: int, pr: Params) -> dict:
    pe, px = tk.p[a] * (1 + s * pr.slip), tk.p[x] * (1 - s * pr.slip)
    ratio = px / pe
    fund = 0.0
    lo, hi = np.searchsorted(tk.f_t, tk.t[a], side="right"), np.searchsorted(tk.f_t, tk.t[trig], side="left")
    for i in range(lo, hi):
        j = max(int(np.searchsorted(tk.t, tk.f_t[i], side="left")) - 1, 0)
        fund += s * tk.f_rate[i] * tk.p[j] / pe
    net = s * (ratio - 1) - pr.fee * (1 + ratio) - fund
    gross = s * (tk.p[x] / tk.p[a] - 1)
    return {"net": net, "gross": gross, "fund": fund, "cost": gross - net - fund}


def simulate(tk: Ticks, z: np.ndarray, pr: Params = Params(), seed: int = 0) -> tuple[list, dict]:
    rng = np.random.default_rng(seed)
    cand = np.flatnonzero(np.abs(z) >= pr.z_min)
    last_s = (tk.end_ms - pr.end_margin_ms - tk.start_ms) // 1000
    cand = cand[cand <= last_s]
    trades, blocked, next_ok = [], 0, -1
    for i in cand:
        S = tk.start_ms + int(i) * 1000
        if S < next_ok:
            blocked += 1
            continue
        s = 1 if z[i] > 0 else -1
        a = first_at(tk, S + pr.latency_ms)
        if a >= tk.t.size - 1:
            break
        trig, reason, x = run_exit(tk, a, s, pr)
        tr = {"S": S, "dir": s, "a": a, "entry_ms": int(tk.t[a]), "entry_px": float(tk.p[a]), "trig_ms": int(tk.t[trig]),
              "reason": reason, "exit_ms": int(tk.t[x]), "exit_px": float(tk.p[x]), "z": float(z[i]),
              **settle(tk, a, x, trig, s, pr)}
        both = {}
        for d in (1, -1):                                        # live's twin: own exits from the same entry
            tg, rs, xx = run_exit(tk, a, d, pr)
            both[d] = (settle(tk, a, xx, tg, d, pr)["net"], int(tk.t[xx]), rs)
        tr["twin"] = 0.5 * (both[1][0] + both[-1][0])
        td = 1 if rng.random() < 0.5 else -1                     # one realized twin, for live's blocking rule
        tr["twin_dir"], tr["twin_realized"], tr["twin_exit_ms"], tr["twin_reason"] = td, both[td][0], both[td][1], both[td][2]
        tr["same_exit_twin"] = 0.5 * (settle(tk, a, x, trig, 1, pr)["net"] + settle(tk, a, x, trig, -1, pr)["net"])
        tr["entry_delay_ms"], tr["exit_delay_ms"] = tr["entry_ms"] - S, tr["exit_ms"] - tr["trig_ms"]
        tr["hold_s"] = (tr["exit_ms"] - tr["entry_ms"]) / 1000
        trades.append(tr)
        next_ok = max(tr["exit_ms"] + pr.cooldown_ms, tr["twin_exit_ms"] + 1)
    return trades, {"signals": int(cand.size), "blocked_by_position_or_cooldown": blocked}
