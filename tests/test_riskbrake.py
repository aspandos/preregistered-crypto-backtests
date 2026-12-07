"""Synthetic tests of the risk brake (riskbrake/preregistration.toml); no network, no real data."""
from __future__ import annotations

import copy
import json

import numpy as np
import pandas as pd
import pytest

from lmap.riskbrake import book as B
from lmap.riskbrake import pipeline as PL
from lmap.riskbrake import readings as R
from lmap.riskbrake.data import DAY_MS, HALF_MS, HOUR_MS, M5_MS, MIN_MS, Data, Depth, Grid, d1_points, ms

FIRST = "2020-01-01"
T0 = ms(FIRST)


# ---------------------------------------------------------------------------------------------- synthetic data
def synth(n_days: int, seed: int = 0, storms: bool = False, plant_froth: bool = False) -> Data:
    """Two coins on every grid. storms: 20-day spells of high volatility and a falling price (the planted effect)."""
    rng = np.random.default_rng(seed)
    sig = np.full(n_days, 0.025)
    mu = np.full(n_days, 0.0008)
    if storms:
        i = 30
        while i < n_days:
            i += int(rng.integers(150, 250))
            sig[i: i + 20], mu[i: i + 20] = 0.08, -0.02
            i += 20
    nm = n_days * 1440
    z = rng.normal(size=nm)
    per_min = np.repeat(mu / 1440, 1440)[:, None] + np.repeat(sig / np.sqrt(1440), 1440)[:, None] * np.column_stack(
        [z, 0.8 * z + 0.6 * rng.normal(size=nm)])
    lp = np.cumsum(per_min, axis=0) + np.log([30000.0, 2000.0])
    c1 = np.exp(lp)
    o1 = np.vstack([c1[:1], c1[:-1]])
    k1m = Grid(T0, MIN_MS, {"open": o1, "close": c1})
    nh = n_days * 24
    ch = c1[59::60][:nh]
    oh = np.vstack([c1[:1], c1[59::60][: nh - 1]])
    spot = Grid(T0, HOUR_MS, {"open": oh, "close": ch})
    mark = Grid(T0, HOUR_MS, {"open": oh, "close": ch * np.exp(rng.normal(0, 2e-4, ch.shape))})
    index = Grid(T0, HOUR_MS, {"open": oh, "close": ch * np.exp(rng.normal(0, 2e-4, ch.shape))})
    prem = rng.normal(1e-4, 1e-4, ch.shape)
    if plant_froth:
        prem += np.repeat(np.where(sig == sig.max(), 5e-4, 0.0), 24)[:, None]
    premium = Grid(T0, HOUR_MS, {"open": prem, "close": prem})
    n5 = n_days * 288
    met = Grid(T0, M5_MS, {k: np.exp(rng.normal(0, 0.1, (n5, 2))) for k in ("oi", "crowd", "taker")})
    tp = T0 + (np.arange(n_days * 48) + 1) * HALF_MS
    dp = Depth({s: tp for s in ("BTCUSDT", "ETHUSDT")},
               {s: np.exp(rng.normal(16, 0.2, tp.size)) for s in ("BTCUSDT", "ETHUSDT")},
               {s: np.full(tp.size, 2, np.int8) for s in ("BTCUSDT", "ETHUSDT")})
    last = pd.Timestamp(T0 + (n_days - 1) * DAY_MS, unit="ms").strftime("%Y-%m-%d")
    return Data(last, k1m, met, premium, mark, index, spot, dp)


def perturb_after(d: Data, cut: int, seed: int = 9) -> Data:
    """A copy with every value stamped at or after `cut` replaced (bars by open time, snapshots by stamp, depth
    points P > cut, whose windows end at P - 1 min >= cut)."""
    rng = np.random.default_rng(seed)
    e = copy.deepcopy(d)
    for g in (e.k1m, e.metrics, e.premium, e.mark, e.index, e.spot):
        i = (cut - g.t0) // g.step
        for c, a in g.cols.items():
            a[i:] = a[i:] * np.exp(rng.normal(0, 0.3, a[i:].shape))
    for s in e.depth.t:
        m = e.depth.t[s] > cut
        e.depth.d1[s][m] = e.depth.d1[s][m] * 5
    return e


