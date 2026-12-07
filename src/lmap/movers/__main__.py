"""`python -I -X utf8 -m lmap.movers download|train|test`: the pre-registered top-movers backtest (paper only).

download: the registered plan (data/movers/plan.json) into data/raw/movers_k1h and movers_funding (checksummed,
          resumable). Refuses to run until the owner's yes on the download is recorded in [amendments].
train:    loads data through 2024-12-31 only and writes movers/results_train.json (code checks, no tuning).
test:     the one scoring of 2025-01-01..2026-10-31. Refuses to run until the pass bar is agreed in the
          pre-registration's [amendments], and while any watched file is uncommitted. Appends started/finished to
          out/movers_test_runs.jsonl, or started/aborted when the train re-score differs from the committed train run
          (then the test period isn't scored).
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

from ..config import OUT, RAW, ROOT
from .data import download, load, missing_plan_files
from .engine import Costs, run_variant
from .score import all_features, score_variant, variants, verdict

PREREG = ROOT / "movers" / "preregistration.toml"
TEST_LOG = OUT / "movers_test_runs.jsonl"
TRADES_DIR = OUT / "movers"
TEST_YEARS = ["2025", "2026"]
TRAIN_RESULTS = ROOT / "movers" / "results_train.json"
MANIFEST = RAW / "movers_manifest.json"
# Code and inputs the scoring depends on (lmap/load.py has the zip reader the loader uses).
WATCH = ["src/lmap/movers", "src/lmap/load.py", "movers/preregistration.toml", "movers/universe.json"]
# The test also compares its train re-score with the committed train run, so that file must be committed too.
WATCH_TEST = WATCH + ["movers/results_train.json"]
MATCH_TOL_BP = 1e-9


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
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def below_normal() -> bool:
    """Set this process to BelowNormal. live_common.lower_priority passes the 64-bit
    pseudo-handle of GetCurrentProcess through ctypes' default 32-bit int and fails with error 6 (invalid handle),
    so this declares the types. Returns True if Windows confirms the new class."""
    if sys.platform != "win32":
        return False
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)       # own instance: no prototype changes leak elsewhere
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.GetPriorityClass.argtypes = [ctypes.c_void_p]
    k32.GetPriorityClass.restype = ctypes.c_uint32
    h = k32.GetCurrentProcess()
    k32.SetPriorityClass(h, 0x00004000)
    return k32.GetPriorityClass(h) == 0x00004000


def _prereg() -> dict:
    return tomllib.loads(PREREG.read_text(encoding="utf-8"))


def _score_period(p, vs, period, tag: str) -> dict:
    TRADES_DIR.mkdir(parents=True, exist_ok=True)
    feats = all_features(p, period)
    cache: dict = {}
    out = {}
    for v in vs:
        t0 = time.time()
        res, t = score_variant(p, v, period, feats, cache)
        out[v.name] = res
        t.drop(columns=["j"]).to_csv(TRADES_DIR / f"trades_{tag}_{v.name}.csv", index=False)
        print(f"  {v.name}: {res['trades']} trades, {time.time() - t0:.0f} s", flush=True)
    return out


def table(res: dict) -> str:
    lines = ["| Variant | Trades | Net/trade bp (interval) | Gross bp | Funding bp | Fees + slippage bp | Twin bp | "
             "Variant - twin bp (interval) | Win rate / break-even | Max DD |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r, x in res.items():
        if not x.get("trades"):
            lines.append(f"| {r} | 0 | | | | | | | | |")
            continue
        ci, cd = x["ci_net_bp"], x["ci_rule_minus_twin_bp"]
        lines.append(f"| {r} | {x['trades']} | {x['mean_net_bp']:.1f} ({ci[0]:.1f}, {ci[1]:.1f}) | {x['mean_gross_bp']:.1f} | "
                     f"{x['mean_fund_bp']:.1f} | {x['mean_fee_bp'] + x['mean_slip_bp']:.1f} | {x['mean_twin_bp']:.1f} | "
                     f"{x['mean_rule_minus_twin_bp']:.1f} ({cd[0]:.1f}, {cd[1]:.1f}) | "
                     f"{x['win_rate']:.0%} / {x['break_even_win_rate']:.0%} | "
                     f"{x['max_drawdown_usdt']:.0f} ({x['max_drawdown_frac']:.0%}) |")
    return "\n".join(lines)


def _lookahead_check(p_full, vs, cut_day: str) -> dict:
    """Trades decided on or before the cut must be identical when the data ends at the cut day."""
    p_cut = load(cut_day)
    out = {}
    for v in vs[:2] + [x for x in vs if x.stop > 0][:1] + [x for x in vs if x.hold > 24][:1]:
        period = ("2023-01-01", cut_day)
        a, _ = run_variant(p_full, v, period, Costs(), path=False)
        b, _ = run_variant(p_cut, v, period, Costs(), path=False)
        key = lambda x: (x["symbol"], x["T"], x["d"])
        same = len(a) == len(b) and all(key(x) == key(y) and abs(x["net"] - y["net"]) < 1e-12 for x, y in zip(a, b))
        out[v.name] = {"trades": len(a), "identical": bool(same)}
    return out


def run_train() -> int:
    pr = _prereg()
    vs = variants(pr)
    period = tuple(pr["movers"]["periods"]["train"])
    t0 = time.time()
    p = load(period[1])
    print("data:", {k: v for k, v in p.qa.items() if k != "symbols_without_funding"}, f"{time.time() - t0:.0f} s", flush=True)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "--", *WATCH)), "period": period, "data_qa": p.qa,
           "variants": _score_period(p, vs, period, "train")}
    res["no_lookahead_check"] = _lookahead_check(p, vs, "2023-12-31")
    print("no-lookahead:", res["no_lookahead_check"], flush=True)
    TRAIN_RESULTS.write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(table(res["variants"]))
    return 0


def train_mismatch(train: dict, ref: dict) -> dict:
    """Variants whose train re-score (on the panel loaded through the test end) differs from the committed train run
    (panel loaded through the train end). They must agree: a train trade reads no row after its exit, which is at or
    before the train end. A difference means the longer load changed train rows, e.g. an overlap between a 2024-12
    and a 2025-01 file resolved by keep="last"."""
    out = {}
    for name, x in train.items():
        r = ref.get(name)
        if r is None:
            out[name] = "missing from movers/results_train.json"
            continue
        bad = [] if x.get("trades") == r.get("trades") else [f"trades {x.get('trades')} vs {r.get('trades')}"]
        for k in ("mean_net_bp", "mean_twin_bp"):
            a, b = _clean(x.get(k)), r.get(k)          # the JSON stores NaN as null
            if (a is None) != (b is None) or (a is not None and not abs(a - b) <= MATCH_TOL_BP):
                bad.append(f"{k} {a} vs {b}")
        if bad:
            out[name] = "; ".join(bad)
    return out


def run_test(note: str) -> int:
    pr = _prereg()
    vs = variants(pr)
    am = pr.get("amendments", {})
    if not am.get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet ([amendments] pass_bar_agreed in movers/preregistration.toml).")
        return 2
    dd_limit = am.get("pass_bar_drawdown_limit", 0.20)
    dd_limit = None if dd_limit in (False, 0, "none") else float(dd_limit)
    periods = {k: tuple(pr["movers"]["periods"][k]) for k in ("train", "test")}
    dirty = _git("status", "--porcelain", "--", *WATCH_TEST).splitlines()
    if dirty:
        print("Refusing: commit these first, so the one scoring is tied to a commit:", dirty)
        return 2
    if not TRAIN_RESULTS.exists():
        print("Refusing: run and commit `lmap.movers train` first (movers/results_train.json).")
        return 2
    missing = missing_plan_files()
    failed = json.loads(MANIFEST.read_text(encoding="utf-8")).get("failures") if MANIFEST.exists() else ["no manifest"]
    if missing or failed:
        print(f"Refusing: {len(missing)} plan files missing on disk, download failures {failed[:5]}. "
              "Rerun `lmap.movers download`; load() would silently leave those symbols out.")
        return 2
    ref = json.loads(TRAIN_RESULTS.read_text(encoding="utf-8"))
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started",
               "git_head": _git("rev-parse", "--short", "HEAD"), "dirty_files": dirty,
               "train_results_git_head": ref.get("git_head"), "note": note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(started) + "\n")
    p = load(periods["test"][1])
    print("data:", {k: v for k, v in p.qa.items() if k != "symbols_without_funding"}, flush=True)
    print("train:", flush=True)
    train = _score_period(p, vs, periods["train"], "train_in_test_run")
    bad = train_mismatch(train, ref.get("variants", {}))
    if bad:
        with open(TEST_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "aborted",
                                "git_head": started["git_head"], "reason": "train re-score differs from "
                                "movers/results_train.json; the test period was not scored", "mismatch": bad}) + "\n")
        print("Aborted before the test period was scored. Train re-score differs:", bad)
        return 3
    print("train re-score matches movers/results_train.json", flush=True)
    print("test:", flush=True)
    test = _score_period(p, vs, periods["test"], "test")
    rep = am.get("drawdown_reported_limit")
    verdicts = {v.name: verdict(test[v.name], train[v.name], dd_limit, TEST_YEARS, rep) for v in vs}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": p.qa,
           "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "movers" / "results_test.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                            "git_head": started["git_head"], "verdicts": {k: v["verdict"] for k, v in verdicts.items()},
                            "test_mean_net_bp": {v.name: test[v.name].get("mean_net_bp") for v in vs}},
                           default=_jdefault) + "\n")
    print("TEST\n" + table(test))
    print({k: v["verdict"] for k, v in verdicts.items()})
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lmap.movers")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("download", help="the registered plan into data/raw/movers_* (checksummed, resumable)")
    sub.add_parser("train", help="train period only (data loaded through 2024-12-31)")
    t = sub.add_parser("test", help="the one held-out scoring; logged in out/movers_test_runs.jsonl")
    t.add_argument("--note", default="", help="why this scoring run happened")
    a = ap.parse_args(argv)
    print("priority BelowNormal:", below_normal(), flush=True)
    if a.cmd == "download":
        if not _prereg().get("amendments", {}).get("download_agreed_mb"):
            print("Refusing: the owner's yes on the download isn't recorded ([amendments] download_agreed_mb).")
            return 2
        man = download()
        return 1 if man["failures"] else 0
    return run_train() if a.cmd == "train" else run_test(a.note)


if __name__ == "__main__":
    sys.exit(main())
