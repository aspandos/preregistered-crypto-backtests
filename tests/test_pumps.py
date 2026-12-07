"""Synthetic tests for the pump study (pumps/anatomy_plan.toml, pumps/preregistration.toml [tests]).
No network, no real data."""
from __future__ import annotations

import numpy as np
import pytest

from lmap.movers.data import HOUR_MS, Panel, ms
from lmap.pumps.features import FEATURES, build, find_events, label_ret, near_mask

T0 = ms("2020-11-01")
H8 = 8 * HOUR_MS


def make_panel(prices: dict, funding: dict | None = None, qv: float = 2e6, seed: int = 0) -> Panel:
    syms = sorted(prices)
    n = len(next(iter(prices.values())))
    S = len(syms)
    rng = np.random.default_rng(seed)
    C = np.column_stack([np.asarray(prices[s], float) for s in syms])
    O = np.vstack([C[:1], C[:-1]])
    O = np.where(np.isfinite(O), O, C)
    H = np.fmax(O, C) * (1 + 0.002 * rng.random((n, S)))
    L = np.fmin(O, C) * (1 - 0.002 * rng.random((n, S)))
    QV = np.where(np.isfinite(C), qv * (0.5 + rng.random((n, S))), np.nan)
    funding = funding or {}
    f_t = [np.asarray(funding.get(s, ([], []))[0], np.int64) for s in syms]
    f_r = [np.asarray(funding.get(s, ([], []))[1], float) for s in syms]
    return Panel(T0, syms, O, H, L, C, QV, f_t, f_r)


def walk(n, seed, sd=0.01, start=1.0):
    rng = np.random.default_rng(seed)
    return start * np.exp(np.cumsum(rng.normal(0, sd, n)))


def eight_hourly(n_hours, seed):
    rng = np.random.default_rng(seed)
    t = T0 + np.arange(0, n_hours, 8) * HOUR_MS
    return t, rng.normal(0, 2e-4, t.size)


def test_features_read_only_rows_before_h():
    n = 24 * 60
    prices = {"AAAUSDT": walk(n, 1), "BBBUSDT": walk(n, 2), "BTCUSDT": walk(n, 3, start=100)}
    fund = {s: eight_hourly(n, k) for k, s in enumerate(prices)}
    p1 = make_panel(prices, fund)
    h0 = 24 * 45 + 5
    p2 = make_panel(prices, fund)
    rng = np.random.default_rng(9)
    for a in (p2.O, p2.H, p2.L, p2.C, p2.QV):
        a[h0:] *= 1 + rng.random(a[h0:].shape)
    t_h0 = T0 + h0 * HOUR_MS
    for j in range(len(p2.symbols)):
        late = p2.f_t[j] >= t_h0                              # every settlement at or after the time of h0
        p2.f_rate[j] = np.where(late, p2.f_rate[j] - 0.01, p2.f_rate[j])
    F1, F2 = build(p1), build(p2)
    for name in FEATURES:
        a, b = F1.X[name][:h0 + 1], F2.X[name][:h0 + 1]
        assert np.array_equal(np.isnan(a), np.isnan(b)), name
        assert np.allclose(a[np.isfinite(a)], b[np.isfinite(b)]), name
    assert np.array_equal(F1.elig()[:h0 + 1], F2.elig()[:h0 + 1])
    # and something does change after h0, so the test can fail
    assert not np.allclose(np.nan_to_num(F1.X["r24"][h0 + 2:]), np.nan_to_num(F2.X["r24"][h0 + 2:]))


def test_funding_settled_at_h_is_not_known_at_h():
    n = 24 * 20
    t, r = eight_hourly(n, 0)
    p = make_panel({"AAAUSDT": walk(n, 1)}, {"AAAUSDT": (t, r)})
    F = build(p)
    h = 24 * 10 + 8                                   # a settlement time (08:00)
    k = int(np.where(t == T0 + h * HOUR_MS)[0][0])
    assert F.X["f_last8"][h, 0] == pytest.approx(r[k - 1], rel=1e-5)
    assert F.X["f_last8"][h + 1, 0] == pytest.approx(r[k], rel=1e-5)
    assert F.X["f_int"][h, 0] == 8


