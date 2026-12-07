"""Top-movers backtest checks on synthetic data: eligibility, ranking, no lookahead, costs, funding sign, stop, gap
exits, the twin, a planted reversal, the bootstrap, the loader and the universe rules. No real data is read."""
import io
import zipfile

import numpy as np
import pytest

from lmap.movers import data as D
from lmap.movers.data import HOUR_MS, Panel, ms
from lmap.movers.engine import NOTIONAL, Costs, Variant, decision_hours, features, rank, run_variant, trade
from lmap.movers.score import block_bootstrap, capital, equity_drawdown, verdict
from lmap.movers.universe import classify

T0 = ms("2024-01-01")


def make_panel(n_days=20, S=12, seed=0, vol=0.01, flat=False, qv=1e6, rate=0.0, interval_h=8):
    rng = np.random.default_rng(seed)
    n = n_days * 24
    if flat:
        C = np.full((n, S), 10.0)
    else:
        C = 10 * np.exp(np.cumsum(rng.normal(0, vol, (n, S)), axis=0))
    O = np.vstack([C[:1], C[:-1]])
    H = np.maximum(O, C) * 1.001
    L = np.minimum(O, C) * 0.999
    QV = np.full((n, S), float(qv))
    f_t = [np.arange(T0, T0 + n * HOUR_MS, interval_h * HOUR_MS, dtype=np.int64) for _ in range(S)]
    f_r = [np.full(f.size, rate) for f in f_t]
    return Panel(T0, [f"S{j:02d}USDT" for j in range(S)], O, H, L, C, QV, f_t, f_r)


def test_eligibility_and_ranking():
    p = make_panel(10, S=8, flat=True)
    T = 9 * 24
    moves = [0.5, 0.2, -0.3, -0.1, 0.05, 0.2, -0.6, 0.0]
    for j, m in enumerate(moves):
        p.C[T - 1, j] = 10 * (1 + m)
    p.QV[T - 24:T, 4] = 1000.0               # S04: 24 h volume 24,000 USDT < 5M
    p.C[: T - 100, 5] = np.nan               # S05: about 4 days of bars only
    p.O[: T - 100, 5] = np.nan
    f = features(p, T)
    assert not f["eligible"][4] and not f["eligible"][5]
    g, lo = rank(f, 5)
    assert list(g) == [0, 1]                 # 0.5, 0.2 (S05's 0.2 is ineligible); 0.0 is neither
    assert list(lo) == [6, 2, 3]
    g2, lo2 = rank(f, 1)
    assert list(g2) == [0] and list(lo2) == [6]


def test_ties_by_symbol_name_and_stable_rule():
    p = make_panel(10, S=4, flat=True)
    T = 9 * 24
    p.C[T - 1, :] = [12.0, 12.0, 12.0, 12.0]
    p.C[:T, 3] = 1.0                          # S03 sits at 1.00: stable by price
    p.C[T - 1, 3] = 1.01
    p.C[T - 25, 3] = 1.0
    f = features(p, T)
    assert f["stable"][3] and not f["eligible"][3]
    g, _ = rank(f, 5)
    assert list(g) == [0, 1, 2]


def test_features_use_no_bar_at_or_after_T():
    p = make_panel(12, S=6, seed=1)
    T = 10 * 24
    f1 = features(p, T)
    for arr in (p.O, p.H, p.L, p.C, p.QV):
        arr[T:] = arr[T:] * 3.7
    f2 = features(p, T)
    for k in ("r24", "sigma", "v7", "qv24", "eligible"):
        assert np.array_equal(f1[k], f2[k], equal_nan=True)


def test_trade_reads_nothing_after_exit():
    p = make_panel(12, S=3, seed=2, rate=0.0003)
    T = 8 * 24
    a = trade(p, 1, T, 1, 24, 0.0, 0.05, 0.001, 0.0005)
    for arr in (p.O, p.H, p.L, p.C):
        arr[T + 25:] *= 5
    p.f_rate[1][p.f_t[1] > p.time(T + 24)] = 0.5
    b = trade(p, 1, T, 1, 24, 0.0, 0.05, 0.001, 0.0005)
    assert a["net"] == b["net"]


