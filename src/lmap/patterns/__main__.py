"""`python -I -X utf8 -m lmap.patterns train|test`: the pre-registered chart-pattern backtest (paper only).

train: loads data through 2024-12-31 only and writes patterns/results_train.json (code checks, no tuning),
       including the shuffled-train check (the same eight tests on the train bars with their 5m returns shuffled).
test:  the one scoring of 2025-01-01..2026-10-31. Refuses to run until the pass bar is agreed in the
       pre-registration's [amendments]. Appends started/finished to out/patterns_test_runs.jsonl.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import tomllib

import numpy as np

from ..config import OUT, ROOT
from ..daytrade.data import load
from .detect import FAMILIES
from .engine import TIMEFRAMES, Flat, timing_twin
from .score import all_signals, period_bars, score_test, verdict

PREREG = ROOT / "patterns" / "preregistration.toml"
TEST_LOG = OUT / "patterns_test_runs.jsonl"
TEST_YEARS = ["2025", "2026"]
WATCHED = ["src/lmap/patterns", "patterns/preregistration.toml"]


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def _jdefault(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    raise TypeError(type(o))


def _clean(o):
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def _periods(pr: dict) -> dict:
    return {k: tuple(v) for k, v in pr["patterns"]["periods"].items() if k in ("train", "test")}


def _score_period(f: Flat, period: tuple[str, str], sig: dict | None = None) -> dict:
    pb = period_bars(f, period)
    sig = all_signals(f) if sig is None else sig
    out = {}
    for tf, n in TIMEFRAMES.items():
        tw = timing_twin(f, n, pb)
        for fam in FAMILIES:
            t0 = time.time()
            r = score_test(f, fam, tf, pb, sig[tf], timing=tw)
            out[f"{fam}_{tf}"] = r
            print(f"  {fam}_{tf}: {r['trades']} trades ({r['detections']} detections), {time.time() - t0:.0f} s", flush=True)
    return out


def _shuffled(f: Flat, seed: int = 0) -> Flat:
    """The same grid with its 5m log returns shuffled (funding and mark kept as they are)."""
    c = f.C.copy()
    r = np.diff(np.log(c), prepend=np.log(f.O[0]))
    r = np.where(np.isfinite(r), r, 0.0)
    np.random.default_rng(seed).shuffle(r)
    c2 = f.O[0] * np.exp(np.cumsum(r))
    o2 = np.concatenate([[f.O[0]], c2[:-1]])
    return Flat(f.t0, o2, c2, o2.copy(), f.f_t, f.f_rate, {"shuffled": True, "seed": seed})


def _table(res: dict) -> str:
    lines = ["| Test | Trades | Net/trade bp (interval) | Rule - timing twin bp (interval) | Gross bp | Funding bp | Max DD USDT |",
             "|---|---|---|---|---|---|---|"]
    for k, x in res.items():
        ci, ct = x["ci_net_bp"], x["ci_rule_minus_twin_time_bp"]
        fmt = lambda v: "n/a" if v is None or not np.isfinite(v) else f"{v:.0f}"
        lines.append(f"| {k} | {x['trades']} | {fmt(x['mean_net_bp'])} ({fmt(ci[0])}, {fmt(ci[1])}) | "
                     f"{fmt(x['mean_rule_minus_twin_time_bp'])} ({fmt(ct[0])}, {fmt(ct[1])}) | {fmt(x['mean_gross_bp'])} | "
                     f"{fmt(x['mean_funding_bp'])} | {x['max_drawdown_usdt']:.0f} |")
    return "\n".join(lines)


def run_train() -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    period = _periods(pr)["train"]
    f = Flat.from_market(load(period[1]))
    print("data:", f.qa, flush=True)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "--", *WATCHED)), "period": period, "data_qa": f.qa,
           "tests": _score_period(f, period)}
    print("shuffled train:", flush=True)
    res["shuffled_train"] = _score_period(_shuffled(f), period)
    (ROOT / "patterns" / "results_train.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print("TRAIN\n" + _table(res["tests"]))
    print("SHUFFLED TRAIN\n" + _table(res["shuffled_train"]))
    return 0


def run_test(note: str) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    am = pr.get("amendments", {})
    if not am.get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet ([amendments] pass_bar_agreed in patterns/preregistration.toml).")
        return 2
    dd_limit = float(am.get("pass_bar_drawdown_limit", 0.20))
    periods = _periods(pr)
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started",
               "git_head": _git("rev-parse", "--short", "HEAD"),
               "dirty_files": _git("status", "--porcelain", "--", *WATCHED).splitlines(), "note": note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(started) + "\n")
    f = Flat.from_market(load(periods["test"][1]))
    print("data:", f.qa, flush=True)
    sig = all_signals(f)
    print("train:", flush=True)
    train = _score_period(f, periods["train"], sig)
    print("test:", flush=True)
    test = _score_period(f, periods["test"], sig)
    verdicts = {k: verdict(test[k], train[k], dd_limit, TEST_YEARS) for k in test}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": f.qa,
           "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "patterns" / "results_test.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(_clean({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                                    "git_head": started["git_head"], "verdicts": {k: v["verdict"] for k, v in verdicts.items()},
                                    "test_trades": {k: test[k]["trades"] for k in test},
                                    "test_mean_net_bp": {k: test[k]["mean_net_bp"] for k in test}}), default=_jdefault) + "\n")
    print("TEST\n" + _table(test))
    print({k: v["verdict"] for k, v in verdicts.items()})
    return 0


def load_symbol(sym: str, last_day: str):
    """The day-trade loader pointed at data/alt/<SYM>/raw (the alt study's Vision files: klines_5m, mark_5m,
    funding; there are no carry_*_early folders there, so those globs come back empty)."""
    from ..daytrade import data as dd
    saved = dd.RAW
    dd.RAW = ROOT / "data" / "alt" / sym / "raw"
    try:
        return load(last_day)
    finally:
        dd.RAW = saved


def _logged(sym: str) -> list[dict]:
    if not TEST_LOG.exists():
        return []
    rows = [json.loads(line) for line in TEST_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if r.get("symbol") == sym and r.get("event") == "finished"]


def run_replicate(sym: str, note: str, check_only: bool) -> int:
    """[patterns.replication]: the same eight tests, unchanged, on ETHUSDT or SOLUSDT, scored once per symbol."""
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    if sym not in pr["patterns"]["replication"]["symbols"]:
        print(f"Refusing: {sym} isn't a pre-registered replication symbol.")
        return 2
    if not pr.get("amendments", {}).get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet.")
        return 2
    periods = _periods(pr)
    f = Flat.from_market(load_symbol(sym, periods["test"][1]))
    first = int(np.argmax(np.isfinite(f.C)))
    qa = {**f.qa, "first_perp_bar_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime((f.t0 + first * 300_000) / 1000)),
          "perp_missing_after_first_bar": int(np.isnan(f.C[first:]).sum())}
    print("data:", qa, flush=True)
    if check_only:
        return 0
    dirty = _git("status", "--porcelain", "--", *WATCHED).splitlines()
    if dirty:
        print("Refusing: uncommitted pattern code or pre-registration:", dirty)
        return 2
    if _logged(sym):
        print(f"Refusing: {sym} was already scored ({TEST_LOG.name}).")
        return 2
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started", "symbol": sym,
               "study": "replication", "git_head": _git("rev-parse", "--short", "HEAD"), "dirty_files": dirty, "note": note}
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(started) + "\n")
    dd_limit = float(pr["amendments"].get("pass_bar_drawdown_limit", 0.20))
    sig = all_signals(f)
    print("train:", flush=True)
    train = _score_period(f, periods["train"], sig)
    print("test:", flush=True)
    test = _score_period(f, periods["test"], sig)
    verdicts = {k: verdict(test[k], train[k], dd_limit, TEST_YEARS) for k in test}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": qa,
           "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "patterns" / f"replication_{sym}.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(_clean({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                                    "symbol": sym, "study": "replication", "git_head": started["git_head"],
                                    "verdicts": {k: v["verdict"] for k, v in verdicts.items()},
                                    "test_trades": {k: test[k]["trades"] for k in test},
                                    "test_mean_net_bp": {k: test[k]["mean_net_bp"] for k in test}}), default=_jdefault) + "\n")
    print(f"TEST {sym}\n" + _table(test))
    print({k: v["verdict"] for k, v in verdicts.items()})
    return 0


def run_synthetic() -> int:
    """Random walks only, no BTC data: the bandwidth and power numbers quoted in the pre-registration."""
    from .synthetic import cv_floor_share, mean_extrema, power_check
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "cv_bandwidth": cv_floor_share(), "mean_extrema_per_35_bars": mean_extrema(), "power": power_check()}
    (ROOT / "patterns" / "synthetic.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(json.dumps(_clean({k: v for k, v in res.items() if k != "power"}), indent=1))
    for label, tests in res["power"].items():
        print(label)
        for k, v in tests.items():
            print(f"  {k}: trades {v['trades_mean']:.1f} ({v['trades_p10_p90'][0]:.0f}-{v['trades_p10_p90'][1]:.0f}), "
                  f"sd {v['sd_net_bp']:.0f} bp, MDE {v['mde_bp']:.0f} bp")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.patterns")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("synthetic", help="random walks only: bandwidth check and power check (patterns/synthetic.json)")
    sub.add_parser("train", help="train period only (data loaded through 2024-12-31), plus the shuffled-train check")
    t = sub.add_parser("test", help="the one held-out scoring; logged in out/patterns_test_runs.jsonl")
    t.add_argument("--note", default="", help="why this scoring run happened")
    r = sub.add_parser("replicate", help="ETH/SOL replication ([patterns.replication]), scored once per symbol, logged")
    r.add_argument("--symbol", required=True)
    r.add_argument("--note", default="")
    r.add_argument("--check-data", action="store_true", help="load and print data counts only; no signal or return")
    a = p.parse_args(argv)
    if a.cmd == "synthetic":
        return run_synthetic()
    if a.cmd == "replicate":
        return run_replicate(a.symbol, a.note, a.check_data)
    return run_train() if a.cmd == "train" else run_test(a.note)


if __name__ == "__main__":
    sys.exit(main())
