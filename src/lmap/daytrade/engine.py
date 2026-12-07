"""Fills, costs, funding, the no-skill twin and the marked-to-market equity path (daytrade/preregistration.toml).

All returns are fractions of the trade's notional (1x of capital). Long: entry fill = open x (1 + slip),
exit fill = close x (1 - slip); a short mirrors it. Fees are charged on both fill notionals. Funding is
charged at every settlement strictly between the entry time (bar e's start) and the exit time (bar x's end).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import BAR_MS, BARS, DAY_MS, Market


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005
    slip_bps: float = 1.0

    @property
    def slip(self) -> float:
        return self.slip_bps / 10_000


def _funding(m: Market, d: int, e: int, x: int, pe: float, s: int, stats: dict) -> tuple[float, list]:
    """Funding cost (positive = paid) and the (bar index, cumulative cost) steps for the equity path."""
    day_start = (m.day0 + d) * DAY_MS
    t_e, t_x = day_start + e * BAR_MS, day_start + (x + 1) * BAR_MS
    i0, i1 = np.searchsorted(m.f_t, t_e, side="right"), np.searchsorted(m.f_t, t_x, side="left")
    total, steps = 0.0, []
    for i in range(i0, i1):
        k = int((m.f_t[i] - day_start) // BAR_MS)          # bar that starts at (or contains) the settlement
        mark = m.MO[d, k] if k < BARS else np.nan
        if not np.isfinite(mark):
            stats["mark_fallback"] = stats.get("mark_fallback", 0) + 1
            mark = m.C[d, k - 1] if np.isfinite(m.C[d, k - 1]) else pe
        total += s * m.f_rate[i] * mark / pe
        steps.append((k, total))
    return total, steps


def price(m: Market, d: int, s: int, e: int, x: int, c: Costs, stats: dict | None = None,
          path: bool = False) -> dict:
    stats = {} if stats is None else stats
    o, cx = m.O[d, e], m.C[d, x]
    pe = o * (1 + s * c.slip)
    px = cx * (1 - s * c.slip)
    ratio = px / pe
    fund, steps = _funding(m, d, e, x, pe, s, stats)
    pnl = s * (ratio - 1)
    fees = c.fee * (1 + ratio)
    out = {"net": pnl - fees - fund, "gross": s * (cx / o - 1), "fund": fund}
    out["cost"] = out["gross"] - out["net"] - fund           # fees + slippage
    if path:
        closes = m.C[d, e:x + 1].copy()
        if not np.isfinite(closes[0]):
            closes[0] = o
        for j in range(1, closes.size):                      # carry the last close over missing bars
            if not np.isfinite(closes[j]):
                closes[j] = closes[j - 1]
        r = closes * (1 - s * c.slip) / pe
        val = s * (r - 1) - c.fee * (1 + r)
        f_acc = np.zeros(closes.size)
        for k, cum in steps:                                 # settled at bar k's start: counts from bar k on
            f_acc[k - e:] = cum
        val = val - f_acc
        val[-1] = out["net"]
        out["path"] = val
    return out


def twin(m: Market, rule: str, d: int, e: int, x: int, c: Costs, period_days: tuple[int, int]) -> float:
    """Expected net of the no-skill twin (random direction, same entry and exit; D4: random other day of the week)."""
    if rule.startswith("D4"):
        vals = []
        for dd in range(d + 1, min(d + 7, period_days[1] + 1)):     # Tue..Sun of the same ISO week, in the period
            if np.isfinite(m.O[dd, 0]) and np.isfinite(m.C[dd, BARS - 1]):
                vals.append(price(m, dd, 1, 0, BARS - 1, c)["net"])
        return float(np.mean(vals)) if vals else np.nan
    return 0.5 * (price(m, d, 1, e, x, c)["net"] + price(m, d, -1, e, x, c)["net"])


def equity(m: Market, trades: list, c: Costs, period_days: tuple[int, int], capital: float) -> np.ndarray:
    """Equity in USDT at every 5m close of the period: capital + realized net + open position at the mark."""
    d_lo, d_hi = period_days
    inc = np.zeros((d_hi - d_lo + 1) * BARS)
    for d, s, e, x in trades:
        v = price(m, d, s, e, x, c, path=True)["path"] * capital
        g = (d - d_lo) * BARS + e
        inc[g] += v[0]
        inc[g + 1:g + v.size] += np.diff(v)
    return capital + np.cumsum(inc)


def max_drawdown(eq: np.ndarray) -> float:
    return float(np.max(np.maximum.accumulate(eq) - eq)) if eq.size else 0.0
