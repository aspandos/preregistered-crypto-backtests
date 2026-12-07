"""A multi-coin spot-hedged carry book (fundcarry/preregistration.toml [common]).

One USDT pool plus, per coin, spot qty qs, an isolated short of qp (the same coin units, so 1:1), its average entry
and its isolated wallet. The single-coin accounting is the carry study's (lmap.carry.book): funding goes into the
coin's wallet at qp x price x rate, the short is liquidated at (wallet + qp avg) / (qp (1 + mmr)) and loses the margin
left, NAV is the value if everything were closed at the bar's close with exit fees and slippage.

Event order at a bar k that holds a funding settlement or a decision (time T = t[k]):
  1. each coin settling at T is paid on the position it held, at its funding price at T;
  2. every held short is tested against the bar's high;
  3. a decision trades every coin to its weight at the bar's fill prices; otherwise each coin that settled at T runs
     the carry check (top up from the pool at lev >= L + 1, resize every coin if the pool can't, re-open after a
     liquidation).
Between events positions don't change, so NAV and the liquidation test are vectorized over the bars.

Decisions: weight_fn(T) returns {coin index: weight}. It is called with T only; it reads funding settled before T
(lmap.fundcarry.a.weights_*), never prices or later rates, which tests/test_fundcarry.py checks.

B1 (lmap.fundcarry.b) adds, without changing A1's path: per-coin, per-leg slippage arrays (CoinData.slip_s/slip_p;
None keeps Costs.slip and A1's exact arithmetic), decisions at Monday + dec_offset_ms (the 01:00 fill), and closes
at given prices (a delisting), which set the coin's weight to 0 until the next decision. Pos.flow counts the USDT
the pool put into a coin minus what came back, so a coin's net = its liquidation value - flow.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

import numpy as np

DAY_MS = 86_400_000
WEEK_MS = 7 * DAY_MS


@dataclass(frozen=True)
class Costs:
    spot_fee: float = 0.0010
    perp_fee: float = 0.0005
    slip: float = 0.0001          # adverse fraction per leg per trade


@dataclass
class CoinData:
    """One coin on the shared grid t. NaN before the coin's data starts."""
    name: str
    spot: np.ndarray              # spot fill price (bar close)
    perp: np.ndarray              # perp fill price (bar close)
    f_price: np.ndarray           # funding price at a settlement bar (mark open)
    high: np.ndarray              # liquidation test (mark high)
    mark: np.ndarray              # targets and leverage (mark close)
    f_t: np.ndarray               # settlement times (ms), sorted, incl. before the period
    f_rate: np.ndarray
    start_ms: int                 # carry start: never traded before it
    mmr: float = 0.004
    slip_s: np.ndarray | None = None   # B: spot slippage per grid bar (the week's movers estimate); None = Costs.slip
    slip_p: np.ndarray | None = None   # B: perp slippage per grid bar

    def trailing(self, T: int, window_ms: int = WEEK_MS) -> float:
        """Sum of the rates settled in [T - window, T): strictly before T."""
        a = int(np.searchsorted(self.f_t, T - window_ms, side="left"))
        b = int(np.searchsorted(self.f_t, T, side="left"))
        return float(self.f_rate[a:b].sum())

    def eligible(self, T: int, window_ms: int = WEEK_MS) -> bool:
        return bool(self.f_t.size) and int(self.f_t[0]) <= T - window_ms and self.start_ms <= T


@dataclass
class Pos:
    qs: float = 0.0
    qp: float = 0.0
    avg: float = 0.0
    wallet: float = 0.0
    funding: float = 0.0
    fees: float = 0.0
    slip_cost: float = 0.0
    traded: float = 0.0
    n_topups: int = 0
    topup_usdt: float = 0.0
    n_liqs: int = 0
    liq_lost: float = 0.0
    n_payments: int = 0
    flow: float = 0.0             # USDT from the pool into this coin (spot buys, margin) minus what came back

    @property
    def on(self) -> bool:
        return self.qs > 0 or self.qp > 0 or self.wallet != 0


