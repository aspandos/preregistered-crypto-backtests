"""Carry book accounting and the on/off rule of variant (b) (no network)."""
import json

import pytest

from lmap.carry.book import Book, Costs

FREE = Costs(spot_fee=0.0, perp_fee=0.0, slip=0.0)
VIP0 = Costs(spot_fee=0.001, perp_fee=0.0005, slip=0.0)


def opened(L=2.0, px=50_000.0, c=FREE):
    b = Book.new(L, 10_000.0)
    b.open(px, px, c)
    return b


def test_free_round_trip_and_hedge_are_neutral():
    b = opened()
    assert b.nav(50_000, 50_000, FREE) == pytest.approx(10_000)
    for px in (30_000, 50_000, 61_000):          # price moves cancel between the legs
        assert b.nav(px, px, FREE) == pytest.approx(10_000)
    assert b.cash == pytest.approx(0.25 * b.qs * 50_000)   # reserve = 25% of spot notional
    assert b.wallet == pytest.approx(b.qp * 50_000 / 2)


def test_entry_and_exit_costs_inside_nav():
    b = opened(c=VIP0)
    n = b.qs * 50_000
    # in and out: spot 0.1% twice (approx), perp 0.05% twice
    assert 10_000 - b.nav(50_000, 50_000, VIP0) == pytest.approx(n * (0.002 + 0.001), rel=0.01)


def test_funding_paid_to_short():
    b = opened()
    pay = b.fund(0.0001, 50_000)
    assert pay == pytest.approx(b.qp * 5.0)
    assert b.nav(50_000, 50_000, FREE) == pytest.approx(10_000 + pay)
    assert b.fund(-0.0001, 50_000) == pytest.approx(-pay)


def test_liquidation_price_2x():
    b = opened()
    assert b.liq_price() == pytest.approx(50_000 * 1.5 / 1.004)
    assert b.lev(50_000) == pytest.approx(2.0)


def test_topup_from_reserve_restores_leverage():
    b = opened()
    px = 50_000 * 1.13                 # lev = 1.13 / (1.5 - 1.13) = 3.05 >= L + 1
    assert b.lev(px) >= 3
    nav0 = b.nav(px, px, FREE)
    assert b.rebalance(px, px, px, px, px, FREE) == "topup"
    assert b.lev(px) == pytest.approx(2.0)
    assert b.nav(px, px, FREE) == pytest.approx(nav0)     # a transfer, not a trade
    assert b.n_topups == 1 and b.n_resizes == 0


def test_resize_when_reserve_too_small():
    b = opened(c=VIP0)
    px = 50_000 * 1.40
    nav0 = b.nav(px, px, VIP0)
    assert b.rebalance(px, px, px, px, px, VIP0) == "resize"
    assert b.lev(px) == pytest.approx(2.0, rel=1e-6)
    assert b.qs == pytest.approx(b.qp)
    assert b.cash > 0                                     # the reserve was refilled
    # shrinking both legs pays exactly the exit costs NAV already counts, so NAV doesn't move
    assert b.nav(px, px, VIP0) == pytest.approx(nav0, rel=1e-9)
    assert b.fees > 0 and b.n_resizes == 1


def test_liquidation_then_reopen():
    b = opened()
    assert not b.check_liq(b.liq_price() * 0.999)
    assert b.check_liq(b.liq_price() * 1.001)
    assert b.qp == 0 and b.n_liqs == 1 and b.qs > 0
    px = 50_000 * 1.6
    assert b.rebalance(px, px, px, px, px, FREE) == "resize"
    assert b.qp == pytest.approx(b.qs) and b.lev(px) == pytest.approx(2.0)


def test_close_is_flat_and_matches_nav():
    b = opened(c=VIP0)
    b.fund(0.0003, 52_000)
    nav = b.nav(51_000, 51_010, VIP0)
    b.close(51_000, 51_010, VIP0)
    assert not b.on and b.cash == pytest.approx(nav)


def test_book_roundtrips_through_dict():
    b = opened()
    b.fund(0.0001, 50_000)
    c = Book.from_dict(json.loads(json.dumps(b.to_dict())))
    assert c.nav(50_000, 50_000, FREE) == pytest.approx(b.nav(50_000, 50_000, FREE))


def test_b_rule_matches_backtest_policy():
    import numpy as np
    from lmap.carry import b_next_state
    from lmap.carry.backtest import on_off_policy
    from lmap.carry.data import Market
    rng = np.random.default_rng(0)
    rates = rng.normal(0.00005, 0.0002, 600)
    m = Market(np.arange(3, dtype=np.int64), *[np.zeros(3)] * 5, np.arange(600, dtype=np.int64), rates,
               np.array(["v"] * 600), {})
    for theta, n in ((0.0, 1), (0.00004, 3), (0.0001, 9)):
        pol = on_off_policy(m, theta, n, 21)
        pol(None)
        on = False
        for k in range(600):
            on = b_next_state(on, list(rates[:k + 1]), theta, n, 21)
            assert pol(k) == on
