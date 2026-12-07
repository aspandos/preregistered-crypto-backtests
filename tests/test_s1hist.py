"""S1 history backtest checks on synthetic data: z-score, exits, costs, funding, cooldown, no lookahead, twin,
planted edge, the loader's period cut, the bootstrap and the verdict."""
import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from lmap.s1hist import data as sdata
from lmap.s1hist.data import MIN_MS, Minutes, ms
from lmap.s1hist.engine import Costs, Variant, equity, funding, max_drawdown, run_exit, settle, signals, simulate, trade, zscore
from lmap.s1hist.score import MIN_TEST_TRADES, block_bootstrap, score_variant, verdict

T0 = ms("2024-01-01")
V0 = Variant("V0", 3.0, 0.003, 0.002, 10)


def make(n=4000, seed=0, vol=0.0004, flat=False, rate=0.0):
    rng = np.random.default_rng(seed)
    c = np.full(n, 100.0) if flat else 30_000 * np.exp(np.cumsum(rng.normal(0, vol, n)))
    o = np.concatenate([[c[0]], c[:-1]])
    wig = 0 if flat else np.abs(rng.normal(0, vol / 2, n))
    h, low = np.maximum(o, c) * (1 + wig), np.minimum(o, c) * (1 - wig)
    net = {k: rng.normal(0, 1, n) for k in ("perp", "spot", "eth", "sol")}
    f_t = np.arange(T0, T0 + n * MIN_MS, 8 * 3_600_000, dtype=np.int64)
    return Minutes(T0, o, h, low, c, net, o[::5].copy(), f_t, np.full(f_t.size, rate))


def zs(m):
    return {k: zscore(v) for k, v in m.net.items()}


def test_zscore_matches_hand_computation_and_needs_all_bars():
    x = np.random.default_rng(1).normal(0, 1, 100)
    z = zscore(x)
    assert np.isnan(z[:30]).all()
    w = x[40:70]
    assert z[70] == pytest.approx((x[70] - w.mean()) / w.std(ddof=1))
    x[50] = np.nan
    z2 = zscore(x)
    assert np.isnan(z2[50:81]).all() and np.isfinite(z2[81])
    assert np.isnan(zscore(np.ones(60))[40])                       # sd 0: no value


def path_market(prices_ohlc):
    """A market whose bars 0..k are given as (o, h, l, c) rows."""
    a = np.array(prices_ohlc, float)
    n = a.shape[0]
    net = {k: np.zeros(n) for k in ("perp", "spot", "eth", "sol")}
    return Minutes(T0, a[:, 0], a[:, 1], a[:, 2], a[:, 3], net, a[::5, 0].copy(), np.array([], np.int64), np.array([]))


def test_exits_target_stop_same_bar_gap_and_time():
    c0 = Costs(0, 0)
    flat = [(100, 100, 100, 100)] * 12
    # long target in bar 3
    m = path_market(flat[:3] + [(100, 100.31, 99.9, 100.2)] + flat[4:])
    assert run_exit(m, 1, 1, V0, c0, 11)[:3] == (pytest.approx(100.3), "tp", 4)
    # long: stop and target in the same bar -> stop
    m = path_market(flat[:3] + [(100, 100.4, 99.7, 100.1)] + flat[4:])
    raw, reason, x_end, both = run_exit(m, 1, 1, V0, c0, 11)
    assert (raw, reason, x_end, both) == (pytest.approx(99.8), "sl", 4, True)
    assert run_exit(m, 1, 1, V0, c0, 11, stop_first=False)[1] == "tp"
    # long: the bar opens below the stop -> fill at the open
    m = path_market(flat[:3] + [(99.5, 99.6, 99.4, 99.5)] + flat[4:])
    assert run_exit(m, 1, 1, V0, c0, 11)[:2] == (pytest.approx(99.5), "sl")
    # short mirror: target below, stop above
    m = path_market(flat[:3] + [(100, 100.1, 99.69, 99.9)] + flat[4:])
    assert run_exit(m, 1, -1, V0, c0, 11)[:2] == (pytest.approx(99.7), "tp")
    m = path_market(flat[:3] + [(100, 100.25, 99.9, 100)] + flat[4:])
    assert run_exit(m, 1, -1, V0, c0, 11)[:2] == (pytest.approx(100.2), "sl")
    # time stop: close of bar e + hold - 1
    m = path_market(flat[:10] + [(100, 100.1, 99.9, 100.05)] + flat[11:])
    assert run_exit(m, 1, 1, V0, c0, 11)[:3] == (pytest.approx(100.05), "time", 11)


