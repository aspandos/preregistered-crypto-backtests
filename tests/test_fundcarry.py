"""fundcarry (fundcarry/preregistration.toml [tests]) on synthetic markets: no network, no downloaded data."""
import copy

import numpy as np
import pandas as pd
import pytest

from lmap.carry import load_carry_prereg
from lmap.carry.backtest import simulate
from lmap.carry.book import Costs as CarryCosts
from lmap.carry.data import Market
from lmap.fundcarry.a import book_result, weights_a1, weights_eq
from lmap.fundcarry.bplan import map_spot, spot_candidates
from lmap.fundcarry.engine import CoinData, Costs, mondays, run
from lmap.fundcarry.score import block_bootstrap

BAR, H8, DAY, WEEK = 300_000, 28_800_000, 86_400_000, 7 * 86_400_000
T0 = 1_704_067_200_000            # 2024-01-01 00:00 UTC, a Monday
FREE = Costs(0.0, 0.0, 0.0)
BASE = Costs(0.0010, 0.0005, 0.0001)


def grid(days: int = 42) -> np.ndarray:
    return np.arange(T0 - WEEK, T0 + days * DAY, BAR, dtype=np.int64)


def walk(t: np.ndarray, seed: int, vol: float = 0.002, drift: float = 0.0, p0: float = 100.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, size=t.size)
    r[0] = 0.0
    return p0 * np.exp(np.cumsum(r))


def coin(name: str, t: np.ndarray, price: np.ndarray, rates, perp=None) -> CoinData:
    f_t = np.arange(T0 - WEEK, t[-1] + 1, H8, dtype=np.int64)
    fr = np.asarray(rates(f_t) if callable(rates) else np.full(f_t.size, rates), float)
    pp = price.copy() if perp is None else perp
    return CoinData(name, price.copy(), pp, pp.copy(), pp.copy(), pp.copy(), f_t, fr, int(t[0]))


def three(t: np.ndarray, seed: int = 0) -> list[CoinData]:
    rng = np.random.default_rng(seed)
    return [coin(n, t, walk(t, seed + i), lambda ft, i=i: rng.normal(0.0001 * (i + 1), 0.0002, ft.size))
            for i, n in enumerate(["BTCUSDT", "ETHUSDT", "SOLUSDT"])]


def test_mondays_are_monday_midnight():
    ms = mondays(T0 - 3 * DAY, T0 + 30 * DAY)
    assert ms[0] == T0 and all(pd.Timestamp(x, unit="ms", tz="UTC").weekday() == 0 for x in ms)
    assert all((x % DAY) == 0 for x in ms)
    assert mondays(T0, T0 + WEEK)[0] == T0 + WEEK      # strictly after the start


def test_weights_use_only_funding_settled_before_T():
    t = grid()
    coins = three(t)
    T = T0 + 2 * WEEK
    w = weights_a1(coins)(T)
    assert w and abs(sum(w.values()) - 1) < 1e-12
    later = copy.deepcopy(coins)
    for c in later:
        c.f_rate[c.f_t >= T] = 5.0 * np.sign(np.random.default_rng(1).normal(size=(c.f_t >= T).sum()))
        c.spot[t > T] *= 3.0
        c.perp[t > T] *= 0.3
    assert weights_a1(later)(T) == w                     # rates at or after T and later prices don't matter
    at_T = copy.deepcopy(coins)
    for c in at_T:
        c.f_rate[c.f_t == T] = -9.0
    assert weights_a1(at_T)(T) == w                      # the settlement at T itself is not in the window
    before = copy.deepcopy(coins)
    before[0].f_rate[before[0].f_t == T - H8] += 0.01
    assert weights_a1(before)(T) != w                    # the window is live up to T - 8 h


def test_negative_funding_closes_the_coin_and_all_negative_is_all_usdt():
    t = grid()
    coins = [coin("BTCUSDT", t, walk(t, 0), 0.0001), coin("ETHUSDT", t, walk(t, 1), -0.0001)]
    assert weights_a1(coins)(T0) == {0: 1.0}
    coins[0].f_rate[:] = -0.0001
    assert weights_a1(coins)(T0) == {}
    assert weights_eq(coins)(T0) == {0: 0.5, 1: 0.5}