def test_flat_price_costs_and_twin():
    p = make_panel(10, S=2, flat=True)
    T = 8 * 24
    s = 0.0007
    for d in (1, -1):
        t = trade(p, 0, T, d, 24, 0.0, 0.05, s, 0.0005)
        assert t["gross"] == 0 and t["fund"] == 0
        # quantity is 1,000 USDT at the entry fill, so the cost is (2 fee + 2 s) / (1 + d s) of the notional
        assert t["net"] == pytest.approx(-(2 * 0.0005 + 2 * s) / (1 + d * s), rel=1e-12)
        assert t["fee"] + t["slip"] == pytest.approx(-t["net"], abs=1e-12)
    v = Variant("x", False, 1, 24, 0.0)
    p.C[T - 1, 0] = 11.0                      # S00 a gainer at T
    trades, _ = run_variant(p, v, ("2024-01-09", "2024-01-10"), Costs(), path=False)
    assert trades and all(x["twin"] == pytest.approx(-(2 * 0.0005 + 2 * x["s"]), abs=1e-6) for x in trades)


def test_slippage_model():
    c = Costs()
    assert c.slippage(0.15, 30e6) == pytest.approx(0.0002 + 0.15 * np.sqrt(1000 / 30e6))
    assert Costs(slip_mult=0).slippage(0.5, 1e6) == 0
    assert Costs(slip_mult=2).slippage(0.1, 1e8) == pytest.approx(2 * (0.0002 + 0.1 * np.sqrt(1e-5)))


def test_funding_sign_and_settlements_inside_hold():
    p = make_panel(6, S=1, flat=True, rate=0.0001)      # 8 h settlements at 00, 08, 16
    T = 3 * 24
    long_ = trade(p, 0, T, 1, 24, 0.0, 0.0, 0.0, 0.0)
    short = trade(p, 0, T, -1, 24, 0.0, 0.0, 0.0, 0.0)
    assert long_["n_fund"] == 3                          # 08:00, 16:00 and the next 00:00, not this 00:00
    assert long_["fund"] == pytest.approx(-0.0003)
    assert short["fund"] == pytest.approx(+0.0003)
    p4 = make_panel(6, S=1, flat=True, rate=-0.002, interval_h=4)
    t = trade(p4, 0, T, 1, 24, 0.0, 0.0, 0.0, 0.0)
    assert t["n_fund"] == 6 and t["fund"] == pytest.approx(+0.012)   # a long receives negative funding


def test_stop_level_gap_and_twin_with_stop():
    p = make_panel(6, S=1, flat=True)
    T = 3 * 24
    sig = 0.10
    lvl = 10.0 * np.exp(-sig)
    p.L[T + 5, 0] = lvl - 0.01                          # the low crosses the long stop inside bar T+5
    t = trade(p, 0, T, 1, 24, 1.0, sig, 0.0, 0.0)
    assert t["reason"] == "stop" and t["xb"] == T + 5
    assert t["gross"] == pytest.approx(np.exp(-sig) - 1)
    p.O[T + 3, 0] = 8.0                                  # a gap: bar T+3 opens below the stop
    p.L[T + 3, 0] = 7.9
    g = trade(p, 0, T, 1, 24, 1.0, sig, 0.0, 0.0)
    assert g["xb"] == T + 3 and g["gross"] == pytest.approx(-0.2)
    sh = trade(p, 0, T, -1, 24, 1.0, sig, 0.0, 0.0)     # the short's stop is above: never touched here
    assert sh["reason"] == "time" and sh["gross"] == 0


def test_gap_or_delisting_exit():
    p = make_panel(6, S=1, flat=True)
    T = 3 * 24
    p.C[T + 10, 0] = 12.0
    for arr in (p.O, p.H, p.L, p.C):
        arr[T + 11:, 0] = np.nan                         # delisted after bar T+10
    t = trade(p, 0, T, 1, 24, 0.0, 0.05, 0.0, 0.0)
    assert t["reason"] == "gap" and t["xb"] == T + 10 and t["gross"] == pytest.approx(0.2)
    p.O[T, 0] = np.nan
    assert trade(p, 0, T, 1, 24, 0.0, 0.05, 0.0, 0.0) is None