def test_label_is_max_close_in_next_24h_over_last_close():
    n = 24 * 10
    c = np.full(n, 10.0)
    c[100] = 13.0                                     # +30% at one close
    p = make_panel({"AAAUSDT": c})
    Y = label_ret(p.C, 24)[:, 0]
    assert Y[100] == pytest.approx(0.3)               # window [100, 123] includes the close at 100; ref C[99]
    assert Y[77] == pytest.approx(0.3)                # window [77, 100]
    assert Y[76] == pytest.approx(0.0)                # window [76, 99] misses it
    assert Y[101] == pytest.approx(10 / 13 - 1)      # ref is the 13 close; later closes are 10
    assert np.isnan(Y[n - 23])                        # window leaves the panel


def test_event_first_crossing_repeats_and_eligibility():
    n = 24 * 40
    c = walk(n, 5, sd=0.002, start=1.0)
    t1 = 24 * 20
    c[t1:] *= 1.6                                     # +60% at close t1, stays up
    c[t1 + 200:] *= 1.6                               # a second jump more than 168 h later
    p = make_panel({"AAAUSDT": c})
    F = build(p)
    ev = find_events(p.C, F.elig(), 0.5)
    assert list(ev.t) == [t1, t1 + 200]
    assert ev.studied.all()
    assert ev.repeats[0] == 23                        # closes t1+1 .. t1+23 still show +60% over 24 h
    # a jump in the first days of a coin's life is not studied (fewer than 150 of 168 bars before h_e)
    c2 = np.full(n, np.nan)
    c2[24 * 30:] = walk(n - 24 * 30, 6, sd=0.002)
    c2[24 * 30 + 48:] *= 2.0
    p2 = make_panel({"AAAUSDT": c, "NEWUSDT": c2})
    F2 = build(p2)
    ev2 = find_events(p2.C, F2.elig(), 0.5)
    j_new = p2.symbols.index("NEWUSDT")
    assert ev2.t[ev2.j == j_new].tolist() == [24 * 30 + 48]
    assert not ev2.studied[ev2.j == j_new].any()


def test_volume_floor_and_near_mask():
    n = 24 * 20
    p = make_panel({"AAAUSDT": walk(n, 7)}, qv=1e4)  # about 0.24M USDT a day
    F = build(p)
    assert not F.elig().any()
    assert F.elig(1e5).any()
    c = np.full(n, 10.0)
    c[300:] = 20.0
    near = near_mask(c[:, None], 0.3, half=10)[:, 0]
    assert near[300 - 23] and near[300 - 23 + 10] and near[300 - 23 - 10]
    assert not near[300 - 23 - 11]


def test_anatomy_runs_end_to_end_on_a_synthetic_panel():
    from lmap.pumps import anatomy as A

    n = 24 * 120
    prices, fund = {}, {}
    for k in range(6):
        c = walk(n, 10 + k, sd=0.01)
        for d in (40 + 7 * k, 90 - 5 * k):
            c[24 * d + 7:] *= 1.8 if k % 2 else 1.4
        prices[f"C{k}USDT"] = c
        fund[f"C{k}USDT"] = eight_hourly(n, k)
    prices["BTCUSDT"] = walk(n, 99, start=100)
    p = make_panel(prices, fund)
    F = build(p)
    res = A.run(p, F, log=lambda s: None)
    assert res["counts"]["0.5"]["studied"] >= 3
    assert set(res["setups"]) >= {"quiet", "quiet_lowvol_negfund", "all_eligible"}
    assert "r24" in res["before"] and "r24" in res["hazard"]


# ---------------------------------------------------------------------------------------------- phase 2
from lmap.movers.engine import Costs, trade as movers_trade  # noqa: E402
from lmap.pumps import book as B  # noqa: E402
from lmap.pumps import predict as P  # noqa: E402
from lmap.pumps.features import label_ret as _label  # noqa: E402

SMALL = {**P.GBT_CFG, "min_leaf": 5, "n_trees": 60}