def test_ineligible_until_a_week_of_funding_and_the_start():
    t = grid()
    c = coin("SOLUSDT", t, walk(t, 0), 0.0001)
    assert not c.eligible(int(c.f_t[0]) + WEEK - BAR) and c.eligible(int(c.f_t[0]) + WEEK)
    c.start_ms = T0 + WEEK
    assert not c.eligible(T0) and c.eligible(T0 + WEEK)


def test_settlement_at_the_decision_is_paid_to_the_old_position():
    t = grid(21)
    T2 = T0 + WEEK
    px = np.full(t.size, 100.0)

    def rates(ft, x):
        r = np.where(ft < T0, 0.0001, -0.0001)          # positive before T0 (held), negative in week 1 (closed at T2)
        r[ft == T2] = x
        return r

    ca = coin("BTCUSDT", t, px, lambda ft: rates(ft, 0.0))
    end = T2 + DAY                                       # before T3, where b's trailing sum would re-open it
    a = run([ca], t, T0, end, weights_a1([ca]), 2.0, 10_000, 0.25, FREE)
    cb = coin("BTCUSDT", t, px, lambda ft: rates(ft, 0.01))
    b = run([cb], t, T0, end, weights_a1([cb]), 2.0, 10_000, 0.25, FREE)
    held = a.decisions[0]["w"]
    assert held == {"BTCUSDT": 1.0} and b.decisions[1]["w"] == {}        # closed at T2 (week 2 funding < 0)
    q = 10_000 / (100 * (1 + 0.5 + 0.25))                                  # free costs: the open formula's q
    assert b.pos[0].funding - a.pos[0].funding == pytest.approx(q * 100 * 0.01, rel=1e-9)


def test_nav_is_causal():
    t = grid()
    coins = three(t, seed=3)
    X = T0 + 3 * WEEK + 5 * H8
    r1 = run(coins, t, T0, int(t[-1]), weights_a1(coins), 2.0, 10_000, 0.25, BASE)
    c2 = copy.deepcopy(coins)
    for c in c2:
        c.spot[t >= X] *= 1.5
        c.perp[t >= X] *= 1.4
        c.high[t >= X] *= 1.6
        c.f_rate[c.f_t >= X] = -0.003
    r2 = run(c2, t, T0, int(t[-1]), weights_a1(c2), 2.0, 10_000, 0.25, BASE)
    before = r1.t < X
    assert np.array_equal(r1.nav[before], r2.nav[before])
    assert not np.allclose(r1.nav[~before], r2.nav[~before])
    d1 = [d for d in r1.decisions if d["t"] < X]
    assert d1 == [d for d in r2.decisions if d["t"] < X]


def test_hedge_cancels_price_exactly():
    t = grid(60)
    coins = [coin(n, t, walk(t, 10 + i, vol=0.003), 0.0) for i, n in enumerate(["BTCUSDT", "ETHUSDT", "SOLUSDT"])]
    r = run(coins, t, T0, int(t[-1]), weights_eq(coins), 2.0, 10_000, 0.25, BASE)
    s = book_result(r, coins, 10_000, BASE, int(np.searchsorted(t, T0)), t)
    assert s["funding_usdt"] == 0 and s["liquidations"] == 0
    assert s["fees_usdt"] > 0 and s["slippage_usdt"] > 0
    assert s["price_basis_rest_usdt"] == pytest.approx(0.0, abs=1e-6)     # price moved a lot, the book didn't
    assert r.nav[-1] - 10_000 == pytest.approx(-(s["fees_usdt"] + s["slippage_usdt"]), abs=1e-6)


def test_planted_funding_on_one_coin():
    t = grid(35)
    px = np.full(t.size, 100.0)
    coins = [coin("BTCUSDT", t, px, 0.0002), coin("ETHUSDT", t, px, 0.0), coin("SOLUSDT", t, px, -0.0001)]
    r = run(coins, t, T0, int(t[-1]), weights_a1(coins), 2.0, 10_000, 0.25, FREE)
    assert all(d["w"] == {"BTCUSDT": 1.0} for d in r.decisions)
    q = 10_000 / (100 * 1.75)
    n = int(((coins[0].f_t > T0) & (coins[0].f_t <= t[-1])).sum())
    # the weekly reweight puts the funding earned back into the position, so it compounds a little
    assert r.pos[0].funding == pytest.approx(q * 100 * 0.0002 * n, rel=0.01)
    assert r.pos[0].funding > q * 100 * 0.0002 * n
    assert r.nav[-1] == pytest.approx(10_000 + r.pos[0].funding, rel=1e-12)
    assert r.pos[1].funding == 0 and r.pos[2].funding == 0