def test_momentum_and_reversal_mirror():
    p = make_panel(30, S=15, seed=4, vol=0.02)
    per = ("2024-01-10", "2024-01-29")
    mom, _ = run_variant(p, Variant("m", True, 5, 24, 0.0), per, Costs(), path=False)
    rev, _ = run_variant(p, Variant("r", False, 5, 24, 0.0), per, Costs(), path=False)
    assert len(mom) == len(rev) > 0
    for a, b in zip(mom, rev):
        assert (a["symbol"], a["T"]) == (b["symbol"], b["T"]) and a["d"] == -b["d"]
        assert a["gross"] == pytest.approx(-b["gross"]) and a["twin"] == b["twin"]


def test_planted_reversal_is_found():
    rng = np.random.default_rng(7)
    n_days, S = 40, 20
    r = rng.normal(0, 0.05, (n_days, S))
    for t in range(1, n_days):
        r[t] += -0.5 * r[t - 1]                          # daily returns revert half of yesterday's move
    hourly = np.repeat(r / 24, 24, axis=0)
    C = 10 * np.exp(np.cumsum(hourly, axis=0))
    p = make_panel(n_days, S)
    p.C, p.O = C, np.vstack([C[:1], C[:-1]])
    p.H, p.L = np.maximum(p.O, p.C), np.minimum(p.O, p.C)
    per = ("2024-01-10", "2024-02-08")
    mom, _ = run_variant(p, Variant("m", True, 5, 24, 0.0), per, Costs(), path=False)
    rev, _ = run_variant(p, Variant("r", False, 5, 24, 0.0), per, Costs(), path=False)
    assert np.mean([x["gross"] for x in rev]) > 0.005 > -0.005 > np.mean([x["gross"] for x in mom])


def test_decision_hours_respect_period_end():
    p = make_panel(20, S=1)
    hrs = decision_hours(p, ("2024-01-10", "2024-01-15"), 72)
    last0 = p.index("2024-01-15")
    assert hrs[0] == p.index("2024-01-10") and max(hrs) + 72 <= last0 and max(hrs) + 72 + 24 > last0
    assert all((h % 24) == 0 for h in hrs)


def test_capital_and_drawdown():
    assert [capital(Variant("a", True, 5, 24, 0)), capital(Variant("b", True, 5, 72, 0)),
            capital(Variant("c", True, 2, 24, 1.0))] == [10_000, 30_000, 4_000]
    p = make_panel(6, S=1, flat=True)
    T = p.index("2024-01-03")
    trades = [{"T": T, "path": np.array([-100.0, -300.0, 50.0])},
              {"T": T + 5, "path": np.array([-20.0])}]
    assert equity_drawdown(p, trades, ("2024-01-03", "2024-01-04"), 10_000) == pytest.approx(300.0)


