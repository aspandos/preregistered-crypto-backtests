"""`python -I -X utf8 -m lmap.movers.coverage`: no registered coin silently dropped from the test panel.

For every universe symbol with test-month (2025-01..2026-10) 1h kline files in the plan, it counts the rows with
trades (count > 0) in those raw zips and the bars the loader put in the panel for the same hours. They must match,
and a symbol with traded rows must have bars. The Chinese-named symbols (stored as u_<hex>) are listed one by one.
First run: 28 Nov 2026, 21:39-21:41 UTC, while the one test scoring ran (out/movers_test_coverage.log).
Exit code 1 on any mismatch.
"""
from __future__ import annotations

import json
import sys

import numpy as np

from ..load import KLINE_COLS, read_zip_csv
from . import data as D

TEST_MONTHS = ("2025-01", "2026-10")


def main() -> int:
    p = D.load("2026-10-31")
    plan = json.loads(D.PLAN.read_text(encoding="utf-8"))
    test_syms = sorted({k.split("/")[5] for f, k, _ in plan
                        if f == D.K_DIR and TEST_MONTHS[0] <= k[-11:-4] <= TEST_MONTHS[1]})
    h0, h1 = p.index("2025-01-01"), p.index("2026-10-31") + 24
    bad, zero, rows_total = [], [], 0
    for s in test_syms:
        raw = 0
        for path in D._files(D.K_DIR, s, "1h", TEST_MONTHS[1]):
            if D._month(path) < TEST_MONTHS[0]:
                continue
            df = read_zip_csv(path, KLINE_COLS)
            raw += int((df["count"].astype(float) > 0).sum())
        j = p.symbols.index(s) if s in p.symbols else None
        bars = int(np.isfinite(p.C[h0:h1, j]).sum()) if j is not None else -1
        rows_total += raw
        if bars != raw:
            bad.append((s, raw, bars))
        if raw == 0:
            zero.append(s)
        if not D.SAFE_SYMBOL.fullmatch(s):
            print(f"  {s} ({D.local_symbol(s)}): raw traded rows {raw}, panel bars {bars}")
    print(f"symbols with test-month kline files: {len(test_syms)}; in panel: {sum(s in p.symbols for s in test_syms)}; "
          f"traded rows {rows_total}")
    print(f"symbols whose files hold only zero-trade rows in the test months (delisted tails): {len(zero)}")
    print("mismatches (symbol, raw traded rows, panel bars):", bad if bad else "none")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
