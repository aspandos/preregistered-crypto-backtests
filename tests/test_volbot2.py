"""volbot2 on synthetic panels only (no network, no real data): no lookahead in the 12 h / 24 h targets, the hour
signal, BTC/ETH inputs and the tick estimate; the strict maker fill; maker and taker costs and the funding sign; the
twin with unfilled attempts; one position per coin; the D_hold reference matches volbot's book; a planted signal is
found and pure noise doesn't pay."""
import numpy as np
import pandas as pd
import pytest

from lmap.movers.data import HOUR_MS, Panel
from lmap.volbot import book as VB
from lmap.volbot import features as Fe
from lmap.volbot import model as M
from lmap.volbot.data import Data, assemble
from lmap.volbot2 import book as Bk
from lmap.volbot2 import score as Sc
from lmap.volbot2 import signals as S

T0 = 1_600_000_000_000 // (24 * HOUR_MS) * (24 * HOUR_MS)     # a UTC midnight


def synth(n_days=60, n_coins=25, beta=0.0, seed=1, fund_rate=0.0001, mkt=0.0, grid=0.01):
    """Random walks (hourly vol 0.5-3%) on a price grid, 5M USDT an hour, taker-buy share u ~ U(0.3, 0.7). beta > 0
    plants a 4 h signal in each coin's taker-buy share (volbot's test); mkt > 0 adds a common market factor."""
    rng = np.random.default_rng(seed)
    n = n_days * 24
    names = sorted([f"C{i:02d}USDT" for i in range(n_coins - 2)] + ["BTCUSDT", "ETHUSDT"])
    f = rng.normal(0, mkt, n) if mkt > 0 else np.zeros(n)
    loaded = {}
    for k, sym in enumerate(names):
        vol = 0.005 + 0.025 * k / n_coins
        u = rng.uniform(0.3, 0.7, n)
        drift = np.zeros(n)
        for lag in range(1, 5):
            drift[lag:] += beta * (u[:-lag] - 0.5)
        r = rng.normal(0, vol, n) + drift + f
        c = np.round(100 * np.exp(np.cumsum(r)) / grid) * grid
        o = np.concatenate([[100.0], c[:-1]])
        h = np.round(np.maximum(o, c) * (1 + vol / 4) / grid) * grid
        lo = np.round(np.minimum(o, c) * (1 - vol / 4) / grid) * grid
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
    f_r = [np.where(t >= p.time(Tstar), -0.01, r) for t, r in zip(p.f_t, p.f_rate)]
    return Data(Panel(p.t0, p.symbols, O, H, L, C, QV, [t.copy() for t in p.f_t], f_r, {}), TB)


def test_horizon_4h_reproduces_volbot_target():
    d = synth(n_days=40)
    r = Fe.build(d)
    r4 = S.horizon_rows(d, r, 4)
    np.testing.assert_array_equal(r4.y, r.y)
    np.testing.assert_array_equal(r4.z, r.z)


@pytest.mark.parametrize("H", [12, 24])
def test_no_lookahead_horizon_targets(H):
    d = synth(n_days=50)
    Tstar = 1000
    a, b = Fe.build(d), Fe.build(_perturb(d, Tstar))
    ma, mb = a.T <= Tstar, b.T <= Tstar
    assert np.array_equal(a.key()[ma], b.key()[mb])
    ya, yb = S.horizon_rows(d, a, H), S.horizon_rows(_perturb(d, Tstar), b, H)
    inside = a.T[ma] + H < Tstar
    assert inside.sum() > 500
    np.testing.assert_array_equal(ya.y[ma][inside], yb.y[mb][inside])
    assert not np.array_equal(ya.y[ma][~inside], yb.y[mb][~inside])     # the target does read the future
    # the scale: z_H = clip(y_H / (2 s sqrt(H/4)))
    ok = np.isfinite(ya.z) & (np.abs(ya.z) < 5)
    np.testing.assert_allclose(ya.z[ok], ya.y[ok] / (2 * np.sqrt(H / 4) * ya.s[ok]))


def test_purge_covers_the_24h_target():
    d = synth(n_days=40)
    r = S.horizon_rows(d, Fe.build(d), 24)
    cut = int(r.T.min()) + 300
    m = M.fit_mask(r, 0, cut)
    assert m.any() and (r.T[m] + 24 <= cut).all()      # every fitted target window ends at or before the cutoff