def test_missing_time_stop_bar_exits_at_next_open():
    rows = [(100, 100, 100, 100)] * 14
    rows[10] = (np.nan,) * 4
    rows[11] = (100.07, 100.1, 100, 100.05)
    m = path_market(rows)
    raw, reason, x_end, _ = run_exit(m, 1, 1, V0, Costs(0, 0), 13)
    assert (raw, reason, x_end) == (pytest.approx(100.07), "time_gap", 11)


def test_flat_price_costs_are_12bp_and_twin_is_minus_costs():
    m = make(400, flat=True)
    s = settle(m, 100, 1, 100.0, 110, Costs())
    assert s["gross"] == 0 and s["net"] == pytest.approx(-0.0012, abs=2e-7)
    assert s["cost"] == pytest.approx(0.0012, abs=2e-7)
    m = make(3000, seed=4)
    for t in (100, 900, 2000):
        tr = trade(m, t, 1, V0, Costs(), 2999)
        assert tr["twin"] * 1e4 == pytest.approx(-12.0, abs=0.05)


def test_funding_sign_and_strict_interval():
    m = make(1200, flat=True, rate=0.0001)                # settlements at minute 0 and 480 and 960
    assert funding(m, 470, 490, 1, 100.0)[0] == pytest.approx(0.0001)
    assert funding(m, 470, 490, -1, 100.0)[0] == pytest.approx(-0.0001)
    assert funding(m, 480, 490, 1, 100.0)[0] == 0         # entry bar starts at the settlement
    assert funding(m, 470, 480, 1, 100.0)[0] == 0         # exit exactly at the settlement
    assert settle(m, 470, 1, 100.0, 490, Costs(0, 0))["net"] == pytest.approx(-0.0001)


def test_one_position_and_cooldown():
    m = make(3000, seed=2)
    z = zs(m)
    z["perp"] = np.full(m.n, 5.0)                          # a signal at every bar
    trades, counts = simulate(m, V0, z, 100, 2999)
    assert len(trades) > 50 and counts["blocked_by_position_or_cooldown"] > 0
    for a, b in zip(trades, trades[1:]):
        assert b["t"] >= a["x_end"]                         # signal close at least 60 s after the exit
        assert b["e"] >= a["x_end"] + 1
    assert all(t["dir"] == 1 for t in trades)


def test_period_bounds():
    m = make(3000, seed=3)
    z = zs(m)
    z["perp"] = np.full(m.n, -4.0)
    v = Variant("V2", 3.0, 0.006, 0.004, 60)
    trades, _ = simulate(m, v, z, 500, 1999)
    assert trades[0]["e"] >= 500 and all(t["e"] + 60 - 1 <= 1999 and t["x_end"] <= 2000 for t in trades)


