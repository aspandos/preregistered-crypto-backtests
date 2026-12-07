"""The paper book of [riskbrake.trading], [riskbrake.loss_limits] and [riskbrake.costs]: daily decisions at D, fills
at the open of the spot 1h bar starting D + 1 h, half the book per coin, the 10% band, sells before buys, the stop at
25% under the average fill price, the measured costs; plus HOLD, the TWIN and the statistics.

Timeline of decision j:  ... bars opened before D_j | D_j: level known, stop checked on the last close before D_j |
fill at the open of the bar starting D_j + 1 h (or the first bar of the next 23 hours). Paper only, not advice.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import DAY_MS, HOUR_MS, ms

CAP = 10_000.0
HALF = 0.5
BAND = 0.10
STOP = 0.75
STOP_DAYS = 7                     # the stop's 0 holds on the day it fires and the 6 after (the 7-day rule)
FEE = 0.0010                      # lmap.slowtrend.engine.FEE (spot, VIP0)
FLAT = 0.0012                     # slow trend's 0.12% a side, every fill before 1 Jan 2023
FLOOR = 0.0002                    # the 2 bp floor where cost() returns nothing
BOOK_FROM = ms("2023-01-01")
FILL_LAG_H, FILL_WINDOW_H = 1, 24
WEEKS_A_YEAR = 365.25 / 7


# ---------------------------------------------------------------------------------------------- costs
@dataclass
class Costs:
    """Per-side cost rate of a fill. parts: (coin, T) -> None (cost() returns nothing) or
    (half_spread, source, buy_curve, sell_curve), a curve (percent levels, cumulative USDT) or None."""
    parts: dict = field(default_factory=dict)
    fee: float = FEE
    mult: float = 1.0             # costs x 2, x 0
    hs_mult: float = 1.0          # the signal-time half-spread stress
    flat_all: float | None = None  # slow trend's flat 0.12% on every fill

    def rate(self, coin: int, T: int, side: int, Q: float) -> tuple[float, str]:
        """(rate, kind): kind is flat (before 2023 or flat_all), floor (no measured cost) or the spread source."""
        from ..costs.book import walk
        if self.flat_all is not None:
            return self.mult * self.flat_all, "flat"
        if T < BOOK_FROM:
            return self.mult * FLAT, "flat"
        p = self.parts.get((coin, int(T)))
        if p is None:
            return self.mult * (self.fee + FLOOR), "floor"
        hs, src, buy, sell = p
        curve = buy if side > 0 else sell
        w = walk(curve[0], curve[1], Q) if curve is not None else None
        if w is None:
            return self.mult * (self.fee + FLOOR), "floor"
        return self.mult * (self.fee + self.hs_mult * hs + w), src

    def variant(self, **kw) -> "Costs":
        return Costs(self.parts, **{"fee": self.fee, "mult": self.mult, "hs_mult": self.hs_mult,
                                    "flat_all": self.flat_all, **kw})


def cost_parts(symbols: list, times: dict, book_root=None, spread_root=None) -> dict:
    """The parts of lmap.costs.book.cost at each (coin index, fill time) of times (coin index -> iterable of ms):
    the half-spread and its source (lmap.costs.spread.half_spread) and each side's walk curve, built as
    lmap.costs.book.slippage builds it; None where neither side is measured."""
    from ..costs import book as B
    from ..costs import spread as SP
    out = {}
    for i, sym in enumerate(symbols):
        for T in sorted(set(int(t) for t in times.get(i, ()))):
            if T < BOOK_FROM:
                continue
            pt = B.point(sym, T, book_root or B.DERIVED)
            curves = [None, None]
            if pt is not None:
                med, cnt, ok = pt
                for side, s_idx in ((1, 1), (-1, 0)):
                    if not ok[s_idx]:
                        continue
                    sel = (side * B.LEVELS > 0) & (cnt >= B.MIN_SNAPSHOTS) & np.isfinite(med)
                    if sel.any():
                        p, d = np.abs(B.LEVELS[sel]), med[sel]
                        o = np.argsort(p)
                        curves[0 if side > 0 else 1] = (p[o], d[o])
            if curves[0] is None and curves[1] is None:
                out[(i, T)] = None
                continue
            hs, src = SP.half_spread(sym, T, spread_root or SP.OUT_ROOT)
            out[(i, T)] = (hs, src, curves[0], curves[1])
    return out


# ---------------------------------------------------------------------------------------------- market
@dataclass
class Market:
    """A period's decisions D (N+1,): D[N] is the last exit, whose fill is the final sale."""
    D: np.ndarray
    T: np.ndarray                 # (N+1, k) fill bar open time; -1 where no bar in the window
    P: np.ndarray                 # (N+1, k) fill price, NaN where none
    Pv: np.ndarray                # (N+1, k) P, else the last close before D + 1 h
    stop_close: np.ndarray        # (N+1, k) the last spot 1h close before D
    h_t0: int                     # hour grid of the marks
    close_ff: np.ndarray          # (n_hours, k) spot closes, carried forward
    rows: np.ndarray              # (N+1,) hour row of D + 1 h

    @property
    def N(self) -> int:
        return self.D.size - 1


