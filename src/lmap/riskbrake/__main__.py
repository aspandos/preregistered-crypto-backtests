"""`python -I -X utf8 -m lmap.riskbrake <command>` (riskbrake/preregistration.toml)

  loadcheck          the load check: columns, stamps, spacing, missing days and bars; no reading (riskbrake/loadcheck.json)
  train [--note]     the three versions and benchmarks on train (riskbrake/results_train.json); every run logged
  seen [--note]      the one seen read, 2025-01 .. 2026-10 (riskbrake/results_seen.json)
  ledger --step S    append the ledger entry of a committed result file
  report             riskbrake/tables.md and the charts from the committed result files
Paper only, not advice. Runs at BelowNormal.
"""
from __future__ import annotations

import argparse
import json


def main() -> None:
    from ..movers.__main__ import below_normal
    below_normal()
    ap = argparse.ArgumentParser(prog="lmap.riskbrake")
    ap.add_argument("command", choices=["loadcheck", "train", "seen", "ledger", "report"])
    ap.add_argument("--step", default="train", choices=["train", "seen"])
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.command == "loadcheck":
        from .loadcheck import run
        r = run()
        print(json.dumps({"seconds": r["seconds"], "out": "riskbrake/loadcheck.json"}), flush=True)
    elif a.command in ("train", "seen"):
        from .run import run_step
        run_step(a.command, a.note)
    elif a.command == "ledger":
        from ..ledger import append
        from .run import ledger_entries
        e = ledger_entries(a.step)
        append(e)
        from .run import ledger_total
        print(json.dumps({"appended": [x["id"] for x in e], "ledger": ledger_total()}, indent=1))
    elif a.command == "report":
        from .report import write
        print(write(), flush=True)


if __name__ == "__main__":
    main()