def test_market_signal_and_inputs_no_lookahead():
    d = synth(n_days=50, mkt=0.004)
    Tstar = 1000
    dp = _perturb(d, Tstar)
    a, b = Fe.build(d), Fe.build(dp)
    za = -0.3 * a.X[:, Fe.FEATURES.index("r4")]           # any function of the inputs stands in for z_hat
    zb = -0.3 * b.X[:, Fe.FEATURES.index("r4")]
    ca, sa, _ = S.market(d, a, za, 800, d.p.n)
    cb, sb, _ = S.market(dp, b, zb, 800, dp.p.n)
    ka, kb = ca.T < Tstar, cb.T < Tstar
    assert ka.sum() > 200
    np.testing.assert_array_equal(ca.T[ka], cb.T[kb])
    np.testing.assert_array_equal(sa[ka], sb[kb])
    np.testing.assert_allclose(ca.slip[ka], cb.slip[kb])
    np.testing.assert_allclose(ca.extra["zbar"][ka], cb.extra["zbar"][kb])
    # BTC's inputs are volbot's definitions computed on its column alone
    ci = S.coin_inputs(d)["BTCUSDT"]
    u = Fe.universe(d)
    jb = d.p.symbols.index("BTCUSDT")
    np.testing.assert_allclose(ci["s"], u["sigma"][:, jb], equal_nan=True)
    np.testing.assert_allclose(ci["v7"], u["v7"][:, jb], equal_nan=True)


def test_hour_mean_needs_min_rows():
    r = Fe.Rows(T=np.array([5, 5, 5, 7, 7]), j=np.zeros(5, int), X=np.zeros((5, 21)), y=np.zeros(5), z=np.zeros(5),
                s=np.ones(5), k=np.ones(5), sigma24=np.ones(5), v7=np.ones(5), moment=np.zeros(5, bool),
                top20=np.zeros(5, bool))
    zbar, cnt = S.hour_mean(r, np.array([0.1, 0.2, np.nan, 0.5, 0.5]), 10, min_rows=2)
    assert zbar[5] == pytest.approx(0.15) and cnt[5] == 2 and zbar[7] == pytest.approx(0.5)
    assert np.isnan(zbar[6])
    zbar3, _ = S.hour_mean(r, np.array([0.1, 0.2, np.nan, 0.5, 0.5]), 10, min_rows=3)
    assert np.isnan(zbar3[5]) and np.isnan(zbar3[7])


def test_tick_estimate_past_only_and_at_least_the_tick():
    d = synth(n_days=50, grid=0.01)
    p = d.p
    T = 40 * 24 + 7
    for j in range(5):
        t = Bk.tick_estimate(p, j, T)
        assert t >= 0.01 - 1e-12 and t == pytest.approx(round(t / 0.01) * 0.01)
    D0 = 40 * 24
    pp = _perturb(d, D0).p                                   # bars from 00:00 of T's day on change
    assert all(Bk.tick_estimate(p, j, T) == Bk.tick_estimate(pp, j, T) for j in range(5))
    coarse = synth(n_days=50, grid=0.5).p
    assert Bk.tick_estimate(coarse, 0, T) >= 0.5 - 1e-12


def _bar_panel(n=40, o=100.0, lo=None, hi=None, rate=0.0, grid=0.01):
    O = np.full((n, 1), o)
    H, L = O + 5 * grid, O - 5 * grid
    for k in range(n):                                      # a dense price history for the tick estimate
        O[k, 0] = o + grid * (k % 7)
    C = O.copy()
    H, L = np.maximum(O, C) + grid, np.minimum(O, C) - grid
    T = n - 10
    O[T:, 0] = o
    C[T:, 0] = o
    H[T, 0] = hi if hi is not None else o
    L[T, 0] = lo if lo is not None else o
    H[T + 1:, 0], L[T + 1:, 0] = o, o
    ft = [np.array([T0 + (T + 2) * HOUR_MS], np.int64)]
    return Panel(T0, ["XUSDT"], O, H, L, C, O * 1e6, ft, [np.array([rate])], {}), T


def test_maker_fill_is_strict():
    p, T = _bar_panel(lo=100.0 - 0.01, hi=100.0)
    tick = 0.01
    assert Bk.maker_filled(p, 0, T, 1, tick)                  # traded one tick through: filled
    assert not Bk.maker_filled(p, 0, T, -1, tick)             # the high only touched the limit: not filled
    p2, T2 = _bar_panel(lo=100.0 - 0.005, hi=100.0 + 0.01)
    assert not Bk.maker_filled(p2, 0, T2, 1, tick)            # half a tick through: not filled
    assert Bk.maker_filled(p2, 0, T2, -1, tick)
    assert not Bk.maker_filled(p2, 0, T2, -1, float("nan"))   # no tick estimate: not filled


