"""Carry backtest engine on synthetic markets (no downloaded data)."""
import numpy as np
import pytest

from lmap.carry import load_carry_prereg
from lmap.carry.backtest import on_off_policy, simulate, summarize
from lmap.carry.book import Costs
from lmap.carry.data import Market

BAR, H8, DAY = 300_000, 28_800_000, 86_400_000
T0 = 1_700_000_000_000 // DAY * DAY
FREE = Costs(0.0, 0.0, 0.0)


def market(days=30, price=None, rates=None):
    t = np.arange(T0, T0 + days * DAY, BAR, dtype=np.int64)
    px = np.full(len(t), 50_000.0) if price is None else price(t)
    f_t = np.arange(T0 + H8, t[-1], H8, dtype=np.int64)
    f_rate = np.full(len(f_t), 0.0001) if rates is None else rates(len(f_t))
    return Market(t, px, px.copy(), px.copy(), px.copy(), px.copy(), f_t, f_rate,
                  np.array(["vision"] * len(f_t)), {})


@pytest.fixture(scope="module")
def pre():
    return load_carry_prereg()


def test_funding_accrues_on_flat_price(pre):
    m = market()
    r = simulate(m, 2.0, pre, int(m.t[0]), int(m.t[-1]), costs=FREE)
    q = r.book.qp
    assert r.book.n_funding == len(m.f_t)
    assert r.nav[-1] == pytest.approx(10_000 + q * 50_000 * 0.0001 * len(m.f_t))
    s = summarize(r, 10_000)
    assert s["liquidations"] == 0 and s["max_drawdown"] == pytest.approx(0, abs=1e-12)


def test_costs_counted_once_each_way(pre):
    m = market(rates=lambda n: np.zeros(n))
    r = simulate(m, 2.0, pre, int(m.t[0]), int(m.t[-1]))
    n = r.book.qs * 50_000
    loss = 10_000 - r.nav[-1]
    fees, slip = 2 * (0.0010 + 0.0005), 4 * 0.0001
    assert loss == pytest.approx(n * (fees + slip), rel=0.02)


def test_gradual_rally_tops_up_without_liquidation(pre):
    m = market(days=60, price=lambda t: 50_000 * (1 + 0.6 * (t - T0) / (60 * DAY)))
    r = simulate(m, 2.0, pre, int(m.t[0]), int(m.t[-1]), costs=FREE)
    assert r.book.n_liqs == 0 and r.book.n_topups >= 1
    assert r.nav[-1] > 10_000          # hedged: the rally doesn't cost, funding still comes in


def test_spike_between_checks_liquidates_and_reports_extra_margin(pre):
    def px(t):
        p = np.full(len(t), 50_000.0)
        spike = (t >= T0 + 3 * DAY + 3_600_000) & (t < T0 + 3 * DAY + 3_900_000)   # one 5m bar, between checks
        p[spike] = 50_000 * 1.45
        return p
    m = market(price=px)
    r3 = simulate(m, 3.0, pre, int(m.t[0]), int(m.t[-1]), costs=FREE)
    r1 = simulate(m, 1.0, pre, int(m.t[0]), int(m.t[-1]), costs=FREE)
    assert r3.book.n_liqs == 1 and r1.book.n_liqs == 0
    ev = [e for e in r3.book.events if e["event"] == "liquidation"][0]
    assert ev["extra_margin_needed"] > 0
    assert r3.book.n_resizes == 1                     # the next check re-opened the short


def test_on_off_exits_after_n_negatives_and_reenters(pre):
    def rates(n):
        r = np.full(n, 0.0003)
        r[30:40] = -0.0001
        return r
    m = market(rates=rates)
    pol = on_off_policy(m, theta=0.0001, n_neg=3, window=21)
    seen = [pol(None)] + [pol(k) for k in range(len(m.f_t))]
    assert seen[21] is True                          # first full window of 21 rates (index 20)
    assert seen[1 + 32] is False                     # third negative in a row: off
    assert any(seen[1 + 41:])                        # back on once the trailing mean clears theta


def test_slice_until_drops_later_data():
    m = market()
    cut = int(m.t[100])
    s = m.slice_until(cut)
    assert s.t[-1] == cut and (s.f_t <= cut).all()
