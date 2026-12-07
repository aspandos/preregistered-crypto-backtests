"""Trend + ML backtest checks on synthetic data: daily series, eligibility and ranking, no lookahead, unit returns
with funding and gap exits, book costs and carry, both twins, a planted trend, the GBT, the purge and walk-forward,
the ML selection rule, the verdict and the test-run refusals. No real data is read and no network is used."""
import json
import re

import numpy as np
import pytest

from lmap.movers.data import DAY_MS, HOUR_MS, Panel, ms
from lmap.trendml import __main__ as M
from lmap.trendml.book import CAPITAL, COST, baseline_signal, max_drawdown, ml_signal, run_book
from lmap.trendml.data import FEATURES, build, ml_table, unit_returns
from lmap.trendml.gbt import GBT
from lmap.trendml.ml import GRID, PURGE_DAYS, Prediction, choose, cfg_name, correlation, fit_mask, walk_forward
from lmap.trendml.score import summarize, verdict

T0 = ms("2020-11-01")          # a Sunday, like the real grid


def make_panel(n_days=220, S=6, seed=0, vol=0.004, drift=0.0, qv=2e6, rate=0.0, interval_h=8, flat=False):
    rng = np.random.default_rng(seed)
    n = n_days * 24
    lr = rng.normal(0.0, vol, (n, S)) + drift
    C = np.full((n, S), 10.0) if flat else 10.0 * np.exp(np.cumsum(lr, axis=0))
    O = np.vstack([C[:1], C[:-1]])
    H, L = np.maximum(O, C) * 1.001, np.minimum(O, C) * 0.999
    QV = np.full((n, S), float(qv))
    f_t = [np.arange(T0, T0 + n * HOUR_MS, interval_h * HOUR_MS, dtype=np.int64) for _ in range(S)]
    f_r = [np.full(f.size, rate) for f in f_t]
    return Panel(T0, [f"S{j:02d}USDT" for j in range(S)], O, H, L, C, QV, f_t, f_r)


def cut(p: Panel, days: int) -> Panel:
    n = days * 24
    end = T0 + days * DAY_MS - 1
    keep = [ft <= end for ft in p.f_t]
    return Panel(p.t0, p.symbols, p.O[:n].copy(), p.H[:n].copy(), p.L[:n].copy(), p.C[:n].copy(), p.QV[:n].copy(),
                 [ft[k] for ft, k in zip(p.f_t, keep)], [fr[k] for fr, k in zip(p.f_rate, keep)])


def test_daily_close_and_volume():
    p = make_panel(10, S=2)
    p.C[2 * 24 - 1, 0] = np.nan              # the last bar of day 1 is missing: the 22:00 bar's close is used
    p.QV[2 * 24 - 1, 0] = np.nan
    st = build(p)
    assert st.Cb[2, 0] == p.C[2 * 24 - 2, 0]
    assert st.Cb[3, 1] == p.C[3 * 24 - 1, 1]
    assert st.Qb[2, 0] == pytest.approx(23 * 2e6)
    assert np.isnan(st.Cb[0]).all()
    assert st.weekday[1] == 0                # 2020-11-02 is a Monday


def test_eligibility_ranking_and_ties():
    p = make_panel(130, S=6)
    p.QV[:, 1] = 1e5                         # S01: 2.4M a day < 10M
    p.C[: 60 * 24, 2] = np.nan               # S02: listed on day 60, not 80 of the last 91 days by day 120
    p.O[: 60 * 24, 2] = np.nan
    p.C[:, 3] = 1.0 + 0.001 * np.sin(np.arange(p.n))   # S03: stable by price
    p.O[:, 3] = p.C[:, 3]
    p.QV[:, 4] = 3e6                         # S04, S05: the same volume, above S00
    p.QV[:, 5] = 3e6
    st = build(p)
    m = 120
    assert not st.elig[m, 1] and not st.elig[m, 2] and not st.elig[m, 3]
    assert list(st.order[m]) == [4, 5, 0]    # by liquidity, ties by name
    assert list(st.universe(m, 2)) == [4, 5]
    assert not st.elig[85].any()             # fewer than 80 of 91 closes before day 91