def test_agreement_filters():
    m = make(500, seed=5)
    z = {k: np.full(m.n, np.nan) for k in m.net}
    z["perp"][[100, 200, 300]] = [3.5, -3.5, 3.5]
    z["eth"][[100, 200, 300]] = [3.1, -3.2, -3.5]
    z["sol"][[100, 200, 300]] = [3.0, -2.9, 3.5]
    z["spot"][[100, 200, 300]] = [4.0, 1.0, 3.0]
    assert list(signals(m, V0, z)) == [100, 200, 300]
    assert list(signals(m, Variant("V3", 3, .003, .002, 10, ("eth", "sol")), z)) == [100]
    assert list(signals(m, Variant("V4", 3, .003, .002, 10, ("spot",)), z)) == [100, 300]
    assert list(signals(m, Variant("V1", 4, .003, .002, 10), z)) == []


@pytest.mark.parametrize("v", [V0, Variant("V2", 3.0, 0.006, 0.004, 60), Variant("V3", 3, .003, .002, 10, ("eth", "sol"))])
def test_no_lookahead(v):
    """Scramble every price and flow from a cut onward: decisions before the cut must not change."""
    rng = np.random.default_rng(11)
    m, m2 = make(6000, seed=6), make(6000, seed=6)
    base = rng.standard_t(2, m.n)                          # fat tails and correlated markets: frequent signals
    for k in m.net:
        m.net[k] = base + rng.normal(0, 0.1, m.n)
        m2.net[k] = m.net[k].copy()
    cut = 3500
    for arr in (m2.O, m2.H, m2.L, m2.C):
        arr[cut:] *= rng.uniform(0.98, 1.02, m2.n - cut)
    for k in m2.net:
        m2.net[k][cut:] = rng.normal(0, 5, m2.n - cut)
    a, _ = simulate(m, v, zs(m), 100, 5999)
    b, _ = simulate(m2, v, zs(m2), 100, 5999)
    assert len([t for t in a if t["t"] < cut]) > 5
    key = lambda ts: [(t["t"], t["e"], t["dir"]) for t in ts if t["t"] < cut]
    assert key(a) == key(b)
    done = lambda ts: [(t["t"], t["x_end"], t["net"], t["twin"]) for t in ts if t["x_end"] <= cut]
    assert done(a) == done(b)


def test_planted_edge_is_found_and_random_walk_has_none():
    rng = np.random.default_rng(7)
    n = 60_000
    net = rng.normal(0, 1, n)
    r = rng.normal(0, 0.0003, n)
    bursts = rng.choice(np.arange(100, n - 20), 600, replace=False)
    net[bursts] = 8 * rng.choice([-1, 1], bursts.size)
    for b in bursts:                                        # price follows the burst over the next 10 min
        r[b + 1:b + 11] += np.sign(net[b]) * 0.0006
    c = 30_000 * np.exp(np.cumsum(r))
    o = np.concatenate([[c[0]], c[:-1]])
    m = Minutes(T0, o, np.maximum(o, c), np.minimum(o, c), c, {"perp": net}, o[::5].copy(),
                np.array([], np.int64), np.array([]))
    trades, _ = simulate(m, V0, {"perp": zscore(net)}, 100, n - 1)
    g = np.mean([t["gross"] for t in trades]) * 1e4
    assert len(trades) > 300 and g > 15
    m.net["perp"] = rng.normal(0, 1, n)                     # the same prices, unrelated flow
    m.net["perp"][bursts] = 8 * rng.choice([-1, 1], bursts.size)
    trades, _ = simulate(m, V0, {"perp": zscore(m.net["perp"])}, 100, n - 1)
    g0 = np.mean([t["gross"] for t in trades]) * 1e4
    assert abs(g0) < 6


def test_equity_ends_at_realized_net_and_drawdown():
    m = make(3000, seed=8, rate=0.0002)
    z = zs(m)
    z["perp"] = np.where(np.arange(m.n) % 97 == 0, 5.0, np.nan)
    trades, _ = simulate(m, V0, z, 50, 2999)
    eq = equity(m, trades, Costs(), 50, 2999, 10_000)
    assert eq[-1] - 10_000 == pytest.approx(sum(t["net"] for t in trades) * 10_000)
    assert max_drawdown(np.array([10, 12, 9, 11, 8.5, 13])) == pytest.approx(3.5)