NO_COST = B.Costs({})


@pytest.fixture(scope="module")
def small():
    return synth(420, seed=1)


@pytest.fixture(scope="module")
def long_storms():
    return synth(1480, seed=2, storms=True)


@pytest.fixture(scope="module")
def long_noise():
    return synth(1480, seed=3)


# ---------------------------------------------------------------------------------------------- readings
def test_readings_shape_and_warmup(small):
    a = R.day_aggregates(small)
    rd = R.readings(a)
    for r in R.READINGS:
        assert rd[r].shape == (a.n + 1, 2)
        assert np.isnan(rd[r][:7]).all()
        assert np.isfinite(rd[r][7:]).all(), r


def test_vol_reading_matches_hand_computation(small):
    a = R.day_aggregates(small)
    rd = R.readings(a)
    j = 100
    c = small.k1m.cols["close"][:, 0]
    dv = []
    for i in range(j - 7, j):
        x = c[i * 1440:(i + 1) * 1440]
        dv.append(np.sum(np.diff(np.log(x)) ** 2))
    assert rd["vol"][j, 0] == pytest.approx(np.sqrt(np.mean(dv)), rel=1e-10)


def test_metrics_and_hourly_readings_by_hand(small):
    a = R.day_aggregates(small)
    rd = R.readings(a)
    j = 50
    lo, hi = (j - 7) * 288, j * 288                                        # stamps D-7d .. D-5min
    oi = small.metrics.cols["oi"][lo:hi, 1]
    assert rd["oi"][j, 1] == pytest.approx(np.mean(np.log(oi)), rel=1e-12)
    tk = small.metrics.cols["taker"][lo:hi, 0]
    assert rd["sell"][j, 0] == pytest.approx(-np.mean(np.log(tk)), rel=1e-12)
    h0, h1 = (j - 7) * 24, j * 24
    assert rd["froth"][j, 0] == pytest.approx(small.premium.cols["close"][h0:h1, 0].mean(), rel=1e-12)
    g = np.abs(np.log(small.mark.cols["close"][h0:h1, 0] / small.spot.cols["close"][h0:h1, 0])).mean()
    assert rd["gap"][j, 0] == pytest.approx(g, rel=1e-12)
    x = np.abs(np.log(small.spot.cols["close"][h0:h1, 1] / small.index.cols["close"][h0:h1, 1])).mean()
    assert rd["xgap"][j, 1] == pytest.approx(x, rel=1e-12)


def test_thin_reading_by_hand(small):
    a = R.day_aggregates(small)
    rd = R.readings(a)
    j = 60
    vals = []
    for i in range(j - 7, j):
        sel = (small.depth.t["BTCUSDT"] > T0 + i * DAY_MS) & (small.depth.t["BTCUSDT"] <= T0 + (i + 1) * DAY_MS)
        assert sel.sum() == 48
        vals.append(np.median(small.depth.d1["BTCUSDT"][sel]) / small.k1m.cols["close"][(i + 1) * 1440 - 1, 0])
    assert rd["thin"][j, 0] == pytest.approx(-np.log(np.median(vals)), rel=1e-12)


def test_data_rules_drop_thin_days(small):
    d = copy.deepcopy(small)
    c = d.k1m.cols["close"]
    c[10 * 1440: 10 * 1440 + 200, 0] = np.nan                               # day 10 keeps 1,240 bars: invalid
    c[11 * 1440: 11 * 1440 + 200, 0] = np.nan
    m = d.metrics.cols["oi"]
    m[20 * 288: 20 * 288 + 40, 0] = np.nan                                  # 248 snapshots: invalid day
    m[21 * 288: 21 * 288 + 40, 0] = np.nan
    a = R.day_aggregates(d)
    rd = R.readings(a)
    assert np.isnan(rd["vol"][17, 0]) and np.isfinite(rd["vol"][17, 1])    # days 10 and 11 both in 10..16
    assert np.isfinite(rd["vol"][18, 0])                                     # only day 11 in 11..17: 6 valid
    assert np.isnan(rd["oi"][27, 0]) and np.isfinite(rd["oi"][29, 0])


