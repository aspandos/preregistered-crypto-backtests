"""volbot3 runs (volbot3/preregistration.toml): the train read (2023-24) and the seen read (2025 - Oct 2026).

compute() is the whole pipeline on a loaded panel and a Source, so the synthetic tests run the same code:
  1. volbot's rows (lmap.volbot.features.build, unchanged) and the 10 inputs at every row (fitting uses all rows);
  2. the coverage rule on the read span, the same rows for all four versions;
  3. the base model (lmap.volbot.model.walk_forward) and the metrics model (31 inputs, same setting, segments and
     purge), D_hold's signal rule (lmap.volbot.book.signals, base costs);
  4. the four versions through the walk of lmap.volbot3.book, skips counted; cost sensitivities, the book-cost read,
     the factor reads, the skipped signals' trades and each version minus base;
  5. volbot's D_hold on all its rows of the span (reference, not counted).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
import tomllib
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import DATA, ROOT
from ..movers.data import HOUR_MS, local_symbol, ms
from ..volbot import book as VB
from ..volbot import features as Fe
from ..volbot import model as M
from . import book as Bk
from . import cache as Ca
from . import model as V3M
from . import score as Sc
from .inputs import (ALL_FEATURES, FACTOR, FACTORS_REPORTED, INPUTS, Source, book_at_rows, book_skip, coverage,
                     caused_no_book, fault_counts, metrics_inputs, with_inputs)

PREREG = ROOT / "volbot3" / "preregistration.toml"
LOAD_CHECK = ROOT / "volbot3" / "load_check.json"
RESULTS = ROOT / "volbot3" / "results_train.json"
SEEN = ROOT / "volbot3" / "results_seen.json"
REPORT = ROOT / "volbot3" / "report.md"
VOLBOT_RESULTS = ROOT / "volbot" / "results_train.json"
OUT = ROOT / "out"
RUNS = OUT / "volbot3_runs.jsonl"
SEEN_LOG = OUT / "volbot3_seen_runs.jsonl"
LISTING = DATA / "dataplan" / "listing.jsonl"
FIRST_SAMPLE = "2020-12-01"
TRAIN_LAST_DAY, SEEN_LAST_DAY = "2024-12-31", "2026-10-31"
# name -> (model, thin-book filter)
VERSIONS = {"base": ("base", False), "metrics": ("metrics", False), "book": ("base", True), "all": ("metrics", True)}
TRAIN_PERIODS = {"y2023": ("2023-01-01", "2023-12-31"), "y2024": ("2024-01-01", "2024-12-31"),
                 "pooled_2023_24": ("2023-01-01", "2024-12-31")}
SEEN_PERIODS = {"y2025": ("2025-01-01", "2025-12-31"), "y2026_jan_oct": ("2026-01-01", "2026-10-31"),
                "pooled_2025_26": ("2025-01-01", "2026-10-31")}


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
        f.write(json.dumps(row, default=float) + "\n")


def _print(s: str) -> None:
    print(s, flush=True)


def _Tof(t0: int, day: str) -> int:
    return int((ms(day) - t0) // HOUR_MS)


def _years(t0: int, T: np.ndarray) -> np.ndarray:
    return pd.to_datetime(t0 + np.asarray(T, np.int64) * HOUR_MS, unit="ms", utc=True).year.to_numpy()


def check_prereg(pr: dict) -> None:
    v = pr["volbot3"]
    assert list(v["versions"]) == list(VERSIONS), f"versions differ from the registration: {list(v['versions'])}"
    names = [s.split(" = ")[0].strip() for s in v["inputs"]["list"]]
    assert names == INPUTS, f"inputs differ from the registration: {names}"
    assert v["book"]["factor"] == FACTOR and v["costs"]["taker_fee"] == VB.BASE.fee
    assert v["scoring"]["versions"] == Sc.N_VERSIONS and abs(v["scoring"]["interval"] - Sc.INTERVAL) < 1e-12
    p = v["periods"]
    assert p["fit_only"][0] == FIRST_SAMPLE and p["train_read"] == ["2023-01-01", TRAIN_LAST_DAY]
    assert p["seen"] == ["2025-01-01", SEEN_LAST_DAY]
    assert V3M.CHOSEN in v["model"] and v["notional_usdt"] == Fe.NOTIONAL
    assert "a1" in pr.get("amendments", {}), "amendment a1 missing"
    a2 = pr.get("amendments", {}).get("a2", {}).get("frozen_side", "")
    assert "1e-6 x |notional at 2%| + 1 USDT" in a2 and (Ca.FROZEN_REL, Ca.FROZEN_ABS) == (1e-6, 1.0), \
        "amendment a2 (frozen bookDepth sides) missing or differs from the code"
    a3 = " ".join(pr.get("amendments", {}).get("a3", {}).get("stuck_side", "").split())
    assert "at least half of its non-frozen snapshots stuck" in a3 and "previous snapshot's 1% value" in a3, \
        "amendment a3 (stuck bookDepth sides) missing or differs from the code"
    vb = tomllib.loads((ROOT / "volbot" / "preregistration.toml").read_text(encoding="utf-8"))["volbot"]
    assert vb["model"]["grid"] == M.GRID and vb["model"]["fixed"] == M.FIXED and vb["model"]["purge_hours"] == M.PURGE_H
    chosen = json.loads(VOLBOT_RESULTS.read_text(encoding="utf-8"))["chosen"]
    assert chosen == V3M.CHOSEN, f"volbot chose {chosen}, the registration says {V3M.CHOSEN}"


def book_format() -> tuple[str, list]:
    """The bookDepth format from the load check: 'cumulative' or 'per_band' and the level list."""
    if not LOAD_CHECK.exists():
        raise SystemExit("volbot3/load_check.json is missing: run `python -I -X utf8 -m lmap.volbot3 load-check` first.")
    lc = json.loads(LOAD_CHECK.read_text(encoding="utf-8"))
    b = lc["datasets"]["book"]
    if not b.get("levels_ok"):
        raise SystemExit("The load check found no +-1% or +-2% bookDepth level: the book rule needs a dated "
                         "amendment before any signal is computed. Stopped.")
    if b.get("mode") not in Ca.MODES:
        raise SystemExit(f"The load check couldn't tell whether notional is cumulative or per band ({b.get('mode')}): "
                         "ask the owner for an amendment. Stopped.")
    return b["mode"], b["levels"]


def _sha(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a, np.int64).tobytes()).hexdigest()[:16]


def _in(t: pd.DataFrame, t0: int, per: tuple[str, str]) -> pd.DataFrame:
    a, b = _Tof(t0, per[0]), _Tof(t0, per[1]) + 24
    return t[(t["T"] >= a) & (t["T"] < b)] if len(t) else t


def correlations(t0: int, rows: Fe.Rows, zh: dict, covered: np.ndarray, years: tuple) -> dict:
    yr = _years(t0, rows.T)
    out = {}
    for m, z in zh.items():
        out[m] = {"all_rows": {str(y): M.correlation(z[yr == y], rows.z[yr == y])["corr"] for y in years},
                  "covered_rows": {str(y): M.correlation(z[(yr == y) & covered], rows.z[(yr == y) & covered])["corr"]
                                   for y in years}}
    return out


def compute(d, rows: Fe.Rows, src: Source, segments: list, first: int, span: tuple[int, int], periods: dict,
            years: tuple, label: str, log=_print, use_book: bool = True, cfg: dict | None = None,
            fixed: dict | None = None, out_dir=None, sensitivities: bool = True, keep: dict | None = None) -> dict:
    """keep (tests): filled with the trades per version, the predictions and the covered mask."""
    p = d.p
    t0, n, S = p.t0, p.n, p.symbols
    cfg = cfg or V3M.chosen_cfg()
    tt = time.time()
    X10 = metrics_inputs(rows, src, t0, n, S)
    rows31 = with_inputs(rows, X10)
    in_span = (rows.T >= span[0]) & (rows.T < span[1])
    covered = coverage(rows.T, rows.j, t0, S, src.files, use_book=use_book)
    sel = in_span & covered
    B = book_at_rows(rows, src, t0, n, S, mask=sel) if use_book else np.full((rows.T.size, 8), np.nan)
    # for counting the no-book skips of amendments a3 and a2 only (which D and U would be valid without the rule)
    B_nostuck = book_at_rows(rows, src, t0, n, S, mask=sel, rule="no_stuck") if use_book else B
    B_kept = book_at_rows(rows, src, t0, n, S, mask=sel, rule="kept") if use_book else B
    log(f"  inputs, coverage and book: {sel.sum():,} of {in_span.sum():,} span rows covered, {time.time() - tt:.0f} s")
    zb, fb = M.walk_forward(rows, cfg, segments, first, fixed)
    zm, fm = V3M.walk_forward(rows31, cfg, segments, first, ALL_FEATURES, fixed)
    zh = {"base": zb, "metrics": zm}
    log(f"  fitted base {[f['fit_rows'] for f in fb]} and metrics {[f['fit_rows'] for f in fm]} rows, "
        f"{time.time() - tt:.0f} s")
    yr = _years(t0, rows.T)
    res = {"label": label, "use_book": use_book, "rows": int(rows.T.size),
           "inputs_missing_share": {f: float(np.isnan(X10[in_span, i]).mean()) if in_span.any() else None
                                    for i, f in enumerate(INPUTS)},
           "inputs_missing_share_covered": {f: float(np.isnan(X10[sel, i]).mean()) if sel.any() else None
                                            for i, f in enumerate(INPUTS)},
           "corr": correlations(t0, rows, zh, covered, years),
           "fits": {"base": fb, "metrics": fm}, "versions": {}}
    rr = rows.select(sel)
    Bc, Bnc, Bkc = B[sel], B_nostuck[sel], B_kept[sel]
    keysha = _sha(rr.key())
    sig = {m: VB.signals(rr, zh[m][sel]) for m in zh}
    sig_all = {m: VB.signals(rows.select(in_span), zh[m][in_span]) for m in zh}
    res["coverage"] = {
        "span_rows": int(in_span.sum()), "covered_rows": int(sel.sum()), "key_sha": keysha,
        "rows_outside_by_year": {str(y): int((in_span & ~covered & (yr == y)).sum()) for y in years},
        "rows_covered_by_year": {str(y): int((sel & (yr == y)).sum()) for y in years},
        "signals_outside_by_year": {m: {str(y): int(((sig_all[m] != 0) & ~covered[in_span] & (yr[in_span] == y)).sum())
                                        for y in years} for m in zh},
        "book_valid_share_covered": float(np.isfinite(Bc).all(axis=1).mean()) if len(Bc) else None,
        "book_valid_share_covered_without_a3": float(np.isfinite(Bnc).all(axis=1).mean()) if len(Bnc) else None,
        "book_valid_share_covered_without_a2_a3": float(np.isfinite(Bkc).all(axis=1).mean()) if len(Bkc) else None,
    }
    if use_book:
        hm = Ca.HALF_MS
        res["book_faults"] = fault_counts(src, S, {k: (ms(a) + hm, ms(b) + 86_400_000 + hm)
                                                   for k, (a, b) in periods.items()})
    res["signals"] = {m: {"long": int((s > 0).sum()), "short": int((s < 0).sum())} for m, s in sig.items()}
    trades = {}
    for v, (m, filt) in VERSIONS.items():
        if filt and not use_book:
            res["versions"][v] = {"model": m, "filter": filt, "not_read": "amendment a1: the seen-period bookDepth "
                                  "doesn't cover every coin, so book and all aren't read on the seen period"}
            continue
        dsig = sig[m]
        skip = book_skip(dsig, Bc, FACTOR) if filt else None
        caused = ({"stuck": caused_no_book(dsig, Bc, Bnc), "frozen": caused_no_book(dsig, Bnc, Bkc)}
                  if filt else None)
        tr, counts, extra = Bk.run_book(p, rr, dsig, skip, would_be=filt, caused=caused)
        trades[v] = tr
        if out_dir is not None:
            tr.to_csv(out_dir / f"volbot3_{label}_trades_{v}.csv", index=False)
        st = {k: Sc.stats(_in(tr, t0, per), t0, per) for k, per in periods.items()}
        entry = {"model": m, "filter": filt, "coverage_rows": int(rr.T.size), "coverage_key_sha": keysha,
                 "counts": counts, **st}
        if sensitivities:
            sens = {}
            for sn, c in VB.SENSITIVITY.items():
                ts, _, _ = Bk.run_book(p, rr, dsig, skip, costs=c, timing=False)
                sens[sn] = {k: Sc.sub(_in(ts, t0, per)) for k, per in periods.items()}
            if use_book:
                slip, kept = Bk.book_cost_slip(rr, dsig, Bc)
                ts, _, _ = Bk.run_book(p, rr, dsig, skip, slip=slip, timing=False)
                sens["book_cost"] = {"movers_slip_kept_signals": kept,
                                     **{k: Sc.sub(_in(ts, t0, per)) for k, per in periods.items()}}
            entry["sensitivity"] = sens
        if filt:
            entry["skips"] = Sc.skip_shares(extra["checked"], t0)
            entry["would_be"] = {k: Sc.would_be(_in(extra["would_be"], t0, per)) for k, per in periods.items()}
            fr = {}
            for fname, f in FACTORS_REPORTED.items():
                tf, cf, _ = Bk.run_book(p, rr, dsig, book_skip(dsig, Bc, f), timing=False)
                fr[fname] = {"factor": f, "counts": cf, **{k: Sc.sub(_in(tf, t0, per)) for k, per in periods.items()}}
            entry["factors"] = fr
        res["versions"][v] = entry
        pk = list(periods)[-1]
        s_ = st[pk]
        log(f"  {v}: {s_.get('trades', 0):,} trades, net {s_.get('mean_net_bp', float('nan')):+.1f} bp, - twin "
            f"{s_.get('mean_net_minus_twin_bp', float('nan')):+.1f} bp ({pk}), {time.time() - tt:.0f} s")
    for v in ("metrics", "book", "all"):
        if v in trades:
            res["versions"][v]["minus_base"] = {k: Sc.minus_base(_in(trades[v], t0, per), _in(trades["base"], t0, per),
                                                                 t0, per) for k, per in periods.items()}
    if keep is not None:
        keep.update({"trades": trades, "zhat": zh, "covered": sel, "rows_covered": rr, "signals": sig,
                     "book": Bc})
    rs = rows.select(in_span)
    ref, refc = VB.run_book(p, rs, sig_all["base"], "D_hold")
    res["reference_dhold_all_rows"] = {"counts": refc, **{k: Sc.stats(_in(ref, t0, per), t0, per)
                                                          for k, per in periods.items()}}
    res["seconds_compute"] = round(time.time() - tt)
    return res


# ---------------------------------------------------------------------------------------------- real runs
def prepare(last_day: str, workers: int, log, use_book: bool = True):
    from ..volbot.data import load
    mode, levels = book_format()
    log(f"loading the panel to {last_day}")
    d = load(last_day)
    first = _Tof(d.p.t0, FIRST_SAMPLE)
    rows = Fe.build(d, T_min=first)
    log(f"  {len(d.p.symbols)} symbols, {rows.T.size:,} rows")
    locs = [local_symbol(s) for s in d.p.symbols]
    datasets = ("metrics", "premium") + (("book",) if use_book else ())
    cq = {}
    for ds in datasets:
        log(f"cache {ds} to {last_day}")
        cq[ds] = Ca.ensure(ds, last_day, locs, workers=workers, mode=mode, levels=levels, log=log)
        cq[ds]["bad_files"] = cq[ds]["bad_files"][:50] + ([f"... {len(cq[ds]['bad_files']) - 50} more"]
                                                           if len(cq[ds]["bad_files"]) > 50 else [])
    src = Source.from_cache(d.p.symbols, last_day, mode, levels, datasets=datasets)
    return d, rows, first, src, cq, {"mode": mode, "levels": levels}


def _run_info(event: str, rerun: str | None = None) -> dict:
    return {"utc": _now(), "event": event, "git_head": _git("rev-parse", "--short", "HEAD"),
            "dirty": bool(_git("status", "--porcelain", "src/lmap/volbot3", "src/lmap/volbot",
                               "volbot3/preregistration.toml")), "rerun_reason": rerun}


def train(ledger: bool, workers: int = 6, log=_print) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    check_prereg(pr)
    t_start = time.time()
    run = _run_info("train")
    d, rows, first, src, cq, fmt = prepare(TRAIN_LAST_DAY, workers, log)
    t0 = d.p.t0
    seg = [(_Tof(t0, f"{y}-01-01"), _Tof(t0, f"{y}-01-01"), _Tof(t0, f"{y + 1}-01-01")) for y in (2023, 2024)]
    OUT.mkdir(exist_ok=True)
    res = compute(d, rows, src, seg, first, (_Tof(t0, "2023-01-01"), _Tof(t0, "2025-01-01")), TRAIN_PERIODS,
                  (2023, 2024), "train", log, out_dir=OUT)
    for v in VERSIONS:
        x = res["versions"][v]
        x["gate"] = Sc.gate(x["y2023"], x["y2024"], x["pooled_2023_24"])
    run["seconds"] = round(time.time() - t_start)
    out = {"registered_in": _git("log", "-1", "--format=%h", "--", "volbot3/preregistration.toml"),
           "amendments_in": _git("log", "-1", "--format=%h", "-S", "[amendments.a1]", "--", "volbot3/preregistration.toml"),
           "run": run, "model": V3M.CHOSEN, "book_format": fmt, "cache": cq, "qa": {k: rows.qa[k] for k in
           ("rows", "moment_rows", "top20_rows", "both", "rows_with_target", "target_clipped")}, **res}
    RESULTS.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    _append(RUNS, {**run, "gate": {v: res["versions"][v]["gate"]["passed"] for v in VERSIONS}})
    if ledger:
        ledger_train(out)
    from .report import _ledger_line, write_report
    write_report()
    log(f"done in {run['seconds']} s; wrote {RESULTS} and {REPORT}. {_ledger_line()}")
    return 0


def book_partial(first_day: str, last_day: str, listing_path=None, raw_root=None) -> dict:
    """Amendment a1: whether every coin with Vision bookDepth files in the seen period has them on disk. Coins only
    (a missing day is the coverage rule's business, not a cut)."""
    from ..config import RAW
    from .files import listing
    listing_path = listing_path or LISTING
    if not listing_path.exists():
        raise SystemExit("data/dataplan/listing.jsonl is missing: can't tell whether amendment a1 applies.")
    listed = set()
    for line in listing_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["ds"] == "bookDepth" and any(first_day <= n[-14:-4] <= last_day for n in r["names"]):
            listed.add(local_symbol(r["vsym"]))
    disk = {s for s, fs in listing("book", last_day, raw_root or RAW).items() if any(f[0] >= first_day for f in fs)}
    missing = sorted(listed - disk)
    return {"coins_listed": len(listed), "coins_on_disk": len(disk & listed), "missing_coins": missing[:50],
            "partial": bool(missing)}


def seen(rerun: str | None, ledger: bool, workers: int = 6, log=_print) -> int:
    pr = tomllib.loads(PREREG.read_text(encoding="utf-8"))
    check_prereg(pr)
    if not RESULTS.exists():
        print("Refusing: the train run comes first.")
        return 2
    prior = [json.loads(x) for x in SEEN_LOG.read_text(encoding="utf-8").splitlines() if x.strip()] if SEEN_LOG.exists() else []
    if any(r.get("event") == "finished" for r in prior) and not rerun:
        print("Refusing: the seen-period read already ran (out/volbot3_seen_runs.jsonl). A rerun needs --rerun \"<reason>\".")
        return 2
    a1 = book_partial("2025-01-01", SEEN_LAST_DAY)
    use_book = not a1["partial"]
    t_start = time.time()
    run = {**_run_info("started", rerun), "amendment_a1_applied": not use_book}
    _append(SEEN_LOG, run)
    d, rows, first, src, cq, fmt = prepare(SEEN_LAST_DAY, workers, log, use_book=use_book)
    t0 = d.p.t0
    a25, a26 = _Tof(t0, "2025-01-01"), _Tof(t0, "2026-01-01")
    res = compute(d, rows, src, [(a25, a25, a26), (a26, a26, d.p.n)], first, (a25, d.p.n), SEEN_PERIODS,
                  (2025, 2026), "seen", log, use_book=use_book, out_dir=OUT)
    run["seconds"] = round(time.time() - t_start)
    out = {"label": "seen, not evidence", "amendment_a1": a1,
           "registered_in": _git("log", "-1", "--format=%h", "--", "volbot3/preregistration.toml"),
           "run": run, "model": V3M.CHOSEN, "book_format": fmt, "cache": cq, **res}
    SEEN.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    read = [v for v in VERSIONS if "not_read" not in res["versions"][v]]
    _append(SEEN_LOG, {"utc": _now(), "event": "finished", "git_head": run["git_head"], "seconds": run["seconds"],
                       "pooled": {v: {k: res["versions"][v]["pooled_2025_26"].get(k) for k in
                                      ("trades", "mean_net_bp", "mean_net_minus_twin_bp")} for v in read}})
    if ledger:
        ledger_seen(out)
    from .report import _ledger_line, write_report
    write_report()
    log(f"done in {run['seconds']} s; wrote {SEEN}. {_ledger_line()}")
    return 0


def ledger_train(res: dict) -> None:
    from .. import ledger as lg
    added = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entries = []
    for v in VERSIONS:
        x = res["versions"][v]
        g, p = x["gate"], x["pooled_2023_24"]
        entries.append({
            "id": f"volbot3/{v}/train-2023-2024", "study": "volbot3", "kind": "train-screen", "coin": "cross-section",
            "period": "2023-01-01..2024-12-31", "verdict": "gate passed" if g["passed"] else "gate missed",
            "trades": int(p.get("trades", 0)), "unit": "bp per trade", "net": p.get("mean_net_bp"),
            "twin": p.get("mean_twin_bp"), "net_minus_twin": p.get("mean_net_minus_twin_bp"), "tries": 1,
            "ref": "volbot3/results_train.json",
            "note": (f"D_hold on the v3 coverage, {VERSIONS[v][0]} model{', thin-book filter' if VERSIONS[v][1] else ''}; "
                     f"net 2023 {x['y2023'].get('mean_net_bp', float('nan')):+.1f}, 2024 "
                     f"{x['y2024'].get('mean_net_bp', float('nan')):+.1f} bp; train only, not evidence"),
            "added": added})
    lg.append(entries)


def ledger_seen(res: dict) -> None:
    from .. import ledger as lg
    note = "; ".join(f"{v}: {p.get('trades', 0)} trades, net {p.get('mean_net_bp', float('nan')):+.1f} bp, "
                     f"- twin {p.get('mean_net_minus_twin_bp', float('nan')):+.1f} bp"
                     for v, p in ((v, res["versions"][v].get("pooled_2025_26", {})) for v in VERSIONS)
                     if "not_read" not in res["versions"][v])
    lg.append([{"id": "volbot3/seen-2025-2026", "study": "volbot3", "kind": "train-screen", "coin": "cross-section",
                "period": "2025-01-01..2026-10-31", "tries": 0, "verdict": "seen, not evidence",
                "unit": "bp per trade", "ref": "volbot3/results_seen.json",
                "note": "the registered seen-period read of the 4 versions; tries 0, it can't pass anything; " + note,
                "added": datetime.now(timezone.utc).strftime("%Y-%m-%d")}])