def test_bootstrap_and_verdict():
    rng = np.random.default_rng(0)
    day_n = np.full(300, 10.0)
    day_net = rng.normal(0.01, 0.05, 300)
    b = block_bootstrap(day_net, day_n)
    m = day_net.sum() / day_n.sum()
    assert b["lo"] < m < b["hi"] and b["se"] > 0
    base = {"trades": 100, "mean_net_bp": 5.0, "ci_net_bp": [1.0, 9.0], "ci_rule_minus_twin_bp": [2.0, 30.0],
            "per_year_usdt": {"2025": 10.0, "2026": 5.0}, "max_drawdown_frac": 0.1}
    assert verdict(base, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "pass"
    assert verdict({**base, "max_drawdown_frac": 0.3}, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    assert verdict({**base, "mean_net_bp": -1.0}, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "fail"
    assert verdict({**base, "trades": 20}, {"mean_net_bp": 1.0}, 0.2, ["2025", "2026"])["verdict"] == "inconclusive"
    # amendment 1: the drawdown is reported, not scored
    nd = verdict({**base, "max_drawdown_frac": 0.3}, {"mean_net_bp": 1.0}, None, ["2025", "2026"], 0.2)
    assert nd["verdict"] == "pass" and nd["reported"] == {"5_test_drawdown_below_limit_not_scored": False}
    assert "5_test_drawdown_below_limit" not in nd["checks"]


def test_score_variant_end_to_end():
    from lmap.movers.score import all_features, score_variant
    p = make_panel(60, S=15, seed=9, vol=0.02, qv=1e6, rate=0.0001)
    per = ("2024-01-10", "2024-02-28")
    feats, cache = all_features(p, per), {}
    for v in (Variant("MOM_K5_24h", True, 5, 24, 0.0), Variant("REV_K5_24h_stop", False, 5, 24, 1.0),
              Variant("MOM_K5_72h", True, 5, 72, 0.0)):
        res, t = score_variant(p, v, per, feats, cache)
        assert res["trades"] == len(t) > 0 and res["ci_net_bp"][0] <= res["mean_net_bp"] <= res["ci_net_bp"][1]
        assert res["mean_net_bp"] == pytest.approx(res["mean_gross_bp"] + res["mean_fund_bp"] - res["mean_fee_bp"] - res["mean_slip_bp"])
        assert sum(x["trades"] for x in res["per_year"].values()) == res["trades"]
        assert res["sensitivity_mean_net_bp"]["slip_x0"] > res["mean_net_bp"] > res["sensitivity_mean_net_bp"]["slip_x2"]
        assert res["max_drawdown_usdt"] >= 0 and res["decision_days"] > 0
        # a roll: the same coin and direction reopened at this trade's time exit; merging it only saves costs
        assert 0 < res["rolls"]["share"] < 1 and res["rolls"]["mean_net_bp_rolls_merged"] > res["mean_net_bp"]


def test_report_tables_render():
    from lmap.movers import tables
    from lmap.movers.score import all_features, score_variant
    p = make_panel(40, S=12, seed=3, vol=0.02, rate=0.0001)
    per = ("2024-01-10", "2024-02-08")
    feats, cache, test, verd = all_features(p, per), {}, {}, {}
    for v in (Variant("MOM_K5_24h", True, 5, 24, 0.0), Variant("REV_K2_24h", False, 2, 24, 0.0)):
        test[v.name], _ = score_variant(p, v, per, feats, cache)
        verd[v.name] = verdict(test[v.name], test[v.name], 0.2, ["2024"])
    res = {"test": test, "train": test, "verdicts": verd}
    for fn in (tables.verdicts, tables.checks, tables.per_year, tables.per_month, tables.breakdown, tables.by_move,
               tables.sensitivity):
        md = fn(res)
        assert "MOM_K5_24h" in md or "| 2024-" in md


def test_universe_classify():
    coin = {"contractType": "PERPETUAL", "underlyingType": "COIN", "baseAsset": "PEPE"}
    assert classify("1000PEPEUSDT", coin) is None
    assert classify("LUNAUSDT", None) is None                                  # delisted, not in exchangeInfo
    assert classify("BTCUSDT_250328", None) == "not a USDT perpetual name"
    assert classify("WLFIUSDC", None) == "not a USDT perpetual name"
    assert classify("TSLAUSDT", {"contractType": "TRADIFI_PERPETUAL", "underlyingType": "EQUITY"}).startswith("TradFi")
    assert classify("BTCDOMUSDT", {"contractType": "PERPETUAL", "underlyingType": "INDEX"}).startswith("not a coin")
    assert classify("DOTECOUSDT", None) == "index contract (delisted)"
    assert classify("USDCUSDT", {**coin, "baseAsset": "USDC"}) == "stablecoin"
    assert classify("PAXGUSDT", {**coin, "baseAsset": "PAXG"}) == "tokenized gold"


def _zip(path, name, text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
    path.write_bytes(buf.getvalue())


def test_loader_cut_glob_zero_trades_and_funding(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "RAW", tmp_path)
    (tmp_path / D.K_DIR).mkdir()
    (tmp_path / D.F_DIR).mkdir()
    t0 = ms("2020-11-01")
    head = "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n"

    def rows(start, n, price, count=5):
        return "".join(f"{start + h * HOUR_MS},{price},{price},{price},{price},1,0,{price},{count},0,0,0\n" for h in range(n))
    _zip(tmp_path / D.K_DIR / "ETHUSDT-1h-2020-11.zip", "ETHUSDT-1h-2020-11.csv", head + rows(t0, 3, 2.0) + rows(t0 + 3 * HOUR_MS, 1, 2.0, count=0))
    _zip(tmp_path / D.K_DIR / "ETHUSDT-1h-2020-12.zip", "ETHUSDT-1h-2020-12.csv", rows(ms("2020-12-01"), 2, 3.0))
    _zip(tmp_path / D.K_DIR / "ETHFIUSDT-1h-2020-11.zip", "ETHFIUSDT-1h-2020-11.csv", head + rows(t0, 2, 9.0))
    _zip(tmp_path / D.F_DIR / "ETHUSDT-fundingRate-2020-11.zip", "x.csv",
         "calc_time,funding_interval_hours,last_funding_rate\n" + f"{t0 + 8 * HOUR_MS + 3},8,0.0001\n")
    _zip(tmp_path / D.F_DIR / "ETHUSDT-fundingRate-2020-12.zip", "y.csv", f"{ms('2020-12-01') + 8 * HOUR_MS},8,0.0002\n")
    p = D.load("2020-11-30", symbols=["ETHUSDT", "ETHFIUSDT"], workers=1)
    j = p.symbols.index("ETHUSDT")
    assert np.isfinite(p.C[:3, j]).all() and np.isnan(p.C[3, j])            # the zero-trade row is missing
    assert np.isnan(p.C[24 * 30:, j]).all()                                  # nothing after the cut day
    assert list(p.f_t[j]) == [t0 + 8 * HOUR_MS] and list(p.f_rate[j]) == [0.0001]
    k = p.symbols.index("ETHFIUSDT")
    assert p.C[0, k] == 9.0 and np.isnan(p.C[2, k])                          # ETH's glob didn't take ETHFI's file
    assert p.qa["zero_trade_rows"] == 1
    q = D.load("2020-12-31", symbols=["ETHUSDT"], workers=1)
    assert q.C[q.index("2020-12-01"), 0] == 3.0 and q.f_rate[0][-1] == 0.0002


def test_report_tables_with_no_trades():
    from lmap.movers import tables
    empty = {"trades": 0}
    res = {"test": {"A": empty, "B": empty}, "train": {"A": empty, "B": empty},
           "verdicts": {"A": verdict(empty, empty, None, ["2025"]), "B": verdict(empty, empty, None, ["2025"])}}
    for fn in (tables.checks, tables.by_move, tables.sensitivity):
        assert fn(res) == tables.NO_TRADES
    # first variant without trades: the checks columns come from the others, and its row shows "–"
    p = make_panel(40, S=12, seed=3, vol=0.02)
    from lmap.movers.score import all_features, score_variant
    per = ("2024-01-10", "2024-02-08")
    x, _ = score_variant(p, Variant("MOM_K5_24h", True, 5, 24, 0.0), per, all_features(p, per), {})
    res = {"test": {"A": empty, "B": x}, "train": {"A": empty, "B": x},
           "verdicts": {"A": verdict(empty, empty, None, ["2024"], 0.2), "B": verdict(x, x, None, ["2024"], 0.2)}}
    md = tables.checks(res)
    assert "| A | – |" in md and "(not scored)" in md and "B" in md


def test_train_mismatch():
    from lmap.movers.__main__ import train_mismatch
    ref = {"A": {"trades": 10, "mean_net_bp": 1.5, "mean_twin_bp": -20.0}, "B": {"trades": 0, "mean_net_bp": None}}
    assert train_mismatch({"A": {"trades": 10, "mean_net_bp": 1.5, "mean_twin_bp": -20.0},
                           "B": {"trades": 0, "mean_net_bp": float("nan")}}, ref) == {}
    bad = train_mismatch({"A": {"trades": 11, "mean_net_bp": 1.5 + 1e-6, "mean_twin_bp": -20.0},
                          "C": {"trades": 1}}, ref)
    assert set(bad) == {"A", "C"} and "trades" in bad["A"] and "mean_net_bp" in bad["A"]


def _complete_download(M, tmp_path, monkeypatch, missing=(), failures=()):
    (tmp_path / "manifest.json").write_text(__import__("json").dumps({"failures": list(failures)}), encoding="utf-8")
    monkeypatch.setattr(M, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setattr(M, "missing_plan_files", lambda: list(missing))


def _fake_run_test(tmp_path, monkeypatch, status: str, ref_trades: int, missing=(), failures=()):
    from lmap.movers import __main__ as M
    _complete_download(M, tmp_path, monkeypatch, missing, failures)
    log, ref_file = tmp_path / "runs.jsonl", tmp_path / "results_train.json"
    ref_file.write_text('{"git_head": "abc", "variants": {"V": {"trades": %d, "mean_net_bp": 2.0, "mean_twin_bp": -9.0}}}'
                        % ref_trades, encoding="utf-8")
    monkeypatch.setattr(M, "TEST_LOG", log)
    monkeypatch.setattr(M, "TRAIN_RESULTS", ref_file)
    monkeypatch.setattr(M, "_git", lambda *a: status if a[0] == "status" else "abc")
    monkeypatch.setattr(M, "_prereg", lambda: {"amendments": {"pass_bar_agreed": True},
                                              "movers": {"periods": {"train": ["2020-12-01", "2024-12-31"],
                                                                     "test": ["2025-01-01", "2026-10-31"]}}})
    monkeypatch.setattr(M, "variants", lambda pr: [Variant("V", True, 5, 24, 0.0)])
    monkeypatch.setattr(M, "load", lambda day: type("P", (), {"qa": {}})())
    scored = []

    def fake_score(p, vs, period, tag):
        scored.append(tag)
        return {"V": {"trades": 5, "mean_net_bp": 2.0, "mean_twin_bp": -9.0}}
    monkeypatch.setattr(M, "_score_period", fake_score)
    return M.run_test("unit test"), log, scored


def test_run_test_refuses_dirty_tree(tmp_path, monkeypatch):
    rc, log, scored = _fake_run_test(tmp_path, monkeypatch, " M src/lmap/load.py", 5)
    assert rc == 2 and not log.exists() and scored == []


def test_run_test_refuses_missing_plan_files_or_download_failures(tmp_path, monkeypatch):
    for kw in ({"missing": ["data/futures/um/monthly/klines/X/1h/X-1h-2025-10.zip"]},
               {"failures": [["data/futures/um/monthly/klines/X/1h/X-1h-2025-10.zip", "bad-name"]]}):
        rc, log, scored = _fake_run_test(tmp_path, monkeypatch, "", 5, **kw)
        assert rc == 2 and not log.exists() and scored == []


def test_missing_plan_files(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(D, "RAW", tmp_path)
    monkeypatch.setattr(D, "PLAN", tmp_path / "plan.json")
    (tmp_path / D.K_DIR).mkdir()
    sym = "龙虾USDT"
    keys = [f"data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2025-10.zip",
            f"data/futures/um/monthly/klines/{sym}/1h/{sym}-1h-2025-10.zip"]
    D.PLAN.write_text(json.dumps([[D.K_DIR, k, 1] for k in keys]), encoding="utf-8")
    assert D.missing_plan_files() == keys
    for k in keys:
        dest = D.local_path(D.K_DIR, k)
        dest.write_bytes(b"x")
        assert D.missing_plan_files().count(k) == 1                          # no .ok marker yet: not verified
        dest.with_suffix(".zip.ok").write_text("x")
    assert D.missing_plan_files() == []


def test_run_test_aborts_when_train_rescore_differs(tmp_path, monkeypatch):
    rc, log, scored = _fake_run_test(tmp_path, monkeypatch, "", 6)
    lines = [__import__("json").loads(s) for s in log.read_text(encoding="utf-8").splitlines()]
    assert rc == 3 and scored == ["train_in_test_run"]                       # the test period was never scored
    assert [x["event"] for x in lines] == ["started", "aborted"] and "V" in lines[1]["mismatch"]


def test_run_test_end_to_end_on_synthetic_panel(tmp_path, monkeypatch):
    """The whole scoring path once, so the one real run can't crash after the test period is scored."""
    import json
    from lmap.movers import __main__ as M
    p = make_panel(60, S=12, seed=5, vol=0.02, rate=0.0001)
    periods = {"train": ["2024-01-10", "2024-01-31"], "test": ["2024-02-01", "2024-02-28"]}
    (tmp_path / "movers").mkdir()
    for k, v in {"ROOT": tmp_path, "TEST_LOG": tmp_path / "runs.jsonl", "TRADES_DIR": tmp_path / "trades",
                 "TRAIN_RESULTS": tmp_path / "movers" / "results_train.json", "TEST_YEARS": ["2024"],
                 "load": lambda day: p}.items():
        monkeypatch.setattr(M, k, v)
    _complete_download(M, tmp_path, monkeypatch)
    monkeypatch.setattr(M, "_git", lambda *a: "" if a[0] == "status" else "abc")
    vs = [Variant("MOM_K5_24h", True, 5, 24, 0.0), Variant("REV_K2_24h_stop", False, 2, 24, 1.0)]
    monkeypatch.setattr(M, "variants", lambda pr: vs)
    monkeypatch.setattr(M, "_prereg", lambda: {"amendments": {"pass_bar_agreed": True, "pass_bar_drawdown_limit": "none",
                                                              "drawdown_reported_limit": 0.2},
                                              "movers": {"periods": periods}})
    ref = M._score_period(p, vs, tuple(periods["train"]), "train")
    M.TRAIN_RESULTS.write_text(json.dumps(M._clean({"git_head": "abc", "variants": ref}), default=M._jdefault),
                               encoding="utf-8")
    assert M.run_test("unit test") == 0
    res = json.loads((tmp_path / "movers" / "results_test.json").read_text(encoding="utf-8"))
    events = [json.loads(s)["event"] for s in M.TEST_LOG.read_text(encoding="utf-8").splitlines()]
    assert events == ["started", "finished"] and res["drawdown_limit"] is None
    assert set(res["verdicts"]) == {v.name for v in vs} and res["test"]["MOM_K5_24h"]["trades"] > 0
    assert "5_test_drawdown_below_limit_not_scored" in res["verdicts"]["MOM_K5_24h"]["reported"]
    from lmap.movers import tables
    for fn in (tables.verdicts, tables.checks, tables.per_year, tables.per_month, tables.breakdown, tables.by_move,
               tables.sensitivity):
        assert fn(res)


def test_non_ascii_symbols_are_fetched_and_read_under_an_ascii_name(tmp_path, monkeypatch):
    import hashlib
    from lmap import download as DL
    monkeypatch.setattr(D, "RAW", tmp_path)
    (tmp_path / D.K_DIR).mkdir()
    sym = "币安人生USDT"
    assert D.local_symbol("ETHUSDT") == "ETHUSDT" and D.local_symbol(sym) == "u_" + sym.encode("utf-8").hex()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{sym}-1h-2025-10.csv", f"{ms('2025-10-01')},1,1,1,1,1,0,1,5,0,0,0\n")
    body, urls = buf.getvalue(), []

    def fake_get(url, timeout=60):
        urls.append(url)
        return (hashlib.sha256(body).hexdigest() + "  x.zip").encode() if url.endswith(".CHECKSUM") else body
    monkeypatch.setattr(DL, "_get", fake_get)
    key = f"data/futures/um/monthly/klines/{sym}/1h/{sym}-1h-2025-10.zip"
    assert D._fetch("https://example.invalid", D.K_DIR, key) == (key, "ok")
    assert all(u.isascii() for u in urls) and "%E5%B8%81" in urls[0]           # percent-encoded UTF-8
    assert D._fetch("https://example.invalid", D.K_DIR, key) == (key, "skip")   # resumes
    assert [p.name for p in D._files(D.K_DIR, sym, "1h", "2026-10")] == [f"{D.local_symbol(sym)}-1h-2025-10.zip"]
    assert D._fetch("https://example.invalid", D.K_DIR, f"data/futures/um/monthly/klines/{sym}/1h/../x.zip")[1] == "bad-name"
