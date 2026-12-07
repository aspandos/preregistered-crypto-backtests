"""Chart-pattern backtest checks on synthetic data only: kernel, planted shapes, no lookahead, costs, twins,
a planted predictive effect is found, and a pure random walk shows no edge."""
import numpy as np
import pytest

from lmap.patterns.detect import A_DERIV, DEC, H_BW, LAST, W, classify, extrema, signals
from lmap.patterns.engine import HOLD, TIMEFRAMES, Costs, direction_twin, equity, max_drawdown, price, timing_twin
from lmap.patterns.score import INTERVAL, MIN_TRADES, all_signals, make_trades, score_test, verdict
from lmap.patterns.synthetic import BARS_DAY, flat_gbm, plant


def zigzag(points):
    """Closes at bars 0..37 interpolated linearly through (bar, price) control points."""
    t, y = zip(*points)
    return np.interp(np.arange(W), t, y)


HS = [(0, 100), (6, 110), (12, 104), (20, 116), (27, 104.5), (34, 110.5), (37, 106)]
DTOP = [(0, 100), (5, 110), (12, 102), (18, 106), (24, 101), (34, 110.3), (37, 106)]
# A breakout inside the 3-bar lag must be about as steep as the move into E5, or the smoothed extremum moves off
# bar 34 (found while writing these tests: a sharp breakout and "E5 at l - 1" pull against each other).
TTOP_DOWN = [(0, 104), (4, 112), (11, 100), (18, 109), (31, 102), (34, 106.5), (37, 102.3)]
RBOT_UP = [(0, 104), (4, 100), (11, 105), (18, 100.4), (31, 105.3), (34, 100.2), (37, 105.6)]


def test_kernel_derivative_matches_finite_difference():
    p = zigzag(HS)
    t = np.arange(W, dtype=float)
    m = lambda x: np.sum(np.exp(-0.5 * ((x - t) / H_BW) ** 2) * p) / np.sum(np.exp(-0.5 * ((x - t) / H_BW) ** 2))
    num = np.array([(m(x + 1e-5) - m(x - 1e-5)) / 2e-5 for x in t])
    assert np.allclose(A_DERIV @ p, num, atol=1e-6)


def test_extrema_alternate_and_land_on_the_raw_peaks():
    ex = extrema(zigzag(HS))
    assert [e[0] for e in ex] == [6, 12, 20, 27, 34]
    assert [e[2] for e in ex] == [1, -1, 1, -1, 1]


@pytest.mark.parametrize("shape,family,want", [
    (HS, "HS", (-1, "HS")),
    ([(t, 220 - y) for t, y in HS], "HS", (1, "IHS")),
    (DTOP, "DT", (-1, "DTOP")),
    ([(t, 220 - y) for t, y in DTOP], "DT", (1, "DBOT")),
    (TTOP_DOWN, "TRI", (-1, "TTOP")),
    (RBOT_UP, "RECT", (1, "RBOT")),
])
def test_planted_shapes_are_found(shape, family, want):
    p = zigzag(shape)
    assert classify(p, extrema(p)).get(family) == want


def test_hs_needs_final_extremum_at_l_minus_1_and_the_tolerances():
    shifted = [(t - 1 if 0 < t < 37 else t, y) for t, y in HS]       # right shoulder at 33, not 34
    p = zigzag(shifted)
    assert "HS" not in classify(p, extrema(p))
    ok = [(t, 113 if t == 34 else y) for t, y in HS]                 # 110 and 113: each 1.35% from their mean
    p = zigzag(ok)
    assert "HS" in classify(p, extrema(p))
    wide = [(t, 114 if t == 34 else y) for t, y in HS]               # 110 and 114: each 1.79% from their mean
    p = zigzag(wide)
    assert "HS" not in classify(p, extrema(p))
    p = zigzag([(t, 104.5 if t == 37 else y) for t, y in TTOP_DOWN])  # inside the lines: no triangle trade
    assert [e[0] for e in extrema(p) if e[0] <= LAST][-1] == LAST      # the triangle itself is still there
    assert "TRI" not in classify(p, extrema(p))


def test_double_top_needs_more_than_22_bars():
    p = zigzag([(0, 100), (13, 110), (18, 102), (24, 106), (29, 101), (34, 110.3), (37, 106)])
    assert "DT" not in classify(p, extrema(p))


def test_no_lookahead_in_signals_and_trades():
    """Scramble every 5m bar from a cut on: decisions at window ends before the cut must not change."""
    f = flat_gbm(400, 0.0015, seed=2)
    g = flat_gbm(400, 0.0015, seed=2)
    cut = 250 * BARS_DAY + 77
    rng = np.random.default_rng(9)
    for arr in (g.O, g.C, g.MO):
        arr[cut:] *= rng.uniform(0.5, 1.5, arr.size - cut)
    for tf, n in TIMEFRAMES.items():
        a, b = signals(f.tf_closes(n)), signals(g.tf_closes(n))
        last_safe = cut // n - 1                     # timeframe bars that closed before the cut
        for fam in ("HS", "DT", "TRI", "RECT"):
            assert [s for s in a[fam] if s[0] <= last_safe] == [s for s in b[fam] if s[0] <= last_safe]
        pb = (0, f.C.size - 1)
        ta, _ = make_trades(f, a["HS"] + a["DT"], n, pb)
        tb, _ = make_trades(g, b["HS"] + b["DT"], n, pb)
        done = lambda ts: [t for t in ts if t[2] < cut]
        assert done(ta) == done(tb)


