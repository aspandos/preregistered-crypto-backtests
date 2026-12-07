"""`python -I -X utf8 -m lmap.slowtrend <command>` (slowtrend/preregistration.toml)

  plan              size the missing 2017-2020 spot 1h zips (data/slowtrend/plan.json); downloads nothing
  download          fetch them (checksummed, resumable, never extracted)
  qa                data quality of the loaded bars, no returns
  train [--note]    the 4 variants and benchmarks on train, once (slowtrend/results_train.json)
  seen [--note]     the one seen read, 2025-01 .. 2026-10 (slowtrend/results_seen.json)
  ledger --step S    append the ledger entries of a committed result file
  report            slowtrend/report_tables.md and the charts from the committed result files
"""
from __future__ import annotations

import argparse
import json


def main() -> None:
    ap = argparse.ArgumentParser(prog="lmap.slowtrend")
    ap.add_argument("command", choices=["plan", "download", "qa", "train", "seen", "report", "ledger"])
    ap.add_argument("--step", default="train", choices=["train", "seen"])
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.command == "plan":
        from .data import plan
        r = plan()
        print(json.dumps({k: v for k, v in r.items() if k != "items"}, indent=1), flush=True)
    elif a.command == "download":
        from .data import download
        print(json.dumps(download(), indent=1), flush=True)
    elif a.command == "qa":
        from .data import load
        print(json.dumps(load("2026-10-31").qa, indent=1), flush=True)
    elif a.command == "ledger":
        from ..ledger import append
        from .run import ledger_entries
        append(ledger_entries(a.step))
        print(f"ledger: {a.step} entries appended", flush=True)
    elif a.command in ("train", "seen"):
        from .run import run_step
        run_step(a.command, a.note)
    else:
        from .report import main as rep
        rep()


if __name__ == "__main__":
    main()