def test_bootstrap_constant_and_score_runs_and_verdict():
    b = block_bootstrap(np.full(100, 0.002), np.ones(100))
    assert b["lo"] == pytest.approx(0.002) and b["hi"] == pytest.approx(0.002) and b["se"] == pytest.approx(0, abs=1e-12)
    m = make(30 * 1440, seed=9)
    res, t = score_variant(m, V0, zs(m), ("2024-01-02", "2024-01-29"))
    assert res["trades"] == len(t) > 0
    assert res["ci_net_bp"][0] <= res["mean_net_bp"] <= res["ci_net_bp"][1]
    assert res["mean_twin_bp"] == pytest.approx(-12.0, abs=0.1)
    assert set(res["sensitivity_mean_net_bp"]) == {"slip_0bp", "slip_2bp", "fee_0.04%", "target_first"}
    good = {"trades": 100, "mean_net_bp": 5.0, "ci_net_bp": [1.0, 9.0], "ci_rule_minus_twin_bp": [10.0, 20.0],
            "per_year_usdt": {"2025": 10.0, "2026": 5.0}, "max_drawdown_frac": 0.05}
    assert verdict(good, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "pass"
    assert verdict({**good, "max_drawdown_frac": 0.25}, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict({**good, "mean_net_bp": -1.0}, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "fail"
    few = {**good, "trades": MIN_TEST_TRADES - 1, "mean_net_bp": -30.0}
    assert verdict(few, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"


def _zip(path, rows):
    buf = io.StringIO()
    pd.DataFrame(rows).to_csv(buf, header=False, index=False)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.stem + ".csv", buf.getvalue())


def test_loader_cuts_at_last_day_and_reads_microseconds(tmp_path, monkeypatch):
    monkeypatch.setattr(sdata, "RAW", tmp_path)
    monkeypatch.setattr(sdata, "GRID_START", "2024-12-31")
    folder = sdata.SETS["perp"][0]
    (tmp_path / folder).mkdir()
    t_dec, t_jan = ms("2024-12-31"), ms("2025-01-01")
    k = lambda t, us=False: [t * 1000 if us else t, 100, 101, 99, 100.5, 10, t + 59_999, 1000, 5, 7, 700, 0]
    _zip(tmp_path / folder / "BTCUSDT-1m-2024-12.zip", [k(t_dec + i * MIN_MS) for i in range(1440)])
    _zip(tmp_path / folder / "BTCUSDT-1m-2025-01.zip", [k(t_jan + i * MIN_MS, us=True) for i in range(1440)])
    for f in sdata.MARK[1:]:
        (tmp_path / f).mkdir()
        _zip(tmp_path / f / "BTCUSDT-5m-2024-12.zip", [k(t_dec + i * 300_000) for i in range(288)])
        _zip(tmp_path / f / "BTCUSDT-5m-2025-01.zip", [k(t_jan + i * 300_000) for i in range(288)])
    for f in sdata.FUNDING[1:]:
        (tmp_path / f).mkdir()
        _zip(tmp_path / f / "BTCUSDT-fundingRate-2024-12.zip", [[t_dec + h * 3_600_000, 8, 0.0001] for h in (0, 8, 16)])
        _zip(tmp_path / f / "BTCUSDT-fundingRate-2025-01.zip", [[t_jan + h * 3_600_000, 8, 0.0001] for h in (0, 8, 16)])
    m = sdata.load("2024-12-31", ("perp",))
    assert m.n == 1440 and m.qa["perp_last_bar_ms"] == t_dec + 1439 * MIN_MS and m.f_t.max() < t_jan
    assert m.net["perp"][0] == pytest.approx(2 * 7 - 10)
    m2 = sdata.load("2025-01-01", ("perp",))
    assert m2.n == 2880 and np.isfinite(m2.O).all() and m2.MO5.size == 576
