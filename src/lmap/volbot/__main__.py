"""volbot commands (volbot/preregistration.toml).

  train [--ledger]   load 2020-11 .. 2024-12, build rows, fit the 4 settings walk-forward (2022, 2023, 2024),
                     choose on 2024, run both versions over 2022-24, apply the gate, write volbot/results_train.json,
                     volbot/report.md and out/volbot_train_trades_<version>.csv; --ledger appends the train
                     screen to research/ledger.toml.
  checks             after train, on train data only: lookahead by truncation on the real panel and where the 2024
                     correlation comes from (volbot/checks_train.json); rebuilds the report.
  seen [--ledger]    [volbot.seen]: 2025-01 .. 2026-10 once, through the yearly refits, only after a gate pass;
                     "seen, not evidence"; volbot/results_seen.json, logged in out/volbot_seen_runs.jsonl.
  report             rebuild volbot/report.md from the results files.
The seen-period read is a separate step, written after the train run ([volbot.seen]). Amendment 1 made the forward
run an unscored demo; its code is not part of this copy.

Run: .venv\\Scripts\\python.exe -I -X utf8 -m lmap.volbot train   (at BelowNormal; about 15-30 minutes)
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
import pandas as pd

from ..config import ROOT
from ..movers.data import HOUR_MS, ms
from . import book as B
from . import features as Fe
from . import model as M
from . import score as Sc
from .data import load

PREREG = ROOT / "volbot" / "preregistration.toml"
RESULTS = ROOT / "volbot" / "results_train.json"
REPORT = ROOT / "volbot" / "report.md"
OUT = ROOT / "out"
RUNS = OUT / "volbot_runs.jsonl"
TRAIN_LAST_DAY = "2024-12-31"
SEEN = ROOT / "volbot" / "results_seen.json"
SEEN_LOG = OUT / "volbot_seen_runs.jsonl"
SEEN_LAST_DAY = "2026-10-31"
YEARS = (2022, 2023, 2024)


def _git(*a) -> str:
    try:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(row: dict) -> None:
    OUT.mkdir(exist_ok=True)
    with open(RUNS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _check_prereg(pr: dict) -> None:
    v = pr["volbot"]
    assert v["model"]["grid"] == M.GRID and v["model"]["fixed"] == M.FIXED, "GRID/FIXED differ from the registration"
    assert v["model"]["purge_hours"] == M.PURGE_H and len(v["features"]["list"]) == len(Fe.FEATURES)
    u = v["universe"]
    assert (u["min_bars_30d"], u["min_v7_usdt"], u["top_volatile"]) == (Fe.MIN_BARS_30D, Fe.MIN_V7, Fe.TOP_N)
    assert (u["moment_vol_ratio"], u["moment_volume_ratio"]) == (Fe.MOMENT_VOL, Fe.MOMENT_VOLUME)
    e = v["versions"]["E_bracket"]
    assert (e["take_profit_btc"], e["stop_btc"]) == (B.TP_BTC, B.SL_BTC)
    assert v["costs"]["taker_fee"] == B.BASE.fee and v["scoring"]["interval"] == Sc.INTERVAL


def _T(d, day: str) -> int:
    return int((ms(day) - d.p.t0) // HOUR_MS)


def _qa(d, rows: Fe.Rows) -> dict:
    yr = pd.to_datetime(d.p.t0 + rows.T.astype(np.int64) * HOUR_MS, unit="ms", utc=True).year
    day = (d.p.t0 // HOUR_MS + rows.T) // 24
    top_coins = pd.Series(rows.j[rows.top20]).groupby(day[rows.top20]).nunique()
    return {**rows.qa, "rows_by_year": {str(y): int(c) for y, c in pd.Series(yr).value_counts().sort_index().items()},
            "moment_only_rows_by_year": {str(y): int(c) for y, c in pd.Series(yr[rows.moment & ~rows.top20]).value_counts().sort_index().items()},
            "distinct_top20_coins": int(np.unique(rows.j[rows.top20]).size),
            "distinct_moment_coins": int(np.unique(rows.j[rows.moment]).size),
            "top20_coins_per_day": {"min": int(top_coins.min()), "median": float(top_coins.median()), "max": int(top_coins.max())}
            if len(top_coins) else None, "panel": d.p.qa}


def train(ledger: bool) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    _check_prereg(pr)
    t0 = time.time()
    run = {"utc": _now(), "event": "train", "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "src/lmap/volbot", "volbot/preregistration.toml"))}
    print("loading the panel to", TRAIN_LAST_DAY, flush=True)
    d = load(TRAIN_LAST_DAY)
    print(f"  {len(d.p.symbols)} symbols, {d.p.n} hours, {time.time() - t0:.0f} s", flush=True)
    first = _T(d, pr["volbot"]["model"]["first_sample"])
    rows = Fe.build(d, T_min=first)
    print(f"  {rows.T.size} rows, {time.time() - t0:.0f} s", flush=True)
    seg = [(_T(d, f"{y}-01-01"), _T(d, f"{y}-01-01"), _T(d, f"{y + 1}-01-01")) for y in YEARS]
    val = (rows.T >= _T(d, "2024-01-01"))
    wf = (rows.T >= _T(d, "2022-01-01")) & ~val
    corrs, corr_wf, fits, zhats = {}, {}, {}, {}
    for cfg in M.GRID:
        name = M.cfg_name(cfg)
        zhat, info = M.walk_forward(rows, cfg, seg, first)
        zhats[name] = zhat
        corrs[name] = M.correlation(zhat[val], rows.z[val])["corr"]
        corr_wf[name] = M.correlation(zhat[wf], rows.z[wf])["corr"]
        fits[name] = info
        print(f"  {name}: 2024 corr {corrs[name]:+.4f}, 2022-23 corr {corr_wf[name]:+.4f}, {time.time() - t0:.0f} s",
              flush=True)
    chosen = M.choose(corrs)
    zhat = zhats[chosen]
    span = rows.T >= _T(d, "2022-01-01")
    rr = rows.select(span)
    sig = B.signals(rr, zhat[span])
    periods = {"walk_forward_2022_23": ("2022-01-01", "2023-12-31"), "validation_2024": ("2024-01-01", "2024-12-31"),
               "pooled_2022_24": ("2022-01-01", "2024-12-31")}
    res = {"registered_in": _git("log", "-1", "--format=%h", "--", "volbot/preregistration.toml"), "run": run,
           "chosen": chosen, "corr_2024": corrs, "corr_2022_23": corr_wf, "fits": fits, "qa": _qa(d, rows),
           "signals": {"rows_2022_24": int(rr.T.size), "long": int((sig > 0).sum()), "short": int((sig < 0).sum())},
           "versions": {}}
    OUT.mkdir(exist_ok=True)
    for v in B.VERSIONS:
        t, counts = B.run_book(d.p, rr, sig, v)
        t.to_csv(OUT / f"volbot_train_trades_{v}.csv", index=False)
        st = {}
        for k, per in periods.items():
            a, b = _T(d, per[0]), _T(d, per[1]) + 24
            st[k] = Sc.stats(t[(t["T"] >= a) & (t["T"] < b)], d.p.t0, per)
        g = Sc.gate(st["validation_2024"], st["pooled_2022_24"])
        sens = {}
        for name, c in B.SENSITIVITY.items():
            ts, _ = B.run_book(d.p, rr, sig, v, costs=c, timing=False)
            va = ts[ts["T"] >= _T(d, "2024-01-01")]
            sens[name] = {"pooled_2022_24": Sc._sub(ts), "validation_2024": Sc._sub(va)}
        res["versions"][v] = {"counts": counts, **st, "gate": g, "sensitivity": sens}
        print(f"  {v}: {len(t)} trades, pooled net {st['pooled_2022_24'].get('mean_net_bp', float('nan')):+.1f} bp, "
              f"gate {'passed' if g['passed'] else 'missed'}, {time.time() - t0:.0f} s", flush=True)
    run["seconds"] = round(time.time() - t0)
    res["run"] = run
    RESULTS.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    _log({**run, "chosen": chosen, "gate": {v: res["versions"][v]["gate"]["passed"] for v in B.VERSIONS}})
    if ledger:
        _ledger(res)
    from .report import write_report
    write_report(res)
    print(f"done in {run['seconds']} s; wrote {RESULTS} and {REPORT}")
    return 0


def _log_seen(row: dict) -> None:
    OUT.mkdir(exist_ok=True)
    with open(SEEN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def seen(rerun: str | None, ledger: bool) -> int:
    """[volbot.seen]: 2025-01-01 .. 2026-10-31 through the yearly refits, once, only after a gate pass. Seen, not
    evidence: it can't pass anything."""
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    _check_prereg(pr)
    tr = json.loads(RESULTS.read_text(encoding="utf-8"))
    passed = [v for v in B.VERSIONS if tr["versions"][v]["gate"]["passed"]]
    if not passed:
        print("Refusing: no version passed the gate, so [volbot.seen] doesn't run.")
        return 2
    prior = [json.loads(x) for x in SEEN_LOG.read_text(encoding="utf-8").splitlines() if x.strip()] if SEEN_LOG.exists() else []
    if any(r.get("event") == "finished" for r in prior) and not rerun:
        print("Refusing: the seen-period read already ran (out/volbot_seen_runs.jsonl). A rerun needs --rerun \"<reason>\".")
        return 2
    t0 = time.time()
    run = {"utc": _now(), "event": "started", "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": bool(_git("status", "--porcelain", "src/lmap/volbot", "volbot/preregistration.toml")),
           "rerun_reason": rerun, "gate_passed": passed}
    _log_seen(run)
    print("loading the panel to", SEEN_LAST_DAY, flush=True)
    d = load(SEEN_LAST_DAY)
    first = _T(d, pr["volbot"]["model"]["first_sample"])
    rows = Fe.build(d, T_min=first)
    print(f"  {len(d.p.symbols)} symbols, {rows.T.size} rows, {time.time() - t0:.0f} s", flush=True)
    cfg = next(c for c in M.GRID if M.cfg_name(c) == tr["chosen"])
    a25, a26 = _T(d, "2025-01-01"), _T(d, "2026-01-01")
    zhat, fits = M.walk_forward(rows, cfg, [(a25, a25, a26), (a26, a26, d.p.n)], first)
    span = rows.T >= a25
    y25, y26 = span & (rows.T < a26), rows.T >= a26
    corr = {"2025": M.correlation(zhat[y25], rows.z[y25]), "2026_jan_oct": M.correlation(zhat[y26], rows.z[y26]),
            "pooled": M.correlation(zhat[span], rows.z[span])}
    print(f"  {tr['chosen']}: corr 2025 {corr['2025']['corr']:+.4f}, 2026 {corr['2026_jan_oct']['corr']:+.4f}, "
          f"{time.time() - t0:.0f} s", flush=True)
    rr = rows.select(span)
    sig = B.signals(rr, zhat[span])
    periods = {"seen_2025": ("2025-01-01", "2025-12-31"), "seen_2026_jan_oct": ("2026-01-01", "2026-10-31"),
               "pooled_2025_26": ("2025-01-01", "2026-10-31")}
    res = {"label": "seen, not evidence", "registered_in": tr["registered_in"], "chosen": tr["chosen"],
           "run": run, "corr": corr, "fits": fits,
           "rows": {"seen_rows": int(rr.T.size), "moment_rows": int(rr.moment.sum()), "top20_rows": int(rr.top20.sum())},
           "signals": {"long": int((sig > 0).sum()), "short": int((sig < 0).sum())}, "versions": {}}
    for v in B.VERSIONS:
        t, counts = B.run_book(d.p, rr, sig, v)
        t.to_csv(OUT / f"volbot_seen_trades_{v}.csv", index=False)
        st = {}
        for k, per in periods.items():
            a, b = _T(d, per[0]), _T(d, per[1]) + 24
            st[k] = Sc.stats(t[(t["T"] >= a) & (t["T"] < b)], d.p.t0, per)
        sens = {}
        for name, c in B.SENSITIVITY.items():
            ts, _ = B.run_book(d.p, rr, sig, v, costs=c, timing=False)
            sens[name] = {"pooled_2025_26": Sc._sub(ts)}
        res["versions"][v] = {"counts": counts, **st, "sensitivity": sens}
        p_ = st["pooled_2025_26"]
        print(f"  {v}: {p_.get('trades', 0)} trades, net {p_.get('mean_net_bp', float('nan')):+.1f} bp, "
              f"net - twin {p_.get('mean_net_minus_twin_bp', float('nan')):+.1f} bp, {time.time() - t0:.0f} s", flush=True)
    res["run"]["seconds"] = round(time.time() - t0)
    SEEN.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    _log_seen({"utc": _now(), "event": "finished", "git_head": run["git_head"], "seconds": res["run"]["seconds"],
               "pooled": {v: {k: res["versions"][v]["pooled_2025_26"].get(k) for k in
                              ("trades", "mean_net_bp", "mean_net_minus_twin_bp")} for v in B.VERSIONS}})
    if ledger:
        from .. import ledger as lg
        pooled = {v: res["versions"][v]["pooled_2025_26"] for v in B.VERSIONS}
        lg.append([{"id": "volbot/seen-2025-2026", "study": "volbot", "kind": "train-screen", "coin": "cross-section",
                    "period": "2025-01-01..2026-10-31", "tries": 0,
                    "verdict": "seen, not evidence", "unit": "bp per trade", "ref": "volbot/results_seen.json",
                    "note": "the registered seen-period read; tries 0 because it screens the same 2 versions as "
                            "volbot/train-2022-2024 and can't pass anything; " +
                            "; ".join(f"{v}: {p.get('trades', 0)} trades, net {p.get('mean_net_bp', float('nan')):+.1f} bp, "
                                      f"net - twin {p.get('mean_net_minus_twin_bp', float('nan')):+.1f} bp" for v, p in pooled.items()),
                    "added": datetime.now(timezone.utc).strftime("%Y-%m-%d")}])
    from .report import write_report
    write_report(tr)
    print(f"done in {res['run']['seconds']} s; wrote {SEEN}")
    return 0