def test_d1_points_uses_measured_sides_only():
    from lmap.costs.book import LEVELS
    med = np.tile(np.arange(1, 13, dtype=float) * 1e6, (3, 1))
    ok = np.array([[True, True], [True, False], [False, False]])
    d1 = d1_points(med, ok)
    ib, ia = int(np.flatnonzero(LEVELS == -1.0)[0]), int(np.flatnonzero(LEVELS == 1.0)[0])
    assert d1[0] == pytest.approx(np.sqrt(med[0, ib] * med[0, ia]))
    assert d1[1] == pytest.approx(med[1, ib])
    assert np.isnan(d1[2])


@pytest.mark.parametrize("cut_day", [40, 200])
def test_no_lookahead_every_reading(small, cut_day):
    cut = T0 + cut_day * DAY_MS
    a, b = R.day_aggregates(small), R.day_aggregates(perturb_after(small, cut))
    ra, rb = R.readings(a), R.readings(b)
    for r in R.READINGS:
        np.testing.assert_array_equal(ra[r][: cut_day + 1], rb[r][: cut_day + 1], err_msg=r)
        assert not np.allclose(ra[r][cut_day + 1:], rb[r][cut_day + 1:], equal_nan=True), r   # not vacuous


def test_snapshot_at_decision_minus_5min_counts_and_at_decision_does_not(small):
    j = 30
    d = copy.deepcopy(small)
    d.metrics.cols["oi"][j * 288 - 1, 0] *= 3.0                            # stamped D - 5 min: read at D
    e = copy.deepcopy(small)
    e.metrics.cols["oi"][j * 288, 0] *= 3.0                                # stamped D: not read at D
    base = R.readings(R.day_aggregates(small))["oi"][j, 0]
    assert R.readings(R.day_aggregates(d))["oi"][j, 0] != base
    assert R.readings(R.day_aggregates(e))["oi"][j, 0] == base


def test_depth_point_at_decision_counts_and_after_does_not(small):
    j = 30
    for P, changes in ((T0 + j * DAY_MS, True), (T0 + j * DAY_MS + HALF_MS, False)):
        d = copy.deepcopy(small)
        i = int(np.flatnonzero(d.depth.t["BTCUSDT"] == P)[0])
        d.depth.d1["BTCUSDT"][i - 30: i + 1] *= 50                          # enough points to move the median
        if not changes:
            d.depth.d1["BTCUSDT"][i - 30: i] /= 50
        v0 = R.readings(R.day_aggregates(small))["thin"][j, 0]
        v1 = R.readings(R.day_aggregates(d))["thin"][j, 0]
        assert (v1 != v0) == changes


