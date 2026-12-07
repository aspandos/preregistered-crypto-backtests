"""`python -I -X utf8 -m lmap.trendml train|validate|test`: the pre-registered trend + ML backtest (paper only).

train:    loads data through 2023-12-31 only; baseline books on train, the ML walk-forward (2022, 2023) for the 4 grid
          settings, a no-lookahead check against a load cut at 2022-12-31; writes trendml/results_train.json.
validate: loads data through 2024-12-31; re-scores train (must match), scores 2024, chooses the ML setting by the
          registered rule and applies the gate; writes trendml/results_validation.json.
test:     the one scoring of 2025-01-01..2026-10-31. Refuses until the pass bar is agreed in the pre-registration's
          [amendments], while a watched file is uncommitted, or while the movers download is incomplete. Appends
          started / finished (or aborted, when a re-score of train or validation differs) to out/trendml_test_runs.jsonl.
Every command runs at BelowNormal priority.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import tomllib

import numpy as np
import pandas as pd

from ..config import OUT, RAW, ROOT
from ..movers.__main__ import _clean, _git, _jdefault, below_normal
from ..movers.data import load, missing_plan_files
from .book import COST, baseline_signal, ml_signal, run_book
from .data import TOP_N, Study, build, ml_table
from .ml import GRID, cfg_name, choose, correlation, walk_forward
from .score import summarize, verdict

PREREG = ROOT / "trendml" / "preregistration.toml"
RESULTS = {k: ROOT / "trendml" / f"results_{k}.json" for k in ("train", "validation", "test")}
TEST_LOG = OUT / "trendml_test_runs.jsonl"
WEEKS_DIR = OUT / "trendml"
MANIFEST = RAW / "movers_manifest.json"
WATCH = ["src/lmap/trendml", "src/lmap/movers/data.py", "src/lmap/movers/score.py", "src/lmap/movers/__main__.py",
         "src/lmap/load.py", "trendml/preregistration.toml", "movers/universe.json"]
WATCH_TEST = WATCH + ["trendml/results_train.json", "trendml/results_validation.json"]
TEST_YEARS = ["2025", "2026"]
TOL_BP = 1e-6
TOL_CORR = 1e-9
VARIANTS = {"TREND_LS": ("baseline", "LS"), "TREND_LF": ("baseline", "LF"), "ML_LS": ("gbt", "LS"), "ML_LF": ("gbt", "LF")}
BASE_OF = {"ML_LS": "TREND_LS", "ML_LF": "TREND_LF"}


def _prereg() -> dict:
    return tomllib.loads(PREREG.read_text(encoding="utf-8"))


def _periods(pr: dict) -> dict:
    t = pr["trendml"]["periods"]
    return {"train": tuple(t["train"]), "validation": tuple(t["validation"]), "test": tuple(t["test"]),
            "first": t["first_decision"]}


def _check_variants(pr: dict) -> None:
    reg = {k: (v["model"], v["mode"]) for k, v in pr["trendml"]["variants"].items()}
    if reg != VARIANTS:
        raise SystemExit(f"variants in the pre-registration {reg} differ from the code {VARIANTS}")


def _base_fn(st: Study, mode: str, lookbacks=None):
    if lookbacks is None:
        return lambda m, cols: baseline_signal(st, m, cols, mode)
    return lambda m, cols: baseline_signal(st, m, cols, mode, lookbacks)


def _bh_fn():
    return lambda m, cols: np.ones(cols.size)


def _save_weeks(st: Study, b: dict, tag: str, name: str) -> None:
    WEEKS_DIR.mkdir(parents=True, exist_ok=True)
    cols = ["net", "gross", "price", "fund", "cost", "turnover", "gross_exposure", "long_exposure", "short_exposure",
            "diff_dir", "diff_time", "positions", "universe", "skipped", "gap_exits", "funding_missing"]
    df = pd.DataFrame({c: b[c] for c in cols})
    df.insert(0, "decision_day", [st.date(m) for m in b["days"]])
    df.to_csv(WEEKS_DIR / f"weeks_{tag}_{name}.csv", index=False)


def score_books(st: Study, days: np.ndarray, fns: dict, tag: str, save: bool = True) -> dict:
    out = {}
    for name, (fn, lf) in fns.items():
        b = run_book(st, days, fn, lf, marks=True)
        out[name] = summarize(st, b)
        if save:
            _save_weeks(st, b, tag, name)
    return out


class _MLFn:
    """The ML signal of one prediction and direction mode."""

    def __init__(self, pred, mode):
        self.pred, self.mode = pred, mode

    def __call__(self, m, cols):
        return ml_signal(self.pred.P[m, cols], self.pred.SD[m], self.mode)


def _ml_fns(pred) -> dict:
    return {"ML_LS": (_MLFn(pred, "LS"), False), "ML_LF": (_MLFn(pred, "LF"), True)}


def _base_fns(st: Study) -> dict:
    return {"TREND_LS": (_base_fn(st, "LS"), False), "TREND_LF": (_base_fn(st, "LF"), True)}


def _weekday_days(st, period, wd, first, pred=None):
    dd = st.decision_days(period[0], period[1], wd, first)
    return dd[np.isfinite(pred.SD[dd])] if pred is not None else dd


def _sens(st, days, period, first, base_fns, ml_fns=None, pred=None) -> dict:
    lite = lambda b: summarize(st, b, full=False)
    rep = {"costs": {}, "weekday": {}, "lookback": {}, "top_n": {}}
    groups = [(base_fns, None)] + ([(ml_fns, pred)] if ml_fns else [])
    for fns, pr_ in groups:
        for name, (fn, lf) in fns.items():
            rep["costs"][name] = {
                "x0_gross": lite(run_book(st, days, fn, lf, cost=0.0))["mean_net_bp"],
                "x2": lite(run_book(st, days, fn, lf, cost=2 * COST))["mean_net_bp"],
                "no_funding": lite(run_book(st, days, fn, lf, funding=False))["mean_net_bp"]}
            rep["weekday"][name] = {}
            for wd, wname in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
                dd = _weekday_days(st, period, wd, first, pr_)
                rep["weekday"][name][wname] = lite(run_book(st, dd, fn, lf, marks=True)) if dd.size else {"weeks": 0}
    for mode in ("LS", "LF"):
        for L in (7, 28, 84):
            rep["lookback"][f"TREND_{mode}_{L}d"] = lite(run_book(st, days, _base_fn(st, mode, (L,)), mode == "LF", marks=True))
        for n in (20, 100):
            rep["top_n"][f"TREND_{mode}_top{n}"] = lite(run_book(st, days, _base_fn(st, mode), mode == "LF", top_n=n, marks=True))
    rep["buy_and_hold"] = summarize(st, run_book(st, days, _bh_fn(), True, marks=True))
    return rep


def ml_segments(st: Study, years: list) -> list:
    """(cutoff, from, to) for 1 Jan refits: a model with cutoff 1 Jan Y predicts year Y."""
    return [(st.day(f"{y}-01-01"), st.day(f"{y}-01-01"), st.day(f"{y + 1}-01-01")) for y in years]


def ml_period(st: Study, tab, cfg: dict, years: list, first_day: int, days: np.ndarray, corr_from: str,
              corr_last_day: int, tag: str, save: bool = True) -> tuple[dict, object]:
    pred = walk_forward(st, tab, cfg, ml_segments(st, years), first_day)
    res = {"setting": cfg_name(cfg), "fits": pred.fits,
           "correlation": correlation(pred, tab, st.day(corr_from), corr_last_day)}
    res["books"] = score_books(st, days, _ml_fns(pred), f"{tag}_{cfg_name(cfg)}", save=save)
    return res, pred


# ---------------------------------------------------------------------------------------------- train
def _no_lookahead(st_full: Study, cut_day: str, first: str) -> dict:
    """Decisions, features, holds and books on or before the cut must be identical when the data ends at the cut."""
    st_cut = build(load(cut_day))
    cmap = [st_full.p.symbols.index(s) for s in st_cut.p.symbols]
    last = st_cut.D - 8                       # last day whose hold ends inside the cut data
    out = {}
    same_order = all([st_cut.p.symbols[j] for j in st_cut.order[m]] == [st_full.p.symbols[j] for j in st_full.order[m]]
                     for m in range(st_cut.D))
    out["universe_order_identical"] = bool(same_order)
    a = st_full.PR[: last + 1][:, cmap]
    b = st_cut.PR[: last + 1]
    out["unit_returns_identical"] = bool(np.array_equal(np.nan_to_num(a, nan=9e9), np.nan_to_num(b, nan=9e9))
                                         and np.array_equal(np.nan_to_num(st_full.GF[: last + 1][:, cmap], nan=9e9),
                                                            np.nan_to_num(st_cut.GF[: last + 1], nan=9e9)))
    t_f, t_c = ml_table(st_full, st_full.day(first)), ml_table(st_cut, st_cut.day(first))
    k = t_c.day.size
    rows_f = (t_f.day[:k], [st_full.p.symbols[j] for j in t_f.col[:k]])
    rows_c = (t_c.day, [st_cut.p.symbols[j] for j in t_c.col])
    out["ml_rows_identical"] = bool(np.array_equal(rows_f[0], rows_c[0]) and rows_f[1] == rows_c[1])
    out["ml_features_identical"] = bool(np.array_equal(np.nan_to_num(t_f.X[:k], nan=9e9), np.nan_to_num(t_c.X, nan=9e9)))
    ok_y = t_c.day <= last
    out["ml_targets_identical"] = bool(np.array_equal(np.nan_to_num(t_f.y[:k][ok_y], nan=9e9), np.nan_to_num(t_c.y[ok_y], nan=9e9)))
    days_c = st_cut.decision_days(first, cut_day, 0, first)
    nets = {}
    for mode in ("LS", "LF"):
        bf = run_book(st_full, days_c, _base_fn(st_full, mode), mode == "LF")
        bc = run_book(st_cut, days_c, _base_fn(st_cut, mode), mode == "LF")
        nets[mode] = bool(np.allclose(bf["net"], bc["net"], rtol=0, atol=1e-12))
    out["baseline_books_identical"] = nets
    pf = walk_forward(st_full, t_f, GRID[0], ml_segments(st_full, [int(cut_day[:4])]), st_full.day(first))
    pc = walk_forward(st_cut, t_c, GRID[0], ml_segments(st_cut, [int(cut_day[:4])]), st_cut.day(first))
    a0 = st_cut.day(f"{cut_day[:4]}-01-01")
    out["ml_predictions_identical"] = bool(np.array_equal(np.nan_to_num(pf.P[a0:st_cut.D][:, cmap], nan=9e9),
                                                          np.nan_to_num(pc.P[a0:st_cut.D], nan=9e9)))
    out["all_identical"] = bool(all(v if not isinstance(v, dict) else all(v.values()) for v in out.values()))
    return out


def run_train() -> int:
    pr = _prereg()
    _check_variants(pr)
    per = _periods(pr)
    t0 = time.time()
    st = build(load(per["train"][1]))
    print("data:", {k: v for k, v in st.p.qa.items() if k != "symbols_without_funding"}, f"{time.time() - t0:.0f} s", flush=True)
    days = st.decision_days(*per["train"], 0, per["first"])
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "--", *WATCH)), "period": per["train"], "data_qa": st.p.qa,
           "decision_days": [st.date(days[0]), st.date(days[-1]), int(days.size)]}
    res["baseline"] = score_books(st, days, _base_fns(st), "train")
    print("baseline done", f"{time.time() - t0:.0f} s", flush=True)
    tab = ml_table(st, st.day(per["first"]))
    ml_days = days[days >= st.day("2022-01-01")]
    res["baseline_ml_window"] = score_books(st, ml_days, _base_fns(st), "train_mlwin")
    res["ml"] = {}
    for cfg in GRID:
        r, _ = ml_period(st, tab, cfg, [2022, 2023], st.day(per["first"]), ml_days, "2022-01-01",
                         st.day(per["train"][1]) - 7, "train")
        res["ml"][cfg_name(cfg)] = r
        print(f"  ml {cfg_name(cfg)}: corr {r['correlation']['corr']:.4f}", f"{time.time() - t0:.0f} s", flush=True)
    res["reported"] = _sens(st, days, per["train"], per["first"], _base_fns(st))
    res["no_lookahead_check"] = _no_lookahead(st, "2022-12-31", per["first"])
    print("no-lookahead:", res["no_lookahead_check"], flush=True)
    RESULTS["train"].write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(table(res["baseline"]))
    print(f"done {time.time() - t0:.0f} s")
    return 0


# ---------------------------------------------------------------------------------------------- validation
def _rescore_train(st: Study, per: dict, ref: dict, chosen: str | None) -> dict:
    """Re-score of the committed train numbers on a longer load; returns mismatches (empty = match)."""
    days = st.decision_days(*per["train"], 0, per["first"])
    bad = {}
    base = score_books(st, days, _base_fns(st), "train_rescore", save=False)
    for k, x in base.items():
        r = ref["baseline"][k]["mean_net_bp"]
        if not abs(x["mean_net_bp"] - r) <= TOL_BP:
            bad[f"train {k}"] = [x["mean_net_bp"], r]
    if chosen is not None:
        cfg = next(c for c in GRID if cfg_name(c) == chosen)
        tab = ml_table(st, st.day(per["first"]))
        ml_days = days[days >= st.day("2022-01-01")]
        r, _ = ml_period(st, tab, cfg, [2022, 2023], st.day(per["first"]), ml_days, "2022-01-01",
                         st.day(per["train"][1]) - 7, "train_rescore", save=False)
        rr = ref["ml"][chosen]
        if not abs(r["correlation"]["corr"] - rr["correlation"]["corr"]) <= TOL_CORR:
            bad[f"train ml {chosen} corr"] = [r["correlation"]["corr"], rr["correlation"]["corr"]]
        for k, x in r["books"].items():
            if not abs(x["mean_net_bp"] - rr["books"][k]["mean_net_bp"]) <= TOL_BP:
                bad[f"train ml {chosen} {k}"] = [x["mean_net_bp"], rr["books"][k]["mean_net_bp"]]
    return bad


def _validation(st: Study, per: dict, save: bool = True) -> dict:
    days = st.decision_days(*per["validation"], 0, per["first"])
    out = {"decision_days": [st.date(days[0]), st.date(days[-1]), int(days.size)]}
    out["baseline"] = score_books(st, days, _base_fns(st), "validation", save=save)
    tab = ml_table(st, st.day(per["first"]))
    out["ml"], preds = {}, {}
    for cfg in GRID:
        r, pred = ml_period(st, tab, cfg, [2024], st.day(per["first"]), days, per["validation"][0],
                            st.day(per["validation"][1]) - 7, "validation", save=save)
        out["ml"][cfg_name(cfg)] = r
        preds[cfg_name(cfg)] = pred
    corrs = {k: v["correlation"]["corr"] for k, v in out["ml"].items()}
    chosen = choose(corrs)
    out["chosen"] = chosen
    books = out["ml"][chosen]["books"]
    out["gate"] = {ml: {"ml_mean_net_bp": books[ml]["mean_net_bp"],
                        "baseline_mean_net_bp": out["baseline"][b]["mean_net_bp"],
                        "passed": bool(books[ml]["mean_net_bp"] > out["baseline"][b]["mean_net_bp"])}
                   for ml, b in BASE_OF.items()}
    out["_pred"] = preds[chosen]
    return out


def run_validate() -> int:
    pr = _prereg()
    _check_variants(pr)
    per = _periods(pr)
    if not RESULTS["train"].exists():
        print("Refusing: run `lmap.trendml train` first.")
        return 2
    ref = json.loads(RESULTS["train"].read_text(encoding="utf-8"))
    t0 = time.time()
    st = build(load(per["validation"][1]))
    print("data:", {k: v for k, v in st.p.qa.items() if k != "symbols_without_funding"}, f"{time.time() - t0:.0f} s", flush=True)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "--", *WATCH)), "period": per["validation"], "data_qa": st.p.qa,
           "train_results_git_head": ref.get("git_head")}
    res["train_rescore_mismatch"] = _rescore_train(st, per, ref, None)
    print("train re-score mismatch:", res["train_rescore_mismatch"], flush=True)
    v = _validation(st, per)
    pred = v.pop("_pred")
    res.update(v)
    days = st.decision_days(*per["validation"], 0, per["first"])
    res["reported"] = _sens(st, days, per["validation"], per["first"], _base_fns(st), _ml_fns(pred), pred)
    RESULTS["validation"].write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(table({**res["baseline"], **{f"{k} ({res['chosen']})": x for k, x in res["ml"][res["chosen"]]["books"].items()}}))
    print("correlations:", {k: x["correlation"]["corr"] for k, x in res["ml"].items()}, "chosen:", res["chosen"])
    print("gate:", res["gate"])
    print(f"done {time.time() - t0:.0f} s")
    return 0


# ---------------------------------------------------------------------------------------------- test
def _validation_mismatch(v: dict, ref: dict) -> dict:
    bad = {}
    for k, x in v["baseline"].items():
        if not abs(x["mean_net_bp"] - ref["baseline"][k]["mean_net_bp"]) <= TOL_BP:
            bad[f"validation {k}"] = [x["mean_net_bp"], ref["baseline"][k]["mean_net_bp"]]
    for k, x in v["ml"].items():
        a, b = x["correlation"]["corr"], ref["ml"][k]["correlation"]["corr"]
        if not abs(a - b) <= TOL_CORR:
            bad[f"validation ml {k} corr"] = [a, b]
        for name, y in x["books"].items():
            if not abs(y["mean_net_bp"] - ref["ml"][k]["books"][name]["mean_net_bp"]) <= TOL_BP:
                bad[f"validation ml {k} {name}"] = [y["mean_net_bp"], ref["ml"][k]["books"][name]["mean_net_bp"]]
    if v["chosen"] != ref["chosen"]:
        bad["chosen"] = [v["chosen"], ref["chosen"]]
    return bad


def run_test(note: str) -> int:
    pr = _prereg()
    _check_variants(pr)
    per = _periods(pr)
    am = pr.get("amendments", {})
    if not am.get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet ([amendments] pass_bar_agreed in trendml/preregistration.toml).")
        return 2
    dd_limit = am.get("pass_bar_drawdown_limit", "none")
    dd_limit = None if dd_limit in (False, 0, "none", None) else float(dd_limit)
    dirty = _git("status", "--porcelain", "--", *WATCH_TEST).splitlines()
    if dirty:
        print("Refusing: commit these first, so the one scoring is tied to a commit:", dirty)
        return 2
    for k in ("train", "validation"):
        if not RESULTS[k].exists():
            print(f"Refusing: run and commit `lmap.trendml {'validate' if k == 'validation' else k}` first.")
            return 2
    missing = missing_plan_files()
    failed = json.loads(MANIFEST.read_text(encoding="utf-8")).get("failures") if MANIFEST.exists() else ["no manifest"]
    if missing or failed:
        print(f"Refusing: {len(missing)} plan files missing on disk, download failures {failed[:5]}.")
        return 2
    ref_t = json.loads(RESULTS["train"].read_text(encoding="utf-8"))
    ref_v = json.loads(RESULTS["validation"].read_text(encoding="utf-8"))
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started",
               "git_head": _git("rev-parse", "--short", "HEAD"), "dirty_files": dirty,
               "train_results_git_head": ref_t.get("git_head"), "validation_results_git_head": ref_v.get("git_head"),
               "chosen": ref_v.get("chosen"), "note": note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(started) + "\n")
    t0 = time.time()
    st = build(load(per["test"][1]))
    print("data:", {k: v for k, v in st.p.qa.items() if k != "symbols_without_funding"}, f"{time.time() - t0:.0f} s", flush=True)
    bad = _rescore_train(st, per, ref_t, ref_v["chosen"])
    v = _validation(st, per, save=False)
    v.pop("_pred")
    bad.update(_validation_mismatch(v, ref_v))
    if bad:
        with open(TEST_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "aborted",
                                "git_head": started["git_head"], "reason": "train or validation re-score differs from "
                                "the committed results; the test period was not scored", "mismatch": bad}, default=_jdefault) + "\n")
        print("Aborted before the test period was scored. Re-score differs:", bad)
        return 3
    print("train and validation re-scores match", f"{time.time() - t0:.0f} s", flush=True)
    chosen = ref_v["chosen"]
    cfg = next(c for c in GRID if cfg_name(c) == chosen)
    days = st.decision_days(*per["test"], 0, per["first"])
    test = score_books(st, days, _base_fns(st), "test")
    tab = ml_table(st, st.day(per["first"]))
    ml_res, pred = ml_period(st, tab, cfg, [2025, 2026], st.day(per["first"]), days, per["test"][0],
                             st.day(per["test"][1]) - 7, "test")
    test.update(ml_res["books"])
    trains = {**ref_t["baseline"], **ref_t["ml"][chosen]["books"]}
    vals = {**ref_v["baseline"], **ref_v["ml"][chosen]["books"]}
    verdicts = {}
    for name, (model, _) in VARIANTS.items():
        is_ml = model == "gbt"
        gate = ref_v["gate"][name]["passed"] if is_ml else None
        base_mean = test[BASE_OF[name]]["mean_net_bp"] if is_ml else None
        verdicts[name] = verdict(test[name], trains[name], vals[name], is_ml, gate, base_mean, TEST_YEARS, dd_limit)
    span_days = st.decision_days(per["train"][0], per["test"][1], 0, per["first"])
    res = {**started, "event": "finished", "periods": per, "drawdown_limit": dd_limit, "data_qa": st.p.qa,
           "test": test, "ml_fits": ml_res["fits"], "ml_test_correlation": ml_res["correlation"], "verdicts": verdicts,
           "reported": _sens(st, days, per["test"], per["first"], _base_fns(st), _ml_fns(pred), pred),
           "baseline_whole_span": score_books(st, span_days, _base_fns(st), "span")}
    RESULTS["test"].write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                            "git_head": started["git_head"], "verdicts": {k: x["verdict"] for k, x in verdicts.items()},
                            "test_mean_net_bp": {k: test[k]["mean_net_bp"] for k in VARIANTS}}, default=_jdefault) + "\n")
    print("TEST\n" + table(test))
    print({k: x["verdict"] for k, x in verdicts.items()})
    print(f"done {time.time() - t0:.0f} s")
    return 0


# ---------------------------------------------------------------------------------------------- tables
def table(res: dict) -> str:
    lines = ["| Variant | Weeks | Net bp/week (interval) | % a year | Sharpe | Gross bp | Funding bp | Costs bp | "
             "Rule - time twin bp (interval) | Max DD USDT (% cap) | MDE80 bp |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, x in res.items():
        if not x.get("weeks"):
            lines.append(f"| {name} | 0 | | | | | | | | | |")
            continue
        ci, ct = x["ci_net_bp"], x["ci_rule_minus_time_twin_bp"]
        lines.append(f"| {name} | {x['weeks']} | {x['mean_net_bp']:.1f} ({ci[0]:.1f}, {ci[1]:.1f}) | {x['ann_net_pct']:.1f} | "
                     f"{x['sharpe_ann']:.2f} | {x['mean_gross_bp']:.1f} | {x['mean_fund_bp']:.1f} | {x['mean_cost_bp']:.1f} | "
                     f"{x['mean_rule_minus_time_twin_bp']:.1f} ({ct[0]:.1f}, {ct[1]:.1f}) | "
                     f"{x['max_drawdown_usdt']:.0f} ({x['max_drawdown_frac']:.0%}) | {x['mde80_net_bp']:.1f} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lmap.trendml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("train", help="train period only (data loaded through 2023-12-31)")
    sub.add_parser("validate", help="2024 (data loaded through 2024-12-31): ML setting and gate")
    t = sub.add_parser("test", help="the one held-out scoring; logged in out/trendml_test_runs.jsonl")
    t.add_argument("--note", default="", help="why this scoring run happened")
    a = ap.parse_args(argv)
    print("priority BelowNormal:", below_normal(), flush=True)
    if a.cmd == "train":
        return run_train()
    if a.cmd == "validate":
        return run_validate()
    return run_test(a.note)


if __name__ == "__main__":
    sys.exit(main())
