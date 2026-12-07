"""volbot3 cache: one small file per coin and month, reduced from that month's verified zips ([volbot3.data],
[volbot3.inputs] lags, [volbot3.book] window). The slow part is bookDepth (about 500,000 daily zips of about 2,900
snapshots x 10 levels, 12 once +-0.2% appears), so this runs once per coin-month in parallel processes at BelowNormal, and again only when the
month's source files change (names and sizes are stored with the cache).

What is kept, so a run never needs the zips again:
- metrics: the snapshots stamped at minute 55 of an hour (exactly on the 5-minute grid), the only stamps any input
  reads: a value "at T" is the snapshot stamped T - 5 min, and every lag (65 min, 24 h 5 min) is also at minute 55.
  Duplicated stamps keep the last file's row (files in date order; conflicting values counted).
- premium: the 1h bars on the hour grid (open time, close).
- bookDepth: per half-hour point t (t on the :00/:30 grid), for each of ask 1%, ask 2%, bid 1%, bid 2%, the median
  and count over the snapshots stamped in [t - 30 min, t - 1 min] (the window of [volbot3.book]). Only snapshots inside
  their file's UTC day are used (others counted), so each window comes from exactly one daily file. "ask p" is the
  notional at +p (cumulative files) or the sum of the levels in (0, +p] (per-band files); bids the same on the
  negative side. Which one, and the level list, come from the load check (volbot3/load_check.json).
  Amendment a2: a side of a snapshot whose 1% and 2% values agree within 1e-6 x |2% value| + 1 USDT is frozen (a fault
  in the Vision files, lmap.liquidity.past.frozen's test) and its two values are left out before the median, tested per
  snapshot. The counts with the frozen sides kept ("cnt_kept") are stored too, only to count the no-book skips a2
  causes; no value is ever read from a frozen side.
  Amendment a3: per point and side, the count of stuck snapshots ("stuck", asks then bids): not frozen, with the 1%
  value equal to the previous snapshot's in the same file. A side with stuck >= half of its non-frozen count is
  unmeasured at that point (applied when read, lmap.volbot3.inputs.book_levels).

A cache file holds no value from a zip dated after the month it belongs to, and a run reads only months up to its last
day (lmap.volbot3.inputs.Source), so the run-date rule of files.py carries over.
"""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import CACHE, RAW
from ..movers.data import DAY_MS, HOUR_MS, ms
from .files import DATASETS, FOLDER, READERS, LookaheadError, listing

CACHE_DIR = CACHE / "volbot3"
# per dataset; book 2: amendment a2 (frozen sides left out, cnt_kept stored); book 3: amendment a3 (stuck counts)
VERSION = {"metrics": 2, "premium": 2, "book": 3}
MIN_MS, HALF_MS, GRID5_MS = 60_000, 1_800_000, 300_000
METRIC_LAG_MS = 5 * MIN_MS
VALUES = ("ask1", "ask2", "bid1", "bid2")
SIDES = (("ask1", 1, 1.0), ("ask2", 1, 2.0), ("bid1", -1, 1.0), ("bid2", -1, 2.0))
PCT_TOL = 1e-6
MODES = ("cumulative", "per_band")
FROZEN_REL, FROZEN_ABS = 1e-6, 1.0                  # amendment a2: |v1 - v2| <= 1e-6 x |v2| + 1 USDT


# ---------------------------------------------------------------------------------------------- reducers
def reduce_metrics(frames: list[pd.DataFrame]) -> tuple[dict, dict]:
    """frames in file-date order -> the minute-55 snapshots (t, oiv, tt, al)."""
    cols = ("oiv", "tt", "al")
    if not frames:
        return {"t": np.zeros(0, np.int64), **{c: np.zeros(0) for c in cols}}, {"rows": 0}
    df = pd.concat(frames, ignore_index=True)
    t = df["t"].to_numpy(np.int64)
    on = t % GRID5_MS == 0
    k55 = on & (t % HOUR_MS == HOUR_MS - METRIC_LAG_MS)
    sub = df[k55]
    g = sub.groupby("t")
    conflicting = int((g[list(cols)].nunique() > 1).any(axis=1).sum()) if len(sub) else 0
    sub = sub.drop_duplicates("t", keep="last").sort_values("t")
    qa = {"rows": int(len(df)), "off_grid": int((~on).sum()), "on_grid": int(on.sum()), "kept_minute55": int(len(sub)),
          "conflicting_duplicates": conflicting}
    return {"t": sub["t"].to_numpy(np.int64), **{c: sub[c].to_numpy(float) for c in cols}}, qa