def _ledger(res: dict) -> None:
    from .. import ledger as lg
    passed = [v for v in B.VERSIONS if res["versions"][v]["gate"]["passed"]]
    pooled = {v: res["versions"][v]["pooled_2022_24"] for v in B.VERSIONS}
    note = "; ".join(f"{v}: {p.get('trades', 0)} trades, net {p.get('mean_net_bp', float('nan')):+.1f} bp, "
                     f"net - twin {p.get('mean_net_minus_twin_bp', float('nan')):+.1f} bp (2022-24)" for v, p in pooled.items())
    lg.append([{"id": "volbot/train-2022-2024", "study": "volbot", "kind": "train-screen", "coin": "cross-section",
                "period": "2022-01-01..2024-12-31", "tries": len(M.GRID) * len(B.VERSIONS),
                "verdict": ("gate passed: " + ", ".join(passed)) if passed else "gate missed by both versions",
                "unit": "bp per trade", "ref": "volbot/results_train.json",
                "note": f"4 GBT settings x 2 exits, {res['chosen']} chosen on 2024 correlation; " + note,
                "added": datetime.now(timezone.utc).strftime("%Y-%m-%d")}])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lmap.volbot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--ledger", action="store_true")
    sub.add_parser("report")
    sub.add_parser("checks")
    s = sub.add_parser("seen")
    s.add_argument("--ledger", action="store_true")
    s.add_argument("--rerun", default=None, help="the reason for a second seen-period read")
    a = ap.parse_args(argv)
    if a.cmd == "train":
        return train(a.ledger)
    if a.cmd == "seen":
        return seen(a.rerun, a.ledger)
    if a.cmd == "checks":
        from .checks import run
        res = json.loads(RESULTS.read_text(encoding="utf-8"))
        cfg = next(c for c in M.GRID if M.cfg_name(c) == res["chosen"])
        print(json.dumps(run(cfg)["truncation"]))
        from .report import write_report
        write_report(res)
        return 0
    if a.cmd == "report":
        from .report import write_report
        write_report(json.loads(RESULTS.read_text(encoding="utf-8")))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
