"""Command line: `uv run python -X utf8 -m lmap <command>`."""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("download", help="fetch Binance Vision files into data/raw (checksummed)")
    sub.add_parser("load", help="parse raw zips into data/cache")
    b = sub.add_parser("build", help="rebuild point-in-time maps and features for every assumption set")
    b.add_argument("--only", help="one assumption set name")
    e = sub.add_parser("evaluate", help="score H1/H2")
    e.add_argument("--period", choices=["train", "test"], default="train")
    sub.add_parser("synthetic", help="null and planted-effect checks")
    sub.add_parser("report", help="write report/")
    sub.add_parser("validity", help="map vs real liquidations and OI drops (not pre-registered)")
    sub.add_parser("extra-download", help="fetch Deribit DVOL (public API) into data/raw/deribit_dvol (personal use only)")
    x = sub.add_parser("extra", help="extra checks h2_dvol_control and h1_ls_crowding (backtest_variants.toml)")
    x.add_argument("--period", choices=["train", "test"], default="train")
    sub.add_parser("all", help="download, load, build, synthetic, evaluate train + test, validity, report")
    a = p.parse_args(argv)

    if a.cmd == "download":
        from . import download
        m = download.run()
        return 0 if not m["failures"] else 1
    if a.cmd == "load":
        from . import load
        load.run()
        return 0
    if a.cmd == "build":
        from . import build
        build.run(only=a.only)
        return 0
    if a.cmd == "evaluate":
        from . import evaluate
        evaluate.run(period=a.period)
        return 0
    if a.cmd == "synthetic":
        from . import synthetic
        synthetic.run()
        return 0
    if a.cmd == "report":
        from . import report
        report.run()
        return 0
    if a.cmd == "validity":
        from . import validity
        validity.run()
        return 0
    if a.cmd == "extra-download":
        from . import extra
        print(extra.download_dvol())
        return 0
    if a.cmd == "extra":
        from . import extra
        extra.run(period=a.period)
        return 0
    if a.cmd == "all":
        from . import download, load, build, synthetic, evaluate, report, validity
        m = download.run()
        if m["failures"]:
            print("download failures, stopping:", m["failures"][:5])
            return 1
        load.run()
        build.run()
        synthetic.run()
        evaluate.run(period="train")
        evaluate.run(period="test")   # the one scoring of the held-out period; logged in out/test_runs.jsonl
        validity.run()
        report.run()
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
