"""Synthetic tests of the slowtrend engine (slowtrend/preregistration.toml); no network, no real data."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from lmap.slowtrend import engine as E

T0 = int(pd.Timestamp("2018-01-01T00:00:00Z").value // 1_000_000)       # a Monday


def hourly(daily_lr: np.ndarray, p0: float = 100.0, noise: float = 0.0, seed: int = 0):
    """Hourly opens and closes whose day-end closes follow exp(cumsum(daily_lr)) from p0."""
    nd, k = daily_lr.shape
    inc = np.repeat(daily_lr / 24, 24, axis=0)
    if noise:
        inc = inc + np.random.default_rng(seed).normal(0, noise, inc.shape)
    close = p0 * np.exp(np.cumsum(inc, axis=0))
    open_ = np.vstack([np.full((1, k), p0), close[:-1]])
    return open_, close


def setup(daily_lr, variant="V1", noise=0.0):
    o, c = hourly(daily_lr, noise=noise)
    nd = daily_lr.shape[0]
    d = E.daily(T0, c)
    m = E.decision_times(T0, T0 + (nd - 1) * E.DAY_MS)
    sig0 = E.signals_at(d, m)
    good = sig0.ok.all(axis=1) & np.isfinite(sig0.sigma).all(axis=1)
    m = m[int(np.argmax(good)):]
    sig = E.signals_at(d, m)
    F = E.fills(T0, o, c, m)
    s, sc = E.signal(sig, variant), E.scale(sig, variant)
    return o, c, d, m, sig, F, s, sc


def test_decision_times_are_mondays_and_exit_inside_period():
    last = T0 + 99 * E.DAY_MS
    m = E.decision_times(T0 + 1, last)
    assert all(E.is_monday(int(x)) for x in m)
    assert m[0] == T0 + 7 * E.DAY_MS
    assert m[-1] + E.WEEK_MS + E.HOUR_MS <= last + 23 * E.HOUR_MS < m[-1] + 2 * E.WEEK_MS + E.HOUR_MS
    tue = E.decision_times(T0, last, offset_days=1)
    assert all(E.is_monday(int(x) - E.DAY_MS) for x in tue)


def test_daily_close_is_last_bar_of_the_day_and_gaps_are_filled():
    c = np.arange(1, 24 * 5 + 1, dtype=float).reshape(-1, 1)
    c[23, 0] = np.nan                              # day 0's 23:00 bar missing: its 22:00 close counts
    c[24:48, 0] = np.nan                           # day 1 has no bar at all: carried, flagged
    d = E.daily(T0, c)
    assert d.D[0] == T0 + E.DAY_MS
    assert d.c[0, 0] == 23.0 and not d.filled[0, 0]
    assert d.c[1, 0] == 23.0 and d.filled[1, 0]
    assert d.c[2, 0] == 72.0


def test_moving_average_votes_and_momentum_by_hand():
    nd = 260
    lr = np.zeros((nd, 1))
    lr[:200] = 0.002                                # a ramp, then flat, then a small fall in the last 10 days
    lr[250:] = -0.005
    o, c = hourly(lr)
    d = E.daily(T0, c)
    j = 258                                         # D_258 = T0 + 259 days
    sig = E.signals_at(d, np.array([d.D[j]]))
    cm = d.c[j, 0]
    for L in (50, 100, 200):
        assert sig.votes[f"a{L}"][0, 0] == float(cm > d.c[j - L + 1: j + 1, 0].mean())
    assert sig.votes["mom"][0, 0] == float(cm > d.c[j - 182, 0])
    assert sig.votes["a50"][0, 0] == 0.0 and sig.votes["a200"][0, 0] == 1.0


def test_no_lookahead_a_planted_future_jump_changes_nothing_before_it():
    rng = np.random.default_rng(1)
    lr = rng.normal(0.001, 0.03, (520, 2))
    o, c, d, m, sig, F, s, sc = setup(lr)
    X = E.targets(s, sc, sig.ok)
    b = E.simulate(F, X)
    w_star = 20
    row = int((m[w_star] - T0) // E.HOUR_MS)        # every bar opening at or after the decision time m*
    o2, c2 = o.copy(), c.copy()
    o2[row:] *= 3.0
    c2[row:] *= 3.0
    c2[row + 30:, 1] = np.nan                       # and a hole later on
    d2 = E.daily(T0, c2)
    sig2 = E.signals_at(d2, m)
    F2 = E.fills(T0, o2, c2, m)
    s2, sc2 = E.signal(sig2, "V1"), E.scale(sig2, "V1")
    X2 = E.targets(s2, sc2, sig2.ok)
    b2 = E.simulate(F2, X2)
    for k in sig.votes:
        np.testing.assert_array_equal(sig.votes[k][: w_star + 1], sig2.votes[k][: w_star + 1])
    np.testing.assert_array_equal(sig.sigma[: w_star + 1], sig2.sigma[: w_star + 1])
    np.testing.assert_array_equal(X[: w_star + 1], X2[: w_star + 1])
    np.testing.assert_array_equal(b.V[: w_star], b2.V[: w_star])          # V[w*] uses the fill price, after m*
    np.testing.assert_array_equal(b.R[: w_star - 1], b2.R[: w_star - 1])
    # positive control: the jump does reach later signals and NAV
    assert not np.array_equal(sig.sigma[w_star + 1:], sig2.sigma[w_star + 1:])
    assert not np.array_equal(b.V[w_star:], b2.V[w_star:])


def test_fill_is_the_next_bar_open_with_fallback_and_no_fill():
    lr = np.random.default_rng(2).normal(0, 0.02, (30, 1))
    o, c = hourly(lr)
    o = o * 1.001                                    # opens differ from the previous close
    m = E.decision_times(T0, T0 + 29 * E.DAY_MS)
    r = [int((x + E.HOUR_MS - T0) // E.HOUR_MS) for x in m]
    o[r[1], 0] = np.nan                              # week 1: the 01:00 bar is missing
    o[r[2]: r[2] + 24, 0] = np.nan                   # week 2: nothing in the 24 h window
    F = E.fills(T0, o, c, m)
    assert F.P[0, 0] == o[r[0], 0] and F.lag_h[0, 0] == 0
    assert F.P[1, 0] == o[r[1] + 1, 0] and F.lag_h[1, 0] == 1
    assert np.isnan(F.P[2, 0]) and F.lag_h[2, 0] == -1
    assert F.Pv[2, 0] == pd.DataFrame(c).ffill().to_numpy()[r[2] - 1, 0]
    X = np.full((m.size, 1), 0.5)
    X[1] = 0.0
    b = E.simulate(F, X)
    assert b.no_fill == 1 and b.trades[0] == 3       # buy, exit, (no fill), buy again


def flat_fills(K, k=1, p=100.0):
    P = np.full((K + 1, k), p)
    return E.Fills(np.arange(K + 1, dtype=np.int64) * E.WEEK_MS, P, np.zeros((K + 1, k), np.int64), P.copy(),
                   np.arange(K + 1, dtype=np.int64) * 168)


def test_band_skips_small_changes_but_always_exits():
    F = flat_fills(4)
    b = E.simulate(F, np.array([[0.5], [0.58], [0.65], [0.6]]))
    assert b.trades[0] == 2                          # 0 -> 0.5, (0.08 skipped), 0.5 -> 0.65, (0.05 skipped)
    assert b.x_post[1, 0] == pytest.approx(0.5, abs=1e-3) and b.x_post[2, 0] == pytest.approx(0.65, abs=1e-3)
    b = E.simulate(F, np.array([[0.05], [0.5], [0.0], [0.04]]))
    assert b.trades[0] == 2 and b.x_post[0, 0] == 0 and b.x_post[2, 0] == 0 and b.x_post[3, 0] == 0
    b = E.simulate(F, np.array([[0.5], [0.45], [0.0], [np.nan]]))
    assert b.trades[0] == 2 and b.x_post[1, 0] == pytest.approx(0.5, abs=1e-3)


def test_costs_of_a_round_trip_are_twice_the_side_cost():
    F = flat_fills(2)
    b = E.simulate(F, np.array([[0.5], [0.0]]))
    assert b.V[0] == E.CAP
    assert E.CAP - b.V[-1] == pytest.approx(2 * E.COST * 5000.0)
    assert E.COST == pytest.approx(0.0012)
    b2 = E.simulate(F, np.array([[0.5], [0.0]]), cost=2 * E.COST)
    assert E.CAP - b2.V[-1] == pytest.approx(4 * E.COST * 5000.0)
    hold = E.simulate(F, np.array([[1.0], [np.nan]]))          # fully in: the buy cost comes out of the notional,
    assert hold.cash.min() >= 0                                 # never a negative cash balance (no borrowing)
    assert E.CAP - hold.V[-1] == pytest.approx(2 * E.COST * E.CAP / (1 + E.COST), rel=1e-9)   # sold at the end


def test_cash_rate_sensitivity_accrues_on_cash_only():
    F = flat_fills(52)
    b = E.simulate(F, np.full((52, 1), np.nan), cash_rate=0.04)
    assert b.V[-1] == pytest.approx(E.CAP * (1 + 0.04 * 7 / 365) ** 52)


def test_volatility_sizing_targets_40pct_and_caps_at_one():
    nd = 260
    lr = np.zeros((nd, 2))
    lr[:, 0] = np.where(np.arange(nd) % 2, -0.04, 0.04)        # sigma = 0.04 x sqrt(365) = 76%
    lr[:, 1] = np.where(np.arange(nd) % 2, -0.004, 0.004)      # 7.6%: capped at fully invested
    o, c = hourly(lr)
    d = E.daily(T0, c)
    m = np.array([d.D[250]])
    sig = E.signals_at(d, m)
    assert sig.sigma[0, 0] == pytest.approx(0.04 * np.sqrt(365))
    sc = E.scale(sig, "V1")
    assert sc[0, 0] == pytest.approx(0.40 / (0.04 * np.sqrt(365)))
    assert sc[0, 1] == 1.0
    assert (E.scale(sig, "V2") == 1).all()
    x = E.targets(np.ones((1, 2)), sc, sig.ok)
    assert x[0, 0] == pytest.approx(0.5 * 0.40 / (0.04 * np.sqrt(365))) and x[0, 1] == 0.5


def test_time_twin_of_a_constant_signal_is_the_rule():
    lr = np.random.default_rng(3).normal(0.001, 0.03, (500, 2))
    o, c, d, m, sig, F, s, sc = setup(lr, "V2")
    ones = np.ones_like(s)
    b = E.simulate(F, E.targets(ones, sc, sig.ok))
    tw = E.twin_time(F, ones, sc, sig.ok, draws=5)
    for x in tw:
        np.testing.assert_allclose(x.R, b.R)


def test_time_twin_shifts_each_coin_and_keeps_the_long_share():
    lr = np.random.default_rng(4).normal(0.0, 0.03, (600, 2))
    o, c, d, m, sig, F, s, sc = setup(lr, "V3")
    K = s.shape[0]
    rng = np.random.default_rng(0)
    off = rng.integers(1, K, size=(3, 2))
    tw = E.twin_time(F, s, sc, sig.ok, draws=3, seed=0)
    for dr in range(3):
        sh = np.column_stack([np.roll(s[:, i], off[dr, i]) for i in range(2)])
        assert np.nanmean(sh) == pytest.approx(np.nanmean(s))
        ref = E.simulate(F, E.targets(sh, sc, sig.ok))
        np.testing.assert_array_equal(tw[dr].R, ref.R)


def test_planted_trend_is_found_and_a_random_walk_shows_no_timing():
    n = 2000
    rng = np.random.default_rng(5)
    regime = np.where((np.arange(n) // 250) % 2 == 0, 0.006, -0.006)
    lr = np.column_stack([regime, regime]) + rng.normal(0, 0.01, (n, 2))
    o, c, d, m, sig, F, s, sc = setup(lr, "V3")
    b = E.simulate(F, E.targets(s, sc, sig.ok))
    tw = E.twin_time(F, s, sc, sig.ok, draws=50)
    dd = b.R - np.mean([x.R for x in tw], axis=0)
    bd = E.boot(dd, reps=2000)
    assert bd["lo"] > 0
    # a driftless random walk: the rule's timing is about zero
    lr = np.random.default_rng(6).normal(0, 0.02, (n, 2))
    o, c, d, m, sig, F, s, sc = setup(lr, "V3")
    b = E.simulate(F, E.targets(s, sc, sig.ok))
    tw = E.twin_time(F, s, sc, sig.ok, draws=50)
    dd = b.R - np.mean([x.R for x in tw], axis=0)
    bd = E.boot(dd, reps=2000)
    assert abs(bd["mean"]) < 4 * bd["se"]


def test_signal_twin_flips_votes_and_uses_the_sizing():
    lr = np.random.default_rng(7).normal(0, 0.03, (500, 2))
    o, c, d, m, sig, F, s, sc = setup(lr, "V1")
    tw = E.twin_signal(F, "V1", sc, sig.ok, draws=20)
    assert len(tw) == 20
    x = np.concatenate([t.x_post for t in tw])
    assert x.max() < 0.5 + E.BAND                    # a target is at most 0.5; the band may leave a drifted holding
    assert sum(int(t.trades.sum()) for t in tw) > sum(1 for _ in tw)
    rng = np.random.default_rng(0)                   # the first draw's votes, reproduced: three fair flips averaged
    s0 = rng.integers(0, 2, size=(3,) + sc.shape).mean(axis=0)
    ref = E.simulate(F, E.targets(s0, sc, sig.ok))
    np.testing.assert_array_equal(tw[0].R, ref.R)


def test_marks_and_drawdown():
    lr = np.zeros((300, 1))
    lr[220:240] = -0.02
    o, c, d, m, sig, F, s, sc = setup(lr, "V3")
    b = E.simulate(F, np.where(np.isfinite(s), 1.0, np.nan))   # always fully in
    t, v = E.marks(F, b, pd.DataFrame(c).ffill().to_numpy(), T0)
    assert np.all(np.diff(t) >= 0)
    dd = E.max_drawdown(t, v)
    assert dd["max_drawdown"] == pytest.approx(1 - np.exp(-0.02 * 20), rel=0.05)


def test_verdict_rules():
    hold = {"max_drawdown": 0.8, "calmar": 0.3}
    good = {"cagr": 0.2, "max_drawdown": 0.3, "calmar": 0.67}
    assert E.verdict(good, hold, {"lo": 0.001}, {"lo": 0.0001})["verdict"] == "pass"
    assert E.verdict(good, hold, {"lo": -0.001}, {"lo": 0.0001})["verdict"] == "inconclusive"
    assert E.verdict(good, hold, {"lo": 0.001}, {"lo": -0.0001})["verdict"] == "inconclusive"
    assert E.verdict({**good, "max_drawdown": 0.41}, hold, {"lo": 1}, {"lo": 1})["verdict"] == "fail"
    assert E.verdict({**good, "calmar": 0.29}, hold, {"lo": 1}, {"lo": 1})["verdict"] == "fail"
    assert E.verdict({**good, "cagr": -0.01}, hold, {"lo": 1}, {"lo": 1})["verdict"] == "fail"


def test_evaluate_end_to_end_on_synthetic_bars(monkeypatch):
    """The whole train pipeline on synthetic bars (no real data): it runs, finds the registered first decision
    shape, and every variant gets a verdict."""
    from lmap.slowtrend import run as RUN
    from lmap.slowtrend.data import Bars, ms

    t0 = ms("2017-08-01T00:00:00Z")
    nd = (ms("2024-12-31T00:00:00Z") - t0) // E.DAY_MS + 1
    lr = np.random.default_rng(8).normal(0.0008, 0.03, (nd, 2))
    o, c = hourly(lr)
    o[: 16 * 24 + 4] = np.nan                        # like Vision: the first bar is 17 Aug 2017 04:00
    c[: 16 * 24 + 4] = np.nan
    monkeypatch.setattr(RUN, "load", lambda last_day: Bars(t0, ["BTCUSDT", "ETHUSDT"], o, c, {}))
    res = RUN.evaluate("train", draws=4)
    assert res["first_decision"].startswith("2018-03-05")
    assert res["weeks"] == 356
    assert set(res["variants"]) == set(E.VARIANTS)
    for v in res["variants"].values():
        assert v["verdict"]["verdict"] in ("pass", "fail", "inconclusive")
    assert len(res["weekdays"]) == 6
    RUN._clean(res)
