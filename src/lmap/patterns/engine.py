"""Fills, costs, funding, the two no-skill twins and the equity path on a flat 5m grid (patterns/preregistration.toml).

The day-trade loader (lmap.daytrade.data.load) gives per-day matrices; here they are flattened, so bar i of the
grid starts at t0 + i * 5 min (t0 = 2020-01-01 00:00 UTC). A trade (s, e, x) fills at the open of 5m bar e and
exits at the close of 5m bar x, both moved 1 bp against it; the fee is charged on both fill notionals; funding is
charged at every settlement strictly between bar e's start and bar x's end, at the mark-price open of the 5m
bar that starts at the settlement (the previous perp close if that mark bar is missing).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..daytrade.data import BAR_MS, DAY_MS, Market

TIMEFRAMES = {"4h": 48, "1d": 288}        # 5m bars per timeframe bar
HOLD = 20                                  # timeframe bars held (Savin, Weller and Zvingelis 2007: 20 trading days)


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005
    slip_bps: float = 1.0

    @property
    def slip(self) -> float:
        return self.slip_bps / 10_000


@dataclass
class Flat:
    t0: int                    # ms of bar 0
    O: np.ndarray
    C: np.ndarray
    MO: np.ndarray
    f_t: np.ndarray
    f_rate: np.ndarray
    qa: dict

    @classmethod
    def from_market(cls, m: Market) -> "Flat":
        return cls(m.day0 * DAY_MS, m.O.reshape(-1), m.C.reshape(-1), m.MO.reshape(-1), m.f_t, m.f_rate, m.qa)

    def bar_index(self, ms: int) -> int:
        return int((ms - self.t0) // BAR_MS)

    def tf_closes(self, n: int) -> np.ndarray:
        """Close of every complete timeframe bar: the close of its last 5m bar."""
        k = self.C.size // n
        return self.C[: k * n].reshape(k, n)[:, -1].copy()


def funding(f: Flat, e: int, x: int, pe: float, s: int, stats: dict | None = None) -> tuple[float, np.ndarray, np.ndarray]:
    """Total funding cost (positive = paid) and, per settlement, its 5m bar index and the running cost."""
    t_e, t_x = f.t0 + e * BAR_MS, f.t0 + (x + 1) * BAR_MS
    i0, i1 = np.searchsorted(f.f_t, t_e, side="right"), np.searchsorted(f.f_t, t_x, side="left")
    if i1 <= i0:
        return 0.0, np.empty(0, dtype=np.int64), np.empty(0)
    k = ((f.f_t[i0:i1] - f.t0) // BAR_MS).astype(np.int64)
    mark = f.MO[k].copy()
    bad = ~np.isfinite(mark)
    if bad.any():
        if stats is not None:
            stats["mark_fallback"] = stats.get("mark_fallback", 0) + int(bad.sum())
        prev = f.C[np.maximum(k[bad] - 1, 0)]
        mark[bad] = np.where(np.isfinite(prev), prev, pe)
    step = s * f.f_rate[i0:i1] * mark / pe
    cum = np.cumsum(step)
    return float(cum[-1]), k, cum


def price(f: Flat, s: int, e: int, x: int, c: Costs = Costs(), stats: dict | None = None, path: bool = False) -> dict:
    o, cx = f.O[e], f.C[x]
    pe = o * (1 + s * c.slip)
    px = cx * (1 - s * c.slip)
    ratio = px / pe
    fund, ks, cum = funding(f, e, x, pe, s, stats)
    out = {"net": s * (ratio - 1) - c.fee * (1 + ratio) - fund, "gross": s * (cx / o - 1), "fund": fund}
    out["cost"] = out["gross"] - out["net"] - fund
    if path:
        closes = f.C[e:x + 1].copy()
        if not np.isfinite(closes[0]):
            closes[0] = o
        for j in range(1, closes.size):
            if not np.isfinite(closes[j]):
                closes[j] = closes[j - 1]
        r = closes * (1 - s * c.slip) / pe
        val = s * (r - 1) - c.fee * (1 + r)
        f_acc = np.zeros(closes.size)
        for k, v in zip(ks, cum):                       # settled at bar k's start: counts from bar k on
            f_acc[k - e:] = v
        val = val - f_acc
        val[-1] = out["net"]
        out["path"] = val
    return out


def direction_twin(f: Flat, e: int, x: int, c: Costs = Costs()) -> float:
    """Random direction, same entry and exit: the mean of the long and the short version."""
    return 0.5 * (price(f, 1, e, x, c)["net"] + price(f, -1, e, x, c)["net"])


def timing_twin(f: Flat, n: int, period_bars: tuple[int, int], c: Costs = Costs()) -> dict[int, float]:
    """Same direction and hold, entered at a random timeframe bar of the same period: the mean net over every
    timeframe bar start b in the period whose exit (close of bar b + HOLD - 1) is inside the period.
    period_bars = (first, last) 5m bar of the period. Returns {+1: long mean, -1: short mean}."""
    lo, hi = period_bars
    starts = np.arange(-(-lo // n) * n, hi + 1, n)
    starts = starts[starts + HOLD * n - 1 <= hi]
    out = {}
    for s in (1, -1):
        v = [price(f, s, int(b), int(b + HOLD * n - 1), c)["net"] for b in starts
             if np.isfinite(f.O[b]) and np.isfinite(f.C[b + HOLD * n - 1])]
        out[s] = float(np.mean(v)) if v else np.nan
    return out


def equity(f: Flat, trades: list, c: Costs, period_bars: tuple[int, int], capital: float) -> np.ndarray:
    """Equity in USDT at every 5m close of the period: capital + realized net + the open position at the mark."""
    lo, hi = period_bars
    inc = np.zeros(hi - lo + 1)
    for s, e, x in trades:
        v = price(f, s, e, x, c, path=True)["path"] * capital
        g = e - lo
        inc[g] += v[0]
        inc[g + 1:g + v.size] += np.diff(v)
    return capital + np.cumsum(inc)


def max_drawdown(eq: np.ndarray) -> float:
    return float(np.max(np.maximum.accumulate(eq) - eq)) if eq.size else 0.0
