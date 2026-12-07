"""`python -I -X utf8 -m lmap.s1hist download|train|test`: the pre-registered S1 history backtest (paper only).

download: the 1m zips of s1hist/preregistration.toml [s1hist.data] into data/raw/s1hist_* (checksummed, resumable).
train:    loads data through 2024-12-31 only and writes s1hist/results_train.json (code checks, no tuning).
test:     the one scoring of 2025-01-01..2026-10-31. Refuses to run until the pass bar is agreed in the
          pre-registration's [amendments]. Appends started/finished to out/s1hist_test_runs.jsonl.
Every command runs at BelowNormal priority.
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
from ..live_common import lower_priority
from .data import SETS, download, load
from .engine import zscore
from .score import score_variant, variants, verdict

PREREG = ROOT / "s1hist" / "preregistration.toml"
TEST_LOG = OUT / "s1hist_test_runs.jsonl"
TRADES_DIR = OUT / "s1hist"
TEST_YEARS = ["2025", "2026"]
WATCH = ["src/lmap/s1hist", "s1hist/preregistration.toml"]


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def _jdefault(o):
    if isinstance(o, (np.floating, np.integer, np.bool_)):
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


def _setup() -> tuple[dict, list, tuple]:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    skip = set(pr.get("amendments", {}).get("skip_variants", []))
    vs = [v for v in variants(pr) if v.name not in skip]
    need = ("perp",) + tuple(sorted({o for v in vs for o in v.others}))
    return pr, vs, need


def _zs(m) -> dict:
    return {k: zscore(v) for k, v in m.net.items()}


def _score_period(m, z, vs, period, tag: str) -> dict:
    out = {}
    TRADES_DIR.mkdir(parents=True, exist_ok=True)
    for v in vs:
        t0 = time.time()
        res, trades = score_variant(m, v, z, period)
        out[v.name] = res
        trades.to_csv(TRADES_DIR / f"trades_{tag}_{v.name}.csv", index=False)
        print(f"  {v.name}: {res['trades']} trades, {time.time() - t0:.0f} s", flush=True)
    return out


def _table(res: dict) -> str:
    lines = ["| Variant | Trades | Net/trade bp (interval) | Twin bp | Variant - twin bp (interval) | Gross bp | Time-stop share | Max DD USDT |",
             "|---|---|---|---|---|---|---|---|"]
    for r, x in res.items():
        ci, cd = x["ci_net_bp"], x["ci_rule_minus_twin_bp"]
        lines.append(f"| {r} | {x['trades']} | {x['mean_net_bp']:.1f} ({ci[0]:.1f}, {ci[1]:.1f}) | {x['mean_twin_bp']:.1f} | "
                     f"{x['mean_rule_minus_twin_bp']:.1f} ({cd[0]:.1f}, {cd[1]:.1f}) | {x['mean_gross_bp']:.1f} | "
                     f"{x['exit_share']['time']:.0%} | {x['max_drawdown_usdt']:.0f} |")
    return "\n".join(lines)


def run_train() -> int:
    pr, vs, need = _setup()
    period = tuple(pr["s1hist"]["periods"]["train"])
    m = load(period[1], need)
    print("data:", m.qa, flush=True)
    z = _zs(m)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "--", *WATCH)), "period": period, "data_qa": m.qa,
           "variants": _score_period(m, z, vs, period, "train")}
    (ROOT / "s1hist" / "results_train.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(_table(res["variants"]))
    return 0


def run_test(note: str) -> int:
    pr, vs, need = _setup()
    am = pr.get("amendments", {})
    if not am.get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet ([amendments] pass_bar_agreed in s1hist/preregistration.toml).")
        return 2
    dd_limit = am.get("pass_bar_drawdown_limit", 0.20)
    dd_limit = None if dd_limit in (False, 0, "none") else float(dd_limit)
    periods = {k: tuple(pr["s1hist"]["periods"][k]) for k in ("train", "test")}
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started",
               "git_head": _git("rev-parse", "--short", "HEAD"),
               "dirty_files": _git("status", "--porcelain", "--", *WATCH).splitlines(), "note": note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(started) + "\n")
    m = load(periods["test"][1], need)
    print("data:", m.qa, flush=True)
    z = _zs(m)
    print("train:", flush=True)
    train = _score_period(m, z, vs, periods["train"], "train_in_test_run")
    print("test:", flush=True)
    test = _score_period(m, z, vs, periods["test"], "test")
    verdicts = {v.name: verdict(test[v.name], train[v.name], dd_limit, TEST_YEARS) for v in vs}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": m.qa,
           "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "s1hist" / "results_test.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                            "git_head": started["git_head"], "verdicts": {k: v["verdict"] for k, v in verdicts.items()},
                            "test_mean_net_bp": {v.name: test[v.name]["mean_net_bp"] for v in vs}}, default=_jdefault) + "\n")
    print("TEST\n" + _table(test))
    print({k: v["verdict"] for k, v in verdicts.items()})
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.s1hist")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="the 1m zips into data/raw/s1hist_* (checksummed, resumable)")
    d.add_argument("--sets", default=",".join(SETS), help="comma list of " + ",".join(SETS))
    sub.add_parser("train", help="train period only (data loaded through 2024-12-31)")
    t = sub.add_parser("test", help="the one held-out scoring; logged in out/s1hist_test_runs.jsonl")
    t.add_argument("--note", default="", help="why this scoring run happened")
    a = p.parse_args(argv)
    lower_priority()
    if a.cmd == "download":
        man = download({k: SETS[k] for k in a.sets.split(",")})
        return 1 if man["failures"] else 0
    return run_train() if a.cmd == "train" else run_test(a.note)


if __name__ == "__main__":
    sys.exit(main())
