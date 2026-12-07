"""`python -I -X utf8 -m lmap.carry <command>`: the funding-carry study (paper only)."""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.carry")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="fetch the carry backtest files")
    d.add_argument("--with-rest", action="store_true", help="set B: Sep-Dec 2019 perp data from public REST")
    d.add_argument("--with-quarterly", action="store_true", help="set C: quarterly klines for variant (c)")
    b = sub.add_parser("backtest", help="historical backtest")
    b.add_argument("--period", choices=["tuning", "all"], default="tuning",
                   help="tuning = tuning years only (pick b's theta and N); all = the one scoring incl. held-out")
    b.add_argument("--note", default="", help="why this scoring run happened (logged in out/carry_test_runs.jsonl)")
    a = p.parse_args(argv)

    if a.cmd == "download":
        from .data import download
        return download(with_rest=a.with_rest, with_quarterly=a.with_quarterly)
    if a.cmd == "backtest":
        from .backtest import run
        run(period=a.period, note=a.note)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
