"""volbot on synthetic panels only (no network, no real data): no lookahead in rows, inputs and target; costs and the
funding sign; the bracket's gap, two-sided and time rules; one position per coin; the purge; a planted signal is
found and pure noise doesn't pay."""
import numpy as np
import pytest

from lmap.movers.data import HOUR_MS, Panel
from lmap.volbot import book as B
from lmap.volbot import features as Fe
from lmap.volbot import model as M
from lmap.volbot import score as Sc
from lmap.volbot.data import Data, assemble

T0 = 1_600_000_000_000 // (24 * HOUR_MS) * (24 * HOUR_MS)     # a UTC midnight


def synth(n_days=120, n_coins=25, beta=0.0, seed=1, fund_rate=0.0001):
    """Random walks with hourly vol 0.5-3%, 5M USDT an hour, taker-buy share u ~ U(0.3, 0.7). With beta > 0 the
    return of bar h gets beta x sum over lags 1..4 of (u[h - lag] - 0.5): a 4 h signal in the last bar's share."""
    rng = np.random.default_rng(seed)
    n = n_days * 24
    names = sorted([f"C{i:02d}USDT" for i in range(n_coins - 1)] + ["BTCUSDT"])
    loaded = {}
    for k, sym in enumerate(names):
        vol = 0.005 + 0.025 * k / n_coins
        u = rng.uniform(0.3, 0.7, n)
        drift = np.zeros(n)
        for lag in range(1, 5):
            drift[lag:] += beta * (u[:-lag] - 0.5)
        r = rng.normal(0, vol, n) + drift
        c = 100 * np.exp(np.cumsum(r))
        o = np.concatenate([[100.0], c[:-1]])
        h = np.maximum(o, c) * (1 + vol / 4)
        lo = np.minimum(o, c) * (1 - vol / 4)
        qv = np.full(n, 5e6) * rng.uniform(0.5, 1.5, n)
        cols = {"open": o, "high": h, "low": lo, "close": c, "quote_volume": qv, "taker_buy_quote_volume": qv * u}
        ft = T0 + np.arange(8, n, 8, dtype=np.int64) * HOUR_MS
        loaded[sym] = ((np.arange(n), cols), (ft, np.full(ft.size, fund_rate)), {})
    return assemble(loaded, T0, n, ["synthetic", "synthetic"])


def _perturb(d: Data, Tstar: int) -> Data:
    p = d.p
    O, H, L, C, QV, TB = (x.copy() for x in (p.O, p.H, p.L, p.C, p.QV, d.TB))
    for a in (O, H, L, C):
        a[Tstar:] *= 1.7
    QV[Tstar:] *= 9.0
    TB[Tstar:] *= 0.1
    f_t = [t.copy() for t in p.f_t]
    f_r = [np.where(t >= p.time(Tstar), -0.01, r) for t, r in zip(p.f_t, p.f_rate)]
    return Data(Panel(p.t0, p.symbols, O, H, L, C, QV, f_t, f_r, {}), TB)


def test_no_lookahead_rows_inputs_target():
    d = synth(n_days=50)
    a = Fe.build(d)
    Tstar = 1000
    b = Fe.build(_perturb(d, Tstar))
    ka, kb = a.key(), b.key()
    ma, mb = a.T <= Tstar, b.T <= Tstar
    assert a.T.min() >= Fe.WIN_30D and ma.sum() > 500
    assert np.array_equal(ka[ma], kb[mb])                      # the same rows up to T*
    np.testing.assert_array_equal(a.X[ma], b.X[mb])           # the same inputs (NaN in the same places)
    inside = a.T[ma] + Fe.HOLD_H < Tstar
    np.testing.assert_array_equal(a.y[ma][inside], b.y[mb][inside])
    assert np.isfinite(a.y[ma][inside]).all()
    assert not np.array_equal(a.y[ma][~inside], b.y[mb][~inside])   # the target does read the future


def test_rows_are_top20_or_moment_and_liquid():
    d = synth(n_days=40)
    r = Fe.build(d)
    per_hour = np.bincount(r.T - r.T.min())
    assert per_hour.max() <= 25 and np.median(per_hour) >= 20       # 20 top coins plus any coin in a moment
    assert (r.top20 | r.moment).all()
    assert r.top20.sum() > r.moment.sum() * 0.5


def _flat_panel(n=400, rate=0.0005):
    o = np.full((n, 1), 100.0)
    ft = [np.array([T0 + 2 * HOUR_MS], np.int64)]
    return Panel(T0, ["XUSDT"], o.copy(), o * 1.001, o * 0.999, o.copy(), o * 1e6, ft, [np.array([rate])], {})


def test_funding_sign_and_twin_is_minus_costs():
    p = _flat_panel()
    long_, short = B._one(p, "D_hold", 0, 0, 1, 1.0, 0.0, 0.0005), B._one(p, "D_hold", 0, 0, -1, 1.0, 0.0, 0.0005)
    assert long_["fund"] == pytest.approx(-0.0005) and short["fund"] == pytest.approx(0.0005)
    assert long_["reason"] == "time" and long_["xb"] == 3
    twin = 0.5 * (long_["net"] + short["net"])
    assert twin == pytest.approx(-0.5 * (long_["fee"] + short["fee"]))
    assert long_["fee"] == pytest.approx(0.001)
    # slippage is charged both ways and shows in the slip column
    t = B._one(p, "D_hold", 0, 0, 1, 1.0, 0.001, 0.0005)
    assert t["slip"] == pytest.approx(0.002, rel=1e-3)


