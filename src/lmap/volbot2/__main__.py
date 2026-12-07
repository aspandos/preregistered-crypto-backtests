"""volbot2 commands (volbot2/preregistration.toml).

  train [--ledger]   load 2020-11 .. 2024-12, build volbot's rows, fit the chosen setting (d3_t300) on the 4 h, 12 h
                     and 24 h targets walk-forward (cutoffs 2022, 2023, 2024), run the 6 versions and the D_hold
                     taker reference over 2022-24, apply the gate, write volbot2/results_train.json,
                     volbot2/report.md and out/volbot2_train_attempts_<version>.csv; --ledger appends one train-screen
                     entry per version to research/ledger.toml.
  seen [--ledger] [--rerun REASON]
                     [volbot2.seen]: 2025-01 .. 2026-10 once, all 6 versions, through the yearly refits (2025, 2026);
                     "seen, not evidence"; volbot2/results_seen.json, logged in out/volbot2_seen_runs.jsonl.
  report             rebuild volbot2/report.md from the results files.

Run at BelowNormal: .venv\\Scripts\\python.exe -I -X utf8 -m lmap.volbot2 train --ledger
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import tomllib
from datetime import datetime, timezone

import numpy as np

from ..config import ROOT
from ..movers.data import HOUR_MS, ms
from ..volbot import book as VB
from ..volbot import features as Fe
from ..volbot import model as M
from ..volbot.data import load
from . import book as Bk
from . import score as Sc
from . import signals as S

PREREG = ROOT / "volbot2" / "preregistration.toml"
VOLBOT_RESULTS = ROOT / "volbot" / "results_train.json"
RESULTS = ROOT / "volbot2" / "results_train.json"
SEEN = ROOT / "volbot2" / "results_seen.json"
REPORT = ROOT / "volbot2" / "report.md"
OUT = ROOT / "out"
RUNS = OUT / "volbot2_runs.jsonl"
SEEN_LOG = OUT / "volbot2_seen_runs.jsonl"
TRAIN_LAST_DAY, SEEN_LAST_DAY = "2024-12-31", "2026-10-31"
CHOSEN = "d3_t300"
HORIZONS = (4, 12, 24)
# name -> (signal, execution, hold hours)
VERSIONS = {
    "mkt_taker": ("mkt", "taker", 4),
    "mkt_maker": ("mkt", "maker", 4),
    "xs_strong": ("strong", "taker", 4),
    "xs_maker": ("dhold", "maker", 4),
    "xs_hold12": ("h12", "taker", 12),
    "xs_hold24": ("h24", "taker", 24),
}
REFERENCE = {"D_hold_taker": ("dhold", "taker", 4)}     # volbot's D_hold recomputed: the maker versions' comparison
LABELS = {"mkt_taker": "mkt_taker (BTC+ETH, taker, 4 h)", "mkt_maker": "mkt_maker (BTC+ETH, maker entry, 4 h)",
          "xs_strong": "xs_strong (|m| >= 2x cost, 4 h)", "xs_maker": "xs_maker (D_hold's entries, maker entry)",
          "xs_hold12": "xs_hold12 (12 h model and hold)", "xs_hold24": "xs_hold24 (24 h model and hold)",
          "D_hold_taker": "D_hold (volbot, taker; reference)"}


def _git(*a) -> str:
    try:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _append(path, row: dict) -> None:
    OUT.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _check_prereg(pr: dict) -> None:
    v = pr["volbot2"]
    names = list(v["versions"])
    assert names == list(VERSIONS), f"versions differ from the registration: {names}"
    assert v["versions"]["mkt_taker"]["coins"] == list(S.MKT_COINS) and v["versions"]["mkt_taker"]["min_rows"] == S.MKT_MIN_ROWS
    assert v["versions"]["xs_strong"]["strong_multiple"] == S.STRONG_MULTIPLE
    assert (v["versions"]["xs_hold12"]["hold_hours"], v["versions"]["xs_hold24"]["hold_hours"]) == S.HOLDS
    assert v["maker"]["maker_fee"] == Bk.MAKER_FEE == v["costs"]["maker_fee"] and v["maker"]["window_minutes"] == 60
    assert v["costs"]["taker_fee"] == Bk.BASE.fee == VB.BASE.fee
    assert v["scoring"]["versions"] == Sc.N_VERSIONS and abs(v["scoring"]["interval"] - Sc.INTERVAL) < 1e-12
    vb = tomllib.loads((ROOT / "volbot" / "preregistration.toml").read_text(encoding="utf-8"))["volbot"]
    assert vb["model"]["grid"] == M.GRID and vb["model"]["fixed"] == M.FIXED and vb["model"]["purge_hours"] == M.PURGE_H
    chosen = json.loads(VOLBOT_RESULTS.read_text(encoding="utf-8"))["chosen"]
    assert chosen == CHOSEN, f"volbot chose {chosen}, the registration says {CHOSEN}"


def _T(d, day: str) -> int:
    return int((ms(day) - d.p.t0) // HOUR_MS)


def _cfg() -> dict:
    return next(c for c in M.GRID if M.cfg_name(c) == CHOSEN)


def fit_all(d, rows: Fe.Rows, segments: list, first: int, log) -> tuple[dict, dict, dict]:
    """z_hat per horizon from the yearly walk-forward of the chosen setting; the targets per horizon; fit info."""
    zh, targets, fits = {}, {}, {}
    for H in HORIZONS:
        rH = rows if H == 4 else S.horizon_rows(d, rows, H)
        zh[H], fits[H] = M.walk_forward(rH, _cfg(), segments, first)
        targets[H] = rH.z
        log(f"  fitted {H} h: {[f['fit_rows'] for f in fits[H]]} rows")
    return zh, targets, fits


def correlations(d, rows: Fe.Rows, zh: dict, targets: dict, years: tuple) -> dict:
    yr = ((d.p.t0 // HOUR_MS + rows.T) * HOUR_MS).astype("datetime64[ms]").astype("datetime64[Y]").astype(int) + 1970
    out = {}
    for H in HORIZONS:
        out[str(H)] = {str(y): M.correlation(zh[H][yr == y], targets[H][yr == y])["corr"] for y in years}
    return out


def evaluate(d, rows: Fe.Rows, zh: dict, T_from: int, periods: dict, prefix: str, log, sens_period: str) -> dict:
    """Every version and the reference over the rows with T >= T_from; stats per period, sensitivities pooled."""
    span = rows.T >= T_from
    rr = rows.select(span)
    cand_xs = S.xs_cand(rr)
    sigs = {"strong": S.strong_signals(rr, zh[4][span]), "dhold": VB.signals(rr, zh[4][span]),
            "h12": S.horizon_signals(rr, zh[12][span], 12), "h24": S.horizon_signals(rr, zh[24][span], 24)}
    cand_m, sig_m, info_m = S.market(d, rows, zh[4], T_from, d.p.n)
    res = {"rows": int(rr.T.size), "market": info_m,
           "signals": {k: {"long": int((s > 0).sum()), "short": int((s < 0).sum())} for k, s in sigs.items()},
           "versions": {}}
    res["signals"]["mkt"] = {"long": info_m["long"], "short": info_m["short"]}
    t0 = time.time()
    for name, (sk, exe, hold) in {**VERSIONS, **REFERENCE}.items():
        cand, sig = (cand_m, sig_m) if sk == "mkt" else (cand_xs, sigs[sk])
        att, counts = Bk.run_book(d.p, cand, sig, exe, hold)
        att.to_csv(OUT / f"volbot2_{prefix}_attempts_{name}.csv", index=False)
        st = {}
        for k, per in periods.items():
            a, b = _T(d, per[0]), _T(d, per[1]) + 24
            st[k] = Sc.stats(att[(att["T"] >= a) & (att["T"] < b)], d.p.t0, per)
        entry = {"signal": sk, "execution": exe, "hold_h": hold, "counts": counts, **st}
        if name in VERSIONS:
            sens = {}
            for sn, c in Bk.SENSITIVITY.items():
                ts, _ = Bk.run_book(d.p, cand, sig, exe, hold, costs=c, timing=False)
                sens[sn] = {sens_period: Sc.sub(ts)}
            entry["sensitivity"] = sens
        res["versions"][name] = entry
        p_ = st[sens_period]
        log(f"  {name}: {p_.get('trades', 0)} trades of {p_.get('attempts', 0)} attempts, net "
            f"{p_.get('mean_net_bp', float('nan')):+.1f} bp, - twin {p_.get('mean_minus_twin_bp', float('nan')):+.1f} bp, "
            f"{time.time() - t0:.0f} s")
    return res


def _log_print(s: str) -> None:
    print(s, flush=True)


def _qa(rows: Fe.Rows, d) -> dict:
    return {k: rows.qa[k] for k in ("rows", "moment_rows", "top20_rows", "both", "rows_with_target", "target_clipped")} | {
        "panel_symbols": len(d.p.symbols), "panel_hours": int(d.p.n)}


def train(ledger: bool) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    _check_prereg(pr)
    t0 = time.time()
    run = {"utc": _now(), "event": "train", "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "src/lmap/volbot2", "src/lmap/volbot", "volbot2/preregistration.toml"))}
    _log_print(f"loading the panel to {TRAIN_LAST_DAY}")
    d = load(TRAIN_LAST_DAY)
    first = _T(d, "2020-12-01")
    rows = Fe.build(d, T_min=first)
    _log_print(f"  {len(d.p.symbols)} symbols, {rows.T.size} rows, {time.time() - t0:.0f} s")
    seg = [(_T(d, f"{y}-01-01"), _T(d, f"{y}-01-01"), _T(d, f"{y + 1}-01-01")) for y in (2022, 2023, 2024)]
    zh, targets, fits = fit_all(d, rows, seg, first, _log_print)
    corr = correlations(d, rows, zh, targets, (2022, 2023, 2024))
    _log_print(f"  correlations {json.dumps(corr)}, {time.time() - t0:.0f} s")
    periods = {"y2022_23": ("2022-01-01", "2023-12-31"), "y2024": ("2024-01-01", "2024-12-31"),
               "pooled_2022_24": ("2022-01-01", "2024-12-31")}
    ev = evaluate(d, rows, zh, _T(d, "2022-01-01"), periods, "train", _log_print, "pooled_2022_24")
    for name in VERSIONS:
        v = ev["versions"][name]
        v["gate"] = Sc.gate(v["y2022_23"], v["y2024"], v["pooled_2022_24"])
    run["seconds"] = round(time.time() - t0)
    res = {"registered_in": _git("log", "-1", "--format=%h", "--", "volbot2/preregistration.toml"), "run": run,
           "model": CHOSEN, "corr": corr, "fits": {str(H): f for H, f in fits.items()}, "qa": _qa(rows, d), **ev}
    RESULTS.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    _append(RUNS, {**run, "gate": {v: ev["versions"][v]["gate"]["passed"] for v in VERSIONS}})
    if ledger:
        _ledger_train(res)
    from .report import write_report
    write_report()
    _log_print(f"done in {run['seconds']} s; wrote {RESULTS} and {REPORT}")
    return 0


def seen(rerun: str | None, ledger: bool) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    _check_prereg(pr)
    if not RESULTS.exists():
        print("Refusing: the train run comes first.")
        return 2
    prior = [json.loads(x) for x in SEEN_LOG.read_text(encoding="utf-8").splitlines() if x.strip()] if SEEN_LOG.exists() else []
    if any(r.get("event") == "finished" for r in prior) and not rerun:
        print("Refusing: the seen-period read already ran (out/volbot2_seen_runs.jsonl). A rerun needs --rerun \"<reason>\".")
        return 2
    t0 = time.time()
    run = {"utc": _now(), "event": "started", "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "src/lmap/volbot2", "src/lmap/volbot", "volbot2/preregistration.toml")),
           "rerun_reason": rerun}
    _append(SEEN_LOG, run)
    _log_print(f"loading the panel to {SEEN_LAST_DAY}")
    d = load(SEEN_LAST_DAY)
    first = _T(d, "2020-12-01")
    rows = Fe.build(d, T_min=first)
    _log_print(f"  {len(d.p.symbols)} symbols, {rows.T.size} rows, {time.time() - t0:.0f} s")
    a25, a26 = _T(d, "2025-01-01"), _T(d, "2026-01-01")
    zh, targets, fits = fit_all(d, rows, [(a25, a25, a26), (a26, a26, d.p.n)], first, _log_print)
    corr = correlations(d, rows, zh, targets, (2025, 2026))
    periods = {"y2025": ("2025-01-01", "2025-12-31"), "y2026_jan_oct": ("2026-01-01", "2026-10-31"),
               "pooled_2025_26": ("2025-01-01", "2026-10-31")}
    ev = evaluate(d, rows, zh, a25, periods, "seen", _log_print, "pooled_2025_26")
    run["seconds"] = round(time.time() - t0)
    res = {"label": "seen, not evidence", "registered_in": _git("log", "-1", "--format=%h", "--", "volbot2/preregistration.toml"),
           "run": run, "model": CHOSEN, "corr": corr, "fits": {str(H): f for H, f in fits.items()}, **ev}
    SEEN.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    _append(SEEN_LOG, {"utc": _now(), "event": "finished", "git_head": run["git_head"], "seconds": run["seconds"],
                       "pooled": {v: {k: ev["versions"][v]["pooled_2025_26"].get(k) for k in
                                      ("trades", "mean_net_bp", "mean_minus_twin_bp")} for v in VERSIONS}})
    if ledger:
        from .. import ledger as lg
        note = "; ".join(f"{v}: {p.get('trades', 0)} trades, net {p.get('mean_net_bp', float('nan')):+.1f} bp, "
                         f"- twin {p.get('mean_minus_twin_bp', float('nan')):+.1f} bp"
                         for v, p in ((v, ev["versions"][v]["pooled_2025_26"]) for v in VERSIONS))
        lg.append([{"id": "volbot2/seen-2025-2026", "study": "volbot2", "kind": "train-screen", "coin": "cross-section and BTC+ETH",
                    "period": "2025-01-01..2026-10-31", "tries": 0, "verdict": "seen, not evidence",
                    "unit": "bp per trade", "ref": "volbot2/results_seen.json",
                    "note": "the registered seen-period read of the 6 train-screen versions; tries 0, it can't pass anything; " + note,
                    "added": datetime.now(timezone.utc).strftime("%Y-%m-%d")}])
    from .report import write_report
    write_report()
    _log_print(f"done in {run['seconds']} s; wrote {SEEN}")
    return 0


def _ledger_train(res: dict) -> None:
    from .. import ledger as lg
    added = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entries = []
    for v in VERSIONS:
        x = res["versions"][v]
        g, p = x["gate"], x["pooled_2022_24"]
        entries.append({"id": f"volbot2/{v}/train-2022-2024", "study": "volbot2", "kind": "train-screen",
                        "coin": "BTCUSDT+ETHUSDT" if v.startswith("mkt") else "cross-section",
                        "period": "2022-01-01..2024-12-31", "tries": 1,
                        "verdict": "gate passed" if g["passed"] else "gate missed", "unit": "bp per trade",
                        "ref": "volbot2/results_train.json",
                        "note": (f"{p.get('trades', 0)} trades of {p.get('attempts', 0)} attempts; net "
                                 f"{p.get('mean_net_bp', float('nan')):+.1f} bp (2022-23 "
                                 f"{x['y2022_23'].get('mean_net_bp', float('nan')):+.1f}, 2024 "
                                 f"{x['y2024'].get('mean_net_bp', float('nan')):+.1f}), version - twin "
                                 f"{p.get('mean_minus_twin_bp', float('nan')):+.1f} bp per attempt (2022-24); train only, not evidence"),
                        "added": added})
    lg.append(entries)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lmap.volbot2")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--ledger", action="store_true")
    s = sub.add_parser("seen")
    s.add_argument("--ledger", action="store_true")
    s.add_argument("--rerun", default=None)
    sub.add_parser("report")
    a = ap.parse_args(argv)
    from ..movers.__main__ import below_normal
    print("priority BelowNormal:", below_normal(), flush=True)
    if a.cmd == "train":
        return train(a.ledger)
    if a.cmd == "seen":
        return seen(a.rerun, a.ledger)
    from .report import write_report
    write_report()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