# ---------------------------------------------------------------------------------------------- ranks, score, levels
def fake_readings(m: int, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    rd = {r: rng.normal(size=(m, 2)) for r in R.READINGS}
    for r in rd:
        rd[r][:7] = np.nan
    rd["thin"][:400] = np.nan                                              # the book family starts later
    rd["crowd"][:150, 1] = np.nan
    return rd


def test_rank_definition():
    x = np.array([np.nan] * 3 + list(range(400)), float)
    x[-1] = 100.0
    p = R.rank(x)
    past = x[-366:-1]
    assert p[-1] == pytest.approx(((past < 100).sum() + 0.5 * (past == 100).sum()) / 365)
    assert np.isnan(p[:303]).all() and np.isfinite(p[303])                # 300 valid past values needed


def test_family_and_in_score_rules():
    rd = fake_readings(1100)
    rk = R.ranks(rd)
    j = 500
    c = rk.coin["crowd"][400]                                              # ETH's crowd starts later: BTC's alone
    assert np.isfinite(c[0]) and np.isnan(c[1]) and rk.book["crowd"][400] == c[0]
    assert rk.book["oi"][j] == pytest.approx(rk.coin["oi"][j].mean())
    assert rk.family["futures"][j] == pytest.approx(np.mean([rk.book[r][j] for r in ("oi", "crowd", "sell")]))
    first_thin = int(np.argmax(np.isfinite(rk.family["book"])))
    assert not rk.in_score["book"][first_thin + 299] and rk.in_score["book"][first_thin + 300]


def test_trailing_year_uses_todays_families():
    """When a family enters the score, the past year's scores are recomputed with it (where it existed)."""
    rd = fake_readings(1300, seed=4)
    rk = R.ranks(rd)
    lv = R.levels(rk, R.FIXED["ALL"])
    first_in = int(np.argmax(rk.in_score["book"]))
    j = first_in + 5
    fams = frozenset(lv.fams[j])
    assert "book" in fams
    S = R.score_series(rk, fams)
    past = S[j - 365: j]
    past = past[np.isfinite(past)]
    assert lv.q80[j] == pytest.approx(np.quantile(past, 0.80))
    assert lv.q95[j] == pytest.approx(np.quantile(past, 0.95))
    S_old = R.score_series(rk, fams - {"book"})
    assert not np.allclose(S[j - 365: j], S_old[j - 365: j], equal_nan=True)


def test_raw_level_thresholds_carry_and_lowest_of_7():
    S = np.array([np.nan, 0.5, 0.85, 0.97, 0.80, np.nan, 0.5])
    q80, q95 = np.full(7, 0.8), np.full(7, 0.95)
    raw, car = R.raw_levels(S, q80, q95)
    np.testing.assert_array_equal(np.nan_to_num(raw, nan=-1), [-1, 1, 0.5, 0, 1, 1, 1])   # 0.80 is not above q80
    assert car.tolist() == [False, False, False, False, False, True, False]
    raw = np.array([np.nan] * 3 + [1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 0.5, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1,
                                   0.5, 1, 1, 1, 1, 1, 1, 1])
    L = R.applied(raw)
    assert np.isnan(L[8])                                                  # 7 raw levels needed
    assert (L[9:16] == 0).all() and L[16] == 1                             # back after 7 calm days
    assert (L[17:24] == 0.5).all() and L[24] == 1
    assert (L[26:33] == 0).all() and (L[33:37] == 0.5).all() and L[37] == 1   # from cash, half comes back first


def test_levels_carry_when_score_missing_and_thresholds_from_past_only():
    rd = fake_readings(1000, seed=5)
    rk = R.ranks(rd)
    lv = R.levels(rk, R.FIXED["VOL"])
    j = 800
    S = R.score_series(rk, frozenset({"candles"}))
    assert lv.q80[j] == pytest.approx(np.quantile(S[j - 365: j][np.isfinite(S[j - 365: j])], 0.8))
    exp = 0.0 if S[j] > lv.q95[j] else (0.5 if S[j] > lv.q80[j] else 1.0)
    assert lv.raw[j] == exp
    rd2 = copy.deepcopy(rd)
    rd2["vol"][801:] = np.nan                                              # the score can't be computed: carried
    lv2 = R.levels(R.ranks(rd2), R.FIXED["VOL"])
    assert lv2.carried[801] and lv2.raw[805] == lv2.raw[800]


@pytest.mark.parametrize("cut", [700, 950])
def test_no_lookahead_rank_score_thresholds_levels(cut):
    rd = fake_readings(1200, seed=6)
    rd2 = copy.deepcopy(rd)
    rng = np.random.default_rng(1)
    for r in rd2:
        rd2[r][cut + 1:] = rng.normal(size=rd2[r][cut + 1:].shape)
    a, b = R.ranks(rd), R.ranks(rd2)
    for r in R.READINGS:
        np.testing.assert_array_equal(a.coin[r][: cut + 1], b.coin[r][: cut + 1])
    for f in R.FAMILIES:
        np.testing.assert_array_equal(a.family[f][: cut + 1], b.family[f][: cut + 1])
        np.testing.assert_array_equal(a.in_score[f][: cut + 1], b.in_score[f][: cut + 1])
    for v in ("VOL", "ALL"):
        la, lb = R.levels(a, R.FIXED[v]), R.levels(b, R.FIXED[v])
        for k in ("S", "q80", "q95", "raw", "L"):
            np.testing.assert_array_equal(getattr(la, k)[: cut + 1], getattr(lb, k)[: cut + 1], err_msg=f"{v} {k}")
        assert not np.allclose(la.S[cut + 1:], lb.S[cut + 1:], equal_nan=True)


# ---------------------------------------------------------------------------------------------- the book
def flat_market(n_days: int, prices=None, start: str = "2021-03-01") -> B.Market:
    """Hourly bars from `start` (a Monday) with given daily prices per coin (held flat within the day)."""
    t0 = ms(start) - 2 * DAY_MS
    if prices is None:
        prices = np.full((n_days + 4, 2), 100.0)
    ph = np.repeat(prices, 24, axis=0)
    D = ms(start) + np.arange(n_days + 1) * DAY_MS
    return B.market(D, t0, ph.copy(), ph.copy())


def test_start_in_cash_buy_never_borrows_and_final_sale():
    m = flat_market(14)
    b = B.simulate(m, np.ones(14), B.Costs({}, flat_all=0.001))
    assert b.V[0] == B.CAP and (b.cash >= -1e-9).all()
    assert len([f for f in b.fills if f[0] == 0]) == 2
    assert b.V[-1] < B.CAP and b.q.shape == (14, 2)
    assert b.V[-1] == pytest.approx(B.CAP * (1 - 0.001) ** 2, rel=1e-3)


def test_band_and_target_changes():
    p = np.full((40, 2), 100.0)
    p[5:, 0] = 115.0                                                       # BTC share drifts to about 0.535: no trade
    p[12:, 0] = 160.0                                                      # about 0.615: back to 0.5
    m = flat_market(30, p)
    b = B.simulate(m, np.ones(30), NO_COST)
    days = sorted({f[0] for f in b.fills})
    assert 0 in days and all(not (3 <= d < 10) for d in days)
    assert any(10 <= d <= 12 for d in days)
    L = np.ones(30)
    L[20:] = 0.5
    b2 = B.simulate(m, L, NO_COST)
    assert {f[1] for f in b2.fills if f[0] == 20} == {0, 1}                 # a new target trades both coins


def test_sells_before_buys():
    """BTC doubles: its share is about 2/3 and ETH's 1/3, both outside the band, with no cash. The ETH buy is paid
    by the BTC sale only if the sale runs first."""
    p = np.full((30, 2), 100.0)
    p[8:, 0] = 200.0
    m = flat_market(20, p)
    b = B.simulate(m, np.ones(20), B.Costs({}, flat_all=0.001))
    j = 6                                                                  # the first fill at 200
    day = [f for f in b.fills if f[0] == j]
    assert [f[2] for f in day] == [-1, 1]
    x_eth = b.q[j, 1] * 100 / (b.cash[j] + b.q[j, 0] * 200 + b.q[j, 1] * 100)
    assert x_eth == pytest.approx(0.5, abs=0.002) and b.cash[j] >= -1e-9


def test_average_cost_stop_and_seven_days_out():
    p = np.full((40, 2), 100.0)
    p[4:, 0] = 120.0                                                       # fills at 120 from day 2
    ph = np.repeat(p, 24, axis=0)
    ph[10 * 24 + 23:, 0] = 80.0                                           # from the bar opened at D_9 - 1 h
    m = flat_market(30)
    m = B.market(m.D, m.h_t0, ph.copy(), ph)
    L = np.full(30, 0.5)
    L[4:] = 1.0                                                            # adds BTC at 120 on day 4
    b = B.simulate(m, L, NO_COST)
    assert b.stops, "the stop should fire"
    j, i, A, c = b.stops[0]
    q0 = 0.25 * B.CAP / 100
    add = b.V[4] * 0.5 - q0 * 120
    assert i == 0 and A == pytest.approx((q0 * 100 + add) / (q0 + add / 120), rel=1e-9)
    assert c <= 0.75 * A and j == 9                                       # the close before D_9 is the first at 80
    assert (b.Lc[j: j + 7, 0] == 0).all() and b.Lc[j + 7, 0] == 1.0 and (b.Lc[4:, 1] == 1.0).all()
    assert b.q[j, 0] == 0 and b.q[j + 7, 0] > 0                            # out 7 days, back at the book's level
    assert len(b.stops) == 1


def test_stop_no_lookahead():
    p = np.full((40, 2), 100.0)
    p[9:, 0] = 70.0
    m = flat_market(30, p)
    b = B.simulate(m, np.ones(30), NO_COST)
    j = b.stops[0][0]
    p2 = p.copy()
    p2[j + 2:, :] *= 1.7                                                   # every bar opened at or after D_j
    m2 = flat_market(30, p2)
    b2 = B.simulate(m2, np.ones(30), NO_COST)
    assert b2.stops[0][:2] == b.stops[0][:2]
    np.testing.assert_array_equal(b.Lc[: j + 1], b2.Lc[: j + 1])           # the decisions up to D_j
    np.testing.assert_allclose(b.V[:j], b2.V[:j])                          # V[j] is valued at the fill, after D_j


def test_stop_reads_the_close_before_the_decision_only():
    m = flat_market(30)
    j = 10
    row = int(m.rows[j])                                                   # the fill bar, opened at D + 1 h
    cl = np.full((len(m.close_ff), 2), 100.0)
    cl[row - 1:, 0] = 10.0                                                 # from the bar opened at D: closes after D
    m2 = B.market(m.D, m.h_t0, cl.copy(), cl)
    assert m2.stop_close[j, 0] == 100.0 and m2.stop_close[j + 1, 0] == 10.0


def test_costs_rate_kinds():
    c = B.Costs({(0, ms("2024-01-01T01:00")): None,
                 (1, ms("2024-01-01T01:00")): (0.0001, "measured", (np.array([1.0, 2.0]), np.array([1e6, 3e6])), None)})
    assert c.rate(0, ms("2022-06-01T01:00"), 1, 1000)[0] == 0.0012
    assert c.rate(0, ms("2024-01-01T01:00"), 1, 1000) == (B.FEE + B.FLOOR, "floor")
    r, k = c.rate(1, ms("2024-01-01T01:00"), 1, 5000)
    assert k == "measured" and r == pytest.approx(B.FEE + 0.0001 + 0.5 * 5000 / 1e6 * 0.01)
    assert c.rate(1, ms("2024-01-01T01:00"), -1, 5000) == (B.FEE + B.FLOOR, "floor")    # sell side unmeasured
    assert c.variant(mult=2.0).rate(1, ms("2024-01-01T01:00"), 1, 5000)[0] == pytest.approx(2 * r)
    assert c.variant(hs_mult=2.5).rate(1, ms("2024-01-01T01:00"), 1, 5000)[0] == pytest.approx(r + 1.5 * 0.0001)


def test_cost_parts_match_lmap_costs_book(tmp_path):
    from lmap.costs import book as CB
    month = "2024-03"
    t = ms("2024-03-05T01:00") + np.arange(3) * HALF_MS
    med = np.tile(np.array([9e7, 7e7, 5e7, 3e7, 1e7, 2e6, 2.5e6, 1.2e7, 3.1e7, 5e7, 7e7, 9e7]), (3, 1))
    cnt = np.full((3, 12), 40, np.int16)
    sn = np.full((3, 2), 40, np.int16)
    frz = np.zeros((3, 2), np.int16)
    stk = np.zeros((3, 2), np.int16)
    frz[1, 0] = 30                                                         # bids frozen at the second point
    p = tmp_path / "BTCUSDT"
    p.mkdir()
    np.savez_compressed(p / f"{month}.npz", meta=np.array(json.dumps({"version": CB.VERSION})), t=t, med=med,
                        cnt=cnt, sn=sn, frz=frz, stk=stk)
    sp = tmp_path / "spread"
    for T in t:
        parts = B.cost_parts(["BTCUSDT"], {0: [int(T)]}, book_root=tmp_path, spread_root=sp)
        c = B.Costs(parts)
        for side, Q in ((1, 4000.0), (-1, 4000.0), (1, 3e7)):
            ref = CB.cost("BTCUSDT", int(T), "buy" if side > 0 else "sell", Q, root=tmp_path, spread_root=sp)
            r, kind = c.rate(0, int(T), side, Q)
            if ref is None:
                assert kind == "floor" and r == pytest.approx(B.FEE + B.FLOOR)
            else:
                assert r == pytest.approx(B.FEE + ref.half_spread + ref.walk, rel=1e-12)


def test_twin_shift_keeps_level_shares_and_constant_level_is_identical():
    m = flat_market(60, np.cumprod(np.full((70, 2), 1.01), axis=0) * 100)
    L = np.ones(60)
    L[10:20], L[30:35] = 0.5, 0.0
    tw = B.twin(m, L, NO_COST, draws=20)
    sh = B.shifts(60, 20)
    for s, b in zip(sh, tw):
        Lt = np.roll(L, int(s))
        assert sorted(Lt) == sorted(L)
        np.testing.assert_allclose(b.V, B.simulate(m, Lt, NO_COST).V)
    one = B.twin(m, np.ones(60), NO_COST, draws=5)
    base = B.simulate(m, np.ones(60), NO_COST)
    for b in one:
        np.testing.assert_allclose(b.V, base.V)


def test_episode_accounting():
    rng = np.random.default_rng(0)
    p = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (70, 2)), axis=0))
    m = flat_market(56, p)
    L = np.ones(56)
    L[10:17], L[30:44] = 0.5, 0.0
    L[50:] = 0.5                                                          # open at the end: closes at the final sale
    b = B.simulate(m, L, B.Costs({}, flat_all=0.001))
    ba = B.simulate(m, np.ones(56), B.Costs({}, flat_all=0.001))
    eps = B.episodes(L, b, ba)
    assert [(e["start"], e["end"]) for e in eps] == [(10, 17), (30, 44), (50, 56)]
    e = eps[1]
    assert e["value"] == pytest.approx(np.log(b.V[44] / b.V[30]) - np.log(ba.V[44] / ba.V[30]))
    assert sum(e["usdt_by_coin"]) == pytest.approx((b.V[44] - b.V[30]) - (ba.V[44] - ba.V[30]), rel=1e-6, abs=1e-6)
    assert sum(b.pnl) == pytest.approx(b.V[-1] - B.CAP, rel=1e-9)