def reduce_premium(frames: list[pd.DataFrame]) -> tuple[dict, dict]:
    if not frames:
        return {"t": np.zeros(0, np.int64), "close": np.zeros(0)}, {"rows": 0}
    df = pd.concat(frames, ignore_index=True)
    on = df["t"].to_numpy(np.int64) % HOUR_MS == 0
    sub = df[on].drop_duplicates("t", keep="last").sort_values("t")
    return ({"t": sub["t"].to_numpy(np.int64), "close": sub["close"].to_numpy(float)},
            {"rows": int(len(df)), "off_grid": int((~on).sum()), "kept": int(len(sub))})


def snapshot_values(df: pd.DataFrame, mode: str, levels: list[float]) -> pd.DataFrame:
    """One row per snapshot stamp t, columns ask1 ask2 bid1 bid2 (NaN where the snapshot lacks what is needed)."""
    assert mode in MODES, mode
    pct = df["pct"].to_numpy(float)
    out = {}
    for name, sign, p in SIDES:
        if mode == "cumulative":
            sel = np.abs(pct - sign * p) < PCT_TOL
            s = df.loc[sel].drop_duplicates("t", keep="last").set_index("t")["notional"]
        else:
            req = [lv for lv in levels if 0 < sign * lv <= p + PCT_TOL]
            sel = (sign * pct > 0) & (sign * pct <= p + PCT_TOL)
            g = df.loc[sel].drop_duplicates(["t", "pct"], keep="last").groupby("t")["notional"]
            s = g.sum(min_count=1).where(g.count() == len(req))
        out[name] = s
    frame = pd.DataFrame(out, columns=list(VALUES)).sort_index()
    return frame.where(frame >= 0)