def pump_panel(days=560, coins=24, seed=0, rate=0.02):
    """Random-walk coins; on some days a coin jumps +80% at 05:00 UTC and stays up."""
    rng = np.random.default_rng(seed)
    n = days * 24
    prices, jumps = {}, {}
    for k in range(coins):
        lr = rng.normal(0, 0.006, n)
        jd = np.where(rng.random(days) < rate)[0]
        jd = jd[jd > 10]
        for d in jd:
            lr[d * 24 + 5] += np.log(1.8)
        prices[f"C{k:02d}USDT"] = 10 * np.exp(np.cumsum(lr))
        jumps[f"C{k:02d}USDT"] = jd
    prices["BTCUSDT"] = walk(n, 999, sd=0.003, start=100)
    return make_panel(prices), jumps


def test_fit_cells_are_purged_and_every_4th_hour():
    elig = np.ones((24 * 40, 3), bool)
    Y = np.zeros((24 * 40, 3))
    r, c = P.fit_cells(elig, Y, first_h=10, cutoff_h=24 * 30)
    assert r.max() + P.PURGE_H <= 24 * 30
    assert np.all((r - 10) % 4 == 0)
    assert set(np.unique(c)) == {0, 1, 2}


def test_walk_forward_fits_only_before_each_year_and_scores_that_year():
    p, _ = pump_panel(days=470)
    F = build(p)
    Y = _label(p.C)
    S = P.walk_forward(p, F, F.elig(), Y, 0.5, [2021, 2022], "2022-02-13", cfg=SMALL, log=lambda s: None)
    for info in S.fits:
        cut = p.index(f"{info['year']}-01-01")
        assert info["cutoff_h"] == cut and info["last_row_h"] + 24 <= cut
    assert S.hours[0] == p.index("2021-01-01") and S.hours[-1] == p.index("2022-02-13")
    assert np.all((S.hours - p.index("2021-01-01")) % 24 == 0)


def test_top_k_ties_by_symbol_and_precision_counts():
    cols = np.array([5, 2, 9, 1])
    score = np.array([1.0, 3.0, 3.0, 0.5])
    assert P.top_k(cols, score, 2).tolist() == [2, 9]
    Y = np.full((50, 10), 0.0)
    Y[24, 2] = 0.6                                       # one pick pumps
    Y[24, 7] = 0.7                                       # one non-pick pumps
    S = P.Scores(np.array([24]), [np.arange(10)], [np.arange(10)[::-1].astype(float)])  # col 0 scores highest
    d = P.precision(S, Y, 3, 0.5)                        # picks 0, 1, 2
    assert d["a_hit"][0] == 1 and d["a_n"][0] == 3 and d["b_hit"][0] == 2 and d["b_n"][0] == 10


def test_planted_input_is_found_and_random_input_is_not():
    p, jumps = pump_panel(days=560, coins=30, rate=0.03)
    F = build(p)
    Y = _label(p.C)
    rng = np.random.default_rng(1)
    # a planted continuous input that carries the label (a deliberate test leak). A 0/1 input wouldn't do: the house
    # GBT bins inputs at 32 quantiles, so a value that is 1 in under 1/32 of the rows can't be split on.
    F.X["f_chg24"] = np.where(np.isfinite(Y), Y, 0.0).astype(np.float32)
    S = P.walk_forward(p, F, F.elig(), Y, 0.5, [2022], "2022-05-31", cfg=SMALL, log=lambda s: None)
    d = P.precision(S, Y, 1, 0.5)
    days_with_pump = d["b_hit"] > 0
    assert d["a_hit"][days_with_pump].mean() > 0.6
    assert d["a_hit"].sum() / d["a_n"].sum() > 10 * d["b_hit"].sum() / d["b_n"].sum()
    for k in P.INPUTS:                                   # now nothing but noise
        F.X[k] = rng.random(F.X[k].shape).astype(np.float32)
    S2 = P.walk_forward(p, F, F.elig(), Y, 0.5, [2022], "2022-05-31", cfg=SMALL, log=lambda s: None)
    d2 = P.precision(S2, Y, 10, 0.5)
    prec, base = d2["a_hit"].sum() / d2["a_n"].sum(), d2["b_hit"].sum() / d2["b_n"].sum()
    assert abs(prec - base) < 0.03