def test_decision_days_rule():
    p = make_panel(140, S=2)
    st = build(p)
    d = st.decision_days("2020-12-01", "2021-03-20", 0, "2021-02-01")
    assert st.date(d[0]) == "2021-02-01" and (st.weekday[d] == 0).all()
    assert d[-1] + 7 <= st.day("2021-03-20") and d[-1] + 14 > st.day("2021-03-20")
    assert st.decision_days("2021-03-01", "2021-03-07").size == 0


def test_no_lookahead_on_truncated_data():
    p = make_panel(200, S=6, seed=3, rate=0.0001)
    k = 160
    a, b = build(p), build(cut(p, k))
    # decision days 0 .. k - 1 (day k has no fill bar in the cut data; its 00:00 funding settlement isn't loaded)
    for m in range(k):
        assert list(a.order[m]) == list(b.order[m])
        for L in a.X:
            np.testing.assert_array_equal(np.nan_to_num(a.X[L][m], nan=9e9), np.nan_to_num(b.X[L][m], nan=9e9))
        np.testing.assert_array_equal(np.nan_to_num(a.fund7[m]), np.nan_to_num(b.fund7[m]))
    last = k - 8
    np.testing.assert_array_equal(a.PR[: last + 1], b.PR[: last + 1])
    np.testing.assert_array_equal(a.GF[: last + 1], b.GF[: last + 1])
    assert np.isnan(b.PR[k - 7:]).all() and not b.OK[k - 7:].any()     # holds that end beyond the data are undefined
    ta, tb = ml_table(a, 92), ml_table(b, 92)
    n = tb.day.size
    np.testing.assert_array_equal(ta.day[:n], tb.day)
    np.testing.assert_array_equal(ta.col[:n], tb.col)
    np.testing.assert_array_equal(np.nan_to_num(ta.X[:n], nan=9e9), np.nan_to_num(tb.X, nan=9e9))
    days = b.decision_days("2021-02-01", b.date(k - 1))
    for mode in ("LS", "LF"):
        na = run_book(a, days, lambda m, c: baseline_signal(a, m, c, mode), mode == "LF")["net"]
        nb = run_book(b, days, lambda m, c: baseline_signal(b, m, c, mode), mode == "LF")["net"]
        np.testing.assert_allclose(na, nb, rtol=0, atol=1e-15)


def test_unit_returns_price_funding_sign_and_gap():
    p = make_panel(30, S=2, flat=True, rate=0.001)
    h0, h1 = np.array([5 * 24 + 1]), np.array([12 * 24 + 1])
    p.O[h1[0], 0] = 12.0                     # S00 exits at 12 from 10: +20%
    PR, GF, GAP, OK, NF = unit_returns(p, h0, h1)
    assert PR[0, 0] == pytest.approx(0.2) and PR[0, 1] == pytest.approx(0.0)
    # settlements at 08:00, 16:00, 00:00 inside (Mon 01:00, +7 d 01:00]: 21; a long pays 0.1% x P_F / P0 each
    assert NF[0, 1] == 21 and GF[0, 1] == pytest.approx(-21 * 0.001)
    # S01 is halted from day 9: the hold exits at the close of the last bar, funding stops at its end
    p.O[9 * 24:, 1] = np.nan
    p.C[9 * 24:, 1] = np.nan
    p.C[9 * 24 - 1, 1] = 9.0
    PR, GF, GAP, OK, NF = unit_returns(p, h0, h1)
    assert GAP[0, 1] and not GAP[0, 0] and OK[0, 1]
    assert PR[0, 1] == pytest.approx(-0.1)
    assert NF[0, 1] == 12                    # day 5 01:00 .. day 9 00:00: 08, 16, 00 x 4 days
    # no entry bar: undefined
    p.O[h0[0], 0] = np.nan
    PR, GF, GAP, OK, NF = unit_returns(p, h0, h1)
    assert not OK[0, 0] and np.isnan(PR[0, 0])