def test_funding_sign():
    t = grid(14)
    px = np.full(t.size, 100.0)
    for rate, sign in ((0.0003, 1), (-0.0003, -1)):
        coins = [coin("BTCUSDT", t, px, rate)]
        r = run(coins, t, T0, int(t[-1]), weights_eq(coins), 2.0, 10_000, 0.25, FREE)
        assert np.sign(r.pos[0].funding) == sign


def _market(t: np.ndarray, px: np.ndarray, f_t: np.ndarray, fr: np.ndarray) -> Market:
    return Market(t, px, px.copy(), px.copy(), px.copy(), px.copy(), f_t, fr, np.array(["vision"] * f_t.size), {})


def test_one_coin_matches_the_carry_book():
    """Same market, one coin always on, no Monday trades: the engine's NAV equals lmap.carry.backtest.simulate.
    The price rises about 20%, so the path has top-ups but no resize."""
    pre = load_carry_prereg()
    t = np.arange(T0, T0 + 40 * DAY, BAR, dtype=np.int64)
    px = walk(t, 7, vol=0.0005, drift=0.18 / t.size, p0=40_000.0)
    f_t = np.arange(T0 + H8, t[-1], H8, dtype=np.int64)
    fr = np.random.default_rng(2).normal(0.0001, 0.0002, f_t.size)
    cc = Costs(0.0010, 0.0005, 0.0001)
    m = _market(t, px, f_t, fr)
    ref = simulate(m, 2.0, pre, int(t[0]), int(t[-1]), costs=CarryCosts(cc.spot_fee, cc.perp_fee, cc.slip))
    c = CoinData("BTCUSDT", px.copy(), px.copy(), px.copy(), px.copy(), px.copy(), f_t, fr, int(t[0]), 0.004)
    mine = run([c], t, int(t[0]), int(t[-1]), lambda T: {0: 1.0}, 2.0, 10_000, 0.25, cc, reweight=False)
    assert ref.book.n_topups >= 1 and ref.book.n_resizes == 0 and ref.book.n_liqs == 0
    assert mine.pos[0].n_topups == ref.book.n_topups
    np.testing.assert_allclose(mine.nav, ref.nav, rtol=1e-10, atol=1e-7)
    assert mine.pos[0].funding == pytest.approx(ref.book.funding, rel=1e-10)


def test_liquidation_loses_the_margin_and_reopens():
    t = grid(21)
    px = np.full(t.size, 100.0)
    jump = (t >= T0 + 3 * DAY + 2 * BAR) & (t < T0 + 3 * DAY + 3 * BAR)
    c = coin("BTCUSDT", t, px, 0.0001)
    c.high[jump] = 300.0                                 # a 5m spike far above the 2x liquidation price
    r = run([c], t, T0, int(t[-1]), weights_eq([c]), 2.0, 10_000, 0.25, FREE)
    assert r.pos[0].n_liqs == 1 and r.pos[0].liq_lost > 0
    assert any(e["event"] == "resize" and e["why"] == "after liquidation" for e in r.events)
    assert r.pos[0].qp > 0 and r.pos[0].qp == pytest.approx(r.pos[0].qs)


def test_shrinking_releases_cash_and_the_pool_never_goes_negative():
    t = grid(56)
    coins = three(t, seed=5)
    for i, c in enumerate(coins):                         # big falls give the shorts unrealized profit
        c.spot[:] = c.perp[:] = c.f_price[:] = c.high[:] = c.mark[:] = walk(t, 30 + i, vol=0.004, drift=-2e-5)
    r = run(coins, t, T0, int(t[-1]), weights_a1(coins), 2.0, 10_000, 0.25, BASE)
    assert r.pool >= -1e-9
    for p in r.pos:
        assert p.qs == pytest.approx(p.qp)


