"""Per-second S1 replay checks on synthetic trades: the z-score equals paper.py's tick() logic, fills, exits, costs,
funding, live's blocking rule, no lookahead, a planted edge, the loader and the verdict."""
import io
import math
import zipfile
from collections import deque

import numpy as np
import pytest

from lmap.s1sec import data as sdata
from lmap.s1sec.__main__ import score, verdict
from lmap.s1sec.data import Ticks, day_ms
from lmap.s1sec.engine import Params, per_second, run_exit, settle, simulate, zscores

T0 = day_ms("2026-11-01")


def make(seconds=4000, rate=3, seed=0, vol=0.00005, flat=False, fat=False):
    rng = np.random.default_rng(seed)
    n = seconds * rate
    t = np.sort(T0 + rng.integers(0, seconds * 1000, n)).astype(np.int64)
    p = np.full(n, 100.0) if flat else 30_000 * np.exp(np.cumsum(rng.normal(0, vol, n)))
    q = (rng.standard_t(2, n) if fat else rng.normal(0, 1, n))
    return Ticks(t, p, q, T0, T0 + seconds * 1000)


def ref_z(tk):
    """paper.py tick() on trade times: flow per second, net60 over the last 60 s, 1800-value history."""
    n = (tk.end_ms - tk.start_ms) // 1000
    flow, hist, out, j = {}, deque(maxlen=1800), np.full(n, np.nan), 0
    for i in range(n):
        sec = tk.start_ms // 1000 + i
        while j < tk.t.size and tk.t[j] < sec * 1000:
            k = int(tk.t[j] // 1000)
            flow[k] = flow.get(k, 0.0) + tk.q[j]
            j += 1
        for k in [k for k in flow if k < sec - 60]:
            del flow[k]
        net60 = sum(v for k, v in flow.items() if sec - 60 <= k < sec)
        if len(hist) >= 1800:
            mu = sum(hist) / len(hist)
            sd = math.sqrt(sum((x - mu) ** 2 for x in hist) / (len(hist) - 1))
            out[i] = (net60 - mu) / sd if sd > 0 else np.nan
        hist.append(net60)
    return out


def test_z_matches_paper_tick_logic():
    tk = make(2600, seed=1)
    a, b = zscores(per_second(tk)), ref_z(tk)
    assert np.isnan(a[:1800]).all() and np.isnan(b[:1800]).all()
    np.testing.assert_allclose(a[1800:], b[1800:], rtol=1e-7, atol=1e-9)


def hand(prices, times):
    return Ticks(np.array(times, np.int64), np.array(prices, float), np.zeros(len(prices)), T0, T0 + 2_000_000)


def test_fills_and_exits():
    pr = Params(slip_bps=0.0)
    # entry at the first trade >= +250 ms; target touched at 5 s; exit fill at the first trade >= trigger + 250 ms
    tk = hand([100, 100, 100.1, 100.31, 100.2, 100.25], [T0, T0 + 300, T0 + 2000, T0 + 5000, T0 + 5100, T0 + 5300])
    trig, reason, x = run_exit(tk, 1, 1, pr)
    assert (trig, reason, x) == (3, "tp", 5)
    # stop for a long; target for a short on the same path
    tk = hand([100, 100, 99.79, 99.7, 99.6], [T0, T0 + 300, T0 + 4000, T0 + 4300, T0 + 9000])
    assert run_exit(tk, 1, 1, pr)[:2] == (2, "sl") and run_exit(tk, 1, 1, pr)[2] == 3
    assert run_exit(tk, 1, -1, pr)[1] == "tp"
    # time stop: the first trade at or after entry + 10 min, filled 250 ms later
    e = T0 + 300
    tk = hand([100, 100, 100.05, 100.02, 100.01], [T0, e, e + 300_000, e + 600_010, e + 600_400])
    assert run_exit(tk, 1, 1, pr) == (3, "time", 4)


def test_flat_costs_and_twins():
    tk = make(5000, flat=True, seed=2)
    z = np.full((tk.end_ms - tk.start_ms) // 1000, np.nan)
    z[2000] = 4.0
    tr, _ = simulate(tk, z)
    t = tr[0]
    assert t["reason"] == "time" and t["gross"] == 0
    assert t["net"] * 1e4 == pytest.approx(-12.0, abs=0.01)
    assert t["twin"] * 1e4 == pytest.approx(-12.0, abs=0.01) and t["same_exit_twin"] * 1e4 == pytest.approx(-12.0, abs=0.01)
    assert t["entry_ms"] >= t["S"] + 250 and t["exit_ms"] >= t["trig_ms"] + 250


def test_funding_strictly_between_entry_fill_and_trigger():
    tk = hand([100] * 5, [T0, T0 + 1000, T0 + 2000, T0 + 3000, T0 + 4000])
    tk.f_t, tk.f_rate = np.array([T0 + 2000, T0 + 3500], np.int64), np.array([0.0001, 0.0001])
    pr = Params(fee=0, slip_bps=0)
    assert settle(tk, 1, 4, 4, 1, pr)["fund"] == pytest.approx(0.0002)
    assert settle(tk, 1, 4, 4, -1, pr)["net"] == pytest.approx(0.0002)
    assert settle(tk, 2, 4, 3, 1, pr)["fund"] == 0          # entry fill at the settlement; trigger before 3500


def test_live_blocking_rule():
    tk = make(9000, seed=3)
    z = np.full((tk.end_ms - tk.start_ms) // 1000, 5.0)
    tr, counts = simulate(tk, z)
    assert len(tr) > 5 and counts["blocked_by_position_or_cooldown"] > 0
    for a, b in zip(tr, tr[1:]):
        assert b["S"] >= a["exit_ms"] + 60_000 and b["S"] > a["twin_exit_ms"]
    assert all(t["S"] <= tk.end_ms - 660_000 for t in tr)


def test_no_lookahead():
    tk, tk2 = make(24_000, seed=4, fat=True, vol=0.0003), make(24_000, seed=4, fat=True, vol=0.0003)
    cut = T0 + 15_000_000
    rng = np.random.default_rng(5)
    m = tk2.t >= cut
    tk2.p[m] *= rng.uniform(0.99, 1.01, m.sum())
    tk2.q[m] = rng.normal(0, 9, m.sum())
    a, _ = simulate(tk, zscores(per_second(tk)))
    b, _ = simulate(tk2, zscores(per_second(tk2)))
    pre = lambda ts: [(t["S"], t["dir"]) for t in ts if t["S"] < cut - 1000]
    assert len(pre(a)) > 3 and pre(a) == pre(b)
    done = lambda ts: [(t["S"], t["exit_ms"], t["net"]) for t in ts if t["exit_ms"] < cut - 1000 and t["twin_exit_ms"] < cut - 1000]
    assert done(a) == done(b)


def test_planted_edge_is_found():
    rng = np.random.default_rng(6)
    seconds = 40_000
    tk = make(seconds, seed=6, vol=0.00003)
    bursts = np.arange(2400, seconds - 1200, 900) + rng.integers(0, 100, 42)[:len(range(2400, seconds - 1200, 900))]
    for bs in bursts:                                      # a 60 s buy burst, then price drifts up 0.5% over 5 min
        sel = (tk.t >= T0 + bs * 1000 - 60_000) & (tk.t < T0 + bs * 1000)
        tk.q[sel] += 6.0
        after = tk.t >= T0 + bs * 1000 + 300
        ramp = np.clip((tk.t[after] - (T0 + bs * 1000)) / 300_000, 0, 1)
        tk.p[after] *= 1 + 0.005 * ramp
    tr, _ = simulate(tk, zscores(per_second(tk)))
    assert len(tr) > 25 and np.mean([t["gross"] for t in tr]) * 1e4 > 8


def _zip(path, text):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.stem + ".csv", text)


def test_loader_header_bools_and_day_cut(tmp_path, monkeypatch):
    monkeypatch.setattr(sdata, "RAW", tmp_path)
    (tmp_path / sdata.FOLDER).mkdir()
    d1, d2 = day_ms("2026-11-01"), day_ms("2026-11-02")
    head = "agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker\n"
    _zip(tmp_path / sdata.FOLDER / "BTCUSDT-aggTrades-2026-11-01.zip",
         head + f"1,100.5,2.0,1,1,{d1 + 5},true\n2,100.6,1.5,2,2,{d1 + 1500},false\n")
    _zip(tmp_path / sdata.FOLDER / "BTCUSDT-aggTrades-2026-11-02.zip",
         f"3,100.7,1.0,3,3,{d2 + 10},False\n4,100.8,1.0,4,4,{d2 + 86_400_000 + 5},True\n")
    tk = sdata.load(["2026-11-01", "2026-11-02"], funding=False)
    assert list(tk.q) == [-2.0, 1.5, 1.0] and list(tk.p) == [100.5, 100.6, 100.7]
    assert tk.start_ms == d1 and tk.end_ms == d2 + 86_400_000 and tk.qa["trades_per_day"]["2026-11-02"] == 2


def test_score_runs_and_verdict():
    tk = make(30_000, seed=7, fat=True, vol=0.0002)
    res, t = score(tk, sensitivity=False)
    assert res["trades"] == len(t) > 10 and res["ci_net_bp"][0] <= res["mean_net_bp"] <= res["ci_net_bp"][1]
    assert res["mean_same_exit_twin_bp"] == pytest.approx(-12.0, abs=0.1)
    good = {"trades": 100, "mean_net_bp": 3.0, "ci_net_bp": [1.0, 5.0], "ci_rule_minus_twin_bp": [2.0, 9.0], "max_drawdown_usdt": 50.0}
    assert verdict(good)["verdict"] == "pass"
    assert verdict({**good, "ci_rule_minus_twin_bp": [-1.0, 9.0]})["verdict"] == "inconclusive"
    assert verdict({**good, "mean_net_bp": -1.0})["verdict"] == "fail"
    assert verdict({**good, "max_drawdown_usdt": 250.0})["verdict"] == "fail"
    assert verdict({**good, "trades": 29, "mean_net_bp": -5.0})["verdict"] == "inconclusive"
