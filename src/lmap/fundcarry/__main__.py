"""`python -I -X utf8 -m lmap.fundcarry <command>`

  b-plan            B1's universe count, spot-pair map and exact Vision download size (data/fundcarry/plan.json)
  a-train           A1 and its twins on the train period (fundcarry/results_a_train.json, with the gate)
  a-seen [--note]   the one seen-period read, 2025-01-01..2026-10-31 (fundcarry/results_a_seen.json)
  b-train [--note]  B1 at 1x/2x/3x and its twins (RANDOM, 100 seeds; BTC) on 2021-2024 (fundcarry/results_b_train.json)
  b-seen [--note]   B1's one seen-period read, first Monday of 2025..2026-10-31 (fundcarry/results_b_seen.json)
"""
from __future__ import annotations

import argparse


def main() -> None:
    ap = argparse.ArgumentParser(prog="lmap.fundcarry")
    ap.add_argument("command", choices=["b-plan", "a-train", "a-seen", "b-train", "b-seen"])
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.command == "b-plan":
        from .bplan import plan
        plan()
        return
    if a.command.startswith("b-"):
        from .b import run_step
    else:
        from .a import run_step
    res = run_step(a.command, a.note)
    b = res["books"]
    print({k: {"cagr": v["cagr"], "years": v["years"]} for k, v in b.items()}, flush=True)
    print("weekly:", {k: {x: v.get(x) for x in ("mean", "lo", "hi")} for k, v in res["weekly"].items()}, flush=True)
    if "gate" in res:
        print("gate:", res["gate"], flush=True)


if __name__ == "__main__":
    main()