def test_block_bootstrap_brackets_the_mean_and_is_reproducible():
    x = np.random.default_rng(0).normal(0.001, 0.01, 260)
    a, b = block_bootstrap(x), block_bootstrap(x)
    assert a == b and a["lo"] < a["mean"] < a["hi"] and a["block_weeks"] == 8
    y = np.repeat(np.random.default_rng(1).normal(0, 0.01, 10), 26)      # long regimes
    assert block_bootstrap(y, block=26)["se"] > 2 * block_bootstrap(y, block=1)["se"]


def test_spot_pair_map():
    vis = {"PEPEUSDT", "1000SATSUSDT", "BTCUSDT", "SHIBUSDT"}
    assert map_spot("1000PEPEUSDT", vis) == ("PEPEUSDT", 1000.0)
    assert map_spot("1000SATSUSDT", vis) == ("1000SATSUSDT", 1.0)     # the identical symbol first
    assert map_spot("BTCUSDT", vis) == ("BTCUSDT", 1.0)
    assert map_spot("FARTCOINUSDT", vis) is None
    assert spot_candidates("1MBABYDOGEUSDT")[1] == ("BABYDOGEUSDT", 1e6)


# ---- B1 (fundcarry/preregistration.toml [b], [tests] last item) ----------------------------------
from lmap.fundcarry import b as B          # noqa: E402
from lmap.movers.data import Panel         # noqa: E402

HOUR = 3_600_000
SPECS = {                                  # perp -> (spot symbol or None, k, rate per 8 h, spot price scale)
    "AAAUSDT": ("AAAUSDT", 1.0, 0.0003, 1.0),
    "1000BBBUSDT": ("BBBUSDT", 1000.0, 0.0002, 1.0),     # the multiplier map: spot holds k x the perp quantity
    "CCCUSDT": ("CCCUSDT", 1.0, 0.0009, 3.0),            # a name clash: spot 3x the perp price, so the ratio guard
    "DDDUSDT": ("DDDUSDT", 1.0, 0.0008, 1.0),            # thinned below to 19 of the last 24 spot bars
    "EEEUSDT": (None, 1.0, 0.0007, 1.0),                 # no spot pair
    "FFFUSDT": ("FFFUSDT", 1.0, 0.00025, 1.0),
    "GGGUSDT": ("GGGUSDT", 1.0, 0.00015, 1.0),
    "HHHUSDT": ("HHHUSDT", 1.0, 0.0001, 1.0),
    "IIIUSDT": ("IIIUSDT", 1.0, -0.0001, 1.0),
}


def bmarket(days: int = 35, seed: int = 0, specs: dict = SPECS, vol: float = 0.003, same_spot: bool = False):
    """Perp and spot 1h panels from T0 - 14 d. The open differs from the previous close, so an open fill and a close
    fill are told apart. same_spot: the spot leg is exactly perp / k (a perfect hedge)."""
    t0, n = T0 - 14 * DAY, days * 24
    rng = np.random.default_rng(seed)
    perps = sorted(specs)
    spots = sorted({v[0] for v in specs.values() if v[0]})
    P = {c: np.full((n, len(perps)), np.nan) for c in "OHLCQ"}
    S = {c: np.full((n, len(spots)), np.nan) for c in "OHLCQ"}

    def bars(C, O):
        return {"O": O, "H": np.maximum(O, C) * 1.002, "L": np.minimum(O, C) * 0.998, "C": C, "Q": np.full(n, 2e6)}

    f_t, f_r = [], []
    for j, name in enumerate(perps):
        spot, k, rate, scale = specs[name]
        C = 100 * np.exp(np.cumsum(rng.normal(0, vol, n)))
        O = np.concatenate([[100.0], C[:-1]]) * (1 if same_spot else np.exp(rng.normal(0, vol / 3, n)))
        for c, v in bars(C, O).items():
            P[c][:, j] = v
        if spot:
            for c, v in bars(C / k * scale, O / k * scale).items():
                S[c][:, spots.index(spot)] = v
        ft = np.arange(t0, t0 + n * HOUR, 8 * HOUR, dtype=np.int64)
        f_t.append(ft)
        f_r.append(np.full(ft.size, rate))
    perp = Panel(t0, perps, P["O"], P["H"], P["L"], P["C"], P["Q"], f_t, f_r)
    sp = Panel(t0, spots, S["O"], S["H"], S["L"], S["C"], S["Q"], [np.zeros(0, np.int64)] * len(spots),
               [np.zeros(0)] * len(spots))
    pairs = {p: (specs[p][0], specs[p][1]) for p in perps if specs[p][0]}
    m = B.Market(perp, sp, pairs, lambda D: list(perps))
    h = m.row(T0 + WEEK)
    if "DDDUSDT" in pairs:
        for c in "OHLCQ":
            getattr(m.spot, {"Q": "QV"}.get(c, c))[h - 5:h, m.sj["DDDUSDT"]] = np.nan
    return m


