"""volbot books ([volbot.trading], [volbot.versions], [volbot.costs], [volbot.baseline]).

Signals: m = z_hat x 2 s; trade long if m > c, short if -m > c, c = 2 fee + 2 slippage at base costs. Each version
holds at most one position per coin. D_hold uses the movers trade (4 h time exit); E_bracket the 85/15 bracket
below. Every trade carries its random-direction twin (mean of the long and the short version) and a timing twin
(same coin, direction and exit rule at a random row hour of the same UTC day, seed 0).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS, Panel
from ..movers.engine import _funding
from ..movers.engine import trade as hold_trade
from .features import HOLD_H, NOTIONAL, Rows

TP_BTC, SL_BTC, MAX_H = 0.0030, 0.0170, 168
VERSIONS = ("D_hold", "E_bracket")


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005
    slip_mult: float = 1.0


BASE = Costs()
SENSITIVITY = {"slip_x0": Costs(slip_mult=0.0), "slip_x0.5": Costs(slip_mult=0.5), "slip_x2": Costs(slip_mult=2.0),
               "fee_0.0004": Costs(fee=0.0004)}


def signals(rows: Rows, zhat: np.ndarray, fee: float = BASE.fee) -> np.ndarray:
    """+1 / -1 / 0 per row; NaN predictions give 0. The rule always uses base costs."""
    m = zhat * 2.0 * rows.s
    c = 2.0 * fee + 2.0 * rows.slip(1.0)
    d = np.zeros(rows.T.size, np.int8)
    with np.errstate(invalid="ignore"):
        d[m > c] = 1
        d[-m > c] = -1
    return d


def bracket_trade(p: Panel, j: int, T: int, d: int, k: float, slip: float, fee: float,
                  tp: float = TP_BTC, sl: float = SL_BTC, max_h: int = MAX_H) -> dict | None:
    """One bracket trade opened at the open of bar T. None if the entry bar is missing."""
    o = p.O[T, j]
    if not np.isfinite(o):
        return None
    pe = o * (1 + d * slip)
    Q = NOTIONAL / pe
    tp_l, sl_l = pe * (1 + d * tp * k), pe * (1 - d * sl * k)
    end = min(T + max_h, p.n)
    O, H, L = p.O[T:end, j], p.H[T:end, j], p.L[T:end, j]
    with np.errstate(invalid="ignore"):
        if d > 0:
            hs, ht, gs, gt = L <= sl_l, H >= tp_l, O <= sl_l, O >= tp_l
        else:
            hs, ht, gs, gt = H >= sl_l, L <= tp_l, O >= sl_l, O <= tp_l
    gs[0] = gt[0] = False                       # the entry bar opens at the entry
    hit = hs | ht
    two_sided = False
    if hit.any():
        kx = int(np.argmax(hit))
        xb = T + kx
        if gs[kx]:
            raw, reason = O[kx], "gap_stop"
        elif gt[kx]:
            raw, reason = O[kx], "gap_tp"
        elif hs[kx]:
            raw, reason, two_sided = sl_l, "stop", bool(ht[kx])
        else:
            raw, reason = tp_l, "tp"
        t_ref = p.time(xb)
    elif T + max_h < p.n and np.isfinite(p.O[T + max_h, j]):
        raw, reason, xb, t_ref = p.O[T + max_h, j], "time", T + max_h - 1, p.time(T + max_h)
    else:
        fin = np.where(np.isfinite(p.C[T:end, j]))[0]
        xb = T + int(fin[-1])
        raw = p.C[xb, j]
        reason = "period_end" if (T + max_h >= p.n and xb == p.n - 1) else "gap"
        t_ref = p.time(xb)
    px = raw * (1 - d * slip)
    fees = fee * (pe + px) * Q
    fund, n_fund = _funding(p, j, p.time(T), t_ref, d, Q, pe)
    price_pnl = d * (px - pe) * Q
    gross = d * (raw / o - 1.0)
    net = (price_pnl - fees + fund) / NOTIONAL
    return {"j": j, "T": T, "d": d, "xb": xb, "reason": reason, "gross": gross, "fund": fund / NOTIONAL,
            "fee": fees / NOTIONAL, "slip": gross - price_pnl / NOTIONAL, "net": net, "n_fund": n_fund,
            "two_sided": two_sided, "s": slip}


def _one(p: Panel, version: str, j: int, T: int, d: int, k: float, slip: float, fee: float) -> dict | None:
    if version == "D_hold":
        if T + HOLD_H >= p.n:
            return None
        t = hold_trade(p, j, T, d, HOLD_H, 0.0, 0.0, slip, fee)
        if t is not None:
            t["two_sided"] = False
        return t
    return bracket_trade(p, j, T, d, k, slip, fee)


def run_book(p: Panel, rows: Rows, d: np.ndarray, version: str, costs: Costs = BASE, timing: bool = True,
             seed: int = 0) -> tuple[pd.DataFrame, dict]:
    """All trades of one version over the given rows (already restricted to the period), in time order."""
    slip = rows.slip(costs.slip_mult)
    busy = np.full(rows.n_symbols, -1, np.int64)     # last bar index held by the open position, per coin
    keys = rows.key()
    day = ((p.t0 // HOUR_MS) + rows.T) // 24
    rng = np.random.default_rng(seed)
    out, counts = [], {"signals": int((d != 0).sum()), "skipped_held": 0, "skipped_entry_missing": 0,
                       "skipped_period_end": 0}
    day_rows: dict = {}
    if timing:
        for i in range(rows.T.size):
            day_rows.setdefault((int(rows.j[i]), int(day[i])), []).append(i)
    for i in np.nonzero(d)[0]:
        j, T, di = int(rows.j[i]), int(rows.T[i]), int(d[i])
        if T <= busy[j]:
            counts["skipped_held"] += 1
            continue
        if version == "D_hold" and T + HOLD_H >= p.n:
            counts["skipped_period_end"] += 1
            continue
        t = _one(p, version, j, T, di, float(rows.k[i]), float(slip[i]), costs.fee)
        if t is None:
            counts["skipped_entry_missing"] += 1
            continue
        busy[j] = t["xb"]
        a = _one(p, version, j, T, 1, float(rows.k[i]), float(slip[i]), costs.fee)
        b = _one(p, version, j, T, -1, float(rows.k[i]), float(slip[i]), costs.fee)
        t["twin"] = 0.5 * (a["net"] + b["net"])
        if timing:
            cand = day_rows[(j, int(day[i]))]
            i2 = cand[int(rng.integers(len(cand)))]
            t2 = _one(p, version, j, int(rows.T[i2]), di, float(rows.k[i2]), float(slip[i2]), costs.fee)
            t["timing"] = t2["net"] if t2 is not None else np.nan
        t.update({"key": int(keys[i]), "moment": bool(rows.moment[i]), "top20": bool(rows.top20[i]),
                  "symbol": p.symbols[j], "k": float(rows.k[i])})
        out.append(t)
    cols = ["symbol", "j", "T", "d", "reason", "gross", "fee", "slip", "fund", "net", "twin", "timing", "n_fund",
            "two_sided", "s", "xb", "moment", "top20", "k"]
    df = pd.DataFrame([{c: t.get(c, np.nan) for c in cols} for t in out], columns=cols)
    if len(df):
        df["time"] = pd.to_datetime(p.t0 + df["T"].astype("int64") * HOUR_MS, unit="ms", utc=True)
    return df, counts