def test_book_costs_carry_and_close_on_flat_prices():
    p = make_panel(150, S=4, flat=True)
    p.C *= np.exp(np.arange(p.n) * 1e-6)[:, None]     # a tiny rise, so every trend vote is long and sigma > 0
    p.O = np.vstack([p.C[:1], p.C[:-1]])
    st = build(p)
    days = st.decision_days("2021-02-01", "2021-03-28")
    b = run_book(st, days, lambda m, c: baseline_signal(st, m, c, "LS"), False)
    assert (b["N"][0][b["N"][0] != 0] > 0).all()
    gross0 = b["gross_exposure"][0] * CAPITAL
    assert gross0 == pytest.approx(4 * CAPITAL / 50, rel=1e-9)      # sigma tiny -> min(1, .) = 1, 200 USDT a coin
    assert b["cost"][0] * CAPITAL == pytest.approx(COST * gross0, rel=1e-3)
    assert np.all(b["cost"][1:-1] * CAPITAL < 1e-3)               # the drift-adjusted carry matches the target
    assert b["cost"][-1] * CAPITAL == pytest.approx(COST * gross0, rel=1e-3)
    res = summarize(st, run_book(st, days, lambda m, c: baseline_signal(st, m, c, "LS"), False, marks=True))
    assert res["max_drawdown_usdt"] == pytest.approx(COST * gross0, rel=1e-2)
    assert res["mean_rule_minus_dir_twin_bp"] == pytest.approx(res["mean_gross_bp"])


def test_funding_sign_long_pays_short_receives():
    p = make_panel(150, S=3, flat=True, rate=0.0005)
    p.C *= np.exp(np.arange(p.n) * 1e-6)[:, None]
    p.O = np.vstack([p.C[:1], p.C[:-1]])
    st = build(p)
    days = st.decision_days("2021-02-01", "2021-03-28")
    lng = run_book(st, days, lambda m, c: np.ones(c.size), True)
    sht = run_book(st, days, lambda m, c: -np.ones(c.size), False)
    assert (lng["fund"] < 0).all() and (sht["fund"] > 0).all()
    np.testing.assert_allclose(lng["fund"], -sht["fund"])


def test_twins():
    # every coin rises at a constant rate: each coin's weekly unit return is the same every week, so the timing
    # part (rule - random-time twin) is zero; the random-direction twin removes LS gross and half the LF long P&L
    p = make_panel(200, S=4, flat=True)
    rates = np.array([1e-5, 2e-5, -1e-5, 3e-5])
    p.C = 10.0 * np.exp(np.arange(p.n)[:, None] * rates[None, :])
    p.O = np.vstack([p.C[:1], p.C[:-1]])
    st = build(p)
    days = st.decision_days("2021-02-01", "2021-05-15")
    ls = run_book(st, days, lambda m, c: baseline_signal(st, m, c, "LS"), False)
    lf = run_book(st, days, lambda m, c: baseline_signal(st, m, c, "LF"), True)
    np.testing.assert_allclose(ls["diff_time"], 0.0, atol=1e-12)
    np.testing.assert_allclose(lf["diff_time"], 0.0, atol=1e-12)
    np.testing.assert_allclose(ls["diff_dir"], ls["gross"])
    np.testing.assert_allclose(lf["diff_dir"], 0.5 * lf["gross"])
    assert (lf["N"] >= 0).all() and (ls["N"][:, 2] < 0).all()