def _panel_arrays(p):
    return [p.O, p.H, p.L, p.C, p.QV]


def test_b_picks_use_rates_in_the_week_before_and_bars_before_D_only():
    m = bmarket()
    D = T0 + WEEK
    wk = B.week(m, D)
    assert wk["picks"] == ["AAAUSDT", "FFFUSDT", "1000BBBUSDT", "GGGUSDT", "HHHUSDT"]
    assert wk["no_pair"] == ["EEEUSDT"] and wk["few_spot_bars"] == ["DDDUSDT"]
    assert [x[0] for x in wk["ratio_excluded"]] == ["CCCUSDT"] and wk["ratio_excluded"][0][1] == pytest.approx(1 / 3)
    assert wk["F"]["AAAUSDT"] == pytest.approx(21 * 0.0003)          # 21 settlements in [D - 7 d, D)
    sl = B.slippage(m, D)
    later = copy.deepcopy(m)
    h = m.row(D)
    for arr in _panel_arrays(later.perp) + _panel_arrays(later.spot):
        arr[h:] *= np.random.default_rng(3).uniform(0.2, 5.0, size=arr[h:].shape)
    for ft, fr in zip(later.perp.f_t, later.perp.f_rate):
        fr[ft >= D] = 0.05 * np.sign(np.random.default_rng(4).normal(size=(ft >= D).sum()))
    assert B.week(later, D) == wk and B.slippage(later, D) == sl     # rates at or after D, bars from D on
    before = copy.deepcopy(m)
    j = m.pj["IIIUSDT"]
    before.perp.f_rate[j][before.perp.f_t[j] == D - 8 * HOUR] = 0.01
    assert B.week(before, D)["picks"] == ["IIIUSDT", "AAAUSDT", "FFFUSDT", "1000BBBUSDT", "GGGUSDT"]


def test_b_fills_at_the_0100_open_and_skips_a_missing_0100_bar():
    m = bmarket()
    pr = B.prepare(m, T0, T0 + 3 * DAY)
    W, skipped = B.weights_b1(m, pr.weeks)
    assert skipped == [] and len(W) == 1 and len(W[0]) == 5
    r, coins = B.book(pr, W, 2.0, 10_000, 0.25, Costs(0.0010, 0.0005, 0.0))
    k = m.row(T0 + HOUR)
    assert r.decisions[0]["t"] == T0 + HOUR and r.n_resizes == 0
    for i, c in enumerate(coins):
        spot, kk = m.pairs[c.name]
        po, so = m.perp.O[k, m.pj[c.name]], kk * m.spot.O[k, m.sj[spot]]
        assert po != m.perp.C[k - 1, m.pj[c.name]]                   # the open is not the 00:00 close
        assert r.pos[i].avg == pytest.approx(po * (1 - c.slip_p[k]), rel=1e-12)
        assert r.pos[i].traded == pytest.approx(r.pos[i].qp * (po + so), rel=1e-12)
    gap = copy.deepcopy(m)
    for arr in _panel_arrays(gap.perp):
        arr[k, m.pj["AAAUSDT"]] = np.nan
    W2, sk2 = B.weights_b1(gap, B.prepare(gap, T0, T0 + 3 * DAY).weeks)
    assert "AAAUSDT" not in W2[0] and len(W2[0]) == 4 and sk2 == [[B.utc(T0), "AAAUSDT"]]