def test_weekly_returns_and_marks():
    m = flat_market(21, 100 * np.cumprod(np.full((30, 2), 1.002), axis=0))
    b = B.simulate(m, np.ones(21), NO_COST)
    R_ = B.weekly(m, b)
    assert R_.size == 3 and R_[0] == pytest.approx(b.V[7] / b.V[0] - 1)
    t, v = B.marks(m, b)
    assert (np.diff(t) >= 0).all() and v[0] == b.V[0]


# ---------------------------------------------------------------------------------------------- earning and pipeline
def test_earning_rule_logic(monkeypatch, long_noise):
    prep = PL.prepare(long_noise, refit_years=[], log=lambda *_: None, costs=NO_COST)
    calls = iter([
        {"total_return": 0.2, "max_drawdown": 0.10}, {"total_return": 0.1, "max_drawdown": 0.20},   # half 1 better
        {"total_return": 0.2, "max_drawdown": 0.10}, {"total_return": 0.3, "max_drawdown": 0.20},   # half 2: lower return
    ] * 8)
    monkeypatch.setattr(PL, "half_result", lambda *a, **k: next(calls))
    r = PL.refit(long_noise, prep.D, prep.rk, prep.lv["VOL"], prep.pair, NO_COST, 2024)
    for f in R.CANDIDATES:
        c = r["candidates"][f]
        assert c["candidate"] == (c["in_score_days"] >= 730)
        if c["candidate"]:
            assert c["halves"][0]["better"] and not c["halves"][1]["better"] and not c["earned"]
    assert r["families"] == []


