"""Two owner-approved extra checks, defined in backtest_variants.toml before they ran (28 Nov 2026).

- h2_dvol_control: Deribit DVOL (BTC implied-volatility index) as a seventh H2 control.
- h1_ls_crowding: a crowded-positioning term (top-trader long/short ratio z-score) in the H1 secondary model.

Not pre-registered: they leave the H1/H2 verdicts unchanged. Both reuse the built map features
(data/cache/h1_*.csv, h2_*.csv) and the refit and bootstrap code of evaluate.py unchanged.

No lookahead (tests/test_extra.py):
- DVOL at tau: ln close of the last hourly bar that ended at or before tau - 5m. Deribit rows are read as
  bar starts; if they were bar ends, the rule would only pick an older bar, so it is safe either way.
- z_ls at tau: the metrics snapshot stamped tau - 5m (the snapshot the map uses) and the 30 days of
  snapshots before it; nothing stamped later.

Terms: Deribit membership terms s2.10 allow market data for personal use only, so every DVOL-derived
number goes to out/extra_dvol_*_private.json and report/private/ (both gitignored). The long/short
ratios are Binance Vision data (CC BY-NC-SA 4.0, credit Binance Vision); those results may be public.
"""
from __future__ import annotations

import json
import math
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from .config import CACHE, OUT, RAW, REPORT, assumption_sets, load_config, load_prereg
from .evaluate import (H4, DAY, MIN_N_FOR_INTERVAL, block_bootstrap, fit_logit, fit_ols, git_state, h1_designs,
                       h2_designs, oos_predict, period_bounds, power_h1, predict_logit, quarter_starts, verdict)
from .load import BAR_MS, read_zip_csv

HOUR = 3_600_000
DVOL_DIR = RAW / "deribit_dvol"
DVOL_URL = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
DVOL_FROM = 1_614_556_800_000          # 2021-03-01; the index starts 2021-03-24
DVOL_MAX_AGE = 6 * HOUR                # the bar used must have ended at most 6 h before tau
MAX_PAGE_BYTES = 2 * 1024 * 1024       # a 1,000-row page is ~40 KB
LS_COL = "sum_toptrader_long_short_ratio"
LS_WINDOW = 8640                       # 30 days of 5-minute snapshots, ending at tau - 5m inclusive
LS_MIN = 6912                          # at least 80% of them present


# ------------------------------------------------------------------ DVOL: download and parse