def market(D: np.ndarray, h_t0: int, open_h: np.ndarray, close_h: np.ndarray) -> Market:
    D = np.asarray(D, np.int64)
    n, k = open_h.shape
    rows = ((D + FILL_LAG_H * HOUR_MS - h_t0) // HOUR_MS).astype(np.int64)
    if rows[-1] >= n or rows[0] < 1:
        raise ValueError("the period's fills are outside the loaded bars")
    close_ff = pd.DataFrame(close_h).ffill().to_numpy()
    T = np.full((D.size, k), -1, np.int64)
    P, Pv, sc = (np.full((D.size, k), np.nan) for _ in range(3))
    for w, r in enumerate(rows):
        hi = min(r + FILL_WINDOW_H, n)
        for i in range(k):
            fin = np.flatnonzero(np.isfinite(open_h[r:hi, i]))
            if fin.size:
                P[w, i] = open_h[r + fin[0], i]
                T[w, i] = h_t0 + (r + fin[0]) * HOUR_MS
            Pv[w, i] = P[w, i] if np.isfinite(P[w, i]) else close_ff[r - 1, i]
            sc[w, i] = close_ff[r - 2, i]          # bar r-2 opened at D - 1 h: its close is the last before D
    return Market(D, T, P, Pv, sc, h_t0, close_ff, rows)


# ---------------------------------------------------------------------------------------------- the book
@dataclass
class Book:
    V: np.ndarray                 # (N+1,) NAV at each fill before its trades; V[N] after the final sale
    q: np.ndarray                 # (N, k) quantities held after the trades of day j
    cash: np.ndarray              # (N,)
    Lc: np.ndarray                # (N, k) coin levels used
    fills: list                   # (j, coin, side, notional, price, rate, kind, NAV)
    stops: list                   # (j, coin, avg price, last close)
    no_fill: int
    V_pre_end: float              # NAV before the final sale
    cost_by_kind: dict
    pnl: np.ndarray               # (k,) USDT profit per coin after its costs
    turnover: float
    pnl_path: np.ndarray          # (N+1, k) cumulative coin profit at each fill before its trades; [N] at the end


def simulate(m: Market, L: np.ndarray, costs: Costs, coins=None, weight: float = HALF, band: float = BAND,
             stop: float = STOP, cash_rate: float = 0.0, cap: float = CAP) -> Book:
    """L (N,): the applied book level of each decision day (NaN: no decision, holdings kept)."""
    k = m.P.shape[1]
    coins = list(range(k)) if coins is None else list(coins)
    N = m.N
    q, A = np.zeros(k), np.full(k, np.nan)
    last_x = np.zeros(k)
    out_until = np.full(k, -1)
    cash = cap
    V = np.empty(N + 1)
    qs, cs, Lcs = np.zeros((N, k)), np.empty(N), np.full((N, k), np.nan)
    fills, stops, kinds = [], [], {}
    pnl = np.zeros(k)
    pnl_path = np.zeros((N + 1, k))
    prev_val = np.zeros(k)
    no_fill, turn = 0, 0.0
    t_prev = int(m.D[0])

    def trade(j, i, dn, p, Vw):
        nonlocal cash, turn
        side = 1 if dn > 0 else -1
        r, kind = costs.rate(i, int(m.T[j, i]), side, abs(dn))
        if dn > 0:
            dn = min(dn, cash / (1 + r))
            if dn <= 0:
                return
            r, kind = costs.rate(i, int(m.T[j, i]), side, dn)
            dn = min(dn, cash / (1 + r))
        c = r * abs(dn)
        cash -= dn + c
        if dn > 0:
            A[i] = p if not q[i] > 0 else (q[i] * A[i] + dn / p * p) / (q[i] + dn / p)
        q[i] = q[i] + dn / p
        if q[i] * p < 1e-9 * max(Vw, 1.0):
            q[i], A[i] = 0.0, np.nan
        pnl[i] -= c
        turn += abs(dn) / Vw
        kinds[kind] = kinds.get(kind, 0.0) + c / Vw
        fills.append((j, i, side, abs(dn), p, r, kind, Vw))

    for j in range(N):
        if cash_rate and j:
            cash *= 1 + cash_rate * (int(m.D[j]) - t_prev) / (365 * DAY_MS)
        t_prev = int(m.D[j])
        val = q * m.Pv[j]
        pnl += val - prev_val
        pnl_path[j] = pnl
        Vw = cash + float(val.sum())
        V[j] = Vw
        lvl = L[j]
        targets = np.full(k, np.nan)
        for i in coins:
            if q[i] > 0 and np.isfinite(A[i]) and m.stop_close[j, i] <= stop * A[i]:
                out_until[i] = j + STOP_DAYS - 1
                stops.append((j, i, float(A[i]), float(m.stop_close[j, i])))
            if j <= out_until[i]:
                Lcs[j, i] = 0.0
            elif np.isfinite(lvl):
                Lcs[j, i] = lvl
            targets[i] = weight * Lcs[j, i]
        orders = []
        for i in coins:
            x = targets[i]
            if not np.isfinite(x):
                continue
            p = m.P[j, i]
            if not np.isfinite(p):
                no_fill += 1
                continue
            held = q[i] * p
            share = held / Vw if Vw > 0 else 0.0
            if x != last_x[i] or abs(share - x) >= band or (x == 0 and q[i] > 0):
                dn = x * Vw - held
                if x == 0:
                    dn = -held
                orders.append((dn, i, p, x))
        for dn, i, p, x in sorted(orders, key=lambda o: o[0] > 0):        # sells first
            if dn != 0:
                trade(j, i, dn, p, Vw)
            last_x[i] = x
        qs[j], cs[j] = q, cash
        prev_val = q * m.Pv[j]
    if cash_rate:
        cash *= 1 + cash_rate * (int(m.D[N]) - t_prev) / (365 * DAY_MS)
    px = np.where(np.isfinite(m.P[N]), m.P[N], m.Pv[N])
    val = q * px
    pnl += val - prev_val
    V_pre = cash + float(val.sum())
    for i in coins:
        if q[i] > 0:
            r, kind = costs.rate(i, int(m.T[N, i]) if m.T[N, i] > 0 else int(m.D[N]) + HOUR_MS, -1, val[i])
            c = r * val[i]
            cash += val[i] - c
            pnl[i] -= c
            turn += val[i] / V_pre
            kinds[kind] = kinds.get(kind, 0.0) + c / V_pre
            q[i] = 0.0
    V[N] = cash
    pnl_path[N] = pnl
    return Book(V, qs, cs, Lcs, fills, stops, no_fill, V_pre, kinds, pnl, turn, pnl_path)


def hold(m: Market, w: list, costs: Costs, cap: float = CAP) -> Book:
    """HOLD: bought at the first fill with the same costs (a buy never borrows), never rebalanced, sold at the end."""
    L = np.full(m.N, np.nan)
    L[0] = 1.0
    k = m.P.shape[1]
    coins = [i for i in range(k) if w[i] > 0]
    # a hold buys w_i x NAV of coin i once; with equal weights this is the book at level 1 on its first day only
    if len(set(w[i] for i in coins)) != 1:
        raise ValueError("hold weights must be equal over the coins held")
    return simulate(m, L, costs, coins=coins, weight=w[coins[0]], band=9.0, stop=0.0, cap=cap)


# ---------------------------------------------------------------------------------------------- marks, weeks
def marks(m: Market, b: Book) -> tuple[np.ndarray, np.ndarray]:
    """NAV at each fill (before trading), at every spot 1h close in between, and before the final sale."""
    N = m.N
    r0, r1 = int(m.rows[0]), int(m.rows[-1])
    rows = np.arange(r0, r1)
    wk = np.searchsorted(m.rows[:N], rows, side="right") - 1
    hv = b.cash[wk] + np.einsum("ij,ij->i", b.q[wk], np.nan_to_num(m.close_ff[rows]))
    ht = m.h_t0 + (rows + 1) * HOUR_MS
    ft = m.D + FILL_LAG_H * HOUR_MS
    fv = np.append(b.V[:N], b.V_pre_end)
    t = np.concatenate([ft, ht])
    v = np.concatenate([fv, hv])
    o = np.argsort(t, kind="stable")
    return t[o], v[o]


def weekly(m: Market, b: Book) -> np.ndarray:
    """R(k) over Monday fills: the period's decisions start on a Monday and the final sale is on a Monday."""
    idx = np.arange(0, m.N + 1, 7)
    if idx[-1] != m.N:
        raise ValueError("a period must run whole weeks")
    return b.V[idx[1:]] / b.V[idx[:-1]] - 1


# ---------------------------------------------------------------------------------------------- twin
def shifts(N: int, draws: int = 1000, seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).integers(1, N, size=draws)


def twin(m: Market, L: np.ndarray, costs: Costs, draws: int = 1000, seed: int = 0, **kw) -> list:
    """TWIN: the applied level series shifted in a circle by a random whole number of days in 1 .. N-1, traded by
    the same rules (stop, band, its own costs)."""
    return [simulate(m, np.roll(L, int(s)), costs, **kw) for s in shifts(len(L), draws, seed)]


# ---------------------------------------------------------------------------------------------- statistics
def max_drawdown(t: np.ndarray, v: np.ndarray) -> dict:
    peak = np.maximum.accumulate(v)
    dd = 1 - v / peak
    i = int(dd.argmax())
    p = int(np.flatnonzero(v[: i + 1] == peak[i])[0]) if i else 0
    rec = np.flatnonzero(v[i:] >= peak[i])
    f = lambda x: pd.Timestamp(int(x), unit="ms", tz="UTC").strftime("%Y-%m-%d")
    return {"max_drawdown": float(dd[i]), "peak": f(t[p]), "trough": f(t[i]),
            "recovered": f(t[i + rec[0]]) if rec.size else None,
            "days_to_recover": float((t[i + rec[0]] - t[p]) / DAY_MS) if rec.size else None}


def stats(m: Market, b: Book, R: np.ndarray) -> dict:
    t, v = marks(m, b)
    f0, f1 = int(m.D[0]) + HOUR_MS, int(m.D[-1]) + HOUR_MS
    days = (f1 - f0) / DAY_MS
    years = days / 365.25
    tot = b.V[-1] / b.V[0]
    cagr = tot ** (1 / years) - 1 if tot > 0 else -1.0
    sd = float(R.std(ddof=1)) if R.size > 1 else float("nan")
    dd = max_drawdown(t, v)
    ser = pd.Series(v, index=pd.to_datetime(t, unit="ms", utc=True))
    per_year, prev = {}, float(b.V[0])
    for y, g in ser.groupby(ser.index.year):
        g = g.to_numpy()
        a = np.append(prev, g)
        per_year[str(y)] = {"return": float(g[-1] / prev - 1), "max_drawdown": float((1 - a / np.maximum.accumulate(a)).max())}
        prev = float(g[-1])
    mo = ser.resample("ME").last().dropna()
    mret = mo / mo.shift(1).fillna(float(b.V[0])) - 1
    lr = np.log1p(R)
    srt = np.sort(lr)
    tot_lr = float(lr.sum())
    kinds = {k: 100 * c / years for k, c in b.cost_by_kind.items()}
    Lc = b.Lc
    nfill = len(b.fills)
    by_coin = np.bincount([f[1] for f in b.fills], minlength=Lc.shape[1]) if nfill else np.zeros(Lc.shape[1], int)
    x_post = b.q * m.Pv[:-1] / np.maximum(b.cash + (b.q * m.Pv[:-1]).sum(axis=1), 1e-12)[:, None]
    return {"weeks": int(R.size), "days": days, "years": years,
            "start_fill": pd.Timestamp(f0, unit="ms", tz="UTC").isoformat(),
            "end_fill": pd.Timestamp(f1, unit="ms", tz="UTC").isoformat(),
            "nav_end": float(b.V[-1]), "profit_usdt": float(b.V[-1] - b.V[0]), "total_return": float(tot - 1),
            "cagr": float(cagr), "vol_ann": sd * math.sqrt(WEEKS_A_YEAR),
            "sharpe": float(R.mean() / sd * math.sqrt(WEEKS_A_YEAR)) if sd and np.isfinite(sd) else None,
            **dd, "calmar": float(cagr / dd["max_drawdown"]) if dd["max_drawdown"] > 0 else None,
            "worst_week": float(R.min()), "worst_month": {"month": mret.idxmin().strftime("%Y-%m"), "return": float(mret.min())},
            "per_year": per_year, "fills": nfill, "fills_per_year": nfill / years,
            "fills_by_coin": by_coin.tolist(), "top_coin_fill_share": float(by_coin.max() / nfill) if nfill else None,
            "turnover_per_year": b.turnover / years, "cost_pct_per_year": sum(kinds.values()),
            "cost_pct_per_year_by_kind": kinds, "mean_exposure": float(x_post.sum(axis=1).mean()),
            "no_fill_coin_days": b.no_fill, "stops": len(b.stops),
            "best5_week_share": float(srt[-5:].sum() / tot_lr) if tot_lr else None,
            "worst5_week_share": float(srt[:5].sum() / tot_lr) if tot_lr else None,
            "pnl_by_coin": b.pnl.tolist()}


def episodes(L: np.ndarray, b: Book, ba: Book) -> list:
    """Brake episodes: runs of days with L < 1, from the cutting fill to the restoring fill (or the final sale).
    Value = ln(NAV end / NAV start) of the version minus the same of ALWAYS_IN."""
    N = len(L)
    out, j = [], 0
    while j < N:
        if np.isfinite(L[j]) and L[j] < 1:
            a = j
            while j < N and not (np.isfinite(L[j]) and L[j] >= 1):
                j += 1
            e = j                                    # restoring fill, or N = the final sale
            v = math.log(b.V[e] / b.V[a]) - math.log(ba.V[e] / ba.V[a])
            usd = (b.pnl_path[e] - b.pnl_path[a]) - (ba.pnl_path[e] - ba.pnl_path[a])
            out.append({"start": a, "end": e, "days": e - a, "min_level": float(np.nanmin(L[a:e])), "value": v,
                        "usdt_by_coin": usd.tolist()})
        else:
            j += 1
    return out