def test_planted_trend_is_found_and_random_walk_is_not():
    n_days, S = 600, 8
    regime = np.repeat(np.resize([1.0, -1.0], n_days // 90 + 1), 90)[:n_days]
    drift = np.repeat(regime, 24)[:, None] * 0.0006            # about 1.4% a day, up and down every 90 days
    p = make_panel(n_days, S=S, seed=1, vol=0.004, drift=drift)
    st = build(p)
    days = st.decision_days("2021-02-01", st.date(st.D - 1))
    ls = summarize(st, run_book(st, days, lambda m, c: baseline_signal(st, m, c, "LS"), False, marks=True))
    assert ls["mean_net_bp"] > 30 and ls["ci_net_bp"][0] > 0 and ls["ci_rule_minus_time_twin_bp"][0] > 0
    lf = summarize(st, run_book(st, days, lambda m, c: baseline_signal(st, m, c, "LF"), True, marks=True))
    assert 0 < lf["mean_net_bp"] < ls["mean_net_bp"]          # long/flat earns the up legs only
    q = make_panel(n_days, S=S, seed=2, vol=0.004)
    sq = build(q)
    rw = summarize(sq, run_book(sq, days, lambda m, c: baseline_signal(sq, m, c, "LS"), False, marks=True))
    assert rw["ci_net_bp"][0] < 0 < rw["ci_net_bp"][1] or rw["mean_net_bp"] < 0


def test_gbt_recovers_a_planted_signal_and_is_deterministic():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(20000, 5))
    X[rng.random(20000) < 0.1, 2] = np.nan
    truth = 0.5 * np.sign(X[:, 0]) + 0.3 * X[:, 1]
    y = truth + rng.normal(size=20000)
    g = GBT(max_depth=3, n_trees=200, min_leaf=200).fit(X, y)
    Xn = rng.normal(size=(5000, 5))
    tn = 0.5 * np.sign(Xn[:, 0]) + 0.3 * Xn[:, 1]
    assert np.corrcoef(g.predict(Xn), tn)[0, 1] > 0.9
    g2 = GBT(max_depth=3, n_trees=200, min_leaf=200).fit(X, y)
    np.testing.assert_array_equal(g.predict(Xn), g2.predict(Xn))
    imp = g.importances(["a", "b", "c", "d", "e"])
    assert imp["a"] > imp["c"] and imp["b"] > imp["d"]
    assert g.fit_pred_sd > 0
    Xn[:, 2] = np.nan
    assert np.isfinite(g.predict(Xn)).all()


def test_gbt_without_a_valid_split_predicts_a_constant():
    rng = np.random.default_rng(1)
    X, y = rng.normal(size=(300, 3)), rng.normal(size=300)
    g = GBT(max_depth=2, n_trees=10, min_leaf=500).fit(X, y)
    pr = g.predict(X)
    np.testing.assert_allclose(pr, pr[0])                          # root leaves only (subsample mean residuals)
    assert abs(pr[0] - y.mean()) < 0.1
    assert g.fit_pred_sd == pytest.approx(0.0, abs=1e-12)
    assert np.all(ml_signal(np.array([0.3, -0.2]), 0.0, "LS") == 0)


def test_ml_signal_clipping():
    np.testing.assert_allclose(ml_signal(np.array([2.0, -0.5, -3.0]), 1.0, "LS"), [1.0, -0.5, -1.0])
    np.testing.assert_allclose(ml_signal(np.array([2.0, -0.5, 0.5]), 1.0, "LF"), [1.0, 0.0, 0.5])


def test_purge_walk_forward_and_selection():
    p = make_panel(330, S=6, seed=4)
    st = build(p)
    tab = ml_table(st, 92)
    assert tab.X.shape[1] == len(FEATURES)
    cutoff = st.day("2021-07-01")
    mk = fit_mask(tab, 92, cutoff)
    assert mk.any() and (tab.day[mk] + PURGE_DAYS <= cutoff).all()
    assert not (fit_mask(tab, 92, cutoff) & (tab.day > cutoff - PURGE_DAYS)).any()
    segs = [(cutoff, cutoff, st.day("2021-08-01"))]
    cfg = {"max_depth": 2, "n_trees": 5}
    import lmap.trendml.ml as ML
    old = dict(ML.FIXED)
    ML.FIXED["min_leaf"] = 20
    try:
        pred = walk_forward(st, tab, cfg, segs, 92)
    finally:
        ML.FIXED.clear()
        ML.FIXED.update(old)
    has = np.isfinite(pred.P).any(axis=1)
    assert has[cutoff:st.day("2021-08-01")].all() and not has[:cutoff].any() and not has[st.day("2021-08-01"):].any()
    assert np.isfinite(pred.SD[cutoff:st.day("2021-08-01")]).all()
    c = correlation(pred, tab, cutoff, st.day("2021-08-01") - 1)
    assert c["rows"] > 0
    names = [cfg_name(g) for g in GRID]
    assert choose({n: 0.1 for n in names}) == names[0]                       # ties to the smallest
    assert choose({names[0]: 0.1, names[1]: float("nan"), names[2]: 0.2, names[3]: 0.2}) == names[2]


def _summary(mean, lo, dlo=1.0, tlo=1.0, y25=1.0, y26=1.0, weeks=94):
    return {"weeks": weeks, "weeks_with_position": weeks, "mean_net_bp": mean, "ci_net_bp": [lo, 99],
            "ci_rule_minus_dir_twin_bp": [dlo, 99], "ci_rule_minus_time_twin_bp": [tlo, 99],
            "per_year": {"2025": {"net_usdt": y25}, "2026": {"net_usdt": y26}}, "max_drawdown_frac": 0.3}


def test_verdict_rules():
    yrs = ["2025", "2026"]
    good, pos = _summary(30, 5), {"mean_net_bp": 1.0}
    assert verdict(good, pos, pos, False, None, None, yrs)["verdict"] == "pass"
    assert verdict(good, pos, pos, False, None, None, yrs, dd_limit=0.2)["verdict"] == "inconclusive"
    assert verdict(_summary(-1, -9), pos, pos, False, None, None, yrs)["verdict"] == "fail"
    assert verdict(_summary(30, 5, tlo=-1), pos, pos, False, None, None, yrs)["verdict"] == "inconclusive"
    assert verdict(_summary(30, 5, y26=-1), pos, pos, False, None, None, yrs)["verdict"] == "inconclusive"
    assert verdict(good, pos, {"mean_net_bp": -1}, False, None, None, yrs)["verdict"] == "inconclusive"
    assert verdict(_summary(30, 5, weeks=20), pos, pos, False, None, None, yrs)["verdict"] == "inconclusive"
    assert verdict(good, pos, pos, True, False, 10, yrs)["verdict"] == "not counted"
    assert verdict(good, pos, pos, True, True, 40, yrs)["verdict"] == "inconclusive"      # below the baseline
    assert verdict(good, pos, pos, True, True, 10, yrs)["verdict"] == "pass"
    assert verdict(good, pos, pos, False, None, None, yrs)["reported"]["drawdown_below_20pct_not_scored"] is False


def test_max_drawdown():
    assert max_drawdown(np.array([10.0, 12.0, 9.0, 11.0, 8.0, 13.0])) == pytest.approx(4.0)


def _unagreed(text: str) -> str:
    """The pre-registration as it was before the owner's yes: without the `pass_bar_agreed = true` line that
    amendment 1 (8373388) added, so a test can add it back without a duplicate TOML key."""
    return re.sub(r"(?m)^pass_bar_agreed\s*=.*\n", "", text)


def test_run_test_refuses_without_the_owners_yes_or_on_a_dirty_tree(tmp_path, monkeypatch):
    pr = tmp_path / "preregistration.toml"
    text = _unagreed(M.PREREG.read_text(encoding="utf-8"))
    pr.write_text(text, encoding="utf-8")
    monkeypatch.setattr(M, "PREREG", pr)
    assert not M._prereg()["amendments"].get("pass_bar_agreed")
    assert M.run_test("x") == 2
    head, tail = text.rsplit("\n[amendments]\n", 1)
    pr.write_text(head + "\n[amendments]\npass_bar_agreed = true\n" + tail, encoding="utf-8")
    monkeypatch.setattr(M, "_git", lambda *a: " M src/lmap/trendml/book.py" if a[0] == "status" else "abc")
    assert M.run_test("x") == 2
    monkeypatch.setattr(M, "_git", lambda *a: "" if a[0] == "status" else "abc")
    monkeypatch.setattr(M, "RESULTS", {k: tmp_path / f"r_{k}.json" for k in ("train", "validation", "test")})
    assert M.run_test("x") == 2              # no train or validation results


def test_train_validate_test_end_to_end_on_a_synthetic_panel(tmp_path, monkeypatch):
    n_days = (ms("2026-11-01") - T0) // DAY_MS
    full = make_panel(n_days, S=5, seed=11, vol=0.003, qv=1e6, rate=0.0001)
    monkeypatch.setattr(M, "load", lambda last_day: cut(full, (ms(last_day) - T0) // DAY_MS + 1))
    pr = tmp_path / "preregistration.toml"
    text = _unagreed(M.PREREG.read_text(encoding="utf-8"))
    pr.write_text(text, encoding="utf-8")
    monkeypatch.setattr(M, "PREREG", pr)
    monkeypatch.setattr(M, "RESULTS", {k: tmp_path / f"results_{k}.json" for k in ("train", "validation", "test")})
    monkeypatch.setattr(M, "OUT", tmp_path)
    monkeypatch.setattr(M, "TEST_LOG", tmp_path / "runs.jsonl")
    monkeypatch.setattr(M, "WEEKS_DIR", tmp_path / "weeks")
    monkeypatch.setattr(M, "MANIFEST", tmp_path / "manifest.json")
    (tmp_path / "manifest.json").write_text(json.dumps({"failures": []}))
    monkeypatch.setattr(M, "missing_plan_files", lambda: [])
    monkeypatch.setattr(M, "_git", lambda *a: "" if a[0] == "status" else "abc1234")
    import lmap.trendml.ml as ML
    monkeypatch.setitem(ML.FIXED, "min_leaf", 100)
    assert M.run_train() == 0
    tr = json.loads((tmp_path / "results_train.json").read_text())
    assert tr["no_lookahead_check"]["all_identical"], tr["no_lookahead_check"]
    assert tr["decision_days"][0] == "2021-02-01" and set(tr["ml"]) == {cfg_name(g) for g in GRID}
    assert M.run_validate() == 0
    va = json.loads((tmp_path / "results_validation.json").read_text())
    assert va["train_rescore_mismatch"] == {} and va["chosen"] in tr["ml"]
    assert M.run_test("x") == 2                                     # the pass bar isn't agreed in the copy
    head, tail = text.rsplit("\n[amendments]\n", 1)
    pr.write_text(head + "\n[amendments]\npass_bar_agreed = true\n" + tail, encoding="utf-8")
    assert M.run_test("synthetic") == 0
    te = json.loads((tmp_path / "results_test.json").read_text())
    log = [json.loads(x) for x in (tmp_path / "runs.jsonl").read_text().splitlines()]
    assert [x["event"] for x in log] == ["started", "finished"]
    assert te["test"]["TREND_LS"]["weeks"] == 94 and te["test"]["TREND_LS"]["first_week"] == "2025-01-06"
    assert set(te["verdicts"]) == {"TREND_LS", "TREND_LF", "ML_LS", "ML_LF"}
    assert [f["cutoff"] for f in te["ml_fits"]] == ["2025-01-01", "2026-01-01"]
    from lmap.trendml import tables
    monkeypatch.setattr(tables, "R", M.RESULTS)
    assert tables.main() == 0
    assert "| TREND_LS |" in tables.checks(te) and "BUY_AND_HOLD" in tables.variants_lite(te["reported"])
    # a changed train result aborts before the test period is scored
    tr["baseline"]["TREND_LS"]["mean_net_bp"] += 1.0
    (tmp_path / "results_train.json").write_text(json.dumps(tr))
    assert M.run_test("x") == 3
    assert json.loads((tmp_path / "runs.jsonl").read_text().splitlines()[-1])["event"] == "aborted"


def test_prereg_variants_match_the_code():
    M._check_variants(M._prereg())
    pr = M._prereg()["trendml"]
    assert pr["scoring"]["n_tests"] == 4 and pr["scoring"]["interval"] == pytest.approx(1 - 0.05 / 4)
    assert pr["universe"]["top_n"] == 50 and pr["costs"]["per_side_total"] == pytest.approx(COST)
    assert [ (g["max_depth"], g["n_trees"]) for g in pr["ml"]["grid"]] == [(g["max_depth"], g["n_trees"]) for g in GRID]
