"""`python -I -X utf8 -m lmap.s1sec download|check|score`: live S1 rebuilt per second on Vision trades (paper only).

download: the aggTrades zips of s1sec/preregistration.toml into data/raw/s1sec_aggtrades (checksummed, resumable).
check:    the code checks on 2024-12-30..31 (train period of s1hist; no claim), s1sec/results_check.json.
score:    the one scoring of 2026-11-01..26. Refuses to run until the pass bar is agreed in [amendments].
          Appends started/finished to out/s1sec_test_runs.jsonl.
Every command runs at BelowNormal priority.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import tomllib
from dataclasses import replace

import numpy as np
import pandas as pd

from ..config import OUT, ROOT
from ..live_common import lower_priority
from ..paper_loop import _block_ci, drawdown
from ..s1hist.score import block_bootstrap
from .data import CHECK_DAYS, TEST_DAYS, download, load
from .engine import Params, per_second, simulate, zscores

PREREG = ROOT / "s1sec" / "preregistration.toml"
TEST_LOG = OUT / "s1sec_test_runs.jsonl"
WATCH = ["src/lmap/s1sec", "s1sec/preregistration.toml"]
CAPITAL = 1000.0
MIN_TRADES = 30
SENS = {"slip_0bp": {"slip_bps": 0.0}, "slip_2bp": {"slip_bps": 2.0}, "fee_0.04%": {"fee": 0.0004},
        "latency_0ms": {"latency_ms": 0}, "latency_1000ms": {"latency_ms": 1000}}


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def _clean(o):
    if isinstance(o, (np.floating, np.integer)):
        o = o.item()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def score(tk, pr: Params = Params(), sensitivity: bool = True) -> tuple[dict, pd.DataFrame]:
    z = zscores(per_second(tk))
    trades, counts = simulate(tk, z, pr)
    t = pd.DataFrame(trades)
    n, bp = len(t), 1e4
    res = {"trades": n, **counts, "z_values": int(np.isfinite(z).sum()),
           "seconds_abs_z_ge_3": int((np.abs(z) >= 3).sum()), "trades_per_day": n / ((tk.end_ms - tk.start_ms) / 86_400_000)}
    if not n:
        return res, t
    r, tw = t["net"].to_numpy(), t["twin"].to_numpy()
    rng = np.random.default_rng(0)                       # as paper_loop: one generator, net first, then the difference
    lo, hi = _block_ci(r, rng)
    dlo, dhi = _block_ci(r - tw, rng)
    days = ((t["entry_ms"].to_numpy() - tk.start_ms) // 86_400_000).astype(int)
    n_days = int(-(-(tk.end_ms - tk.start_ms) // 86_400_000))
    day_net, day_n = np.zeros(n_days), np.zeros(n_days)
    np.add.at(day_net, days, r), np.add.at(day_n, days, 1)
    dd, dd_hit = drawdown(r * CAPITAL, 0.20 * CAPITAL)
    half = n_days // 2
    res.update({
        "mean_net_bp": float(r.mean() * bp), "ci_net_bp": [lo * bp, hi * bp],
        "mean_twin_bp": float(tw.mean() * bp), "mean_rule_minus_twin_bp": float((r - tw).mean() * bp),
        "ci_rule_minus_twin_bp": [dlo * bp, dhi * bp],
        "mean_twin_realized_bp": float(t["twin_realized"].mean() * bp),
        "mean_same_exit_twin_bp": float(t["same_exit_twin"].mean() * bp),
        "mean_gross_bp": float(t["gross"].mean() * bp), "mean_cost_bp": float(t["cost"].mean() * bp),
        "mean_funding_bp": float(t["fund"].mean() * bp), "sd_net_bp": float(r.std(ddof=1) * bp) if n > 1 else None,
        "hit_rate": float((r > 0).mean()), "long_share": float((t["dir"] > 0).mean()),
        "exit_share": {k: float(v) for k, v in t["reason"].value_counts(normalize=True).items()},
        "mean_hold_s": float(t["hold_s"].mean()),
        "entry_delay_ms_median": float(t["entry_delay_ms"].median()), "exit_delay_ms_median": float(t["exit_delay_ms"].median()),
        "total_net_usdt": float(r.sum() * CAPITAL), "max_drawdown_usdt": dd, "drawdown_200_hit_at_trade": dd_hit,
        "net_usdt_first_half": float(r[days < half].sum() * CAPITAL), "net_usdt_second_half": float(r[days >= half].sum() * CAPITAL),
        "mde80_net_bp": (1.96 + 0.84) * (hi - lo) / 3.92 * bp,
    })
    for blk in (2, 3):
        b = block_bootstrap(day_net, day_n, block=blk, interval=0.95)
        res[f"ci_net_bp_{blk}day_blocks"] = [b["lo"] * bp, b["hi"] * bp]
    if sensitivity:
        res["sensitivity_mean_net_bp"] = {}
        for k, ch in SENS.items():
            tr2, _ = simulate(tk, z, replace(pr, **ch))
            res["sensitivity_mean_net_bp"][k] = float(np.mean([x["net"] for x in tr2]) * bp) if tr2 else None
    return res, t


def verdict(res: dict) -> dict:
    checks = {"1_net_ci_above_0": bool(res.get("mean_net_bp", 0) > 0 and res["ci_net_bp"][0] > 0),
              "2_rule_minus_twin_ci_above_0": bool(res["ci_rule_minus_twin_bp"][0] > 0),
              "3_drawdown_below_20pct": bool(res["max_drawdown_usdt"] < 0.20 * CAPITAL)}
    if res["trades"] < MIN_TRADES:
        v = "inconclusive"
    elif not res["mean_net_bp"] > 0 or not checks["3_drawdown_below_20pct"]:
        v = "fail"
    elif all(checks.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks}


def _run(days: list[str], tag: str) -> dict:
    tk = load(days)
    print("data:", {k: v for k, v in tk.qa.items() if k != "gaps_over_60s"}, flush=True)
    t0 = time.time()
    res, t = score(tk)
    (OUT / "s1sec").mkdir(parents=True, exist_ok=True)
    t.to_csv(OUT / "s1sec" / f"trades_{tag}.csv", index=False)
    print(f"{res['trades']} trades in {time.time() - t0:.0f} s", flush=True)
    return {"data_qa": tk.qa, "result": res}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.s1sec")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download")
    d.add_argument("--which", choices=["check", "test", "all"], default="all")
    sub.add_parser("check")
    s = sub.add_parser("score")
    s.add_argument("--note", default="")
    a = p.parse_args(argv)
    lower_priority()
    if a.cmd == "download":
        days = {"check": CHECK_DAYS, "test": TEST_DAYS, "all": CHECK_DAYS + TEST_DAYS}[a.which]
        return 1 if download(days)["failures"] else 0
    head = _git("rev-parse", "--short", "HEAD")
    dirty = _git("status", "--porcelain", "--", *WATCH).splitlines()
    if a.cmd == "check":
        out = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "git_head": head, "dirty_files": dirty,
               **_run(CHECK_DAYS, "check")}
        (ROOT / "s1sec" / "results_check.json").write_text(json.dumps(_clean(out), indent=1), encoding="utf-8")
        print(json.dumps(_clean({k: v for k, v in out["result"].items() if k != "exit_share"}), indent=0)[:3000])
        return 0
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    if not pr.get("amendments", {}).get("pass_bar_agreed"):
        print("Refusing: the pass bar isn't agreed yet ([amendments] pass_bar_agreed in s1sec/preregistration.toml).")
        return 2
    started = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started", "git_head": head,
               "dirty_files": dirty, "note": a.note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(started) + "\n")
    out = _run(TEST_DAYS, "test")
    v = verdict(out["result"])
    res = {**started, "event": "finished", **out, "verdict": v}
    (ROOT / "s1sec" / "results_test.json").write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(_clean({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "finished",
                                   "git_head": head, "verdict": v["verdict"],
                                   "mean_net_bp": out["result"].get("mean_net_bp")})) + "\n")
    print(json.dumps(_clean({"verdict": v, **{k: out["result"].get(k) for k in ("trades", "mean_net_bp", "ci_net_bp", "mean_gross_bp", "mean_twin_bp", "ci_rule_minus_twin_bp", "exit_share")}}), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