def test_b_multiplier_hedge_cancels_price():
    """1000BBB perp against BBB spot with k = 1000: zero costs, zero funding, the spot exactly perp / k, so the book
    stays at its capital at every instant while the price moves."""
    specs = {"AAAUSDT": ("AAAUSDT", 1.0, 0.0, 1.0), "1000BBBUSDT": ("BBBUSDT", 1000.0, 0.0, 1.0)}
    m = bmarket(specs=specs, same_spot=True, vol=0.01)
    pr = B.prepare(m, T0, T0 + 12 * DAY)
    W = [{"AAAUSDT": 0.2, "1000BBBUSDT": 0.2} for _ in pr.weeks]
    r, coins = B.book(pr, W, 2.0, 10_000, 0.25, Costs(0.0, 0.0, 0.0), mult=0.0)
    i = [c.name for c in coins].index("1000BBBUSDT")
    assert r.pos[i].qs == pytest.approx(r.pos[i].qp) and np.ptp(coins[i].spot[100:]) > 1.0
    assert sum(p.n_liqs for p in r.pos) == 0
    np.testing.assert_allclose(r.nav, 10_000, rtol=1e-10)
    assert B.week(m, T0)["ratio"]["1000BBBUSDT"] == pytest.approx(1.0)


def test_b_delisting_closes_both_legs_at_the_last_closes():
    m = bmarket()
    X = m.row(T0 + 2 * DAY + 5 * HOUR)                 # FFF's spot has no bar from here on
    for arr in _panel_arrays(m.spot):
        arr[X:, m.sj["FFFUSDT"]] = np.nan
    pr = B.prepare(m, T0, T0 + 10 * DAY)
    W, _ = B.weights_b1(m, pr.weeks)
    assert "FFFUSDT" in W[0] and "FFFUSDT" not in W[1]              # next Monday it fails the spot-bar check
    c = Costs(0.0010, 0.0005, 0.0)
    r, coins = B.book(pr, W, 2.0, 10_000, 0.25, c)
    ev = [e for e in r.events if e["event"] == "close"]
    assert len(ev) == 1 and ev[0]["coin"] == "FFFUSDT" and ev[0]["t"] == int(m.t[X]) and ev[0]["why"] == "spot stopped"
    assert ev[0]["spot_px"] == m.spot.C[X - 1, m.sj["FFFUSDT"]]                     # the stopped leg's last close
    assert ev[0]["perp_px"] == m.perp.C[X - 1, m.pj["FFFUSDT"]]                     # the same hour's perp close
    assert ev[0]["perp_px"] != m.perp.O[X, m.pj["FFFUSDT"]]
    i = [d.name for d in coins].index("FFFUSDT")
    assert r.pos[i].qs == 0 and r.pos[i].qp == 0 and r.pos[i].wallet == 0
    res = B.b_result(r, coins, W, pr, 2.0, 10_000, 0.25, c)
    assert res["net_identity_error"] < 1e-6                         # coins' nets add up to the book's P&L
    assert res["by_coin"]["FFFUSDT"]["weeks_held"] == 1


def test_b_slippage_arrays_equal_to_the_scalar_give_the_same_book():
    t = grid()
    coins = three(t, seed=4)
    r1 = run(coins, t, T0, int(t[-1]), weights_a1(coins), 2.0, 10_000, 0.25, BASE)
    c2 = [copy.copy(c) for c in coins]
    for c in c2:
        c.slip_s = np.full(t.size, BASE.slip)
        c.slip_p = np.full(t.size, BASE.slip)
    r2 = run(c2, t, T0, int(t[-1]), weights_a1(c2), 2.0, 10_000, 0.25, BASE)
    np.testing.assert_allclose(r2.nav, r1.nav, rtol=1e-12)
    assert r2.pos[0].slip_cost == pytest.approx(r1.pos[0].slip_cost, rel=1e-12)


def test_b_instant_price_is_the_open_else_the_previous_close():
    O = np.array([np.nan, 10.0, np.nan, np.nan, 13.0])
    C = np.array([np.nan, 11.0, np.nan, np.nan, 14.0])
    np.testing.assert_array_equal(B._instant(O, C), [np.nan, 10.0, 11.0, 11.0, 13.0])
