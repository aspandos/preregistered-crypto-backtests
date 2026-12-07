"""Day-trade backtest checks on synthetic data: costs, funding, no lookahead, flat by 24:00, twin, bootstrap."""
import numpy as np
import pytest

from lmap.daytrade.data import BAR_MS, BARS, DAY_MS, Market, epoch_day
from lmap.daytrade.engine import Costs, equity, max_drawdown, price, twin
from lmap.daytrade.rules import RULES, d2_noise_area_momentum
from lmap.daytrade.score import block_bootstrap, score_rule

DAY0 = epoch_day("2024-01-01")         # a Monday


def make_market(n_days=60, seed=0, vol=0.002, flat=False, rate=0.0):
    rng = np.random.default_rng(seed)
    n = n_days * BARS
    if flat:
        c = np.full(n, 100.0)
    else:
        c = 30_000 * np.exp(np.cumsum(rng.normal(0, vol, n)))
    o = np.concatenate([[c[0]], c[:-1]])
    f_t = np.array([(DAY0 + d) * DAY_MS + h * 3_600_000 for d in range(n_days) for h in (0, 8, 16)], dtype=np.int64)
    return Market(DAY0, o.reshape(n_days, BARS).copy(), c.reshape(n_days, BARS).copy(),
                  np.ones((n_days, BARS)), c.reshape(n_days, BARS).copy(), o.reshape(n_days, BARS).copy(),
                  f_t, np.full(f_t.size, rate))


def test_flat_price_costs_are_12bp():
    m = make_market(10, flat=True)
    p = price(m, 2, 1, 0, BARS - 1, Costs())
    assert p["gross"] == 0
    assert p["net"] == pytest.approx(-0.0012, abs=2e-7)
    q = price(m, 2, -1, 10, 20, Costs())
    assert q["net"] == pytest.approx(-0.0012, abs=2e-7)
    assert price(m, 2, 1, 0, 5, Costs(fee=0, slip_bps=0))["net"] == 0


def test_funding_sign_and_strict_interval():
    m = make_market(5, flat=True, rate=0.0001)
    e, x = 7 * 12, 9 * 12 - 1                     # 07:00 .. 09:00 holds the 08:00 settlement
    long_, short = price(m, 1, 1, e, x, Costs(0, 0)), price(m, 1, -1, e, x, Costs(0, 0))
    assert long_["fund"] == pytest.approx(0.0001) and long_["net"] == pytest.approx(-0.0001)
    assert short["net"] == pytest.approx(0.0001)
    assert price(m, 1, 1, 8 * 12, 9 * 12, Costs(0, 0))["fund"] == 0      # entry exactly at 08:00
    assert price(m, 1, 1, 7 * 12, 8 * 12 - 1, Costs(0, 0))["fund"] == 0  # exit exactly at 08:00
    assert price(m, 1, 1, 0, BARS - 1, Costs(0, 0))["fund"] == pytest.approx(0.0002)  # 08:00, 16:00, not 00:00


@pytest.mark.parametrize("rule", list(RULES))
def test_flat_by_end_of_day_and_valid_bars(rule):
    m = make_market(240, seed=1)
    trades, _ = RULES[rule](m, range(40, 240))
    assert trades
    for d, s, e, x in trades:
        assert 40 <= d < 240 and s in (1, -1) and 0 <= e <= x <= BARS - 1


@pytest.mark.parametrize("rule", list(RULES))
def test_no_lookahead(rule):
    """Scramble every bar from a cut onward: decisions taken before the cut must not change."""
    m = make_market(240, seed=2)
    cut_day, cut_bar = 150, 133
    g = cut_day * BARS + cut_bar
    rng = np.random.default_rng(9)
    m2 = make_market(240, seed=2)
    for arr in (m2.O, m2.C, m2.V, m2.QV, m2.MO):
        flat = arr.reshape(-1)
        flat[g:] = flat[g:] * rng.uniform(0.5, 1.5, flat.size - g)
    a, _ = RULES[rule](m, range(40, 240))
    b, _ = RULES[rule](m2, range(40, 240))
    pre = lambda ts: [t for t in ts if t[0] * BARS + t[2] < g]                  # entered before the cut
    assert [(d, s, e) for d, s, e, x in pre(a)] == [(d, s, e) for d, s, e, x in pre(b)]
    done = lambda ts: [t for t in ts if t[0] * BARS + t[3] + 1 <= g]            # finished before the cut
    assert done(a) == done(b)


def test_d4_only_mondays_and_twin_uses_same_week():
    m = make_market(28, seed=3)
    trades, _ = RULES["D4_monday_long"](m, range(0, 28))
    assert [t[0] for t in trades] == [0, 7, 14, 21]
    c = Costs()
    manual = np.mean([price(m, dd, 1, 0, BARS - 1, c)["net"] for dd in range(8, 14)])
    assert twin(m, "D4_monday_long", 7, 0, BARS - 1, c, (0, 27)) == pytest.approx(manual)
    assert twin(m, "D4_monday_long", 21, 0, BARS - 1, c, (0, 23)) == pytest.approx(
        np.mean([price(m, dd, 1, 0, BARS - 1, c)["net"] for dd in (22, 23)]))


def test_time_exit_twin_is_minus_costs():
    m = make_market(30, seed=4)
    for e, x in ((282, 287), (0, 47), (96, 191)):
        assert twin(m, "D1", 10, e, x, Costs(), (0, 29)) * 1e4 == pytest.approx(-12.0, abs=0.3)


def test_d2_goes_long_on_a_trend_day():
    m = make_market(40, seed=5, vol=0.0005)
    d = 30
    base = m.C[d - 1, -1]
    path = base * np.exp(np.linspace(0, 0.2, BARS))             # steady rise, far beyond the noise area by 00:30
    m.C[d] = path
    m.O[d] = np.concatenate([[base], path[:-1]])
    m.QV[d] = path
    trades, _ = d2_noise_area_momentum(m, range(d, d + 1))
    assert trades and trades[0][1] == 1 and trades[0][2] == 6 and trades[-1][3] == BARS - 1


def test_equity_ends_at_realized_net():
    m = make_market(20, seed=6, rate=0.0001)
    trades = [(3, 1, 10, 200), (5, -1, 0, BARS - 1)]
    eq = equity(m, trades, Costs(), (0, 19), 10_000)
    want = sum(price(m, *t[:1], t[1], t[2], t[3], Costs())["net"] for t in trades) * 10_000
    assert eq[-1] - 10_000 == pytest.approx(want)
    assert max_drawdown(np.array([10, 12, 9, 11, 8.5, 13])) == pytest.approx(3.5)


def test_block_bootstrap_constant_and_score_runs():
    day_net, day_n = np.full(100, 0.002), np.ones(100)
    lo, hi = block_bootstrap(day_net, day_n)
    assert lo == pytest.approx(0.002) and hi == pytest.approx(0.002)
    m = make_market(120, seed=7)
    r = score_rule(m, "D3_fade_large_4h_move", (40, 119))
    assert r["trades"] > 0 and np.isfinite(r["mean_net_bp"]) and r["ci_net_bp"][0] <= r["mean_net_bp"] <= r["ci_net_bp"][1]