def test_h24_equals_movers_trade_and_tp_and_gap_exits():
    n = 24 * 12
    c = walk(n, 3, sd=0.004, start=10.0)
    T = 24 * 9
    c2 = c.copy()
    c2[T + 6:] *= 1.5                                    # close at T+6 is 1.5x: TP fires there
    t, r = eight_hourly(n, 1)
    p = make_panel({"AAAUSDT": c, "BBBUSDT": c2}, {"AAAUSDT": (t, r), "BBBUSDT": (t, r)})
    F = build(p)
    costs = Costs()
    sig, v7 = float(F.X["rv24"][T, 0]), float(F.v7[T, 0])
    slip = costs.slippage(sig, v7)
    mine = B.one(p, F, 0, T, "H24", costs)
    ref = movers_trade(p, 0, T, 1, 24, 0.0, sig, slip, costs.fee)
    for k in ("gross", "fee", "fund", "net"):
        assert mine[k] == pytest.approx(ref[k], abs=1e-12)
    tp = B.one(p, F, 1, T, "TP", costs)
    assert tp["reason"] == "tp" and tp["x_open"] == T + 7
    assert tp["gross"] == pytest.approx(p.O[T + 7, 1] / p.O[T, 1] - 1)
    p.O[T + 24, 0] = np.nan                              # the exit open is missing: sell at the last close
    g = B.one(p, F, 0, T, "H24", costs)
    assert g["reason"] == "gap" and g["gross"] == pytest.approx(p.C[T + 23, 0] / p.O[T, 0] - 1)


def test_direction_twin_is_minus_costs_on_a_flat_price_and_coin_twin_uses_eligible_coins():
    n = 24 * 12
    p = make_panel({"AAAUSDT": np.full(n, 10.0), "BBBUSDT": walk(n, 4)})
    p.H[:, 0] = 10.0
    p.L[:, 0] = 10.0
    F = build(p)
    costs = Costs()
    T = 24 * 9
    x = B.one(p, F, 0, T, "H24", costs)
    s = x["s"]
    rt = 2 * s + costs.fee * ((1 + s) + (1 - s))      # long and short pay the same round trip on a flat price
    assert x["twin_dir"] == pytest.approx(-rt, rel=1e-6)
    S = P.Scores(np.array([T]), [np.array([0])], [np.array([1.0])])   # only coin 0 eligible that day
    v = B.Version("t", "M50", 1, "H24")
    tr = B.run_book(p, F, F.elig(), S, v, costs, path=False)
    assert tr[0]["twin_coin"] == pytest.approx(tr[0]["net"])


def test_book_on_random_walks_loses_about_the_costs():
    p, _ = pump_panel(days=200, coins=30, rate=0.0)
    F = build(p)
    elig = F.elig()
    hours = P.day_hours(p, "2021-01-01", "2021-05-31")
    rng = np.random.default_rng(5)
    S = P.Scores(hours, [np.where(elig[h])[0] for h in hours], [rng.random(elig[h].sum()) for h in hours])
    tr = B.run_book(p, F, elig, S, B.Version("t", "M50", 10, "H24"), path=False)
    t = B.frame(tr, p)
    cost = (t["fee"] + t["s"] * 2).mean()
    assert abs(t["net"].mean() + cost) < 0.004          # 24 h returns of sd ~3% average out to within 40 bp
    assert abs((t["net"] - t["twin_coin"]).mean()) < 0.004


# ---------------------------------------------------------------------------------------------- dumps
from lmap.pumps import dumps as D  # noqa: E402
from lmap.pumps.features import label_drop, recent_pump  # noqa: E402


def test_dump_events_label_and_recent_pump():
    n = 24 * 40
    c = np.full(n, 10.0) * np.exp(np.random.default_rng(1).normal(0, 0.002, n))
    t1 = 24 * 20 + 5
    c[t1:] *= 0.6                                        # -40% at close t1
    c[t1 + 30:] *= 0.65                                  # again within 168 h: a repeat
    p = make_panel({"AAAUSDT": c, "BBBUSDT": walk(n, 2)})
    F = build(p)
    ev = find_events(p.C, F.elig(), 0.30, down=True)
    k = ev.j == 0
    assert ev.t[k].tolist() == [t1] and ev.repeats[k].tolist() and ev.repeats[k][0] >= 1 and ev.studied[k][0]
    Yd = label_drop(p.C, 24)
    h = t1 - 10                                          # the window [h, h + 23] holds close t1
    assert Yd[h, 0] == pytest.approx(1 - p.C[t1:h + 24, 0].min() / p.C[h - 1, 0])
    assert Yd[t1 - 24, 0] < 0.30 <= Yd[t1 - 23, 0]       # the drop enters the window only at h = t1 - 23
    up = np.full(n, 10.0)
    up[300:] = 14.0                                      # closes 300..323 are +40% over the close 24 h before
    rp = recent_pump(up[:, None])
    assert not rp[300, 0] and rp[301, 0] and rp[323 + 168, 0] and not rp[323 + 169, 0]