def test_bracket_gap_two_sided_tp_and_time():
    n = 400
    base = np.full((n, 1), 100.0)
    O, H, L, C = base.copy(), base * 1.0001, base * 0.9999, base.copy()

    def run(O, H, L, C, d=1, k=1.0):
        p = Panel(T0, ["XUSDT"], O, H, L, C, base * 1e6, [np.zeros(0, np.int64)], [np.zeros(0)], {})
        return B.bracket_trade(p, 0, 10, d, k, 0.0, 0.0005)

    # a gap below the stop at bar 12: exits at that open, not at the stop
    o2, l2, c2 = O.copy(), L.copy(), C.copy()
    o2[12:], l2[12:], c2[12:] = 97.0, 96.9, 97.0
    t = run(o2, H, l2, c2)
    assert t["reason"] == "gap_stop" and t["xb"] == 12 and t["gross"] == pytest.approx(-0.03)
    # a bar touching both levels: the stop counts
    h3, l3 = H.copy(), L.copy()
    h3[11], l3[11] = 100.5, 98.0
    t = run(O, h3, l3, C)
    assert t["reason"] == "stop" and t["two_sided"] and t["gross"] == pytest.approx(-0.017)
    # take profit touched: exit at the level; a short mirrors
    h4 = H.copy()
    h4[13] = 100.35
    t = run(O, h4, L, C)
    assert t["reason"] == "tp" and t["gross"] == pytest.approx(0.003)
    l5 = L.copy()
    l5[13] = 99.6
    t = run(O, H, l5, C, d=-1)
    assert t["reason"] == "tp" and t["gross"] == pytest.approx(0.003)
    # the scale k widens both levels
    t = run(O, h4, L, C, k=2.0)
    assert t["reason"] == "time" and t["xb"] == 10 + B.MAX_H - 1
    # nothing touched for 168 h: the safety bound exits at the open of bar T + 168
    t = run(O, H, L, C)
    assert t["reason"] == "time" and t["gross"] == pytest.approx(0.0)


def test_one_position_per_coin_and_period_end():
    d = synth(n_days=40)
    r = Fe.build(d)
    sel = r.j == np.bincount(r.j).argmax()        # a top-20 coin: a row every hour
    rr = r.select(sel)
    sig = np.ones(rr.T.size, np.int8)
    t, c = B.run_book(d.p, rr, sig, "D_hold", timing=False)
    assert (np.diff(t["T"].to_numpy()) >= 4).all()
    assert c["skipped_held"] >= 3 * (len(t) - 1)
    assert t["T"].max() + Fe.HOLD_H < d.p.n


def test_fit_mask_purges_the_last_day():
    d = synth(n_days=40)
    r = Fe.build(d)
    cut = int(r.T.min()) + 200
    m = M.fit_mask(r, 0, cut)
    assert m.any() and (r.T[m] + M.PURGE_H <= cut).all()
    assert not m[(r.T > cut - M.PURGE_H)].any()


def _signal_run(beta):
    d = synth(n_days=120, beta=beta, seed=3)
    r = Fe.build(d)
    mid = int(np.median(r.T))
    fixed = {**M.FIXED, "min_leaf": 200}
    zhat, _ = M.walk_forward(r, {"max_depth": 2, "n_trees": 60}, [(mid, mid, d.p.n)], int(r.T.min()), fixed)
    later = r.select(r.T >= mid)
    sig = B.signals(later, zhat[r.T >= mid])
    t, _ = B.run_book(d.p, later, sig, "D_hold", timing=False)
    return t, M.correlation(zhat, r.z)


def test_planted_signal_is_found():
    t, corr = _signal_run(beta=0.04)
    assert corr["corr"] > 0.2
    assert len(t) > 200
    assert t["net"].mean() > 0.003 and (t["net"] - t["twin"]).mean() > 0.003


def test_noise_does_not_pay():
    t, corr = _signal_run(beta=0.0)
    assert abs(corr["corr"]) < 0.05
    if len(t) >= 30:
        diff = (t["net"] - t["twin"]).to_numpy()
        assert abs(diff.mean()) < 3 * diff.std(ddof=1) / np.sqrt(diff.size)
        assert t["net"].mean() < 0.002


def test_stats_and_gate_shapes():
    d = synth(n_days=40)
    r = Fe.build(d)
    sig = np.where(np.arange(r.T.size) % 7 == 0, 1, 0).astype(np.int8)
    t, _ = B.run_book(d.p, r, sig, "E_bracket")
    first = str(np.datetime64(d.p.t0 + int(r.T.min()) * HOUR_MS, "ms"))[:10]
    last = str(np.datetime64(d.p.t0 + int(r.T.max()) * HOUR_MS, "ms"))[:10]
    s = Sc.stats(t, d.p.t0, (first, last))
    assert s["trades"] == len(t) > 30
    assert s["ci_net_bp"][0] <= s["mean_net_bp"] <= s["ci_net_bp"][1]
    assert 0 < s["win_rate"] < 1 and s["peak_open_positions"] >= 1
    g = Sc.gate(s, s)
    assert set(g) == {"trades_2024_at_least_30", "net_2024_above_0", "net_minus_twin_2022_24_above_0", "passed"}
    v = Sc.forward_verdict(s, (s, s), True)
    assert v["verdict"] in ("pass", "fail", "inconclusive")
