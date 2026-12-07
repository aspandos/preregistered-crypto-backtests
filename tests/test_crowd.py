"""Synthetic tests of the crowded-funding backtest (lmap.crowd). No real data is read."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from lmap.crowd import btc, xs
from lmap.crowd.metrics import Metrics
from lmap.crowd.score import MIN_TRADES, verdict
from lmap.crowd.signals import DAY_MS, HOUR_MS, extremes, stats
from lmap.crowd.synthetic import ar_funding, plant, synthetic_flat
from lmap.patterns.engine import Costs, Flat, direction_twin, price
from lmap.patterns.score import period_bars

BAR = 300_000


def _flat(days=400, seed=0) -> Flat:
    return synthetic_flat(days, vol_daily=0.02, seed=seed)


def _day(f: Flat, k: int) -> str:
    return pd.Timestamp(f.t0 + k * DAY_MS, unit="ms", tz="UTC").strftime("%Y-%m-%d")


# ------------------------------------------------------------------ statistics and the signal
def test_stats_windows_and_interval_scaling():
    t = np.array([0, 8, 16, 24, 26, 28], dtype=np.int64) * HOUR_MS
    r = np.array([1.0, 2.0, 3.0, 4.0, 1.0, 1.0]) * 1e-4
    s = stats(t, r)
    assert s["sum1d"][3] == pytest.approx((2 + 3 + 4) * 1e-4)           # (T - 24h, T]: 0h excluded at T = 24h
    assert s["sum1d"][5] == pytest.approx((2 + 3 + 4 + 1 + 1) * 1e-4)   # T = 28h: (4h, 28h]
    assert s["rate8"][4] == pytest.approx(4e-4)                          # 2h interval scaled to 8h
    assert s["rate8"][3] == pytest.approx(4e-4)


def test_extremes_strict_sign_and_warmup():
    n = 400
    t = np.arange(n, dtype=np.int64) * 8 * HOUR_MS
    x = np.full(n, 1e-4)                                   # all ties at the baseline: never extreme
    side, _, _ = extremes(t, x)
    assert not side.any()
    x2 = x.copy()
    x2[300] = 5e-4
    x2[310] = -2e-4
    x2[5] = 9e-4                                           # inside the warm-up (fewer than 200 references)
    side, _, _ = extremes(t, x2)
    assert side[300] == -1 and side[310] == 1 and side[5] == 0
    x3 = np.full(n, 3e-4)
    x3[300] = 1e-4                                         # low tail but positive: no long
    assert extremes(t, x3)[0][300] == 0


def test_signal_uses_no_later_funding():
    f = _flat(300, seed=1)
    full = extremes(f.f_t, stats(f.f_t, f.f_rate)["sum1d"])[0]
    k = 600                                                # settlement index 600 = day 200
    rate2 = f.f_rate.copy()
    rate2[k + 1:] = np.random.default_rng(9).normal(0, 1e-3, rate2.size - k - 1)
    pert = extremes(f.f_t, stats(f.f_t, rate2)["sum1d"])[0]
    assert np.array_equal(full[:k + 1], pert[:k + 1])
    trunc = extremes(f.f_t[:k + 1], stats(f.f_t[:k + 1], f.f_rate[:k + 1])["sum1d"])[0]
    assert np.array_equal(full[:k + 1], trunc)


def test_trades_unchanged_when_prices_after_entry_change():
    f = _flat(400, seed=2)
    pb = period_bars(f, (_day(f, 120), _day(f, 399)))
    ev, _ = btc.events(f, None, "sum1d", None)
    tr, _ = btc.make_trades(f, ev, 24, pb)
    g = Flat(f.t0, f.O * 1.5, f.C * 0.7, f.MO, f.f_t, f.f_rate, {})
    tr2, _ = btc.make_trades(g, ev, 24, pb)
    assert [t[:3] for t in tr] == [t[:3] for t in tr2] and len(tr) > 10


# ------------------------------------------------------------------ fills and funding
def test_entry_is_the_bar_after_the_settlement_and_skips_its_funding():
    f = _flat(30, seed=3)
    T = int(f.f_t[30])
    e = f.bar_index(T) + 1
    assert f.t0 + e * BAR == T + BAR                       # first bar that starts after T
    x = e + 24 * 12 - 1
    f.f_rate[:] = 0.0
    f.f_rate[30] = 0.01                                    # the signal settlement itself
    p = price(f, -1, e, x)
    assert p["fund"] == 0.0
    f.f_rate[31] = 0.001                                   # T + 8 h, inside the hold: a short receives it
    p2 = price(f, -1, e, x)
    assert p2["fund"] < 0 and p2["net"] > p["net"]
    f.f_rate[33] = 0.002                                   # T + 24 h: exit is at T + 24 h + 5 m, so inside
    assert price(f, -1, e, x)["fund"] < p2["fund"]


def test_direction_twin_is_minus_costs():
    f = _flat(30, seed=4)
    e, x = 1000, 1000 + 287
    tw = direction_twin(f, e, x)
    assert -13e-4 < tw < -11e-4


# ------------------------------------------------------------------ metrics at T - 5 min
def _metrics(n_days=60, seed=0):
    t0 = 1_704_067_200_000
    idx = t0 + np.arange(n_days * 288, dtype=np.int64) * BAR
    rng = np.random.default_rng(seed)
    snaps = pd.DataFrame({"oi": 1e5 * np.exp(np.cumsum(rng.normal(0, 1e-3, idx.size))),
                          "ls": np.exp(np.cumsum(rng.normal(0, 1e-3, idx.size)))}, index=idx)
    return t0, snaps


def test_metrics_read_only_the_snapshot_stamped_t_minus_5m():
    t0, snaps = _metrics()
    T = np.array([t0 + 40 * DAY_MS + 8 * HOUR_MS], dtype=np.int64)
    m = Metrics(snaps)
    base_oi, base_ls = m.oi_change(T)[0], m.ls_lean(T)[0]
    later = snaps.copy()
    later.loc[later.index >= T[0], ["oi", "ls"]] *= 3.0     # snapshots stamped T and later
    m2 = Metrics(later)
    assert m2.oi_change(T)[0] == pytest.approx(base_oi) and m2.ls_lean(T)[0] == pytest.approx(base_ls)
    used = snaps.copy()
    used.loc[T[0] - BAR, ["oi", "ls"]] *= 3.0
    m3 = Metrics(used)
    assert m3.oi_change(T)[0] != pytest.approx(base_oi) and m3.ls_lean(T)[0] != pytest.approx(base_ls)
    gap = snaps.drop(index=[T[0] - BAR])
    assert np.isnan(Metrics(gap).oi_change(T)[0])


# ------------------------------------------------------------------ planted effect, twins and the shuffle
def test_planted_fade_is_found_and_the_shuffle_removes_it():
    f = _flat(700, seed=5)
    period = (_day(f, 100), _day(f, 699))
    pb = period_bars(f, period)
    ev, _ = btc.events(f, None, "sum1d", None)
    tr, _ = btc.make_trades(f, ev, 24, pb)
    g = plant(f, tr, 0.02)
    r = btc.score_variant(g, None, "B2_sum1d_24h", pb, reps=500)
    assert r["trades"] >= MIN_TRADES
    assert r["ci_rule_minus_twin_time_bp"][0] > 0 and r["ci_rule_minus_twin_dir_bp"][0] > 0
    assert r["mean_twin_dir_bp"] == pytest.approx(-12.0, abs=0.5)
    s = btc.score_variant(btc.shuffled(g), None, "B2_sum1d_24h", pb, reps=500)
    assert s["mean_rule_minus_twin_time_bp"] < 100                     # planted 200 bp is gone
    r0 = btc.score_variant(f, None, "B2_sum1d_24h", pb, reps=500)
    assert r0["ci_rule_minus_twin_time_bp"][0] < 0 < r0["ci_rule_minus_twin_time_bp"][1]


def test_shuffle_keeps_the_returns():
    f = _flat(20, seed=6)
    s = btc.shuffled(f)
    assert np.allclose(np.sort(np.diff(np.log(np.concatenate([[f.O[0]], f.C])))),
                       np.sort(np.diff(np.log(np.concatenate([[s.O[0]], s.C])))))
    assert not np.allclose(f.C, s.C)


# ------------------------------------------------------------------ cross-section
def _panel(days=200, coins=8, seed=0):
    from lmap.movers.data import Panel
    rng = np.random.default_rng(seed)
    t0 = 1_604_188_800_000                                  # 2020-11-01
    n = days * 24
    C = 50 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, coins)), axis=0))
    O = np.vstack([C[:1], C[:-1]])
    QV = np.full((n, coins), 1e9)
    f_t, f_rate = [], []
    for j in range(coins):
        t = t0 + np.arange(days * 3, dtype=np.int64) * 8 * HOUR_MS
        f_t.append(t)
        f_rate.append(ar_funding(t.size, seed=seed * 100 + j, base=0.0, phi=0.9, sd=1e-4))
    syms = [f"C{j}USDT" for j in range(coins)]
    return Panel(t0, syms, O, O.copy(), O.copy(), C, QV, f_t, f_rate, {})


def test_xs_picks_use_nothing_after_the_decision():
    from lmap.trendml.data import build
    p = _panel()
    st = build(p)
    d = 150
    s1, l1 = xs.picks(st, d, st.fund1)
    assert s1 and len(s1) <= xs.K and len(l1) <= xs.K
    assert all(st.fund1[d, j] > 0 for j in s1) and all(st.fund1[d, j] < 0 for j in l1)
    cut = p.t0 + d * DAY_MS
    p2 = dataclasses.replace(p, f_rate=[np.where(t > cut, 0.05, r) for t, r in zip(p.f_t, p.f_rate)])
    h = d * 24
    C2 = p.C.copy()
    C2[h:] *= 2.0
    O2 = p.O.copy()
    O2[h:] *= 2.0
    p2 = dataclasses.replace(p2, C=C2, O=O2)
    st2 = build(p2)
    assert xs.picks(st2, d, st2.fund1) == (s1, l1)
    assert xs.picks(st2, d, st2.fund7) == xs.picks(st, d, st.fund7)
    p3 = dataclasses.replace(p, f_rate=[np.where(t == cut, 0.05 * (j % 2 * 2 - 1), r)
                                        for j, (t, r) in enumerate(zip(p.f_t, p.f_rate))])
    assert xs.picks(build(p3), d, build(p3).fund1) != (s1, l1)      # the 00:00 settlement itself is used


def test_xs_variant_twins_and_funding():
    from lmap.trendml.data import build
    p = _panel(days=260, seed=1)
    st = build(p)
    period = (st.date(120), st.date(259))
    r = xs.score_variant(st, "X1_xs1d_K5_24h", period, reps=300)
    assert r["trades"] > 100
    assert r["mean_twin_dir_bp"] == pytest.approx(-12.0, abs=0.6)
    assert r["mean_funding_bp"] < 0                        # fading the funding sign receives funding on average
    days = xs.period_days(st, period, 24)
    assert days[-1] * 24 + xs.FILL_HOUR + 24 <= st.day(period[1]) * 24 + 23
    sh = xs.shuffled_panel(p)
    j = 3
    a = np.sort(np.diff(np.log(p.C[:, j])))
    b = np.sort(np.diff(np.log(sh.C[:, j])))
    assert np.allclose(a, b)


# ------------------------------------------------------------------ the pre-registration and the code agree
def test_preregistration_matches_the_code():
    import tomllib

    from lmap.config import ROOT
    from lmap.crowd.score import BLOCK_DAYS, INTERVAL, REPS
    from lmap.crowd.signals import MIN_REF, Q_HI, Q_LO, REF_DAYS

    pr = tomllib.loads((ROOT / "crowd" / "preregistration.toml").read_text(encoding="utf-8"))["crowd"]
    v = pr["variants"]
    assert set(v) == set(btc.B_VARIANTS) | set(xs.X_VARIANTS)
    for n, (stat, hold, _) in btc.B_VARIANTS.items():
        assert v[n]["statistic"] == stat and v[n]["hold_hours"] == hold
    for n, (_, hold, cap) in xs.X_VARIANTS.items():
        assert v[n]["hold_hours"] == hold and v[n]["capital_usdt"] == cap and v[n]["notional_usdt"] == xs.NOTIONAL
    assert pr["scoring"]["interval"] == INTERVAL == 1 - 0.05 / 8
    assert "30 calendar days, 10,000 reps" in pr["scoring"]["bootstrap"] and BLOCK_DAYS == 30 and REPS == 10_000
    assert "90 days" in pr["signal"]["reference"] and REF_DAYS == 90 and MIN_REF == 200
    assert "95th percentile" in pr["signal"]["crowded_long"] and Q_HI == 0.95 and Q_LO == 0.05
    assert pr["periods"]["train"] == ["2020-12-01", "2024-12-31"] and pr["periods"]["test"] == ["2025-01-01", "2026-10-31"]
    assert xs.K == 5 and xs.TOP_N == 50 and xs.FILL_HOUR == 1


# ------------------------------------------------------------------ verdict and refusals
def _res(n, mean, lo, years=(1.0, 1.0), dd=0.05):
    return {"trades": n, "mean_net_bp": mean, "ci_net_bp": [lo, 99], "ci_rule_minus_twin_dir_bp": [lo, 99],
            "ci_rule_minus_twin_time_bp": [lo, 99], "per_year_usdt": {"2025": years[0], "2026": years[1]},
            "max_drawdown_frac": dd}


def test_verdict_rules():
    tr = {"mean_net_bp": 5.0}
    assert verdict(_res(40, 20, 3), tr, 0.2, ["2025", "2026"])["verdict"] == "pass"
    assert verdict(_res(29, 20, 3), tr, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict(_res(29, -20, -30), tr, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict(_res(30, -1, -30), tr, 0.2, ["2025", "2026"])["verdict"] == "fail"
    assert verdict(_res(40, 20, -3), tr, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict(_res(40, 20, 3, dd=0.3), tr, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict(_res(40, 20, 3, dd=0.3), tr, None, ["2025", "2026"])["verdict"] == "pass"
    assert verdict(_res(40, 20, 3, years=(1, -1)), tr, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"


def test_test_scoring_refuses_without_the_owner_yes(tmp_path, monkeypatch):
    import lmap.crowd.__main__ as cm
    pr = tmp_path / "preregistration.toml"
    pr.write_text('[crowd.periods]\ntrain = ["2020-12-01", "2024-12-31"]\ntest = ["2025-01-01", "2026-10-31"]\n'
                  '[crowd.replication]\nsymbols = ["ETHUSDT"]\n[amendments]\n', encoding="utf-8")
    log = tmp_path / "log.jsonl"
    monkeypatch.setattr(cm, "PREREG", pr)
    monkeypatch.setattr(cm, "TEST_LOG", log)
    assert cm.run_test("x") == 2
    assert cm.run_replicate("ETHUSDT", "x", False) == 2
    assert cm.run_replicate("XRPUSDT", "x", False) == 2
    assert not log.exists()
