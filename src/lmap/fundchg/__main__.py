"""`.venv\\Scripts\\python.exe -I -X utf8 -m lmap.fundchg train | test --yes "<owner's words>" [--note "<reason>"]`

train: the train period (code checks, the counts shown to the owner, check 5 of the pass bar).
test:  the test period, scored ONCE after the owner's yes on the train counts; logged in out/fundchg_test_runs.jsonl.
Both refuse to run with uncommitted changes in this study's own paths, so every result names the code it came from.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time

import numpy as np

from ..config import ROOT
from ..movers.data import load
from . import OUT, RESULTS, RUN_LOG, load_prereg
from .engine import REPLICATIONS, VERSIONS, Universe, signal_table
from .score import base_rate, score_version, verdict

TEST_LOG = OUT / "fundchg_test_runs.jsonl"
OWN_PATHS = ["src/lmap/fundchg", "fundchg/preregistration.toml", "tests/test_fundchg.py"]


def git_head() -> tuple[str, list]:
    def g(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout
    dirty = [ln[3:] for ln in g("status", "--porcelain", "--untracked-files=all", "--", *OWN_PATHS).splitlines()]
    return g("rev-parse", "HEAD").strip(), dirty


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return o


def append(path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(clean(entry)) + "\n")


def finished(path, step: str) -> list:
    if not path.exists():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r.get("step") == step and r.get("event") == "finished"]


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def run(step: str, yes: str = "", note: str = "") -> dict:
    pre = load_prereg()
    head, dirty = git_head()
    if dirty:
        raise SystemExit(f"uncommitted changes in {dirty}: commit the code before a {step} run")
    period = tuple(pre["periods"][step])
    log = RUN_LOG if step == "train" else TEST_LOG
    if step == "test":
        if not finished(RUN_LOG, "train"):
            raise SystemExit("the test period is scored after the train run")
        if not yes:
            raise SystemExit("the test period is scored only after the owner's yes on the train counts: pass --yes with their words")
        if finished(TEST_LOG, "test") and not note:
            raise SystemExit("the test period was already scored once; a rerun needs --note with the reason")
    t_start = time.time()
    append(log, {"utc": now(), "step": step, "event": "started", "git_head": head, "yes": yes, "note": note})
    p = load(period[1])
    u = Universe(p)
    sigs = signal_table(p)
    res = {"step": step, "period": list(period), "git_head": head, "utc": now(), "panel_qa": p.qa,
           "signals_all_coins_in_panel": len([s for s in sigs if p.index(period[0]) <= s["E"]]),
           "versions": {}, "replications": {}}
    for group, vs in (("versions", VERSIONS), ("replications", REPLICATIONS)):
        for name, v in vs.items():
            r, _ = score_version(p, u, sigs, v, period, sensitivity=(group == "versions"))
            res[group][name] = r
            print(f"{step} {name}: {r.get('trades', 0)} trades, {r.get('mean_net_bp', float('nan')):+.1f} bp",
                  flush=True)
    res["base_rate"] = base_rate(p, u, sigs, period)
    if step == "test":
        tr = json.loads((RESULTS / "results_train.json").read_text(encoding="utf-8"))
        res["verdicts"] = {n: verdict(res["versions"][n], tr["versions"][n]) for n in VERSIONS}
        res["replication_verdicts"] = {n: verdict(res["replications"][n], tr["replications"][n]) for n in REPLICATIONS}
    res["seconds"] = round(time.time() - t_start)
    out = RESULTS / f"results_{step}.json"
    out.write_text(json.dumps(clean(res), indent=1), encoding="utf-8")
    summary = {n: {"trades": r.get("trades"), "mean_net_bp": r.get("mean_net_bp")} for n, r in res["versions"].items()}
    append(log, {"utc": now(), "step": step, "event": "finished", "git_head": head, "result": str(out.name),
                 "summary": summary, "verdicts": res.get("verdicts"), "yes": yes, "note": note})
    return res


def main() -> None:
    ap = argparse.ArgumentParser(prog="lmap.fundchg")
    ap.add_argument("step", choices=["train", "test"])
    ap.add_argument("--yes", default="", help="the owner's words agreeing to score the test period")
    ap.add_argument("--note", default="", help="the reason for a rerun of the test scoring")
    a = ap.parse_args()
    run(a.step, a.yes, a.note)


if __name__ == "__main__":
    main()