@dataclass
class Run:
    t: np.ndarray
    nav: np.ndarray
    pos: list
    decisions: list               # per decision: {"k", "t", "w", "F", "nav", "lam"}
    events: list = field(default_factory=list)
    pool: float = 0.0
    n_resizes: int = 0
    n_scaled: int = 0


class Book:
    def __init__(self, coins: list[CoinData], L: float, capital: float, rf: float, c: Costs):
        self.coins, self.L, self.capital, self.rf, self.c = coins, float(L), float(capital), float(rf), c
        self.pool = float(capital)
        self.pos = [Pos() for _ in coins]
        self.w = {}
        self.events: list = []
        self.n_resizes = 0
        self.n_scaled = 0

    # ---- valuation ----------------------------------------------------------------------------
    def equity(self, i: int, mark: float) -> float:
        p = self.pos[i]
        return p.wallet + p.qp * (p.avg - mark)

    def liq_price(self, i: int) -> float:
        p = self.pos[i]
        if p.qp <= 0:
            return math.inf
        return (p.wallet + p.qp * p.avg) / (p.qp * (1 + self.coins[i].mmr))

    def navs(self, a: int, b: int) -> np.ndarray:
        c = self.c
        sk, pk, pfk = (1 - c.slip) * (1 - c.spot_fee), 1 + c.slip, (1 + c.slip) * c.perp_fee
        out = np.full(b - a, self.pool)
        for i, p in enumerate(self.pos):
            if not p.on:
                continue
            out += self.value(i, a, b, sk, pk, pfk)
        return out

    def value(self, i: int, a: int, b: int, sk=None, pk=None, pfk=None) -> np.ndarray:
        """Coin i's liquidation value over bars [a, b): spot sold and the short bought back at the close with exit
        fees and slippage, plus its wallet."""
        p, d, c = self.pos[i], self.coins[i], self.c
        if d.slip_s is None:
            if sk is None:
                sk, pk, pfk = (1 - c.slip) * (1 - c.spot_fee), 1 + c.slip, (1 + c.slip) * c.perp_fee
            return p.qs * d.spot[a:b] * sk + p.wallet + p.qp * (p.avg - d.perp[a:b] * pk) - p.qp * d.perp[a:b] * pfk
        ss, sp = d.slip_s[a:b], d.slip_p[a:b]
        return (p.qs * d.spot[a:b] * ((1 - ss) * (1 - c.spot_fee)) + p.wallet
                + p.qp * (p.avg - d.perp[a:b] * (1 + sp)) - p.qp * d.perp[a:b] * ((1 + sp) * c.perp_fee))

    def slips(self, i: int, k: int) -> tuple[float, float]:
        d = self.coins[i]
        if d.slip_s is None:
            return self.c.slip, self.c.slip
        return float(d.slip_s[k]), float(d.slip_p[k])

    def nav_at(self, k: int) -> float:
        return float(self.navs(k, k + 1)[0])

    @property
    def flat(self) -> bool:
        return not any(p.on for p in self.pos)

    # ---- trades -------------------------------------------------------------------------------
    def _trade(self, i: int, k: int, q_s: float, q_p: float, s_px: float | None = None,
               p_px: float | None = None) -> None:
        """Trade coin i's spot to q_s and its short to q_p at bar k's fill prices (or at s_px / p_px if given)."""
        p, d, c = self.pos[i], self.coins[i], self.c
        s = float(d.spot[k]) if s_px is None else float(s_px)
        f = float(d.perp[k]) if p_px is None else float(p_px)
        ss, sp = self.slips(i, k)
        ds, dp = q_s - p.qs, q_p - p.qp
        if ds < 0:
            px = s * (1 - ss)
            self.pool += -ds * px * (1 - c.spot_fee)
            p.flow -= -ds * px * (1 - c.spot_fee)
            p.fees += -ds * px * c.spot_fee
        elif ds > 0:
            px = s * (1 + ss)
            x = ds * px / (1 - c.spot_fee)
            self.pool -= x
            p.flow += x
            p.fees += x * c.spot_fee
        if dp < 0:
            px = f * (1 + sp)
            fee = -dp * px * c.perp_fee
            p.wallet += -dp * (p.avg - px) - fee
            p.fees += fee
        elif dp > 0:
            px = f * (1 - sp)
            fee = dp * px * c.perp_fee
            p.avg = (p.qp * p.avg + dp * px) / (p.qp + dp)
            p.wallet -= fee
            p.fees += fee
        if d.slip_s is None:
            p.slip_cost += (abs(ds) * s + abs(dp) * f) * c.slip
        else:
            p.slip_cost += abs(ds) * s * ss + abs(dp) * f * sp
        p.traded += abs(ds) * s + abs(dp) * f
        p.qs, p.qp = q_s, q_p
        if p.qp == 0:
            p.avg = 0.0
            if p.qs == 0:
                self.pool += p.wallet
                p.flow -= p.wallet
                p.wallet = 0.0

    def _set_margin(self, i: int, k: int, phase: str) -> None:
        """Short equity to qp mark / L: 'out' moves the removable surplus to the pool (unrealized profit stays),
        'in' tops up from the pool."""
        p = self.pos[i]
        if p.qp <= 0:
            return
        mark = float(self.coins[i].mark[k])
        m = p.qp * mark / self.L
        e = self.equity(i, mark)
        if phase == "out" and e > m:
            rem = min(p.wallet, e) - m
            if rem > 0:
                p.wallet -= rem
                self.pool += rem
                p.flow -= rem
        elif phase == "in" and e < m:
            tr = min(m - e, max(self.pool, 0.0))
            p.wallet += tr
            self.pool -= tr
            p.flow += tr

    def _open_flat(self, k: int, w: dict) -> None:
        """From an all-USDT book: per coin, spend U of its cash share on spot so that U + margin + perp fee +
        reserve_frac x U = the share (the carry study's open, lmap.carry.book.Book.open)."""
        c, cash0 = self.c, self.pool
        for i, wi in sorted(w.items()):
            if wi <= 0:
                continue
            d, p = self.coins[i], self.pos[i]
            ss, sp = self.slips(i, k)
            s_px, p_px = float(d.spot[k]) * (1 + ss), float(d.perp[k]) * (1 - sp)
            share = cash0 * wi
            kk = (1 - c.spot_fee) * (p_px / s_px) * (1 / self.L + c.perp_fee)
            u = share / (1 + self.rf + kk)
            q = u / s_px * (1 - c.spot_fee)
            margin = q * p_px / self.L
            pfee = q * p_px * c.perp_fee
            p.qs, p.qp, p.avg, p.wallet = q, q, p_px, margin
            self.pool -= u + margin + pfee
            p.flow += u + margin + pfee
            p.fees += u * c.spot_fee + pfee
            if d.slip_s is None:
                p.slip_cost += (q * float(d.spot[k]) + q * float(d.perp[k])) * c.slip
            else:
                p.slip_cost += q * float(d.spot[k]) * ss + q * float(d.perp[k]) * sp
            p.traded += q * float(d.spot[k]) + q * float(d.perp[k])

    def rebalance_to(self, k: int, w: dict) -> float:
        """Trade every coin to its weight at bar k. Returns the growth scale used (1 unless the pool fell short)."""
        self.w = dict(w)
        if self.flat:
            if any(v > 0 for v in w.values()):
                self._open_flat(k, w)
            return 1.0
        V = self.nav_at(k)
        tgt = []
        for i, d in enumerate(self.coins):
            wi = float(w.get(i, 0.0))
            tgt.append(wi * V / (float(d.mark[k]) * (1 + 1 / self.L + self.rf)) if wi > 0 else 0.0)
        shrink = [i for i in range(len(self.coins)) if tgt[i] < self.pos[i].qs or (tgt[i] == 0 and self.pos[i].on)]
        grow = [i for i in range(len(self.coins)) if i not in shrink and (tgt[i] > self.pos[i].qs or tgt[i] > self.pos[i].qp)]
        for i in shrink:
            self._trade(i, k, tgt[i], tgt[i])
        for i in range(len(self.coins)):
            self._set_margin(i, k, "out")
        for i in shrink:
            self._set_margin(i, k, "in")
        lam = 1.0
        if grow:
            def after(l: float) -> float:
                b = copy.copy(self)            # positions and pool copied; the price arrays are shared, read only
                b.pos = [copy.copy(p) for p in self.pos]
                b._grow(grow, tgt, k, l)
                return b.pool
            if after(1.0) < 0:
                lo, hi = 0.0, 1.0
                for _ in range(50):
                    mid = (lo + hi) / 2
                    if after(mid) >= 0:
                        lo = mid
                    else:
                        hi = mid
                lam = lo
                self.n_scaled += 1
            self._grow(grow, tgt, k, lam)
        for i in range(len(self.coins)):
            self._set_margin(i, k, "in")
        return lam

    def _grow(self, grow: list, tgt: list, k: int, lam: float) -> None:
        for i in grow:
            p = self.pos[i]
            q_s = p.qs + lam * max(tgt[i] - p.qs, 0.0)
            q_p = p.qp + lam * max(tgt[i] - p.qp, 0.0)
            self._trade(i, k, q_s, q_p)
            self._set_margin(i, k, "in")

    # ---- funding, liquidation, checks ---------------------------------------------------------
    def fund(self, i: int, k: int, rate: float) -> None:
        p = self.pos[i]
        if p.qp <= 0:
            return
        pay = p.qp * float(self.coins[i].f_price[k]) * rate
        p.wallet += pay
        p.funding += pay
        p.n_payments += 1

    def liquidate(self, i: int, k: int, t_ms: int) -> None:
        p = self.pos[i]
        px = self.liq_price(i)
        lost = self.equity(i, px)
        p.liq_lost += lost
        p.n_liqs += 1
        self.events.append({"t": t_ms, "coin": self.coins[i].name, "event": "liquidation", "liq_px": px, "lost": lost})
        p.qp = p.avg = p.wallet = 0.0

    def close(self, i: int, k: int, t_ms: int, s_px: float, p_px: float, why: str) -> bool:
        """Close both legs of coin i at the given prices (B: a delisting) and keep it out until the next decision."""
        p = self.pos[i]
        if not p.on:
            return False
        self._trade(i, k, 0.0, 0.0, s_px, p_px)
        self.w = {j: v for j, v in self.w.items() if j != i}
        self.events.append({"t": t_ms, "coin": self.coins[i].name, "event": "close", "why": why,
                            "spot_px": float(s_px), "perp_px": float(p_px)})
        return True

    def check(self, i: int, k: int, t_ms: int) -> None:
        p = self.pos[i]
        if not p.on:
            return
        if p.qp == 0 and p.qs > 0:
            self.rebalance_to(k, self.w)
            self.n_resizes += 1
            self.events.append({"t": t_ms, "coin": self.coins[i].name, "event": "resize", "why": "after liquidation"})
            return
        mark = float(self.coins[i].mark[k])
        e = self.equity(i, mark)
        lev = math.inf if e <= 0 else p.qp * mark / e
        if lev < self.L + 1:
            return
        need = p.qp * mark / self.L - e
        tr = min(need, max(self.pool, 0.0))
        if tr > 0:
            p.wallet += tr
            self.pool -= tr
            p.flow += tr
            p.n_topups += 1
            p.topup_usdt += tr
        e = self.equity(i, mark)
        if e <= 0 or p.qp * mark / e > self.L * (1 + 1e-9):
            self.rebalance_to(k, self.w)
            self.n_resizes += 1
            self.events.append({"t": t_ms, "coin": self.coins[i].name, "event": "resize", "why": "pool too small"})