def test_earning_refit_no_lookahead(long_noise):
    cut = ms("2024-01-01")
    prep = PL.prepare(long_noise, refit_years=[], log=lambda *_: None, costs=NO_COST)
    a = PL.refit(long_noise, prep.D, prep.rk, prep.lv["VOL"], prep.pair, NO_COST, 2024)
    e = perturb_after(long_noise, cut)
    pe = PL.prepare(e, refit_years=[], log=lambda *_: None, costs=NO_COST)
    b = PL.refit(e, pe.D, pe.rk, pe.lv["VOL"], pe.pair, NO_COST, 2024)
    assert any(c.get("candidate") for c in a["candidates"].values())
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_full_levels_no_lookahead(long_noise):
    cut_day = 1300
    cut = T0 + cut_day * DAY_MS
    pa = PL.prepare(long_noise, refit_years=[2023], log=lambda *_: None, costs=NO_COST)
    pb = PL.prepare(perturb_after(long_noise, cut), refit_years=[2023], log=lambda *_: None, costs=NO_COST)
    for v in R.VERSIONS:
        np.testing.assert_array_equal(pa.lv[v].L[: cut_day + 1], pb.lv[v].L[: cut_day + 1])
    assert not np.array_equal(np.nan_to_num(pa.lv["VOL"].S[cut_day + 1:]), np.nan_to_num(pb.lv["VOL"].S[cut_day + 1:]))


