"""Signals, fills, exits, costs, funding, the twins and the equity path (s1hist/preregistration.toml).

All returns are fractions of the trade's notional (1x of capital). A signal at the close of bar t enters at the
open of bar e = t + 1: entry fill pe = O[e] x (1 + s x slip). Target and stop are measured from pe. Exits come from
1m high/low with the stop first when both are inside one bar; the time stop exits at the close of bar e + hold - 1.
Every exit fill is moved 1 bp against the trade; fees are charged on both fill notionals. A trade's exit time is
kept as x_end, an exclusive minute index: the exit happens at t0 + x_end minutes (the end of the exit bar).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import BAR5_MS, MIN_MS, Minutes

WINDOW = 30


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005
    slip_bps: float = 1.0

    @property
    def slip(self) -> float:
        return self.slip_bps / 10_000


@dataclass(frozen=True)
class Variant:
    name: str
    z_min: float
    tp: float
    sl: float
    hold: int                      # minutes = bars
    others: tuple = ()             # markets that must burst the same way: "eth", "sol", "spot"
    other_z_min: float = 3.0


def zscore(net: np.ndarray, window: int = WINDOW) -> np.ndarray:
    """z_t = (net_t - mean(net[t-w:t])) / std(net[t-w:t], ddof 1); NaN unless all w + 1 bars exist and sd > 0."""
    s = pd.Series(net)
    prev = s.shift(1).rolling(window, min_periods=window)
    mu, sd = prev.mean().to_numpy(), prev.std(ddof=1).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (net - mu) / sd
    z[~(sd > 1e-12)] = np.nan
    return z


def signals(m: Minutes, v: Variant, z: dict) -> np.ndarray:
    """Bars t whose close gives a signal (before the position and cooldown check). z: market -> z array."""
    zp = z["perp"]
    ok = np.abs(zp) >= v.z_min
    for o in v.others:
        zo = z[o]
        ok &= (np.abs(zo) >= v.other_z_min) & (np.sign(zo) == np.sign(zp))
    ok[-1] = False
    ok[:-1] &= np.isfinite(m.O[1:])                 # the entry bar must exist
    return np.flatnonzero(ok)


def run_exit(m: Minutes, e: int, s: int, v: Variant, c: Costs, last: int, stop_first: bool = True) -> tuple:
    """(raw exit price, reason, x_end, both_in_one_bar) for a position entered at bar e's open. last = the last
    bar index the trade may look at (the period's last minute)."""
    pe = m.O[e] * (1 + s * c.slip)
    tp_px, sl_px = pe * (1 + s * v.tp), pe * (1 - s * v.sl)
    xt = e + v.hold - 1
    prev_ok = e
    for j in range(e, last + 1):
        if not np.isfinite(m.H[j]):
            continue
        if j > xt:                                  # the time-stop bar was missing: next existing open
            return m.O[j], "time_gap", j, False
        hi, lo = m.H[j], m.L[j]
        stop = lo <= sl_px if s > 0 else hi >= sl_px
        tgt = hi >= tp_px if s > 0 else lo <= tp_px
        stop_px = (min(m.O[j], sl_px) if s > 0 else max(m.O[j], sl_px))
        if stop and (stop_first or not tgt):
            return stop_px, "sl", j + 1, bool(tgt)
        if tgt:
            return tp_px, "tp", j + 1, bool(stop)
        if j == xt:
            return m.C[j], "time", j + 1, False
        prev_ok = j
    # no existing bar after a missing time-stop bar inside the period: close of the last existing bar
    return m.C[prev_ok], "time_period_end", prev_ok + 1, False


def funding(m: Minutes, e: int, x_end: int, s: int, pe: float) -> tuple[float, list]:
    """Funding cost (positive = paid) for settlements strictly inside (start of bar e, t0 + x_end minutes), and the
    (minute index, cumulative cost) steps for the equity path."""
    t_e, t_x = m.t0 + e * MIN_MS, m.t0 + x_end * MIN_MS
    i0, i1 = np.searchsorted(m.f_t, t_e, side="right"), np.searchsorted(m.f_t, t_x, side="left")
    total, steps = 0.0, []
    for i in range(i0, i1):
        k5 = int((m.f_t[i] - m.t0) // BAR5_MS)
        k1 = int((m.f_t[i] - m.t0) // MIN_MS)
        mark = m.MO5[k5] if k5 < m.MO5.size else np.nan
        if not np.isfinite(mark):
            mark = m.O[k1] if np.isfinite(m.O[k1]) else pe
        total += s * m.f_rate[i] * mark / pe
        steps.append((k1, total))
    return total, steps


def settle(m: Minutes, e: int, s: int, raw: float, x_end: int, c: Costs) -> dict:
    """Net, gross, cost and funding of side s entered at bar e's open and exited at raw price raw at x_end."""
    o = m.O[e]
    pe, px = o * (1 + s * c.slip), raw * (1 - s * c.slip)
    ratio = px / pe
    fund, _ = funding(m, e, x_end, s, pe)
    net = s * (ratio - 1) - c.fee * (1 + ratio) - fund
    gross = s * (raw / o - 1)
    return {"net": net, "gross": gross, "fund": fund, "cost": gross - net - fund}


def trade(m: Minutes, t: int, s: int, v: Variant, c: Costs, last: int, stop_first: bool = True) -> dict:
    e = t + 1
    raw, reason, x_end, both = run_exit(m, e, s, v, c, last, stop_first)
    out = {"t": t, "e": e, "x_end": x_end, "dir": s, "reason": reason, "both": both, "raw_exit": raw,
           **settle(m, e, s, raw, x_end, c)}
    # twin: random direction, same entry, same exit time and raw exit price (expected value)
    out["twin"] = 0.5 * (settle(m, e, 1, raw, x_end, c)["net"] + settle(m, e, -1, raw, x_end, c)["net"])
    # bracket twin (reported only): random direction with its own exits, as the live twin
    bt = []
    for d in (1, -1):
        r2, _, x2, _ = run_exit(m, e, d, v, c, last, stop_first)
        bt.append(settle(m, e, d, r2, x2, c)["net"])
    out["bracket_twin"] = 0.5 * (bt[0] + bt[1])
    return out


def simulate(m: Minutes, v: Variant, z: dict, lo: int, hi: int, c: Costs = Costs(),
             stop_first: bool = True) -> tuple[list, dict]:
    """Trades of variant v with entry bars in [lo, hi - hold + 1] (the time stop ends by bar hi), one position at a
    time, no signal until 60 s after the last exit. Returns (trades, counts)."""
    cand = signals(m, v, z)
    trades, n_blocked, next_ok = [], 0, -1
    first_t, last_t = lo - 1, hi - v.hold                       # entry e = t + 1 in [lo, hi - hold + 1]
    cand = cand[(cand >= first_t) & (cand <= last_t)]
    for t in cand:
        if t < next_ok:
            n_blocked += 1
            continue
        s = 1 if z["perp"][t] > 0 else -1
        tr = trade(m, int(t), s, v, c, hi, stop_first)
        trades.append(tr)
        next_ok = tr["x_end"]                     # signal close t + 1 >= exit + 1 minute  <=>  t >= x_end
    return trades, {"signals": int(cand.size), "blocked_by_position_or_cooldown": n_blocked}


def path(m: Minutes, tr: dict, c: Costs) -> np.ndarray:
    """Marked-to-market value of one trade at each 1m close from bar e to bar x_end - 1 (the last is the net)."""
    e, x_end, s = tr["e"], tr["x_end"], tr["dir"]
    closes = m.C[e:x_end].copy()
    if not np.isfinite(closes[0]):
        closes[0] = m.O[e]
    for j in range(1, closes.size):
        if not np.isfinite(closes[j]):
            closes[j] = closes[j - 1]
    pe = m.O[e] * (1 + s * c.slip)
    r = closes * (1 - s * c.slip) / pe
    val = s * (r - 1) - c.fee * (1 + r)
    _, steps = funding(m, e, x_end, s, pe)
    f_acc = np.zeros(closes.size)
    for k, cum in steps:
        f_acc[max(k - e, 0):] = cum
    val = val - f_acc
    val[-1] = tr["net"]
    return val


def equity(m: Minutes, trades: list, c: Costs, lo: int, hi: int, capital: float) -> np.ndarray:
    """Equity in USDT at every 1m close of bars lo..hi: capital + realized net + open position at the mark."""
    inc = np.zeros(hi - lo + 1)
    for tr in trades:
        v = path(m, tr, c) * capital
        g = tr["e"] - lo
        inc[g] += v[0]
        inc[g + 1:g + v.size] += np.diff(v)
    return capital + np.cumsum(inc)


def max_drawdown(eq: np.ndarray) -> float:
    return float(np.max(np.maximum.accumulate(eq) - eq)) if eq.size else 0.0
