"""Pump study commands (BelowNormal priority).

    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.pumps anatomy     # phase 1, train 2020-11 .. 2024 -> pumps/anatomy.json
    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.pumps train [--ledger]   # phase 2 walk-forward 2022-24 -> results_train.json
    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.pumps seen [--ledger] [--rerun "reason"]   # 2025 - Oct 2026, once
    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.pumps dumps       # dump anatomy, train -> pumps/dumps.json
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

import numpy as np

from ..config import ROOT
from ..movers.data import load

TRAIN_LAST = "2024-12-31"
OUT = ROOT / "pumps"


def _git(*a) -> str:
    try:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def panel_train(log=print):
    """The movers panel through 31 Dec 2024 (no later bar or settlement)."""
    t = time.time()
    p = load(TRAIN_LAST)
    log(f"panel loaded: {p.n} hours x {len(p.symbols)} symbols in {time.time() - t:.0f} s")
    return p


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        v = float(x)
        return None if np.isnan(v) else ("inf" if np.isinf(v) else v)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def anatomy() -> int:
    from . import anatomy as A
    from .features import build

    t = time.time()
    p = panel_train()
    last_bar = p.qa.get("last_bar_ms")
    assert last_bar is None or last_bar < 1735689600000, "the panel holds a bar after 2024-12-31"
    F = build(p)
    print(f"features built in {time.time() - t:.0f} s", flush=True)
    res = A.run(p, F, log=lambda s: print(f"{s} ({time.time() - t:.0f} s)", flush=True))
    res["run"] = _run_info(t)
    (OUT / "anatomy.json").write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    print("wrote pumps/anatomy.json", flush=True)
    return 0


def _run_info(t: float) -> dict:
    return {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "commit": _git("rev-parse", "--short", "HEAD"),
            "code_dirty": bool(_git("status", "--porcelain", "--", "src/lmap/pumps", "pumps/preregistration.toml",
                                    "pumps/anatomy_plan.toml")),
            "seconds": round(time.time() - t)}


def _check_prereg(files=("pumps/preregistration.toml",)) -> None:
    for fn in files:
        if not _git("log", "--format=%H", "--", fn):
            raise SystemExit(f"{fn} is not committed")
    if _git("status", "--porcelain", "--", "src/lmap/pumps", *files):
        raise SystemExit("uncommitted changes in src/lmap/pumps or the pre-registration: commit first")


def _ledger_train(res: dict) -> None:
    from datetime import datetime, timezone

    from .. import ledger as lg
    from .book import COUNTED

    ents = []
    for v in COUNTED:
        r = res["versions"][v.name]
        g = r["gate"]
        failed = [k.split("_")[0] for k, ok in g.items() if k != "passed" and not ok]
        b, tw = r["basic"], r["net_minus_twin_coin"]
        yrs = ", ".join(f"{y} {d['net_bp']:+.1f}" for y, d in r["per_year"].items())
        ents.append({"id": f"pumps/{v.name}/train-2022-2024", "study": "pumps", "kind": "train-screen",
                     "coin": "cross-section", "period": "2022-01-01..2024-12-31",
                     "verdict": "gate passed" if g["passed"] else "gate missed (" + ", ".join(failed) + ")",
                     "unit": "bp per trade", "tries": 1, "net": b["net_bp"], "twin": b["twin_coin_bp"],
                     "net_minus_twin": tw["mean_bp"], "trades": b["trades"], "ref": "pumps/results_train.json",
                     "note": f"walk-forward GBT pump picks, top 10 a day at 00:00 UTC, long; net by year {yrs}; twin = 20 random coins the same day; train only, inputs chosen on train, not evidence",
                     "added": datetime.now(timezone.utc).strftime("%Y-%m-%d")})
    lg.append(ents)


def _ledger_seen(res: dict) -> None:
    from datetime import datetime, timezone

    from .. import ledger as lg
    from .book import COUNTED

    note = "; ".join(f"{v.name}: {res['versions'][v.name]['basic']['trades']} trades, net "
                     f"{res['versions'][v.name]['basic']['net_bp']:+.1f} bp, net - coin twin "
                     f"{res['versions'][v.name]['net_minus_twin_coin']['mean_bp']:+.1f} bp" for v in COUNTED)
    lg.append([{"id": "pumps/seen-2025-2026", "study": "pumps", "kind": "train-screen", "coin": "cross-section",
                "period": "2025-01-01..2026-10-31", "verdict": "seen, not evidence", "unit": "bp per trade", "tries": 0,
                "ref": "pumps/results_seen.json",
                "note": "the registered seen-period read; tries 0 because it screens the same 4 versions and can't pass anything; " + note,
                "added": datetime.now(timezone.utc).strftime("%Y-%m-%d")}])


def train(ledger: bool) -> int:
    from . import run as R
    from .features import build

    _check_prereg()
    t = time.time()
    p = panel_train()
    assert p.qa["grid"][1] == TRAIN_LAST
    F = build(p)
    print(f"features built in {time.time() - t:.0f} s", flush=True)
    res = R.run(p, F, [2022, 2023, 2024], ("2022-01-01", "2024-12-31"), (2022, 2023, 2024),
                log=lambda s: print(f"{s} ({time.time() - t:.0f} s)", flush=True))
    res["run"] = _run_info(t)
    (OUT / "results_train.json").write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    print("wrote pumps/results_train.json", flush=True)
    if ledger:
        _ledger_train(res)
        print("ledger: 4 entries appended", flush=True)
    return 0


SEEN_LOG = ROOT / "out" / "pumps_seen_runs.jsonl"
SEEN_LAST = "2026-10-31"


def seen(ledger: bool, rerun: str | None) -> int:
    from . import run as R
    from .features import build

    _check_prereg()
    if SEEN_LOG.exists() and SEEN_LOG.read_text(encoding="utf-8").strip() and not rerun:
        raise SystemExit("the seen read already ran (out/pumps_seen_runs.jsonl); a rerun needs --rerun \"reason\"")
    t = time.time()
    row = {"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "commit": _git("rev-parse", "HEAD"),
           "rerun_reason": rerun}
    p = load(SEEN_LAST)
    last_bar = p.qa.get("last_bar_ms")
    assert last_bar is None or last_bar < 1793491200000, "the panel holds a bar after 2026-10-31"
    print(f"panel loaded: {p.n} hours x {len(p.symbols)} symbols in {time.time() - t:.0f} s", flush=True)
    F = build(p)
    print(f"features built in {time.time() - t:.0f} s", flush=True)
    res = R.run(p, F, [2025, 2026], ("2025-01-01", SEEN_LAST), None,
                log=lambda s: print(f"{s} ({time.time() - t:.0f} s)", flush=True))
    res["run"] = _run_info(t)
    res["label"] = "seen, not evidence"
    (OUT / "results_seen.json").write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    row["end_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    SEEN_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(SEEN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    print("wrote pumps/results_seen.json", flush=True)
    if ledger:
        _ledger_seen(res)
        print("ledger: 1 entry appended", flush=True)
    return 0


def dumps() -> int:
    from . import dumps as D
    from .features import build

    _check_prereg()
    t = time.time()
    p = panel_train()
    assert p.qa["grid"][1] == TRAIN_LAST
    F = build(p)
    print(f"features built in {time.time() - t:.0f} s", flush=True)
    res = D.run(p, F, log=lambda s: print(f"{s} ({time.time() - t:.0f} s)", flush=True))
    res["run"] = _run_info(t)
    (OUT / "dumps.json").write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    print("wrote pumps/dumps.json", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    from ..live_common import lower_priority

    lower_priority()
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else ""
    if cmd == "anatomy":
        return anatomy()
    if cmd == "train":
        return train("--ledger" in argv)
    if cmd == "seen":
        rr = argv[argv.index("--rerun") + 1] if "--rerun" in argv else None
        return seen("--ledger" in argv, rr)
    if cmd == "dumps":
        return dumps()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
