"""volbot2 books ([volbot2.maker], [volbot2.costs], [volbot2.baseline], [volbot2.rules]).

A version walks its signals in time order (then by coin column), holds at most one position per coin, and records
one attempt per signal on a coin it doesn't hold. Taker attempts are the movers trade (lmap.movers.engine.trade,
D_hold's time exit with a gap exit). Maker attempts post a limit at the decision hour's open and fill only if that
hour trades through it by at least one tick; an unfilled attempt holds nothing and counts 0. Every attempt carries
the random-direction twin, 0.5 x (long attempt + short attempt) with the same execution, and, unless switched off,
a timing twin at a random hour of the same day (seed 0).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS, Panel
from ..movers.engine import _funding
from ..movers.engine import trade as taker_trade
from .signals import Cand

NOTIONAL = 1000.0
MAKER_FEE = 0.0002
TICK_WINDOW_H = 720
TICK_SIG = 6
EPS_REL = 1e-9          # float noise allowance in the trade-through test, far below any tick


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005            # taker fee per side
    maker_fee: float = MAKER_FEE
    slip_mult: float = 1.0


BASE = Costs()
SENSITIVITY = {"slip_x0": Costs(slip_mult=0.0), "slip_x0.5": Costs(slip_mult=0.5), "slip_x2": Costs(slip_mult=2.0),
               "fee_0.0004": Costs(fee=0.0004)}


def tick_estimate(p: Panel, j: int, T: int) -> float:
    """The smallest positive difference between distinct O/H/L/C prices of column j over the 720 1h bars before
    00:00 UTC of T's day (bars before T only), at 6 significant digits; NaN with fewer than two distinct prices.
    Two floats closer than 1e-9 of the price are the same price (float noise; no tick is that fine)."""
    D0 = T - int(((p.t0 // HOUR_MS) + T) % 24)
    a = max(D0 - TICK_WINDOW_H, 0)
    if D0 <= a:
        return float("nan")
    x = np.concatenate([p.O[a:D0, j], p.H[a:D0, j], p.L[a:D0, j], p.C[a:D0, j]])
    u = np.unique(x[np.isfinite(x)])
    if u.size < 2:
        return float("nan")
    dd = np.diff(u)
    dd = dd[dd > EPS_REL * u[1:]]
    return float(f"{dd.min():.{TICK_SIG}g}") if dd.size else float("nan")


def maker_filled(p: Panel, j: int, T: int, d: int, tick: float) -> bool:
    """Strict fill of a post-only limit at P = O[T] during hour T: long L[T] <= P - tick, short H[T] >= P + tick."""
    P = p.O[T, j]
    if not (np.isfinite(P) and np.isfinite(tick) and tick > 0):
        return False
    eps = EPS_REL * P
    if d > 0:
        lo = p.L[T, j]
        return bool(np.isfinite(lo) and lo <= P - tick + eps)
    hi = p.H[T, j]
    return bool(np.isfinite(hi) and hi >= P + tick - eps)


def maker_trade(p: Panel, j: int, T: int, d: int, hold: int, slip: float, fee: float, maker_fee: float,
                tick: float) -> dict | None:
    """One maker-entry attempt at hour T: None if the entry bar is missing; {"filled": False} if the limit wasn't
    traded through; else the trade, entered at P = O[T] (no slippage, maker fee), exited taker as D_hold."""
    P = p.O[T, j]
    if not np.isfinite(P):
        return None
    if not maker_filled(p, j, T, d, tick):
        return {"j": j, "T": T, "d": d, "filled": False}
    pe = P
    Q = NOTIONAL / pe
    end = T + hold
    ox = p.O[end, j] if end < p.n else np.nan
    if np.isfinite(ox):
        raw, xb, reason, t_ref = ox, end - 1, "time", p.time(end)
    else:
        fin = np.where(np.isfinite(p.C[T:end, j]))[0]
        xb = T + int(fin[-1])
        raw, reason, t_ref = p.C[xb, j], "gap", p.time(xb)
    px = raw * (1 - d * slip)
    fees = maker_fee * pe * Q + fee * px * Q
    fund, n_fund = _funding(p, j, p.time(T), t_ref, d, Q, pe)
    price_pnl = d * (px - pe) * Q
    gross = d * (raw / P - 1.0)
    net = (price_pnl - fees + fund) / NOTIONAL
    return {"j": j, "T": T, "d": d, "xb": xb, "reason": reason, "gross": gross, "fund": fund / NOTIONAL,
            "fee": fees / NOTIONAL, "slip": gross - price_pnl / NOTIONAL, "net": net, "n_fund": n_fund,
            "s": slip, "filled": True}


class Attempts:
    """The execution of one version: taker or maker, a hold in hours, costs; caches tick estimates per (coin, day)."""

    def __init__(self, p: Panel, exe: str, hold: int, costs: Costs = BASE):
        assert exe in ("taker", "maker")
        self.p, self.exe, self.hold, self.costs = p, exe, hold, costs
        self._ticks: dict = {}

    def tick(self, j: int, T: int) -> float:
        key = (j, (int(self.p.t0 // HOUR_MS) + T) // 24)
        if key not in self._ticks:
            self._ticks[key] = tick_estimate(self.p, j, T)
        return self._ticks[key]

    def one(self, j: int, T: int, d: int, slip_base: float) -> dict | None:
        """None when the entry bar is missing or the exit would need a bar after the loaded data."""
        if T + self.hold >= self.p.n:
            return None
        slip = self.costs.slip_mult * slip_base
        if self.exe == "taker":
            t = taker_trade(self.p, j, T, d, self.hold, 0.0, 0.0, slip, self.costs.fee)
            if t is not None:
                t["filled"] = True
            return t
        return maker_trade(self.p, j, T, d, self.hold, slip, self.costs.fee, self.costs.maker_fee, self.tick(j, T))


def _outcome(t: dict | None) -> float:
    if t is None:
        return np.nan
    return float(t["net"]) if t.get("filled") else 0.0


COLS = ["symbol", "j", "T", "d", "filled", "reason", "gross", "fee", "slip", "fund", "net", "outcome", "twin",
        "timing", "n_fund", "s", "xb", "moment", "top20", "tick"]


def run_book(p: Panel, cand: Cand, d: np.ndarray, exe: str, hold: int, costs: Costs = BASE, timing: bool = True,
             seed: int = 0) -> tuple[pd.DataFrame, dict]:
    """All attempts of one version over the given candidates (already restricted to the period), in time order."""
    ex = Attempts(p, exe, hold, costs)
    busy = np.full(cand.n_symbols, -1, np.int64)
    day = cand.day(p.t0)
    rng = np.random.default_rng(seed)
    counts = {"signals": int((d != 0).sum()), "skipped_held": 0, "skipped_entry_missing": 0,
              "skipped_period_end": 0, "attempts": 0, "filled": 0, "missed": 0}
    pool: dict = {}
    if timing:
        for i in range(cand.T.size):
            pool.setdefault((int(cand.j[i]), int(day[i])), []).append(i)
    out = []
    for i in np.nonzero(d)[0]:
        j, T, di = int(cand.j[i]), int(cand.T[i]), int(d[i])
        if T <= busy[j]:
            counts["skipped_held"] += 1
            continue
        if T + hold >= p.n:
            counts["skipped_period_end"] += 1
            continue
        t = ex.one(j, T, di, float(cand.slip[i]))
        if t is None:
            counts["skipped_entry_missing"] += 1
            continue
        counts["attempts"] += 1
        if t["filled"]:
            counts["filled"] += 1
            busy[j] = t["xb"]
        else:
            counts["missed"] += 1
        t["outcome"] = _outcome(t)
        a, b = ex.one(j, T, 1, float(cand.slip[i])), ex.one(j, T, -1, float(cand.slip[i]))
        t["twin"] = 0.5 * (_outcome(a) + _outcome(b))
        if timing:
            c = pool[(j, int(day[i]))]
            i2 = c[int(rng.integers(len(c)))]
            t["timing"] = _outcome(ex.one(j, int(cand.T[i2]), di, float(cand.slip[i2])))
        t.update({"symbol": p.symbols[j], "moment": bool(cand.moment[i]), "top20": bool(cand.top20[i]),
                  "tick": ex.tick(j, T) if exe == "maker" else np.nan})
        out.append(t)
    df = pd.DataFrame([{c: t.get(c, np.nan) for c in COLS} for t in out], columns=COLS)
    if len(df):
        df["filled"] = df["filled"].astype(bool)
        df["time"] = pd.to_datetime(p.t0 + df["T"].astype("int64") * HOUR_MS, unit="ms", utc=True)
    return df, counts
