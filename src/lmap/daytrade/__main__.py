"""`python -I -X utf8 -m lmap.daytrade train|test`: the pre-registered day-trade backtest (paper only).

train: loads data through 2024-12-31 only and writes daytrade/results_train.json (code checks, no tuning).
test:  the one scoring of 2025-01-01..2026-10-31. Refuses to run until the pass bar is agreed in the
       pre-registration's [amendments]. Appends started/finished to out/daytrade_test_runs.jsonl.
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
from .data import epoch_day, load
from .rules import RULES
from .score import score_rule, verdict

PREREG = ROOT / "daytrade" / "preregistration.toml"
TEST_LOG = OUT / "daytrade_test_runs.jsonl"
TEST_YEARS = ["2025", "2026"]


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
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def _periods(pr: dict) -> dict:
    return {k: tuple(v) for k, v in pr["daytrade"]["periods"].items() if k in ("train", "test")}


def _score_period(m, period: tuple[str, str]) -> dict:
    d_lo, d_hi = m.day_index(period[0]), m.day_index(period[1])
    out = {}
    for rule in RULES:
        t0 = time.time()
        out[rule] = score_rule(m, rule, (d_lo, d_hi))
        print(f"  {rule}: {out[rule]['trades']} trades, {time.time() - t0:.0f} s", flush=True)
    return out


def _table(res: dict) -> str:
    lines = ["| Rule | Trades | Net/trade bp (interval) | Twin bp | Rule - twin bp (interval) | Gross bp | Cost bp | Max DD USDT |",
             "|---|---|---|---|---|---|---|---|"]
    for r, x in res.items():
        ci, cd = x["ci_net_bp"], x["ci_rule_minus_twin_bp"]
        lines.append(f"| {r} | {x['trades']} | {x['mean_net_bp']:.1f} ({ci[0]:.1f}, {ci[1]:.1f}) | {x['mean_twin_bp']:.1f} | "
                     f"{x['mean_rule_minus_twin_bp']:.1f} ({cd[0]:.1f}, {cd[1]:.1f}) | {x['mean_gross_bp']:.1f} | "
                     f"{x['mean_cost_bp']:.1f} | {x['max_drawdown_usdt']:.0f} |")
    return "\n".join(lines)


def run_train() -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    period = _periods(pr)["train"]
    m = load(period[1])
    print("data:", m.qa, flush=True)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "--", "src/lmap/daytrade", "daytrade/preregistration.toml")),
           "period": period, "data_qa": m.qa, "rules": _score_period(m, period)}
    (ROOT / "daytrade" / "results_train.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(_table(res["rules"]))
    return 0


def run_test(note: str) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    am = pr.get("amendments", {})
    if not am.get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet ([amendments] pass_bar_agreed in daytrade/preregistration.toml).")
        return 2
    dd_limit = am.get("pass_bar_drawdown_limit", 0.20)
    dd_limit = None if dd_limit in (False, 0, "none") else float(dd_limit)
    periods = _periods(pr)
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started",
               "git_head": _git("rev-parse", "--short", "HEAD"),
               "dirty_files": _git("status", "--porcelain", "--", "src/lmap/daytrade", "daytrade/preregistration.toml").splitlines(),
               "note": note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(started) + "\n")
    m = load(periods["test"][1])
    print("data:", m.qa, flush=True)
    print("train:", flush=True)
    train = _score_period(m, periods["train"])
    print("test:", flush=True)
    test = _score_period(m, periods["test"])
    verdicts = {r: verdict(test[r], train[r], dd_limit, TEST_YEARS) for r in RULES}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": m.qa,
           "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "daytrade" / "results_test.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                            "git_head": started["git_head"], "verdicts": {r: v["verdict"] for r, v in verdicts.items()},
                            "test_mean_net_bp": {r: test[r]["mean_net_bp"] for r in RULES}}, default=_jdefault) + "\n")
    print("TEST\n" + _table(test))
    print({r: v["verdict"] for r, v in verdicts.items()})
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.daytrade")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("train", help="train period only (data loaded through 2024-12-31)")
    t = sub.add_parser("test", help="the one held-out scoring; logged in out/daytrade_test_runs.jsonl")
    t.add_argument("--note", default="", help="why this scoring run happened")
    a = p.parse_args(argv)
    return run_train() if a.cmd == "train" else run_test(a.note)


if __name__ == "__main__":
    sys.exit(main())