def mondays(t0: int, t1: int) -> list[int]:
    """Monday 00:00 UTC times in (t0, t1]. 1970-01-01 was a Thursday, so Monday 00:00 = 4 days + n weeks."""
    first = ((t0 - 4 * DAY_MS) // WEEK_MS + 1) * WEEK_MS + 4 * DAY_MS
    return list(range(int(first), int(t1) + 1, WEEK_MS))


def run(coins: list[CoinData], t: np.ndarray, start_ms: int, end_ms: int, weight_fn, L: float, capital: float,
        rf: float, c: Costs, reweight: bool = True, dec_offset_ms: int = 0, closes: dict | None = None) -> Run:
    """One book from start_ms (opened at that bar's close) to end_ms. reweight=False opens once and only runs the
    checks (the carry study's always-on variant, used by the accounting test). Decisions fall on Monday 00:00 +
    dec_offset_ms. closes = {bar k: [(coin index, spot price, perp price, why), ...]}: at bar k, after the funding and
    the liquidation test and before any decision or check, each listed coin still held is closed at those prices."""
    book = Book(coins, L, capital, rf, c)
    i0 = int(np.searchsorted(t, start_ms, "left"))
    i1 = int(np.searchsorted(t, end_ms, "right")) - 1
    nav = np.empty(i1 - i0 + 1)
    events: dict[int, dict] = {}
    for ci, d in enumerate(coins):
        fidx = np.searchsorted(t, d.f_t)
        ok = np.flatnonzero((fidx > i0) & (fidx <= i1))
        ok = ok[t[fidx[ok]] == d.f_t[ok]]
        for r in ok:
            events.setdefault(int(fidx[r]), {"dec": False, "fund": []})["fund"].append((ci, int(r)))
    if reweight:
        for T in mondays(int(t[i0]) - dec_offset_ms, int(t[i1]) - dec_offset_ms):
            T += dec_offset_ms
            k = int(np.searchsorted(t, T, "left"))
            if k <= i1 and t[k] == T:
                events.setdefault(k, {"dec": False, "fund": []})["dec"] = True
    for k, lst in (closes or {}).items():
        if i0 < k <= i1:
            events.setdefault(int(k), {"dec": False, "fund": []}).setdefault("close", []).extend(lst)
    decisions = []

    def decide(k: int) -> None:
        T = int(t[k])
        w = weight_fn(T)
        lam = book.rebalance_to(k, w)
        decisions.append({"k": k, "t": T, "w": {coins[i].name: float(v) for i, v in w.items()},
                          "nav": book.nav_at(k), "lam": lam})

    def segment(a: int, b: int) -> None:
        while a < b:
            first, who = b, []
            for i, p in enumerate(book.pos):
                if p.qp > 0:
                    hit = np.flatnonzero(coins[i].high[a:b] >= book.liq_price(i))
                    if hit.size:
                        j = a + int(hit[0])
                        if j < first:
                            first, who = j, [i]
                        elif j == first:
                            who.append(i)
            if first == b:
                nav[a - i0:b - i0] = book.navs(a, b)
                return
            if first > a:
                nav[a - i0:first - i0] = book.navs(a, first)
            for i in who:
                book.liquidate(i, first, int(t[first]))
            a = first

    decide(i0)
    nav[0] = book.nav_at(i0)
    cur = i0 + 1
    for k in sorted(events):
        segment(cur, k)
        ev = events[k]
        for ci, r in ev["fund"]:
            book.fund(ci, k, float(coins[ci].f_rate[r]))
        for i, p in enumerate(book.pos):
            if p.qp > 0 and coins[i].high[k] >= book.liq_price(i):
                book.liquidate(i, k, int(t[k]))
        for ci, s_px, p_px, why in ev.get("close", ()):
            book.close(ci, k, int(t[k]), s_px, p_px, why)
        if ev["dec"]:
            decide(k)
        else:
            for ci, _ in ev["fund"]:
                book.check(ci, k, int(t[k]))
        nav[k - i0] = book.nav_at(k)
        cur = k + 1
    segment(cur, i1 + 1)
    return Run(t[i0:i1 + 1], nav, book.pos, decisions, book.events, book.pool, book.n_resizes, book.n_scaled)