def frozen_sides(v: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Amendment a2, per snapshot: (asks frozen, bids frozen), where a side's 1% and 2% values agree within
    1e-6 x |2% value| + 1 USDT (lmap.liquidity.past.frozen's test). A side missing either value isn't frozen."""
    def eq(a: str, b: str) -> np.ndarray:
        x, y = v[a].to_numpy(float), v[b].to_numpy(float)
        with np.errstate(invalid="ignore"):
            return np.abs(x - y) <= FROZEN_REL * np.abs(y) + FROZEN_ABS
    return eq("ask1", "ask2"), eq("bid1", "bid2")


def drop_frozen(v: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """The snapshot values with each frozen side's two values set to NaN (amendment a2), and the two masks."""
    fa, fb = frozen_sides(v)
    out = v.copy()
    out.loc[fa, ["ask1", "ask2"]] = np.nan
    out.loc[fb, ["bid1", "bid2"]] = np.nan
    return out, fa, fb


def stuck_sides(raw: pd.DataFrame, fa: np.ndarray, fb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Amendment a3, per snapshot (raw values in time order, one daily file): (asks stuck, bids stuck), where the side
    isn't frozen and its 1% value equals the previous snapshot's exactly. The file's first snapshot isn't stuck."""
    out = []
    for col, fz in (("ask1", fa), ("bid1", fb)):
        x = raw[col].to_numpy(float)
        out.append(np.r_[False, x[1:] == x[:-1]] & np.isfinite(x) & ~fz)
    return out[0], out[1]


def reduce_book_file(df: pd.DataFrame, day0: int, mode: str, levels: list[float]) -> tuple[dict, dict]:
    """One daily file -> its half-hour points: t, med (k, 4) and cnt (k, 4) with frozen sides left out (amendment
    a2), cnt_kept (k, 4), the counts had the frozen sides been kept (only for counting a2's no-book skips), and stuck
    (k, 2), the stuck snapshots per side, asks then bids (amendment a3)."""
    t = df["t"].to_numpy(np.int64)
    in_day = (t >= day0) & (t < day0 + DAY_MS)
    raw = snapshot_values(df[in_day], mode, levels)
    v, fa, fb = drop_frozen(raw)
    sa, sb = stuck_sides(raw, fa, fb)
    ts = v.index.to_numpy(np.int64)
    inside = ts % HALF_MS <= HALF_MS - MIN_MS
    b = (ts // HALF_MS + 1) * HALF_MS
    g = v[inside].groupby(b[inside])
    med, cnt = g.median(), g.count()
    cnt_kept = raw[inside].groupby(b[inside]).count().reindex(cnt.index)
    stuck = (pd.DataFrame({"ask": sa, "bid": sb}, index=v.index)[inside].groupby(b[inside]).sum()
             .reindex(cnt.index).fillna(0))
    qa = {"rows": int(len(df)), "outside_day": int((~in_day).sum()), "snapshots": int(len(v)),
          "in_last_minute": int((~inside).sum()), "frozen_ask": int(fa.sum()), "frozen_bid": int(fb.sum()),
          "stuck_ask": int(sa.sum()), "stuck_bid": int(sb.sum())}
    return {"t": med.index.to_numpy(np.int64), "med": med.to_numpy(float), "cnt": cnt.to_numpy(np.int32),
            "cnt_kept": cnt_kept.to_numpy(np.int32), "stuck": stuck.to_numpy(np.int32).reshape(-1, 2)}, qa


BOOK_ARRAYS = ("med", "cnt", "cnt_kept", "stuck")


def reduce_book(parts: list[dict]) -> dict:
    if not parts:
        return {"t": np.zeros(0, np.int64), "med": np.zeros((0, 4)), "cnt": np.zeros((0, 4), np.int32),
                "cnt_kept": np.zeros((0, 4), np.int32), "stuck": np.zeros((0, 2), np.int32)}
    t = np.concatenate([p["t"] for p in parts])
    order = np.argsort(t, kind="stable")
    return {"t": t[order], **{k: np.concatenate([p[k] for p in parts])[order] for k in BOOK_ARRAYS}}


# ---------------------------------------------------------------------------------------------- cache files
def path_for(cache_root: Path, ds: str, local: str, month: str) -> Path:
    return cache_root / ds / local / f"{month}.npz"


def want_meta(ds: str, files: list, mode: str | None, levels: list | None) -> dict:
    m = {"version": VERSION[ds], "ds": ds, "sources": [f"{n}:{s}" for _, n, s in files]}
    if ds == "book":
        m["mode"], m["levels"] = mode, [float(x) for x in (levels or [])]
    return m


def read_cache(path: Path) -> tuple[dict, dict]:
    with np.load(path, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files if k != "meta"}
        meta = json.loads(str(z["meta"]))
    return arrays, meta


def is_fresh(path: Path, want: dict) -> bool:
    if not path.exists():
        return False
    try:
        _, meta = read_cache(path)
    except Exception:
        return False
    return all(meta.get(k) == v for k, v in want.items())


def _save(path: Path, arrays: dict, meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".tmp.npz")
    np.savez(tmp, meta=np.array(json.dumps(meta)), **arrays)
    os.replace(tmp, path)


def months_of(files: list) -> dict[str, list]:
    out = defaultdict(list)
    for f in files:
        out[f[0][:7]].append(f)
    return dict(sorted(out.items()))


def build_coin(ds: str, local: str, files: list, last_day: str, mode: str | None = None,
               levels: list | None = None, raw_root: Path = RAW, cache_root: Path = CACHE_DIR) -> dict:
    """Write every stale month cache of one coin. Unreadable zips are skipped and listed (a LookaheadError isn't)."""
    qa = {"ds": ds, "local": local, "months": 0, "built": 0, "fresh": 0, "files_read": 0, "bad_files": []}
    for month, fs in months_of(files).items():
        qa["months"] += 1
        want = want_meta(ds, fs, mode, levels)
        path = path_for(cache_root, ds, local, month)
        if is_fresh(path, want):
            qa["fresh"] += 1
            continue
        frames, parts, fq = [], [], defaultdict(int)
        for date, name, _ in fs:
            try:
                df, q = READERS[ds](raw_root / FOLDER[ds] / name, last_day)
            except LookaheadError:
                raise
            except Exception as e:                  # an untrusted file that doesn't parse: skipped and listed
                qa["bad_files"].append(f"{name}: {type(e).__name__}")
                continue
            qa["files_read"] += 1
            for k, v in q.items():
                fq[k] += int(v)
            if ds == "book":
                part, bq = reduce_book_file(df, ms(date), mode, levels)
                parts.append(part)
                for k, v in bq.items():
                    fq["book_" + k] += int(v)
            else:
                frames.append(df)
        if ds == "metrics":
            arrays, rq = reduce_metrics(frames)
        elif ds == "premium":
            arrays, rq = reduce_premium(frames)
        else:
            arrays, rq = reduce_book(parts), {}
        _save(path, arrays, {**want, "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "qa": {**fq, **rq}, "bad_files": [b for b in qa["bad_files"]]})
        qa["built"] += 1
    return qa


def _worker_init() -> None:
    from ..movers.__main__ import below_normal
    below_normal()


def _task(args: tuple) -> dict:
    return build_coin(*args)


def ensure(ds: str, last_day: str, locals_: list[str] | None = None, workers: int = 6, mode: str | None = None,
           levels: list | None = None, raw_root: Path = RAW, cache_root: Path = CACHE_DIR, log=print) -> dict:
    """Build every stale coin-month cache of a dataset from the verified zips dated up to last_day."""
    assert ds in DATASETS
    if ds == "book" and mode not in MODES:
        raise ValueError("the book cache needs the load check's mode (cumulative or per_band)")
    idx = listing(ds, last_day, raw_root)
    keys = sorted(idx) if locals_ is None else [k for k in locals_ if k in idx]
    tasks = [(ds, k, idx[k], last_day, mode, levels, raw_root, cache_root) for k in keys]
    t0, done, files = time.time(), 0, 0
    total = {"ds": ds, "coins": len(tasks), "files_listed": sum(len(idx[k]) for k in keys), "months": 0, "built": 0,
             "fresh": 0, "files_read": 0, "bad_files": []}

    def add(q: dict) -> None:
        nonlocal done, files
        done += 1
        files += q["files_read"]
        for k in ("months", "built", "fresh", "files_read"):
            total[k] += q[k]
        total["bad_files"] += q["bad_files"]
        if done % 20 == 0 or done == len(tasks):
            el = time.time() - t0
            eta = el / done * (len(tasks) - done)
            log(f"  {ds}: {done}/{len(tasks)} coins, {files:,} files read, {el / 60:.1f} min, about "
                f"{eta / 60:.0f} min left")

    if workers <= 1:
        for a in tasks:
            add(_task(a))
    else:
        with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
            for fut in as_completed([ex.submit(_task, a) for a in tasks]):
                add(fut.result())
    total["seconds"] = round(time.time() - t0)
    return total


def load_coin(ds: str, local: str, files: list, mode: str | None = None, levels: list | None = None,
              cache_root: Path = CACHE_DIR) -> dict:
    """The coin's month caches (for the given verified files, all dated up to the run's last day), concatenated in
    time order. Refuses a stale or missing month: run `lmap.volbot3 cache` first."""
    parts = []
    for month, fs in months_of(files).items():
        path = path_for(cache_root, ds, local, month)
        want = want_meta(ds, fs, mode, levels)
        if not is_fresh(path, want):
            raise RuntimeError(f"volbot3 cache missing or stale: {path} (run the cache step)")
        parts.append(read_cache(path)[0])
    if not parts:
        return {}
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