def test_dump_classes_post_pump_and_market_wide():
    n = 24 * 80
    prices = {f"Q{k}USDT": walk(n, 40 + k, sd=0.004, start=10.0) for k in range(4)}
    a = walk(n, 7, sd=0.004, start=10.0)
    a[24 * 50:] *= 1.5                                   # pump, then a dump two days later
    a[24 * 52 + 3:] *= 0.6
    prices["AAAUSDT"] = a
    btc = walk(n, 8, sd=0.002, start=100.0)
    btc[24 * 65:] *= 0.9                                 # BTC -10% the day BBB dumps
    b = walk(n, 9, sd=0.004, start=10.0)
    b[24 * 65 + 2:] *= 0.6
    prices["BBBUSDT"], prices["BTCUSDT"] = b, btc
    p = make_panel(prices)
    F = build(p)
    ev = find_events(p.C, F.elig(), 0.30, down=True)
    df = D.classify(p, F, ev, cut=1.0, rp=recent_pump(p.C))
    cls = dict(zip(df["symbol"], df["cls"]))
    assert cls["AAAUSDT"] == "post_pump" and cls["BBBUSDT"] == "market_wide"
    res = D.run(p, F, log=lambda s: None)
    assert res["classes"]["events"] >= 2 and "crowded_longs" in res["setups"]


def test_hourly_scores_equal_the_daily_walk_forward_and_stay_in_their_year():
    p, _ = pump_panel(days=470)
    F = build(p)
    Y = _label(p.C)
    elig = F.elig()
    S = P.walk_forward(p, F, elig, Y, 0.5, [2021, 2022], "2022-02-13", cfg=SMALL, log=lambda s: None)
    A, fits = P.walk_forward_hourly(p, F, elig, Y, 0.5, [2021, 2022], "2022-02-13", cfg=SMALL, log=lambda s: None)
    S2 = P.daily_scores(A, elig, S.hours)
    for i in range(len(S.hours)):
        assert np.array_equal(S.cols[i], S2.cols[i]) and np.array_equal(S.score[i], S2.score[i])
    a, b = p.index("2021-01-01"), p.index("2022-02-13") + 24
    assert np.isnan(A[:a]).all() and np.isnan(A[b:]).all()
    assert np.isfinite(A[a:b][elig[a:b]]).all() and np.isnan(A[a:b][~elig[a:b]]).all()
    assert [f["cutoff_h"] for f in fits] == [a, p.index("2022-01-01")]


def test_short_book_mirrors_the_long_and_receives_positive_funding():
    n = 24 * 12
    t = T0 + np.arange(0, n, 8) * HOUR_MS
    fund = (t, np.full(t.size, 1e-3))                    # longs pay 0.1% every 8 h
    p = make_panel({"AAAUSDT": np.full(n, 10.0), "BBBUSDT": walk(n, 4)}, {"AAAUSDT": fund, "BBBUSDT": fund})
    p.H[:, 0] = 10.0
    p.L[:, 0] = 10.0
    F = build(p)
    costs = Costs()
    T = 24 * 9
    lo, sh = B.one(p, F, 0, T, "H24", costs), B.one(p, F, 0, T, "H24", costs, d=-1)
    assert sh["fund"] > 0 and lo["fund"] < 0
    assert sh["fund"] == pytest.approx(-lo["fund"], rel=0.01)
    assert sh["net"] == pytest.approx(-sh["fee"] - 2 * sh["s"] + sh["fund"], abs=1e-6)
    lo1, sh1 = B.one(p, F, 1, T, "H24", costs), B.one(p, F, 1, T, "H24", costs, d=-1)
    assert sh1["gross"] == pytest.approx(-lo1["gross"])
    with pytest.raises(ValueError):
        B.one(p, F, 0, T, "TP", costs, d=-1)