def test_maker_costs_funding_and_exit():
    p, T = _bar_panel(lo=99.99, hi=100.01, rate=0.0005)
    t = Bk.maker_trade(p, 0, T, 1, 4, 0.001, 0.0005, 0.0002, 0.01)
    assert t["filled"] and t["reason"] == "time" and t["xb"] == T + 3
    assert t["gross"] == pytest.approx(0.0)                   # entered at P = O[T], exited at O[T + 4] = P
    assert t["fee"] == pytest.approx(0.0002 + 0.0005 * (1 - 0.001), rel=1e-6)   # maker in, taker out
    assert t["slip"] == pytest.approx(0.001, rel=1e-6)                           # slippage on the exit only
    assert t["fund"] == pytest.approx(-0.0005)                # a long pays positive funding
    s = Bk.maker_trade(p, 0, T, -1, 4, 0.0, 0.0005, 0.0002, 0.01)
    assert s["fund"] == pytest.approx(0.0005) and s["fee"] == pytest.approx(0.0007)
    # the taker version of the same trade pays the fee and slippage both ways
    tk = Bk.Attempts(p, "taker", 4).one(0, T, 1, 0.001)
    assert tk["fee"] == pytest.approx(0.001, rel=1e-2) and tk["slip"] == pytest.approx(0.002, rel=1e-2)
    p2, T2 = _bar_panel(lo=100.0, hi=100.0)
    miss = Bk.maker_trade(p2, 0, T2, 1, 4, 0.0, 0.0005, 0.0002, 0.01)
    assert miss == {"j": 0, "T": T2, "d": 1, "filled": False}


def test_unfilled_attempt_holds_nothing_and_twin_counts_zero():
    p, T = _bar_panel(n=60, lo=100.0, hi=100.02)          # hour T: only a short fills
    cand = S.Cand(np.array([T, T + 1]), np.array([0, 0]), np.zeros(2), np.zeros(2, bool), np.zeros(2, bool), 1, "xs")
    att, c = Bk.run_book(p, cand, np.array([1, 1], np.int8), "maker", 4, timing=False)
    assert c["attempts"] == 2 and c["missed"] >= 1 and c["skipped_held"] == 0   # the miss didn't block hour T + 1
    a0 = att.iloc[0]
    assert not a0["filled"] and a0["outcome"] == 0.0
    short = Bk.maker_trade(p, 0, T, -1, 4, 0.0, 0.0005, 0.0002, Bk.tick_estimate(p, 0, T))
    assert short["filled"]
    assert a0["twin"] == pytest.approx(0.5 * (0.0 + short["net"]))


def test_one_position_per_coin_long_hold_and_period_end():
    d = synth(n_days=40)
    r = Fe.build(d)
    sel = r.j == np.bincount(r.j).argmax()
    rr = r.select(sel)
    att, c = Bk.run_book(d.p, S.xs_cand(rr), np.ones(rr.T.size, np.int8), "taker", 12, timing=False)
    assert (np.diff(att["T"].to_numpy()) >= 12).all()
    assert c["skipped_held"] >= 11 * (len(att) - 1)
    assert att["T"].max() + 12 < d.p.n and c["skipped_period_end"] > 0


def test_strong_signals_are_a_subset_of_dhold():
    d = synth(n_days=40)
    r = Fe.build(d)
    zhat = np.random.default_rng(0).normal(0, 0.3, r.T.size)
    st, dh = S.strong_signals(r, zhat), VB.signals(r, zhat)
    assert (st != 0).sum() > 0 and ((st != 0) <= (dh != 0)).all() and (st[st != 0] == dh[st != 0]).all()
    assert (st != 0).sum() < (dh != 0).sum()


def test_reference_matches_volbot_book():
    d = synth(n_days=40)
    r = Fe.build(d)
    zhat = np.random.default_rng(1).normal(0, 0.3, r.T.size)
    sig = VB.signals(r, zhat)
    a, _ = VB.run_book(d.p, r, sig, "D_hold")
    b, _ = Bk.run_book(d.p, S.xs_cand(r), sig, "taker", 4)
    assert len(a) == len(b) > 100
    for col in ("T", "j", "d", "net", "twin", "timing"):
        np.testing.assert_allclose(a[col].to_numpy(float), b[col].to_numpy(float))


