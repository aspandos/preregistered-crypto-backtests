"""volbot3 commands (volbot3/preregistration.toml). Every command sets this process to BelowNormal; the cache's worker
processes inherit it.

  load-check [--last-day 2024-12-31] [--sample 300] [--no-rows]
                     [volbot3.data].load_check on the downloaded files: columns, stamps and spacing, bookDepth levels,
                     cumulative or per band, the coverage share of volbot's 2023-24 rows, missing days; no input,
                     signal, target or return. Writes volbot3/load_check.json; exit 3 if the book rule can't run.
  cache [--last-day 2024-12-31] [--workers 6] [--datasets metrics,premium,book]
                     the per coin-month cache from the zips dated up to --last-day (the slow part: bookDepth); only
                     stale months are rebuilt. Needs the load check. Summary in out/volbot3_cache_<last-day>.json.
  train [--ledger] [--workers 6]
                     the train read: panel to 2024-12-31, the cache (built if stale), fits with cutoffs 2023-01-01 and
                     2024-01-01, the 4 versions over 2023-24, the gate; volbot3/results_train.json, volbot3/report.md,
                     out/volbot3_train_trades_<version>.csv; --ledger appends the 4 train-screen entries.
  seen [--ledger] [--rerun REASON] [--workers 6]
                     [volbot3.seen] once: 2025-01 .. 2026-10 through the refits 2025-01-01 and 2026-01-01, all 4
                     versions (amendment a1 if the seen bookDepth doesn't cover every coin); "seen, not evidence";
                     volbot3/results_seen.json, logged in out/volbot3_seen_runs.jsonl.
  report             rebuild volbot3/report.md from the results files.

At BelowNormal with logs: powershell -File scripts\\volbot3-low.ps1 cache --last-day 2024-12-31
"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lmap.volbot3")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lc = sub.add_parser("load-check")
    lc.add_argument("--last-day", default="2024-12-31")
    lc.add_argument("--sample", type=int, default=300)
    lc.add_argument("--no-rows", action="store_true")
    c = sub.add_parser("cache")
    c.add_argument("--last-day", default="2024-12-31")
    c.add_argument("--workers", type=int, default=6)
    c.add_argument("--datasets", default="metrics,premium,book")
    t = sub.add_parser("train")
    t.add_argument("--ledger", action="store_true")
    t.add_argument("--workers", type=int, default=6)
    s = sub.add_parser("seen")
    s.add_argument("--ledger", action="store_true")
    s.add_argument("--rerun", default=None)
    s.add_argument("--workers", type=int, default=6)
    sub.add_parser("report")
    a = ap.parse_args(argv)
    from ..movers.__main__ import below_normal
    print("priority BelowNormal:", below_normal(), flush=True)
    if a.cmd == "load-check":
        from . import loadcheck
        res = loadcheck.run(a.last_day, sample=a.sample, with_rows=not a.no_rows)
        loadcheck.write(res)
        print(json.dumps({"verdict": res["verdict"], "book_mode": res["datasets"]["book"].get("mode"),
                          "levels": res["datasets"]["book"].get("levels"), "coverage": res.get("coverage")}, indent=1))
        return 0 if res["verdict"].startswith("ok") else 3
    if a.cmd == "cache":
        from ..config import OUT
        from ..movers.data import local_symbol
        from ..movers.data import universe_symbols
        from . import cache as Ca
        from .run import book_format
        mode, levels = book_format()
        locs = [local_symbol(x) for x in universe_symbols()]
        summ = {}
        for ds in a.datasets.split(","):
            print(f"cache {ds} to {a.last_day}", flush=True)
            summ[ds] = Ca.ensure(ds, a.last_day, locs, workers=a.workers, mode=mode, levels=levels)
            print(f"  {ds}: built {summ[ds]['built']}, fresh {summ[ds]['fresh']}, files read {summ[ds]['files_read']:,}, "
                  f"bad files {len(summ[ds]['bad_files'])}, {summ[ds]['seconds']} s", flush=True)
        OUT.mkdir(exist_ok=True)
        (OUT / f"volbot3_cache_{a.last_day}.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
        return 0
    from . import run
    if a.cmd == "train":
        return run.train(a.ledger, a.workers)
    if a.cmd == "seen":
        return run.seen(a.rerun, a.ledger, a.workers)
    from .report import write_report
    write_report()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