def _period(prep):
    from lmap.riskbrake.run import first_decision, mondays
    last = pd.Timestamp(int(prep.D[-2]), unit="ms").strftime("%Y-%m-%d")
    return mondays(prep.D, first_decision(prep, None), last, 0)


def test_planted_effect_is_found(long_storms):
    from lmap.riskbrake.run import evaluate_period
    prep = PL.prepare(long_storms, log=lambda *_: None, costs=NO_COST)
    j0, j1 = _period(prep)
    r = evaluate_period(prep, j0, j1, draws=60)
    vol, hold = r["versions"]["VOL"], r["benchmarks"]["HOLD"]
    assert vol["stats"]["max_drawdown"] < 0.75 * hold["max_drawdown"]
    assert vol["minus_twin_boot"]["mean"] > 0
    assert vol["levels"]["full"] < 0.95


def test_period_output_is_complete_and_json_clean(long_noise):
    from lmap.riskbrake.run import clean, evaluate_period, reading_stats
    prep = PL.prepare(long_noise, log=lambda *_: None, costs=NO_COST)
    j0, j1 = _period(prep)
    r = evaluate_period(prep, j0, j1, draws=5)
    m = r.pop("_m")
    r.pop("_navs")
    assert m.N == j1 - j0 and r["weeks"] * 7 == m.N
    for v in R.VERSIONS:
        x = r["versions"][v]
        assert {"stats", "check1_boot_weekly_log", "minus_twin_boot", "twin", "verdict", "episodes", "stops",
                "sensitivity", "per_coin", "levels"} <= set(x)
        assert set(x["sensitivity"]) == {"costs_x2", "costs_x0", "flat_0.12pct", "half_spread_x1.7",
                                         "half_spread_x2.5", "cash_4pct"}
    assert r["versions"]["EARNED"]["extra_data"]["judgement"] in ("helped", "no sign", "can't tell",
                                                                   "no dataset earned a place")
    json.dumps(clean(r))
    json.dumps(clean(reading_stats(prep, j0, j1)))
    short = evaluate_period(prep, j0, j1, full=False)
    assert set(short["versions"]) == set(R.VERSIONS)


def test_pure_noise_is_not_found(long_noise):
    from lmap.riskbrake.run import evaluate_period
    prep = PL.prepare(long_noise, log=lambda *_: None, costs=NO_COST)
    j0, j1 = _period(prep)
    r = evaluate_period(prep, j0, j1, draws=60)
    for v in R.VERSIONS:
        b4 = r["versions"][v]["minus_twin_boot"]
        assert b4["lo"] < 0 < b4["hi"], v