def _model_run(beta, version):
    d = synth(n_days=120, beta=beta, seed=3)
    r = Fe.build(d)
    mid = int(np.median(r.T))
    fixed = {**M.FIXED, "min_leaf": 200}
    H = {"xs_strong": 4, "xs_hold12": 12, "xs_maker": 4}[version]
    rH = S.horizon_rows(d, r, H)
    zhat, _ = M.walk_forward(rH, {"max_depth": 2, "n_trees": 60}, [(mid, mid, d.p.n)], int(r.T.min()), fixed)
    later = r.select(r.T >= mid)
    zl = zhat[r.T >= mid]
    sig = {"xs_strong": S.strong_signals(later, zl), "xs_hold12": S.horizon_signals(later, zl, 12),
           "xs_maker": VB.signals(later, zl)}[version]
    exe = "maker" if version == "xs_maker" else "taker"
    att, _ = Bk.run_book(d.p, S.xs_cand(later), sig, exe, H, timing=False)
    return att, M.correlation(zhat, rH.z)


@pytest.mark.parametrize("version", ["xs_strong", "xs_hold12"])
def test_planted_signal_is_found(version):
    att, corr = _model_run(0.04, version)
    t = att[att["filled"]]
    assert corr["corr"] > 0.1 and len(t) > 100
    assert t["net"].mean() > 0.003 and (att["outcome"] - att["twin"]).mean() > 0.003


@pytest.mark.parametrize("version", ["xs_strong", "xs_maker"])
def test_noise_does_not_pay(version):
    att, corr = _model_run(0.0, version)
    assert abs(corr["corr"]) < 0.05
    if len(att) >= 30:
        diff = (att["outcome"] - att["twin"]).to_numpy()
        assert abs(diff.mean()) < 3.5 * diff.std(ddof=1) / np.sqrt(diff.size)
        t = att[att["filled"]]
        assert len(t) == 0 or t["net"].mean() < 0.002


def test_planted_market_signal_is_found_and_noise_is_not():
    d = synth(n_days=90, mkt=0.006, seed=5)
    r = Fe.build(d)
    p = d.p
    jb = p.symbols.index("BTCUSDT")
    with np.errstate(invalid="ignore", divide="ignore"):
        fut = np.log(p.O[np.minimum(r.T + 4, p.n - 1), jb] / p.O[r.T, jb])   # BTC's next 4 h: an oracle stand-in
    rng = np.random.default_rng(0)
    oracle = fut / (2 * 0.01) + rng.normal(0, 0.5, r.T.size)
    noise = rng.normal(0, 0.5, r.T.size)
    res = {}
    for name, z in (("oracle", oracle), ("noise", noise)):
        cand, sig, _ = S.market(d, r, z, 1000, p.n)
        att, _ = Bk.run_book(p, cand, sig, "taker", 4, timing=False)
        res[name] = att
    o, nz = res["oracle"], res["noise"]
    assert len(o) > 100 and set(o["symbol"]) == {"BTCUSDT", "ETHUSDT"}
    assert (o["outcome"] - o["twin"]).mean() > 0.002
    if len(nz) >= 30:
        diff = (nz["outcome"] - nz["twin"]).to_numpy()
        assert abs(diff.mean()) < 3.5 * diff.std(ddof=1) / np.sqrt(diff.size)


def test_stats_and_gate_shapes():
    d = synth(n_days=40)
    r = Fe.build(d)
    sig = np.where(np.arange(r.T.size) % 7 == 0, 1, 0).astype(np.int8)
    att, _ = Bk.run_book(d.p, S.xs_cand(r), sig, "maker", 4)
    first = str(np.datetime64(d.p.t0 + int(r.T.min()) * HOUR_MS, "ms"))[:10]
    last = str(np.datetime64(d.p.t0 + int(r.T.max()) * HOUR_MS, "ms"))[:10]
    s = Sc.stats(att, d.p.t0, (first, last))
    assert s["attempts"] == len(att) and s["trades"] == int(att["filled"].sum()) > 30
    assert 0 < s["filled_share"] <= 1
    assert s["ci_net_bp"][0] <= s["mean_net_bp"] <= s["ci_net_bp"][1]
    assert s["mean_outcome_per_attempt_bp"] == pytest.approx(s["mean_net_bp"] * s["filled_share"], rel=1e-9)
    g = Sc.gate(s, s, s)
    assert set(g) == {"trades_at_least_30_each", "net_above_0_each", "minus_twin_2022_24_above_0", "passed",
                      "pooled_net_interval_above_0"}
    assert Sc.INTERVAL == pytest.approx(1 - 0.05 / 6) and Sc.MDE_FACTOR == pytest.approx(3.48, abs=0.01)


def test_prereg_matches_code():
    from lmap.volbot2.__main__ import PREREG, _check_prereg
    import tomllib
    _check_prereg(tomllib.loads(PREREG.read_text(encoding="utf-8")))
