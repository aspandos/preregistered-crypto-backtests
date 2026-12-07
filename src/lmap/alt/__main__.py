"""`python -I -X utf8 -m lmap.alt <step> --symbol ETHUSDT|SOLUSDT|all`: BTC's three historical studies on ETH and SOL.

Steps (alt/preregistration.toml [process]):
  download                         Vision zips into data/alt/<SYMBOL>/raw (SHA-256 checked)
  load, build, synthetic,          the map study's pipeline; map-train is the train period (code checks only)
  map-train, validity
  daytrade-train, carry-check      train / tuning-period runs of the other two studies (code checks only)
  prepare                          load .. carry-check in order
  test-map, test-daytrade,         the one held-out scoring per symbol and study, logged in alt/test_runs.jsonl
  test-carry, test
  report                           alt/report.md (ETH and SOL next to BTC's existing numbers)
Runs at BelowNormal priority. After every step it checks that no BTC output or cache file changed.
"""
from __future__ import annotations

import argparse
import sys

from ..live_common import lower_priority
from . import SYMBOLS, btc_snapshot, snapshot_diff

PREPARE = ["load", "build", "synthetic", "map-train", "validity", "daytrade-train", "carry-check"]
TESTS = ["test-map", "test-daytrade", "test-carry"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.alt")
    p.add_argument("step", choices=["download", *PREPARE, "prepare", *TESTS, "test", "report"])
    p.add_argument("--symbol", default="all", help="ETHUSDT, SOLUSDT or all")
    p.add_argument("--note", default="", help="why a held-out scoring is rerun (required for any rerun)")
    a = p.parse_args(argv)
    lower_priority()
    from . import steps
    if a.step == "report":
        from .report import write
        write()
        return 0
    syms = SYMBOLS if a.symbol == "all" else (a.symbol.upper(),)
    plan = PREPARE if a.step == "prepare" else TESTS if a.step == "test" else [a.step]
    fns = {"download": steps.download, "load": steps.load, "build": steps.build, "synthetic": steps.synthetic,
           "map-train": steps.map_train, "validity": steps.validity, "daytrade-train": steps.daytrade_train,
           "carry-check": steps.carry_check, "test-map": steps.test_map, "test-daytrade": steps.test_daytrade,
           "test-carry": steps.test_carry}
    before = btc_snapshot()
    for sym in syms:
        for step in plan:
            print(f"=== {sym} {step}", flush=True)
            fns[step](sym, a.note) if step.startswith("test-") else fns[step](sym)
            changed = snapshot_diff(before, btc_snapshot())
            if changed:
                print("STOP: BTC files changed during this run:", changed[:20], flush=True)
                return 3
    print("BTC outputs unchanged:", len(before), "files checked", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
