"""lmap.costrecheck on synthetic inputs: the recharge arithmetic, the bulk model reader against lmap.costs.book.cost,
the coin groups and the trade-file reader. No real data, no network."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from lmap import costrecheck as R
from lmap.costs import book, spread

COIN = "TESTUSDT"


def ms(s: str) -> int:
    return int(pd.Timestamp(s, tz="UTC").value // 10**6)


# ---------------------------------------------------------------------------------------------- arithmetic
def test_recompute_matches_the_fill_arithmetic():
    rng = np.random.default_rng(0)
    for _ in range(200):
        o, d = rng.uniform(0.01, 5e4), int(rng.choice([-1, 1]))
        raw = o * np.exp(rng.normal(0, 0.05))
        c_e, c_x, fee = rng.uniform(0, 0.003), rng.uniform(0, 0.003), 0.0005
        N = 1000.0
        pe, px = o * (1 + d * c_e), raw * (1 - d * c_x)
        Q = N / pe
        fund_usdt = rng.normal(0, 1.0)                     # received, at size Q
        net_ref = (d * (px - pe) * Q - fee * (pe + px) * Q + fund_usdt) / N
        gross = d * (raw / o - 1)
        net, fees, slip, fund = R.recompute(gross, d, c_e, c_x, fee, fee, fund_usdt / N, c_e)
        assert net == pytest.approx(net_ref, abs=1e-13)
        assert fees == pytest.approx(fee * (pe + px) * Q / N, abs=1e-13)
        assert slip == pytest.approx(gross - d * (px - pe) * Q / N, abs=1e-13)
        # a different entry cost scales the funding with the size
        _, _, _, fund2 = R.recompute(gross, d, 0.001, c_x, fee, fee, fund_usdt / N, c_e)
        Q2 = N / (o * (1 + d * 0.001))
        assert fund2 == pytest.approx(fund_usdt / N * Q2 / Q, rel=1e-12)


def test_recompute_maker_entry():
    o, raw, d, s = 10.0, 10.3, 1, 0.0007
    N, pe = 1000.0, 10.0
    px = raw * (1 - d * s)
    Q = N / pe
    ref = (d * (px - pe) * Q - (0.0002 * pe + 0.0005 * px) * Q) / N
    net, *_ = R.recompute(d * (raw / o - 1), d, 0.0, s, 0.0002, 0.0005, 0.0, 0.0)
    assert net == pytest.approx(ref, abs=1e-14)


# ---------------------------------------------------------------------------------------------- the walk
def test_walk_vec_equals_book_walk():
    rng = np.random.default_rng(1)
    n, L = 3000, len(R.ABS_LEVELS)
    D = np.cumsum(rng.lognormal(10, 2, (n, L)), axis=1)
    D[rng.random((n, L)) < 0.15] *= rng.uniform(0.2, 1.0)          # lower medians: flat or falling bands
    V = rng.random((n, L)) > 0.2
    q = rng.choice([0.0, -5.0, 1e2, 1e3, 1e4, 1e6, 1e9], n) * rng.uniform(0.5, 2.0, n)
    w = R.walk_vec(D, V, q)
    for k in range(n):
        ref = book.walk(R.ABS_LEVELS[V[k]], D[k, V[k]], float(q[k])) if V[k].any() or q[k] <= 0 else None
        if ref is None:
            assert np.isnan(w[k])
        else:
            assert w[k] == pytest.approx(ref, rel=1e-12, abs=1e-18)


# ---------------------------------------------------------------------------------------------- the model reader
def _write_tables(broot, sroot, rng):
    """Two months of half-hour points for COIN, with missing points, thin levels, frozen and stuck sides, and a
    spread table that lacks some points."""
    pts = np.arange(ms("2024-01-30 00:00"), ms("2024-02-02 00:00") + 1, R.HALF_MS, dtype=np.int64)
    pts = pts[rng.random(len(pts)) > 0.1]                              # missing points
    k, L = len(pts), len(book.LEVELS)
    med = np.empty((k, L))
    for cols in (R.ASK_COLS, R.BID_COLS):
        med[:, cols] = np.cumsum(rng.lognormal(11, 1.5, (k, len(cols))), axis=1)
    med[rng.random((k, L)) < 0.05] = np.nan
    cnt = rng.integers(20, 60, (k, L)).astype(np.int16)
    sn = rng.integers(25, 60, (k, 2)).astype(np.int16)
    frz = (rng.random((k, 2)) < 0.15) * sn
    stk = ((rng.random((k, 2)) < 0.15) * sn).astype(np.int16)
    month = pd.to_datetime(pts - 60_000, unit="ms").strftime("%Y-%m").to_numpy()
    for m in np.unique(month):
        sel = month == m
        path = book.path_for(broot, "TESTUSDT", m)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, meta=np.array(json.dumps({"version": book.VERSION})), t=pts[sel], med=med[sel],
                            cnt=cnt[sel], sn=sn[sel], frz=frz[sel].astype(np.int16), stk=stk[sel])
        have = sel & (rng.random(k) > 0.2)
        sp = spread.table_path(sroot, "TESTUSDT", m)
        sp.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(sp, meta=np.array(json.dumps({"version": spread.MODEL_VERSION})), t=pts[have],
                            hs=rng.uniform(1e-6, 5e-4, have.sum()), src=rng.integers(0, 3, have.sum()).astype(np.int8))
    return pts


def test_side_costs_equal_book_cost(tmp_path):
    rng = np.random.default_rng(2)
    broot, sroot = tmp_path / "book", tmp_path / "spread"
    _write_tables(broot, sroot, rng)
    tab = R.CoinTable(COIN, broot, sroot)
    T = rng.integers(ms("2024-01-29 20:00"), ms("2024-02-02 03:00"), 2000)
    T[:20] = ms("2024-02-01 00:00") + np.arange(20)                    # the point stored in the previous month
    side = rng.choice([-1, 1], len(T))
    Q = rng.choice([1e3, 1e4, 1e6, 1e10], len(T))
    got = R.side_costs(tab, T, side, Q)
    n_none = 0
    for k in range(len(T)):
        ref = book.cost(COIN, int(T[k]), "buy" if side[k] > 0 else "sell", float(Q[k]), root=broot,
                        spread_root=sroot)
        if ref is None:
            n_none += 1
            assert np.isnan(got["walk"][k])
            pt = book.point(COIN, int(T[k]), broot)
            want = 1 if pt is None else (2 if not pt[2][int(side[k] > 0)] else 3)
            assert got["why"][k] == want
        else:
            assert got["why"][k] == 0
            assert got["walk"][k] == pytest.approx(ref.walk, rel=1e-12, abs=1e-18)
            assert got["hs"][k] == ref.half_spread
            assert R.SRC_NAMES[got["src"][k]] == ref.spread_source
    assert 0 < n_none < len(T)                                         # both cases were exercised


def test_walk_without_the_02_level(tmp_path):
    """The resolution side check: use_02=False is book.walk over the valid levels other than ±0.2%."""
    rng = np.random.default_rng(4)
    broot, sroot = tmp_path / "book", tmp_path / "spread"
    _write_tables(broot, sroot, rng)
    tab = R.CoinTable(COIN, broot, sroot)
    i = np.arange(len(tab.t))
    found = np.ones(len(i), bool)
    for side, cols, s in ((1, R.ASK_COLS, 1), (-1, R.BID_COLS, 0)):
        q = np.full(len(i), 5e4)
        got = tab.walk(i, found, np.full(len(i), side), q, use_02=False)
        for k in i:
            v = (tab.cnt[k, cols] >= book.MIN_SNAPSHOTS) & np.isfinite(tab.med[k, cols])
            v[np.abs(R.ABS_LEVELS - 0.2) < 1e-9] = False
            ref = book.walk(R.ABS_LEVELS[v], tab.med[k, cols][v], 5e4) if (tab.ok[k, s] and v.any()) else None
            assert (ref is None and np.isnan(got[k])) or got[k] == pytest.approx(ref, rel=1e-12)


def test_charge_counts_unmeasured_and_keeps_charged_numbers(tmp_path):
    rng = np.random.default_rng(3)
    broot, sroot = tmp_path / "book", tmp_path / "spread"
    _write_tables(broot, sroot, rng)
    n = 400
    entry = rng.integers(ms("2024-01-30 01:00"), ms("2024-02-01 12:00"), n)
    df = pd.DataFrame({"coin": COIN, "d": rng.choice([-1, 1], n), "entry_ms": entry,
                       "exit_ms": entry + 4 * R.HOUR_MS, "gross": rng.normal(0, 0.02, n), "fee_e": R.FEE,
                       "fee_x": R.FEE, "c_e_used": 0.0003, "c_x_used": 0.0003, "fund": 0.0, "notional": 1000.0,
                       "reason": "time", "study": "x", "version": "v", "period": "train"})
    df["net_used"], *_ = R.recompute(df["gross"], df["d"], 0.0003, 0.0003, R.FEE, R.FEE, 0.0, 0.0003)
    df["twin_used"] = -0.0016
    out = R.charge(df, R.Tables(2, broot, sroot))
    assert (out["reprod_err"] < 1e-15).all()
    m = out["measured"].to_numpy()
    assert 0 < m.sum() < n
    assert out.loc[~m, "net_meas"].isna().all()
    tab = R.CoinTable(COIN, broot, sroot)
    sub = out[m].head(30)
    for _, r in sub.iterrows():
        e = book.cost(COIN, int(r.entry_ms), "buy" if r.d > 0 else "sell", 1000.0, broot, sroot)
        x = book.cost(COIN, int(r.exit_ms), "sell" if r.d > 0 else "buy", 1000.0 * (1 + r.d * r.gross), broot, sroot)
        ref, *_ = R.recompute(r.gross, r.d, e.half_spread + e.walk, x.half_spread + x.walk, R.FEE, R.FEE, 0.0, 0.0003)
        assert r.net_meas == pytest.approx(float(ref), abs=1e-14)
    assert len(tab.t)
    s = R.summarize(out, ["version"]).iloc[0]
    assert s["trades"] == n and s["measured"] + s["not_measured"] == n
    assert s["src_measured"] + s["src_fitted"] + s["src_floor"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------------------------- groups
def test_coin_groups_use_the_previous_month_and_new_listings():
    alts = [f"A{k:02d}USDT" for k in range(60)]
    rows = []
    for m, scale in (("2024-01", 1.0), ("2024-02", -1.0)):            # February reverses the order
        rows += [{"coin": "BTCUSDT", "month": m, "quote_volume": 1e3, "first_ms": ms("2020-11-01")},
                 {"coin": "ETHUSDT", "month": m, "quote_volume": 1e3, "first_ms": ms("2020-11-01")}]
        rows += [{"coin": c, "month": m, "quote_volume": 1e6 + scale * k * 1e3, "first_ms": ms("2021-01-01")}
                 for k, c in enumerate(alts)]
    rows.append({"coin": "NEWUSDT", "month": "2024-02", "quote_volume": 1e9, "first_ms": ms("2024-02-10")})
    ranks, listing = R.coin_groups(pd.DataFrame(rows))
    # March ranks come from February volumes: NEW is the biggest, A00 the biggest alt, A59 the smallest
    t = ms("2024-03-05")
    g = R.group_of(np.array(["BTCUSDT", "A59USDT", "A00USDT", "NEWUSDT"]), np.full(4, t), ranks, listing)
    assert list(g) == ["BTC and ETH", "smaller", "rest of top 10", "new listing (first 90 days)"]
    # February ranks come from January, where the order is the other way round
    g = R.group_of(np.array(["A59USDT", "A00USDT", "A45USDT"]), np.full(3, ms("2024-02-05")), ranks, listing)
    assert list(g) == ["rest of top 10", "smaller", "top 11-50"]
    # after 90 days NEW gets its rank group (here no ranks for June: smaller); BTC never counts as new
    assert R.group_of(np.array(["NEWUSDT"]), np.array([ms("2024-06-01")]), ranks, listing)[0] == "smaller"


# ---------------------------------------------------------------------------------------------- trade files
def test_load_reads_times_and_exits(tmp_path):
    t0 = R.GRID_T0
    T = np.array([100, 200, 300, 400])
    xb = np.array([103, 210, 300, 405])
    df = pd.DataFrame({"symbol": "XUSDT", "j": 0, "T": T, "d": [1, -1, 1, -1],
                       "reason": ["time", "stop", "tp", "gap"], "gross": [0.01, -0.02, 0.003, 0.0],
                       "fee": 0.001, "slip": 0.0006, "fund": 0.0, "net": 0.0, "twin": 0.0, "s": 0.0003, "xb": xb,
                       "time": pd.to_datetime(t0 + T * R.HOUR_MS, unit="ms", utc=True)})
    df["net"], *_ = R.recompute(df["gross"], df["d"], 0.0003, 0.0003, R.FEE, R.FEE, 0.0, 0.0003)
    (tmp_path / "out").mkdir()
    df.to_csv(tmp_path / "out" / "x.csv", index=False)
    got = R.load(R.Source("volbot", "v", "train", "out/x.csv", "movers"), tmp_path)
    assert list(got["entry_ms"]) == list(t0 + T * R.HOUR_MS)
    assert list(got["exit_ms"]) == list(t0 + np.array([104, 210, 300, 406]) * R.HOUR_MS)
    assert R.check_reproduction(got) < 1e-15
    df["time"] = pd.to_datetime(t0 + (T + 1) * R.HOUR_MS, unit="ms", utc=True)
    df.to_csv(tmp_path / "out" / "x.csv", index=False)
    with pytest.raises(ValueError):
        R.load(R.Source("volbot", "v", "train", "out/x.csv", "movers"), tmp_path)
    # s1hist: minute grid, funding saved as paid
    s1 = pd.DataFrame({"t": [10, 20], "e": [11, 21], "x_end": [15, 31], "dir": [1, -1], "reason": ["sl", "time"],
                       "gross": [-0.002, 0.001], "fund": [0.00001, -0.00002]})
    s1["net"], *_ = R.recompute(s1["gross"], s1["dir"], 0.0001, 0.0001, R.FEE, R.FEE, -s1["fund"], 0.0001)
    s1["cost"], s1["twin"] = 0.0012, -0.0012
    s1.to_csv(tmp_path / "out" / "s.csv", index=False)
    got = R.load(R.Source("s1hist", "v", "train", "out/s.csv", "s1hist"), tmp_path)
    assert list(got["exit_ms"]) == [t0 + 14 * R.MIN_MS, t0 + 31 * R.MIN_MS]
    assert R.check_reproduction(got) < 1e-15


# ---------------------------------------------------------------------------------------------- gates and bounds
def _gate_rows():
    """volbot2 version V: 2 trades in 2022 (no book), 2 measured and 1 unmeasured in 2023, 2 measured in 2024."""
    r = []
    for year, used, meas, measured in [(2022, -10, None, False), (2022, -20, None, False),
                                       (2023, -10, -6, True), (2023, -20, -14, True), (2023, -30, None, False),
                                       (2024, 5, 9, True), (2024, 15, 21, True)]:
        r.append({"study": "volbot2", "version": "V", "period": "train", "year": year, "net_used": used * 1e-4,
                  "net_meas": np.nan if meas is None else meas * 1e-4, "twin_used": -12e-4,
                  "twin_meas": np.nan if meas is None else -8e-4, "measured": measured})
    r.append(dict(r[-1], period="seen", year=2025))           # a seen row is ignored
    return pd.DataFrame(r)


def test_gate_table_keeps_unmeasured_and_estimates_2022():
    got = R.gate_table(_gate_rows()).set_index("window")
    # 2023's mean change per measured trade: (+4 + +6) / 2 = +5 bp; the twin moves by +4, so net - twin by +1
    y = got.loc["2022-23"]
    assert (y["trades"], y["recharged"], y["before_2023"], y["no_book_cost"]) == (5, 2, 2, 1)
    assert y["net_charged"] == pytest.approx((-10 - 20 - 10 - 20 - 30) / 5)
    assert y["net_model"] == pytest.approx((-10 - 20 + 2 * 5 - 6 - 14 - 30) / 5)
    assert y["minus_twin_model"] == pytest.approx((2 + -8 + 2 * 1 + 2 - 6 - 18) / 5)
    assert bool(y["estimate_2022"])
    y = got.loc["2024"]
    assert (y["net_charged"], y["net_model"], bool(y["estimate_2022"])) == (10.0, 15.0, False)
    # volbot2 divides by attempts where given
    got = R.gate_table(_gate_rows(), {("volbot2", "V", "2024"): 4}).set_index("window")
    assert got.loc["2024", "net_model"] == pytest.approx(30 / 4)


def test_test_breakevens():
    rows = [{"study": "a", "variant": "fail_close", "coin": "X", "unit": "bp/trade", "period": "test", "trades": 100,
             "verdict": "fail", "net_bp": -20.0, "slip_bp": 23.0, "net_ci": [-80.0, 40.0]},
            {"study": "a", "variant": "fail_far", "coin": "X", "unit": "bp/trade", "period": "test", "trades": 100,
             "verdict": "fail", "net_bp": -12.0, "slip_bp": 2.0, "net_ci": [-15.0, -9.0]},
            {"study": "a", "variant": "near_pass", "coin": "X", "unit": "bp/trade", "period": "test", "trades": 40,
             "verdict": "inconclusive", "net_bp": 110.0, "slip_bp": 2.0, "net_ci": [-0.8, 264.0]},
            {"study": "a", "variant": "train_row", "coin": "X", "unit": "bp/trade", "period": "train", "trades": 9,
             "verdict": "", "net_bp": 1.0, "slip_bp": 2.0, "net_ci": [5.0, 6.0]}]
    got = R.test_breakevens(rows).set_index("variant")
    assert list(got.index) == ["fail_close", "fail_far", "near_pass"]
    assert got.loc["fail_close", "fail_if_slippage_at_least"] == pytest.approx(3.0)
    assert pd.isna(got.loc["fail_close", "check1_if_slippage_below"])
    assert pd.isna(got.loc["fail_far", "fail_if_slippage_at_least"])
    assert pd.isna(got.loc["near_pass", "fail_if_slippage_at_least"])
    assert got.loc["near_pass", "check1_if_slippage_below"] == pytest.approx(1.2)


# ---------------------------------------------------------------------------------------------- two test periods
def test_price2_and_equity2_equal_the_engine_at_one_cost():
    from lmap.crowd.synthetic import synthetic_flat
    from lmap.patterns.engine import Costs, equity, price
    f = synthetic_flat(20, seed=5)
    trades = [(1, 300, 300 + 863), (-1, 1500, 1500 + 287), (1, 2000, 2000 + 863)]
    for c in (0.0, 0.0001, 0.00037):
        for s, e, x in trades:
            a, b = R.price2(f, s, e, x, c, c, path=True), price(f, s, e, x, Costs(slip_bps=c * 1e4), path=True)
            for k in ("net", "gross", "fund", "cost"):
                assert a[k] == pytest.approx(b[k], abs=1e-15)
            assert np.allclose(a["path"], b["path"], atol=1e-15)
        pb = (0, f.C.size - 1)
        got = R.equity2(f, [(s, e, x, c, c) for s, e, x in trades], pb, 10_000.0)
        assert np.allclose(got, equity(f, trades, Costs(slip_bps=c * 1e4), pb, 10_000.0), atol=1e-9)
    # two costs: the entry fill carries c_e, the exit fill c_x
    o, cx = f.O[300], f.C[1163]
    a = R.price2(f, 1, 300, 1163, 0.0002, 0.0005)
    pe, px = o * 1.0002, cx * (1 - 0.0005)
    assert a["net"] == pytest.approx(px / pe - 1 - R.FEE * (1 + px / pe) - a["fund"], abs=1e-15)


def test_position_costs_equal_book_cost(tmp_path):
    from lmap.crowd.synthetic import synthetic_flat
    rng = np.random.default_rng(6)
    broot, sroot = tmp_path / "book", tmp_path / "spread"
    _write_tables(broot, sroot, rng)
    tab = R.CoinTable(COIN, broot, sroot)
    f = synthetic_flat(40, seed=1)                                     # from 2024-01-01 00:00
    e = (ms("2024-01-30 00:00") - f.t0) // R.BAR_MS + rng.integers(0, 600, 50)
    x = e + rng.integers(10, 400, 50)
    s = rng.choice([-1, 1], 50)
    got = R.position_costs(tab, f, s, e, x, 10_000.0)
    for k in range(50):
        a = book.cost(COIN, int(f.t0 + e[k] * R.BAR_MS), "buy" if s[k] > 0 else "sell", 10_000.0, broot, sroot)
        b = book.cost(COIN, int(f.t0 + (x[k] + 1) * R.BAR_MS), "sell" if s[k] > 0 else "buy",
                      10_000.0 * f.C[x[k]] / f.O[e[k]], broot, sroot)
        for ref, c in ((a, got["c_e"][k]), (b, got["c_x"][k])):
            assert (ref is None and np.isnan(c)) or c == pytest.approx(ref.half_spread + ref.walk, rel=1e-12)


def test_crowd_test_recharge_reproduces_crowd_and_counts_unmeasured(tmp_path):
    from lmap.crowd import btc as cb
    from lmap.crowd import score as cs
    from lmap.crowd.synthetic import synthetic_flat
    from lmap.patterns.score import period_bars
    rng = np.random.default_rng(7)
    broot, sroot = tmp_path / "book", tmp_path / "spread"
    _write_tables(broot, sroot, rng)
    tab = R.CoinTable(COIN, broot, sroot)
    f = synthetic_flat(60, seed=2)
    period = ("2024-01-01", "2024-02-29")
    pb = period_bars(f, period)
    ev = [(ms(t), s, 1e-5 * (k + 1)) for k, (t, s) in enumerate(
        [("2024-01-05 08:00", 1), ("2024-01-06 00:00", -1), ("2024-01-12 16:00", -1), ("2024-01-20 00:00", 1),
         ("2024-01-25 16:00", -1), ("2024-01-30 00:00", -1), ("2024-02-10 08:00", 1)])]   # 30 Jan: both sides measured
    v = "B4_sum7d_72h"
    pub = cb.score_variant(f, None, v, pb, reps=200, ev_cache={("sum7d", None): (ev, {"extreme_settlements": 7})})
    train = {"mean_net_bp": 3.0}
    res = {"symbol": COIN, "periods": {"test": list(period)}, "drawdown_limit": 0.2, "test": {v: pub},
           "train": {v: train}, "verdicts": {v: cs.verdict(pub, train, 0.2, ["2025", "2026"])}}
    path = tmp_path / "results_test.json"
    path.write_text(json.dumps(res), encoding="utf-8")
    out = R.crowd_test_recharge(f, tab, path, v, reps=200)
    rep = out["reproduction"]
    assert rep["max_summary_diff"] < 1e-6 and rep["first_entry_matches"] and rep["verdict_matches"]
    assert out["trades"] == pub["trades"] == len(pub["trade_list"])
    assert out["rerun_charged"]["round_trip_cost_per_side_sum_bp"] == pytest.approx(2.0)
    assert 0 < out["trades_measured_both_sides"] < out["trades"]
    assert sum(out["unmeasured_why"]["entry"]) == out["trades"]
    tw = out["timing_twin_unmeasured"]
    assert 0 < tw["long"] + tw["short"] < 2 * out["timing_twin_settlements"]   # one 72 h twin fits the 3-day tables
    assert out["model"]["mean_net_bp"] != pytest.approx(out["rerun_charged"]["mean_net_bp"], abs=1e-9)
    # the unmeasured sides at the 2 bp floor instead of the charged 1 bp: 1 bp more on each such side
    extra = (2 * out["trades"] - (out["unmeasured_why"]["entry"][0] + out["unmeasured_why"]["exit"][0])) / out["trades"]
    assert out["model"]["mean_net_bp"] - out["model_unmeasured_at_floor"]["mean_net_bp"] == pytest.approx(extra, rel=0.02)
    assert out["sides"]["measured"] == out["unmeasured_why"]["entry"][0] + out["unmeasured_why"]["exit"][0]
    assert json.dumps(out, default=float)


def test_movers_test_recharge(tmp_path):
    rng = np.random.default_rng(8)
    broot, sroot = tmp_path / "book", tmp_path / "spread"
    _write_tables(broot, sroot, rng)
    n = 200
    T = (ms("2024-01-29 12:00") - R.GRID_T0) // R.HOUR_MS + rng.integers(0, 60, n)
    d = rng.choice([-1, 1], n)
    gross = rng.normal(0, 0.03, n)
    fund = rng.normal(0, 2e-4, n)
    net, fees, slip, _ = R.recompute(gross, d, 0.0006, 0.0006, R.FEE, R.FEE, fund, 0.0006)
    date = pd.to_datetime(R.GRID_T0 + T * R.HOUR_MS, unit="ms", utc=True).astype(str)
    pd.DataFrame({"symbol": COIN, "T": T, "d": d, "reason": "time", "s": 0.0006, "gross": gross, "fee": fees,
                  "slip": slip, "fund": fund, "net": net, "twin": -0.002, "xb": T + 23, "date": date}
                 ).to_csv(tmp_path / "t.csv", index=False)
    src = R.Source("movers", "V", "test", "t.csv", "movers")
    out = R.movers_test_recharge(src, R.Tables(2, broot, sroot), root=tmp_path, groups=False)
    a = out["all"]
    assert out["reproduction_max_error"] < 1e-14
    assert a["trades"] == n and 0 < a["measured"] < n
    assert a["net_charged_bp"] == pytest.approx(float(np.mean(net)) * 1e4, abs=0.01)
    assert a["slip_charged_bp"] == pytest.approx(float(np.mean(slip)) * 1e4, abs=0.01)
    assert sum(out["unmeasured_why"].values()) == n - a["measured"]
    assert sum(b["trades"] for b in out["by_year"].values()) == n
    assert out["verdict_arithmetic"]["fail_on_mixed"] == (not a["net_mixed_bp"] > 0)