def test_flat_price_costs_and_twins_are_12bp():
    f = flat_gbm(60, 0.0, seed=0)
    p = price(f, 1, 100, 100 + HOLD * 48 - 1)
    assert p["gross"] == 0 and p["net"] == pytest.approx(-0.0012, abs=2e-7)
    assert price(f, -1, 100, 5000)["net"] == pytest.approx(-0.0012, abs=2e-7)
    assert direction_twin(f, 300, 4000) == pytest.approx(-0.0012, abs=2e-7)
    tw = timing_twin(f, 48, (0, f.C.size - 1))
    assert tw[1] == pytest.approx(-0.0012, abs=2e-7) and tw[-1] == pytest.approx(-0.0012, abs=2e-7)


def test_funding_strictly_inside_across_days():
    f = flat_gbm(10, 0.0, seed=0, rate=0.0001)
    e = 1 * BARS_DAY                                 # day 1 00:00: the 00:00 settlement is at entry, excluded
    x = 3 * BARS_DAY - 1                             # day 2 23:55 close: day 3 00:00 is at exit, excluded
    long_ = price(f, 1, e, x, Costs(0, 0))
    assert long_["fund"] == pytest.approx(0.0005)    # day 1 08:00, 16:00; day 2 00:00, 08:00, 16:00
    assert price(f, -1, e, x, Costs(0, 0))["net"] == pytest.approx(0.0005)


def test_one_position_and_period_edges():
    f = flat_gbm(100, 0.0015, seed=3)
    n = 48
    sig = [(50, 1, "HS"), (55, -1, "HS"), (50 + HOLD, 1, "HS"), (590, 1, "HS")]
    trades, skips = make_trades(f, sig, n, (0, f.C.size - 1))
    assert [(t[1], t[2]) for t in trades] == [(51 * n, (51 + HOLD) * n - 1), ((51 + HOLD) * n, (51 + 2 * HOLD) * n - 1)]
    assert skips["skipped_position_open"] == 1 and skips["skipped_exit_after_period"] == 1


def test_equity_ends_at_realized_net():
    f = flat_gbm(30, 0.0015, seed=6, rate=0.0001)
    trades = [(1, 500, 2000), (-1, 3000, 6000)]
    eq = equity(f, trades, Costs(), (0, f.C.size - 1), 10_000)
    assert eq[-1] - 10_000 == pytest.approx(sum(price(f, *t)["net"] for t in trades) * 10_000)
    assert max_drawdown(np.array([10, 12, 9, 11, 8.5, 13])) == pytest.approx(3.5)


def test_planted_effect_is_found():
    """HS signals followed by 0.3% drift per 4h bar in the signal's direction: the score must find the edge."""
    f = plant(1500, 0.01 / np.sqrt(48), "HS", 48, 0.003, seed=4)
    pb = (0, f.C.size - 1)
    r = score_test(f, "HS", "4h", pb, signals(f.tf_closes(48)))
    assert r["trades"] >= MIN_TRADES
    assert r["ci_net_bp"][0] > 0 and r["ci_rule_minus_twin_time_bp"][0] > 0 and r["ci_rule_minus_twin_dir_bp"][0] > 0


def test_random_walk_has_no_edge():
    f = flat_gbm(1500, 0.01 / np.sqrt(48), seed=5)
    pb = (0, f.C.size - 1)
    sig = signals(f.tf_closes(48))
    tw = timing_twin(f, 48, pb)
    for fam in ("HS", "DT", "TRI", "RECT"):
        r = score_test(f, fam, "4h", pb, sig, timing=tw)
        lo, hi = r["ci_rule_minus_twin_time_bp"]
        assert r["trades"] > 0 and lo < 0 < hi, (fam, r["trades"], lo, hi)
        assert r["mean_twin_dir_bp"] == pytest.approx(-12.0, abs=0.5)


def test_load_symbol_restores_the_btc_path_even_on_error():
    from lmap.config import RAW
    from lmap.daytrade import data as dd
    from lmap.patterns.__main__ import load_symbol
    with pytest.raises(Exception):
        load_symbol("NO_SUCH_SYMBOL", "2020-01-31")       # no files there: the loader fails
    assert dd.RAW == RAW


def test_verdict_rules():
    base = {"mean_net_bp": 50.0, "ci_net_bp": [5.0, 90.0], "ci_rule_minus_twin_dir_bp": [5.0, 90.0],
            "ci_rule_minus_twin_time_bp": [5.0, 90.0], "per_year_usdt": {"2025": 10.0, "2026": 5.0},
            "max_drawdown_frac": 0.1, "trades": 40}
    train = {"mean_net_bp": 1.0}
    assert verdict(base, train, 0.2, ["2025", "2026"])["verdict"] == "pass"
    assert verdict({**base, "trades": 12}, train, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict({**base, "trades": 12, "mean_net_bp": -30.0}, train, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict({**base, "mean_net_bp": -30.0}, train, 0.2, ["2025", "2026"])["verdict"] == "fail"
    assert verdict({**base, "max_drawdown_frac": 0.25}, train, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert INTERVAL == pytest.approx(0.99375)