def download_dvol(folder: Path = DVOL_DIR, end_ms: int | None = None, pause_s: float = 0.5) -> dict:
    """Page backwards 1,000 hourly rows at a time via `continuation` (public endpoint, no key)."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("page_*.json"):
        old.unlink()
    end = end_ms or int(time.time() * 1000)
    pages, rows = 0, 0
    while pages < 200:
        q = urllib.parse.urlencode({"currency": "BTC", "start_timestamp": DVOL_FROM, "end_timestamp": end,
                                    "resolution": "3600"})
        req = urllib.request.Request(f"{DVOL_URL}?{q}", headers={"User-Agent": "research-client/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(MAX_PAGE_BYTES + 1)
        if len(raw) > MAX_PAGE_BYTES:
            raise ValueError("DVOL page larger than expected")
        (folder / f"page_{pages:03d}.json").write_bytes(raw)
        res = json.loads(raw)["result"]
        data, cont = res.get("data") or [], res.get("continuation")
        pages += 1
        rows += len(data)
        print(f"page {pages}: {len(data)} rows, continuation {cont}", flush=True)
        if not data or cont is None or int(cont) >= end or int(cont) < DVOL_FROM:
            break
        end = int(cont)
        time.sleep(pause_s)
    note = {"source": DVOL_URL, "params": "currency=BTC, resolution=3600, paged by continuation",
            "downloaded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pages": pages, "rows": rows,
            "checksum": "none published by Deribit; parsed as untrusted JSON (lmap.extra.read_dvol)",
            "terms": "Deribit membership terms s2.10: personal use only. Do not share or publish."}
    (folder / "NOTE.json").write_text(json.dumps(note, indent=1))
    return note


def read_dvol(folder: Path = DVOL_DIR) -> tuple[pd.DataFrame, dict]:
    """Hourly rows [start_ms, open, high, low, close] from the saved pages. Untrusted: shape and range checked."""
    t, c, bad = [], [], 0
    for p in sorted(folder.glob("page_*.json")):
        raw = p.read_bytes()
        if len(raw) > MAX_PAGE_BYTES:
            raise ValueError(f"{p.name}: too large")
        data = json.loads(raw)["result"]["data"]
        if not isinstance(data, list):
            raise ValueError(f"{p.name}: data is not a list")
        for r in data:
            if not (isinstance(r, list) and len(r) == 5 and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                                                 for v in r)):
                bad += 1
                continue
            t.append(int(r[0]))
            c.append(float(r[4]))
    df = pd.DataFrame({"t": np.asarray(t, np.int64), "close": np.asarray(c, float)})
    n = len(df)
    ok = (df["t"] % HOUR == 0) & np.isfinite(df["close"]) & (df["close"] > 0) & (df["close"] < 1000)
    df = df[ok].drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    qa = {"rows": n, "malformed": bad, "off_grid_or_out_of_range": int((~ok).sum()), "unique_hours": len(df),
          "first_utc": str(pd.Timestamp(int(df["t"].iloc[0]), unit="ms")) if len(df) else None,
          "last_utc": str(pd.Timestamp(int(df["t"].iloc[-1]), unit="ms")) if len(df) else None,
          "missing_hours": int((df["t"].iloc[-1] - df["t"].iloc[0]) // HOUR + 1 - len(df)) if len(df) else None}
    return df, qa


def dvol_at(dv: pd.DataFrame, times, max_age_ms: int = DVOL_MAX_AGE) -> np.ndarray:
    """ln(close) of the last hourly bar with start + 1h <= tau - 5m, if it ended at most max_age before tau."""
    times = np.asarray(times, dtype=np.int64)
    t_end = dv["t"].to_numpy(np.int64) + HOUR
    c = dv["close"].to_numpy(float)
    j = np.searchsorted(t_end, times - BAR_MS, "right") - 1
    jj = np.maximum(j, 0)
    ok = (j >= 0) & (times - t_end[jj] <= max_age_ms) if len(t_end) else np.zeros(len(times), bool)
    return np.where(ok, np.log(c[jj]) if len(c) else np.nan, np.nan)


# ------------------------------------------------------------------ long/short ratio

def read_ls_ratio(folder: Path = RAW / "metrics", col: str = LS_COL) -> tuple[pd.Series, dict]:
    """The ratio column of the Vision metrics zips, by snapshot time (ms), deduplicated like load.read_metrics."""
    frames = []
    for p in sorted(folder.glob("*.zip")):
        d = read_zip_csv(p)
        t = pd.to_datetime(d["create_time"], format="%Y-%m-%d %H:%M:%S", utc=True)
        frames.append(pd.DataFrame({"t": t, "x": pd.to_numeric(d[col], errors="coerce")}))
    df = pd.concat(frames, ignore_index=True)
    n = len(df)
    ms_ = (df["t"] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)
    df = df.assign(ms=ms_)[(ms_ % BAR_MS == 0) & np.isfinite(df["x"]) & (df["x"] > 0)]
    g = df.groupby("ms")["x"]
    conflicting = int((g.nunique() > 1).sum())
    s = g.last().sort_index()
    return s, {"files": len(frames), "rows": n, "unique_snapshots": len(s), "conflicting_duplicates": conflicting,
               "column": col}


def ls_z_series(ratio: pd.Series, window: int = LS_WINDOW, min_n: int = LS_MIN) -> pd.Series:
    """z of ln(ratio) at each snapshot time, from that snapshot and the window - 1 before it (regular 5m grid)."""
    if not len(ratio):
        return pd.Series(dtype=float)
    lo, hi = int(ratio.index.min()), int(ratio.index.max())
    grid = np.arange(lo, hi + BAR_MS, BAR_MS, dtype=np.int64)
    x = np.log(ratio.reindex(grid))
    r = x.rolling(window, min_periods=min_n)
    z = (x - r.mean()) / r.std()            # ddof = 1
    return z.where(np.isfinite(z))


def ls_z_at(z: pd.Series, times) -> np.ndarray:
    """z_ls at tau: the value at the snapshot stamped tau - 5m (NaN if that snapshot is missing)."""
    return z.reindex(np.asarray(times, dtype=np.int64) - BAR_MS).to_numpy(float)


# ------------------------------------------------------------------ the two statistics

def eval_h2_dvol(h2: pd.DataFrame, ldvol: np.ndarray, pre: dict, period: str) -> dict:
    """MSE reduction of the map term on top of six controls + ln DVOL (same refits and bootstrap as H2)."""
    P = pre["h2"]
    lo, hi, first_q, fit_start = period_bounds(pre, period)
    keep = (h2["tau"] >= fit_start).to_numpy()
    d = h2[keep].reset_index(drop=True)
    v = np.asarray(ldvol, float)[keep]
    tau = d["tau"].to_numpy(np.int64)
    y = d["y_range24"].to_numpy(float)
    t_res = d["t_res"].to_numpy(float)
    base = h2_designs(d, "frac2")
    c7 = np.column_stack([base["controls"], v])
    X = {"controls6": base["controls"], "map6": base["map"], "controls7": c7,
         "map7": np.column_stack([c7, base["map"][:, -1]])}
    usable = np.isfinite(y) & np.isfinite(X["map7"]).all(1)
    pred, coefs = oos_predict(X, y, tau, t_res, usable, fit_start, quarter_starts(first_q, hi), hi,
                              fit_ols, lambda A, beta: A @ beta)
    in_p = (tau >= lo) & (tau < hi)
    ok = usable & in_p & np.all([np.isfinite(p) for p in pred.values()], axis=0)
    se = {k: (pred[k][ok] - y[ok]) ** 2 for k in X}
    n_slots = int((hi - lo) // DAY)
    slot = ((tau[ok] - lo) // DAY).astype(np.int64)

    def red(a: str, b: str) -> dict:
        pt, ci_lo, ci_hi = block_bootstrap(slot, n_slots, {"a": se[a], "b": se[b]}, lambda s: 1 - s["a"] / s["b"],
                                           P["bootstrap_block_days"], P["bootstrap_reps"])
        return {"point": pt, "lo": ci_lo, "hi": ci_hi, "verdict": verdict(ci_lo, ci_hi)}

    base_ok = np.isfinite(y) & np.isfinite(base["map"]).all(1) & in_p
    return {"n": int(ok.sum()), "first_day": str(pd.Timestamp(int(tau[ok][0]), unit="ms").date()) if ok.any() else None,
            "dropped_no_dvol": int((base_ok & ~np.isfinite(v)).sum()),
            "mse": {k: float(s.mean()) if len(s) else float("nan") for k, s in se.items()},
            "map_vs_controls_dvol": red("map7", "controls7"),                 # the statistic
            "context_map_vs_controls_same_days": red("map6", "controls6"),
            "context_dvol_vs_six_controls": red("controls7", "controls6"),
            "map_coef_by_quarter": [r["map7"][-1] for r in coefs], "dvol_coef_by_quarter": [r["controls7"][-1] for r in coefs],
            "coefficients": coefs}


def eval_h1_ls(h1: pd.DataFrame, z: np.ndarray, pre: dict, period: str) -> dict:
    """Brier skill of (map model + z_ls) over the map model, on the same samples (same refits as H1)."""
    P = pre["h1"]
    lo, hi, first_q, fit_start = period_bounds(pre, period)
    keep = (h1["tau"] >= fit_start).to_numpy()
    d = h1[keep].reset_index(drop=True)
    zl = np.asarray(z, float)[keep]
    tau = d["tau"].to_numpy(np.int64)
    mu, md = d["mass_up"].to_numpy(float), d["mass_down"].to_numpy(float)
    res = (d["outcome"].fillna("").to_numpy(object) == "resolved") & (mu != md)
    y = d["y_up_first"].to_numpy(float)
    t_res = d["t_res"].to_numpy(float)
    X0 = h1_designs(d)
    X = {"map": X0["map"], "map_ls": np.column_stack([X0["map"], zl])}
    usable = res & np.isfinite(X["map_ls"]).all(1)
    qs = quarter_starts(first_q, hi)
    pred, coefs = oos_predict(X, y, tau, t_res, usable, fit_start, qs, hi, fit_logit, predict_logit)
    in_p = (tau >= lo) & (tau < hi)
    ok = usable & in_p & np.isfinite(pred["map"]) & np.isfinite(pred["map_ls"])
    bm = (pred["map"][ok] - y[ok]) ** 2
    bl = (pred["map_ls"][ok] - y[ok]) ** 2
    n_slots = int((hi - lo) // H4)
    slot = ((tau[ok] - lo) // H4).astype(np.int64)
    block = P["bootstrap_block_days"] * 24 // P["sample_every_hours"]
    pt, ci_lo, ci_hi = block_bootstrap(slot, n_slots, {"bl": bl, "bm": bm}, lambda s: 1 - s["bl"] / s["bm"],
                                       block, P["bootstrap_reps"])
    # c3 sign: quarterly fits that predicted at least one scored sample
    c3 = [r["map_ls"][-1] for r in coefs if r["n_pred"] > 0]
    n_neg = sum(c < 0 for c in c3)
    sign_ok = bool(c3) and n_neg > len(c3) / 2
    n = int(ok.sum())
    larger_up = mu > md
    hit = np.where(larger_up, y, 1 - y)[ok]
    p0l = np.where(larger_up, d["p0_up"].to_numpy(float), 1 - d["p0_up"].to_numpy(float))[ok]
    pw = power_h1(n, float((hit - p0l).mean()) if n else float("nan"), float(p0l.mean()) if n else 0.5)
    v = verdict(ci_lo, ci_hi)
    return {"n": n, "dropped_no_z": int((res & in_p & np.isfinite(X0["map"]).all(1) & ~np.isfinite(zl)).sum()),
            "brier_map": float(bm.mean()) if n else float("nan"), "brier_map_ls": float(bl.mean()) if n else float("nan"),
            "skill_ls_vs_map": {"point": pt, "lo": ci_lo, "hi": ci_hi, "verdict": v},
            "c3_by_quarter": c3, "c3_negative": n_neg, "c3_fits": len(c3), "sign_as_expected": sign_ok,
            "inconclusive": n < MIN_N_FOR_INTERVAL, "power_h1_same_samples": pw,
            # An inconclusive set never counts as support: with one scored sample the bootstrap interval has zero
            # width and can sit above zero. Added by the double check of 28 Nov 2026, after the test scoring; the
            # report already read it this way, so no reported number changes (docs/lookahead-review-extra-2026-11-28.md).
            "supported": v == "beats baseline" and sign_ok and n >= MIN_N_FOR_INTERVAL,
            "mean_z": float(zl[ok].mean()) if n else float("nan"), "sd_z": float(zl[ok].std()) if n > 1 else float("nan"),
            "coefficients": coefs}


# ------------------------------------------------------------------ the run

def _log(event: str, note: str = "") -> None:
    with open(OUT / "test_runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event,
                             "scope": "extra: h2_dvol_control, h1_ls_crowding", **git_state(),
                             **({"note": note} if note else {})}) + "\n")


def run(period: str = "train") -> dict:
    cfg = load_config()
    pre = load_prereg()
    names = [s["name"] for s in assumption_sets(cfg)]
    OUT.mkdir(exist_ok=True)
    if period == "test":
        note = os.environ.get("LMAP_TEST_NOTE", "").strip()
        if not note:
            raise SystemExit("set LMAP_TEST_NOTE: every test scoring needs a note")
        _log("started", note)
    ratio, qa_ls = read_ls_ratio()
    z = ls_z_series(ratio)
    dv, qa_dv = read_dvol()
    if not len(dv):
        raise SystemExit("no DVOL data: run `lmap extra-download` first")
    ls, dvol = {}, {}
    for n in names:
        h1 = pd.read_csv(CACHE / f"h1_{n}.csv")
        h2 = pd.read_csv(CACHE / f"h2_{n}.csv")
        ls[n] = eval_h1_ls(h1, ls_z_at(z, h1["tau"]), pre, period)
        dvol[n] = eval_h2_dvol(h2, dvol_at(dv, h2["tau"]), pre, period)
        e, f = ls[n]["skill_ls_vs_map"], dvol[n]["map_vs_controls_dvol"]
        print(f"{period} {n:16s} L/S skill {e['point']:+.4f} [{e['lo']:+.4f}, {e['hi']:+.4f}] n={ls[n]['n']} "
              f"c3<0 {ls[n]['c3_negative']}/{ls[n]['c3_fits']}  | private DVOL: map MSE red {f['point']:+.4f} "
              f"[{f['lo']:+.4f}, {f['hi']:+.4f}] n={dvol[n]['n']}", flush=True)
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    g = git_state()
    pub = {"period": period, "created_utc": created, "git": g, "variant": "h1_ls_crowding", "ls_qa": qa_ls,
           "z_coverage": {"first_utc": str(pd.Timestamp(int(z.first_valid_index()), unit="ms")),
                          "values": int(z.notna().sum())},
           "sets": ls, "n_supported": sum(v["supported"] for v in ls.values()),
           "supported": all(v["supported"] for v in ls.values())}
    priv = {"PRIVATE": "Deribit-derived (membership terms s2.10, personal use only). Do not share.",
            "period": period, "created_utc": created, "git": g, "variant": "h2_dvol_control", "dvol_qa": qa_dv,
            "sets": dvol, "n_beats": sum(v["map_vs_controls_dvol"]["verdict"] == "beats baseline" for v in dvol.values()),
            "supported": all(v["map_vs_controls_dvol"]["verdict"] == "beats baseline" for v in dvol.values())}
    (OUT / f"extra_ls_{period}.json").write_text(json.dumps(pub, indent=1))
    (OUT / f"extra_dvol_{period}_private.json").write_text(json.dumps(priv, indent=1))
    write_private()
    if period == "test":
        _log("finished")
    return {"ls": pub, "dvol": priv}


def write_private() -> None:
    """report/private/extra_dvol.html from whatever DVOL results exist. Gitignored; never share."""
    pages = {}
    for period in ("train", "test"):
        p = OUT / f"extra_dvol_{period}_private.json"
        if p.exists():
            pages[period] = json.loads(p.read_text())
    if not pages:
        return

    def ci(r: dict) -> str:
        if not (np.isfinite(r["lo"]) and np.isfinite(r["hi"])):
            return f"{r['point'] * 100:+.2f}% (no interval)"
        return f"{r['point'] * 100:+.2f}% [{r['lo'] * 100:+.2f}%, {r['hi'] * 100:+.2f}%] {r['verdict']}"

    body = []
    for period, res in pages.items():
        qa = res["dvol_qa"]
        body.append(f"<h2>{period} period (scored {res['created_utc']}, commit {res['git']['commit']}"
                    f"{', uncommitted files' if res['git']['dirty'] else ''})</h2>"
                    f"<p>Sets where the map term beats six controls + ln DVOL: <b>{res['n_beats']} of {len(res['sets'])}</b>; "
                    f"supported (all six): <b>{'yes' if res['supported'] else 'no'}</b>.</p>"
                    "<table><tr><th>Set</th><th>Days</th><th>First day</th><th>Map term vs controls + DVOL (the test)</th>"
                    "<th>Context: map vs six controls, same days</th><th>Context: DVOL vs six controls</th>"
                    "<th>Map coef. (last fit)</th><th>DVOL coef. (last fit)</th></tr>")
        for s, v in res["sets"].items():
            body.append(f"<tr><td>{s}</td><td>{v['n']}</td><td>{v['first_day']}</td><td>{ci(v['map_vs_controls_dvol'])}</td>"
                        f"<td>{ci(v['context_map_vs_controls_same_days'])}</td><td>{ci(v['context_dvol_vs_six_controls'])}</td>"
                        f"<td>{v['map_coef_by_quarter'][-1]:+.4f}</td><td>{v['dvol_coef_by_quarter'][-1]:+.4f}</td></tr>")
        body.append(f"</table><p class=s>DVOL rows: {qa['rows']} ({qa['unique_hours']} unique hours, {qa['missing_hours']} "
                    f"missing, {qa['malformed']} malformed), {qa['first_utc']} to {qa['last_utc']}. Days dropped for "
                    f"no DVOL bar within 6 h, default set: {next(iter(res['sets'].values()))['dropped_no_dvol']}.</p>")
    html = ("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,"
            "initial-scale=1'><title>Private DVOL appendix</title><style>body{font:14px system-ui,sans-serif;"
            "margin:24px 16px;max-width:1100px;background:#fff;color:#111}table{border-collapse:collapse;display:block;"
            "overflow-x:auto}td,th{padding:4px 8px;border-bottom:1px solid #ddd;text-align:right}td:first-child,"
            "th:first-child{text-align:left}.w{background:#fff4d6;padding:8px 12px;border-radius:6px}.s{color:#555}"
            "@media (prefers-color-scheme: dark){body{background:#151515;color:#eee}.w{background:#4a3b10}"
            ".s{color:#aaa}td,th{border-color:#333}}</style></head><body>"
            "<p class=w><b>PRIVATE.</b> Derived from Deribit DVOL (public API). Deribit's membership terms s2.10 allow "
            "market data for personal use only. Do not publish or share this page.</p>"
            "<h1>Extra check h2_dvol_control: does the H2 map term survive an implied-volatility control?</h1>"
            "<p>Not pre-registered; defined in <code>backtest_variants.toml</code> (commit 3ba841b) before any DVOL "
            "download. Control at &tau;: ln close of the last hourly DVOL bar that ended at or before &tau; &minus; 5 min "
            "(at most 6 h old). OLS of the next-24h ln range, quarterly expanding refits on resolved days, 14-day block "
            "bootstrap, as in H2. DVOL starts 2021-03-24, so fits start there and the sample is shorter than H2's. "
            "The pre-registered H2 verdict is unchanged by this check.</p>" + "".join(body) + "</body></html>")
    d = REPORT / "private"
    d.mkdir(parents=True, exist_ok=True)
    (d / "extra_dvol.html").write_text(html, encoding="utf-8")
