"""One carry book: long spot Q BTC + short Q BTC of the USDⓈ-M perp (isolated margin) + a USDT reserve.

Shared by the live tracker and the historical backtest, so both use the same accounting. The rules are
fixed in carry/preregistration.toml [carry.margin] and [carry.rebalance]:
  * equity of the short = wallet + Q_perp * (avg_entry - mark); funding goes into the wallet;
  * liquidated when the mark reaches (wallet + Q * avg) / (Q * (1 + mmr)); the remaining margin is lost;
  * at each funding time: lev >= L + 1 -> top up from the reserve to lev = L; if the reserve can't, resize the
    whole book to target weights; after a liquidation, resize (re-open the short); price falls -> no action.
Prices passed in are the prices a fill would get (ask for buys, bid for sells; historical callers pass the
5m close). `slip` is an extra adverse fraction per leg per trade (historical 1 bp, live 0).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field


@dataclass
class Costs:
    spot_fee: float = 0.0010
    perp_fee: float = 0.0005
    slip: float = 0.0

    @classmethod
    def from_prereg(cls, pre: dict, live: bool) -> "Costs":
        f = pre["fees"]
        return cls(spot_fee=f["spot_taker"], perp_fee=f["perp_taker"],
                   slip=0.0 if live else f["hist_slippage_bps"] / 1e4)


@dataclass
class Book:
    L: float
    capital: float
    reserve_frac: float = 0.25
    mmr: float = 0.004
    qs: float = 0.0          # spot BTC held
    qp: float = 0.0          # perp short size, BTC (positive number)
    avg: float = 0.0         # average entry price of the short
    wallet: float = 0.0      # isolated margin wallet of the short, USDT (fees, funding, top-ups go here)
    cash: float = 0.0        # USDT outside the short: the top-up reserve (and everything when flat)
    # running totals for the report
    fees: float = 0.0
    funding: float = 0.0
    n_funding: int = 0
    n_topups: int = 0
    topup_usdt: float = 0.0
    n_resizes: int = 0
    n_liqs: int = 0
    liq_lost: float = 0.0
    n_trades: int = 0
    events: list = field(default_factory=list)

    @classmethod
    def new(cls, L: float, capital: float, reserve_frac: float = 0.25, mmr: float = 0.004) -> "Book":
        """A flat book holding its capital in USDT."""
        return cls(L=L, capital=capital, reserve_frac=reserve_frac, mmr=mmr, cash=capital)

    # ---- valuation -------------------------------------------------------------------------------
    def equity(self, mark: float) -> float:
        return self.wallet + self.qp * (self.avg - mark)

    def lev(self, mark: float) -> float:
        e = self.equity(mark)
        if self.qp == 0:
            return 0.0
        return math.inf if e <= 0 else self.qp * mark / e

    def liq_price(self) -> float:
        if self.qp <= 0:
            return math.inf
        return (self.wallet + self.qp * self.avg) / (self.qp * (1 + self.mmr))

    def liq_distance(self, mark: float) -> float:
        """How far the mark can rise before liquidation, as a fraction of the mark (inf if no short)."""
        return self.liq_price() / mark - 1

    def nav(self, spot_bid: float, perp_ask: float, c: Costs) -> float:
        """Value if both legs were closed now: spot sold at the bid, short bought back at the ask, fees paid."""
        s_px = spot_bid * (1 - c.slip)
        p_px = perp_ask * (1 + c.slip)
        return (self.qs * s_px * (1 - c.spot_fee) + self.wallet + self.qp * (self.avg - p_px)
                - self.qp * p_px * c.perp_fee + self.cash)

    @property
    def on(self) -> bool:
        return self.qs > 0 or self.qp > 0

    # ---- trades ----------------------------------------------------------------------------------
    def _event(self, t, kind: str, **kw) -> None:
        self.events.append({"t": t, "L": self.L, "event": kind, **kw})

    def open(self, spot_ask: float, perp_bid: float, c: Costs, t=None) -> None:
        """From flat: spend U on spot, short what spot received, post margin for lev L (plus the perp fee),
        keep reserve_frac * U as the reserve. U solves U + margin + fee + reserve = cash."""
        assert not self.on, "open() needs a flat book"
        s_px = spot_ask * (1 + c.slip)
        p_px = perp_bid * (1 - c.slip)
        k = (1 - c.spot_fee) * (p_px / s_px) * (1 / self.L + c.perp_fee)
        u = self.cash / (1 + self.reserve_frac + k)
        q = u / s_px * (1 - c.spot_fee)
        margin = q * p_px / self.L
        pfee = q * p_px * c.perp_fee
        self.qs, self.qp, self.avg = q, q, p_px
        self.wallet = margin            # margin + fee posted, fee charged at once
        self.cash -= u + margin + pfee
        self.fees += u * c.spot_fee + pfee
        self.n_trades += 2
        self._event(t, "open", q=q, spot_px=s_px, perp_px=p_px, reserve=self.cash)

    def close(self, spot_bid: float, perp_ask: float, c: Costs, t=None) -> None:
        """Sell all spot, buy back the whole short, move the wallet to cash. The book is flat after."""
        s_px = spot_bid * (1 - c.slip)
        p_px = perp_ask * (1 + c.slip)
        proceeds = self.qs * s_px * (1 - c.spot_fee)
        pfee = self.qp * p_px * c.perp_fee
        self.fees += self.qs * s_px * c.spot_fee + pfee
        self.cash += proceeds + self.wallet + self.qp * (self.avg - p_px) - pfee
        self.n_trades += (self.qs > 0) + (self.qp > 0)
        self._event(t, "close", spot_px=s_px, perp_px=p_px, cash=self.cash)
        self.qs = self.qp = self.avg = self.wallet = 0.0

    def fund(self, rate: float, mark: float) -> float:
        """Funding at a settlement: the short receives Q * mark * rate (pays when rate < 0)."""
        pay = self.qp * mark * rate
        self.wallet += pay
        self.funding += pay
        if self.qp > 0:
            self.n_funding += 1
        return pay

    def shortfall(self, mark: float) -> float:
        """USDT missing below maintenance margin at this mark (0 if the short is safe)."""
        return max(0.0, self.mmr * self.qp * mark - self.equity(mark))

    def check_liq(self, mark_high: float, t=None, extra_needed: float | None = None) -> bool:
        """Liquidate the short if the mark reached the liquidation price. The margin left is lost."""
        if self.qp <= 0 or mark_high < self.liq_price():
            return False
        p = self.liq_price()
        lost = self.equity(p)
        self.liq_lost += lost
        self.n_liqs += 1
        self._event(t, "liquidation", liq_px=p, lost=lost, extra_margin_needed=extra_needed)
        self.qp = self.avg = self.wallet = 0.0
        return True

    def _resize(self, mark: float, spot_bid: float, spot_ask: float, perp_bid: float, perp_ask: float,
                c: Costs, t, why: str) -> None:
        """Trade both legs to target weights: spot = short = Q*, short equity = Q* mark / L, rest = reserve."""
        v = self.nav(spot_bid, perp_ask, c)
        q_t = max(0.0, v / (mark * (1 + 1 / self.L + self.reserve_frac)))
        ds, dp = q_t - self.qs, q_t - self.qp
        if ds < 0:  # sell spot
            px = spot_bid * (1 - c.slip)
            self.cash += -ds * px * (1 - c.spot_fee)
            self.fees += -ds * px * c.spot_fee
        elif ds > 0:  # buy spot: spend X to receive ds after the fee
            px = spot_ask * (1 + c.slip)
            x = ds * px / (1 - c.spot_fee)
            self.cash -= x
            self.fees += x * c.spot_fee
        if dp < 0:  # buy back part of the short: realize its PnL into the wallet
            px = perp_ask * (1 + c.slip)
            fee = -dp * px * c.perp_fee
            self.wallet += -dp * (self.avg - px) - fee
            self.fees += fee
        elif dp > 0:  # sell more perp
            px = perp_bid * (1 - c.slip)
            fee = dp * px * c.perp_fee
            self.avg = (self.qp * self.avg + dp * px) / (self.qp + dp)
            self.wallet -= fee
            self.fees += fee
        self.qs, self.qp = q_t, q_t
        if self.qp == 0:
            self.avg = 0.0
        self.n_trades += (ds != 0) + (dp != 0)
        need = self.qp * mark / self.L - self.equity(mark)
        if need > 0:
            tr = min(need, max(self.cash, 0.0))
            self.wallet += tr
            self.cash -= tr
        self.n_resizes += 1
        self._event(t, "resize", why=why, q=q_t, ds=ds, dp=dp, reserve=self.cash)

    def rebalance(self, mark: float, spot_bid: float, spot_ask: float, perp_bid: float, perp_ask: float,
                  c: Costs, t=None, allow_topup: bool = True) -> str:
        """The pre-registered check at a funding time. Returns what it did: '', 'topup', 'resize'.
        allow_topup=False is the report's 'no top-ups' risk case: only re-open after a liquidation."""
        if not self.on:
            return ""
        if self.qp == 0 and self.qs > 0:  # after a liquidation: re-open the short
            self._resize(mark, spot_bid, spot_ask, perp_bid, perp_ask, c, t, "after liquidation")
            return "resize"
        if not allow_topup or self.lev(mark) < self.L + 1:
            return ""
        need = self.qp * mark / self.L - self.equity(mark)
        tr = min(need, max(self.cash, 0.0))
        if tr > 0:
            self.wallet += tr
            self.cash -= tr
            self.n_topups += 1
            self.topup_usdt += tr
            self._event(t, "topup", usdt=tr, reserve_left=self.cash)
        if self.lev(mark) > self.L * (1 + 1e-9):
            self._resize(mark, spot_bid, spot_ask, perp_bid, perp_ask, c, t, "reserve too small")
            return "resize"
        return "topup"

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("events")
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Book":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__ and k != "events"})
