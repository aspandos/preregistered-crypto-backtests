"""riskbrake files ([riskbrake.data]): the verified Vision zips of BTCUSDT and ETHUSDT, read in memory onto regular
time grids, plus the bookDepth cost tables.

- 1m perp klines (b5), 5-minute metrics (b2), premium-index, mark and index 1h klines (b1), spot 1h klines (b6).
- A month is read from its monthly zip if one is verified (.zip.ok) in any of the dataset's folders, else from the
  verified daily zips of that month; the first folder that has a file wins, so nothing is counted twice.
- A run opens no file dated after its last day (a monthly file of the last day's month is allowed and its later rows
  are dropped), and keeps no row stamped after the last day's 23:59:59.
- Raw files are untrusted: run with `python -I -X utf8`; zips are read in memory by lmap.load.read_zip_csv (one CSV
  member, size-capped, never extracted); unparsable stamps and values are dropped and counted, never evaluated.
- Depth: the cost model's tables data/derived/bookdepth/<coin>/<YYYY-MM>.npz (lmap.costs.book, read-only). d1(P) is
  the geometric mean of the +1% and -1% medians over the sides lmap.costs.book.side_ok calls measured.

Nothing here computes a reading, rank, level or return.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import DATA, RAW
from ..load import KLINE_COLS, _ms, read_zip_csv

SYMBOLS = ("BTCUSDT", "ETHUSDT")
MIN_MS, M5_MS, HALF_MS, HOUR_MS, DAY_MS = 60_000, 300_000, 1_800_000, 3_600_000, 86_400_000
FIRST_DAY = "2020-01-01"                 # grid start of every dataset (warm-up from 1 Jan 2020)
FWD = "riskbrake_fwd"
# read order per dataset; the forward folders come last (data/raw/riskbrake_fwd/<name>)
FOLDERS = {
    "k1m": ("dp_klines_1m", f"{FWD}/klines_1m"),
    "metrics": ("dp_metrics", f"{FWD}/metrics"),
    "premium": ("dp_premium_1h", f"{FWD}/premium_1h"),
    "mark": ("dp_mark_1h", f"{FWD}/mark_1h"),
    "index": ("dp_index_1h", f"{FWD}/index_1h"),
    "spot": ("dp_spot_1h", f"{FWD}/spot_1h"),
}
INTERVAL = {"k1m": "1m", "premium": "1h", "mark": "1h", "index": "1h", "spot": "1h"}
STEP = {"k1m": MIN_MS, "premium": HOUR_MS, "mark": HOUR_MS, "index": HOUR_MS, "spot": HOUR_MS, "metrics": M5_MS}
METRICS_ORDER = ["create_time", "symbol", "sum_open_interest", "sum_open_interest_value",
                 "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio", "count_long_short_ratio",
                 "sum_taker_long_short_vol_ratio"]           # Vision's documented order (lmap.volbot3.files)
METRICS_USED = {"oi": "sum_open_interest", "crowd": "count_long_short_ratio", "taker": "sum_taker_long_short_vol_ratio"}
BOOK_ROOT = DATA / "derived" / "bookdepth"
CACHE = DATA / "riskbrake" / "cache"


class LookaheadError(RuntimeError):
    """A file dated after the run's last day was about to be opened."""


def ms(s: str) -> int:
    """UTC ms of an ISO date or time (unit-safe: Timestamp.value is ns whatever the parse resolution)."""
    ts = pd.Timestamp(s)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return int(ts.value // 1_000_000)


def utc(t: int, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return time.strftime(fmt, time.gmtime(int(t) / 1000))


def months(first_day: str, last_day: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(first_day[:7], last_day[:7], freq="M")]


def days_of(month: str, last_day: str) -> list[str]:
    d0 = pd.Timestamp(month + "-01")
    out = []
    for i in range(d0.days_in_month):
        d = (d0 + pd.Timedelta(days=i)).strftime("%Y-%m-%d")
        if d <= last_day:
            out.append(d)
    return out


def _verified(raw: Path, folders, name: str) -> Path | None:
    for f in folders:
        p = raw / f / name
        if p.exists() and (raw / f / (name + ".ok")).exists():
            return p
    return None


def files(ds: str, sym: str, first_day: str, last_day: str, raw: Path = RAW) -> tuple[list[tuple[str, Path]], dict]:
    """[(date, path)] in date order: per month the monthly zip if verified, else the month's daily zips up to
    last_day. Names are built, never listed."""
    out, missing = [], []
    folders = FOLDERS[ds]
    for mo in months(first_day, last_day):
        if ds == "metrics":                      # metrics are daily files only
            for d in days_of(mo, last_day):
                if d < first_day:
                    continue
                p = _verified(raw, folders, f"{sym}-metrics-{d}.zip")
                (out.append((d, p)) if p else missing.append(d))
            continue
        p = _verified(raw, folders, f"{sym}-{INTERVAL[ds]}-{mo}.zip")
        if p:
            out.append((mo, p))
            continue
        for d in days_of(mo, last_day):
            q = _verified(raw, folders, f"{sym}-{INTERVAL[ds]}-{d}.zip")
            (out.append((d, q)) if q else missing.append(d))
    for date, _ in out:
        if date > (last_day if len(date) == 10 else last_day[:7]):
            raise LookaheadError(f"{ds} {sym} {date} is after {last_day}")
    return out, {"files": len(out), "monthly": sum(len(d) == 7 for d, _ in out),
                 "daily": sum(len(d) == 10 for d, _ in out), "missing_files": missing}


def _header(path: Path) -> bool:
    import zipfile
    with zipfile.ZipFile(path) as z:
        with z.open(z.namelist()[0]) as f:
            first = f.read(64).lstrip()
    return not first[:1].isdigit()


# ---------------------------------------------------------------------------------------------- klines
def read_klines(path: Path) -> tuple[pd.DataFrame, dict]:
    """open_time (ms), open, close, count; rows with an unparsable stamp dropped and counted."""
    df = read_zip_csv(path, KLINE_COLS)
    t = pd.to_numeric(df["open_time"], errors="coerce")
    ok = np.isfinite(t.to_numpy(float))
    us = int((t[ok] >= 10**14).sum())
    out = pd.DataFrame({"t": _ms(t[ok].astype("int64")).to_numpy(np.int64)})
    for c in ("open", "close", "count"):
        out[c] = pd.to_numeric(df[c], errors="coerce").to_numpy(float)[ok]
    return out, {"rows": int(len(df)), "unparsed": int((~ok).sum()), "us_stamps": us}


@dataclass
class Grid:
    """Values on a regular grid t0 + i x step; NaN where missing."""
    t0: int
    step: int
    cols: dict                                   # name -> (n, k) arrays
    qa: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return next(iter(self.cols.values())).shape[0]


def load_klines(ds: str, last_day: str, first_day: str = FIRST_DAY, raw: Path = RAW,
                symbols=SYMBOLS) -> Grid:
    """open and close per bar (NaN where missing). Spot and 1m perp bars with no trades count as missing."""
    step = STEP[ds]
    t0, end = ms(first_day), ms(last_day) + DAY_MS            # bars with open time in [t0, end)
    n = (end - t0) // step
    o, c = np.full((n, len(symbols)), np.nan), np.full((n, len(symbols)), np.nan)
    qa = {}
    for j, sym in enumerate(symbols):
        fl, q = files(ds, sym, first_day, last_day, raw)
        q.update({"rows": 0, "unparsed": 0, "us_stamps": 0, "off_grid": 0, "out_of_range": 0, "duplicates": 0,
                  "zero_trade": 0, "nonpositive_price": 0, "headers": 0})
        parts = []
        for _, p in fl:
            df, rq = read_klines(p)
            for k in ("rows", "unparsed", "us_stamps"):
                q[k] += rq[k]
            q["headers"] += int(_header(p))
            parts.append(df)
        if parts:
            df = pd.concat(parts, ignore_index=True)
            tt = df["t"].to_numpy(np.int64)
            on = tt % step == 0
            inr = (tt >= t0) & (tt < end)
            q["off_grid"] = int((~on).sum())
            q["out_of_range"] = int((on & ~inr).sum())
            df = df[on & inr]
            q["duplicates"] = int(df["t"].duplicated().sum())
            df = df.drop_duplicates("t", keep="last")
            bad = ~(np.isfinite(df["open"]) & np.isfinite(df["close"]))
            if ds != "premium":                  # the premium index is a signed fraction; prices must be positive
                bad |= ~((df["open"] > 0) & (df["close"] > 0))
            q["nonpositive_price"] = int(bad.sum())
            df = df[~bad]
            if ds in ("k1m", "spot"):
                zero = ~(df["count"].to_numpy(float) > 0)
                q["zero_trade"] = int(zero.sum())
                df = df[~zero]
            idx = ((df["t"].to_numpy(np.int64) - t0) // step).astype(np.int64)
            o[idx, j], c[idx, j] = df["open"].to_numpy(float), df["close"].to_numpy(float)
            fin = np.isfinite(c[:, j])
            if fin.any():
                first = int(np.argmax(fin))
                last = int(n - 1 - np.argmax(fin[::-1]))
                q.update({"bars": int(fin.sum()), "first_bar": utc(t0 + first * step), "last_bar": utc(t0 + last * step),
                          "missing_between": int((~fin[first:last + 1]).sum())})
        qa[sym] = q
    return Grid(t0, step, {"open": o, "close": c}, qa)


# ---------------------------------------------------------------------------------------------- metrics
def stamp_ms(x: pd.Series) -> tuple[np.ndarray, np.ndarray, str]:
    """Epoch ms, a parsed mask and the format seen: 'number' (ms or us) or 'text' ('YYYY-MM-DD HH:MM:SS' UTC)."""
    if pd.api.types.is_numeric_dtype(x):
        v = pd.to_numeric(x, errors="coerce")
        ok = np.isfinite(v.to_numpy(float))
        out = np.zeros(len(x), np.int64)
        if ok.any():
            out[ok] = _ms(v[ok].astype("int64")).to_numpy(np.int64)
        return out, ok, "number"
    t = pd.to_datetime(pd.Series(x).astype(str), format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce")
    ok = ~t.isna().to_numpy()
    out = np.zeros(len(x), np.int64)
    if ok.any():                                  # unit-safe (docs/data-plan.md): not astype(int64)
        out[ok] = ((t[ok] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)).to_numpy(np.int64)
    return out, ok, "text"


def read_metrics(path: Path) -> tuple[pd.DataFrame, dict]:
    """t (ms) and the three used columns. The header names the columns; a file without one uses Vision's
    documented order; a header that lacks a used column is an error (never renamed by position)."""
    df = read_zip_csv(path)
    need = ["create_time", *METRICS_USED.values()]
    header = all(c in df.columns for c in need)
    if not header:
        if str(df.columns[0]).strip()[:1].isdigit():
            df = read_zip_csv(path, METRICS_ORDER)
        else:
            raise ValueError(f"{path.name}: header {list(df.columns)} lacks {[c for c in need if c not in df.columns]}")
    t, ok, fmt = stamp_ms(df["create_time"])
    out = pd.DataFrame({"t": t[ok]})
    for k, c in METRICS_USED.items():
        out[k] = pd.to_numeric(df[c], errors="coerce").to_numpy(float)[ok]
    return out, {"rows": int(len(df)), "unparsed": int((~ok).sum()), "header": header, "format": fmt,
                 "columns": [str(x) for x in df.columns] if header else None}


def load_metrics(last_day: str, first_day: str = FIRST_DAY, raw: Path = RAW, symbols=SYMBOLS) -> Grid:
    """oi, crowd, taker on the 5-minute grid; NaN where a snapshot is missing or its value isn't a positive number."""
    t0, end = ms(first_day), ms(last_day) + DAY_MS
    n = (end - t0) // M5_MS
    cols = {k: np.full((n, len(symbols)), np.nan) for k in METRICS_USED}
    qa = {}
    for j, sym in enumerate(symbols):
        fl, q = files("metrics", sym, first_day, last_day, raw)
        if fl:                                   # the dataset starts later than the grid: days before are not missing
            q["missing_files"] = [d for d in q["missing_files"] if d > fl[0][0]]
        q.update({"rows": 0, "unparsed": 0, "headers": 0, "formats": {}, "columns_seen": [], "off_grid": 0,
                  "out_of_range": 0, "duplicates": 0, "not_positive": {k: 0 for k in METRICS_USED},
                  "other_file_day": 0})
        parts = []
        for d, p in fl:
            df, rq = read_metrics(p)
            q["rows"] += rq["rows"]
            q["unparsed"] += rq["unparsed"]
            q["headers"] += int(rq["header"])
            q["formats"][rq["format"]] = q["formats"].get(rq["format"], 0) + 1
            if rq["columns"] and rq["columns"] not in q["columns_seen"]:
                q["columns_seen"].append(rq["columns"])
            day0 = ms(d)
            q["other_file_day"] += int(((df["t"] < day0) | (df["t"] >= day0 + DAY_MS)).sum())
            parts.append(df)
        if parts:
            df = pd.concat(parts, ignore_index=True)
            tt = df["t"].to_numpy(np.int64)
            on = tt % M5_MS == 0
            inr = (tt >= t0) & (tt < end)
            q["off_grid"] = int((~on).sum())
            q["off_grid_examples"] = [utc(x, "%Y-%m-%d %H:%M:%S") for x in tt[~on][:5]]
            q["out_of_range"] = int((on & ~inr).sum())
            df = df[on & inr]
            q["duplicates"] = int(df["t"].duplicated().sum())
            q["duplicates_differing"] = int(df.duplicated(["t"], keep=False).sum()
                                            - df.duplicated(["t", *METRICS_USED], keep=False).sum())
            df = df.drop_duplicates("t", keep="last")
            idx = ((df["t"].to_numpy(np.int64) - t0) // M5_MS).astype(np.int64)
            for k in METRICS_USED:
                v = df[k].to_numpy(float)
                good = np.isfinite(v) & (v > 0)
                q["not_positive"][k] = int((~good).sum())
                cols[k][idx[good], j] = v[good]
            fin = np.isfinite(cols["oi"][:, j])
            if fin.any():
                first = int(np.argmax(fin))
                q.update({"snapshots": int(fin.sum()), "first": utc(t0 + first * M5_MS)})
        qa[sym] = q
    return Grid(t0, M5_MS, cols, qa)


# ---------------------------------------------------------------------------------------------- depth tables
def d1_points(med: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """d1 per point: geometric mean of the +1% and -1% medians over the measured sides with a positive median;
    NaN where none. med (n, levels) in lmap.costs.book.LEVELS order, ok (n, 2) [bids, asks]."""
    from ..costs.book import LEVELS, PCT_TOL
    i_bid = int(np.flatnonzero(np.abs(LEVELS + 1.0) < PCT_TOL)[0])
    i_ask = int(np.flatnonzero(np.abs(LEVELS - 1.0) < PCT_TOL)[0])
    v = np.column_stack([med[:, i_bid], med[:, i_ask]]).astype(float)
    use = ok & np.isfinite(v) & (v > 0)
    lg = np.where(use, np.log(np.where(use, v, 1.0)), 0.0)
    k = use.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(k > 0, np.exp(lg.sum(axis=1) / np.maximum(k, 1)), np.nan)


@dataclass
class Depth:
    t: dict                                      # sym -> (m,) half-hour points P (ms)
    d1: dict                                     # sym -> (m,) d1 at P, NaN where no side is measured
    sides: dict                                  # sym -> (m,) number of measured sides (0, 1, 2)
    qa: dict = field(default_factory=dict)


def load_depth(last_day: str, root: Path = BOOK_ROOT, symbols=SYMBOLS, first_month: str = "2023-01") -> Depth:
    """d1 at every table point P <= last_day + 24:00 (the last day's points), from the version-2 tables."""
    from ..costs.book import VERSION, read_month, side_ok
    from ..movers.data import local_symbol
    end = ms(last_day) + DAY_MS
    T, D1, S, qa = {}, {}, {}, {}
    for sym in symbols:
        ts, ds, ss, q = [], [], [], {"months": 0, "missing_months": [], "versions": set(), "sources": 0}
        for mo in months(first_month + "-01", pd.Timestamp(end - MIN_MS, unit="ms").strftime("%Y-%m-%d")):
            path = root / local_symbol(sym) / f"{mo}.npz"
            if not path.exists():
                q["missing_months"].append(mo)
                continue
            a, meta = read_month(path)
            q["versions"].add(meta.get("version"))
            if meta.get("version") != VERSION:
                raise RuntimeError(f"{path} is table version {meta.get('version')}, not {VERSION}")
            q["months"] += 1
            q["sources"] += len(meta.get("sources", []))
            keep = a["t"] <= end
            ok = side_ok(a["sn"][keep], a["frz"][keep], a["stk"][keep])
            ts.append(a["t"][keep].astype(np.int64))
            ds.append(d1_points(a["med"][keep], ok))
            ss.append(ok.sum(axis=1).astype(np.int8))
        q["versions"] = sorted(q["versions"])
        T[sym] = np.concatenate(ts) if ts else np.zeros(0, np.int64)
        D1[sym] = np.concatenate(ds) if ds else np.zeros(0)
        S[sym] = np.concatenate(ss) if ss else np.zeros(0, np.int8)
        o = np.argsort(T[sym], kind="stable")
        T[sym], D1[sym], S[sym] = T[sym][o], D1[sym][o], S[sym][o]
        q["points"] = int(T[sym].size)
        q["duplicate_points"] = int((np.diff(T[sym]) == 0).sum()) if T[sym].size else 0
        q["off_half_hour"] = int((T[sym] % HALF_MS != 0).sum())
        if T[sym].size:
            q["first"], q["last"] = utc(T[sym][0]), utc(T[sym][-1])
        qa[sym] = q
    return Depth(T, D1, S, qa)


# ---------------------------------------------------------------------------------------------- everything
@dataclass
class Data:
    last_day: str
    k1m: Grid
    metrics: Grid
    premium: Grid
    mark: Grid
    index: Grid
    spot: Grid
    depth: Depth

    @property
    def qa(self) -> dict:
        return {k: getattr(self, k).qa for k in ("k1m", "metrics", "premium", "mark", "index", "spot", "depth")}


def _fingerprint(last_day: str, raw: Path, root: Path) -> str:
    h = hashlib.sha256(last_day.encode())
    for ds in FOLDERS:
        for sym in SYMBOLS:
            for d, p in files(ds, sym, FIRST_DAY, last_day, raw)[0]:
                h.update(f"{ds}{sym}{d}{p}{p.stat().st_size}".encode())
    for sym in SYMBOLS:
        for p in sorted((root / sym).glob("*.npz")):
            h.update(f"{p.name}{p.stat().st_size}{p.stat().st_mtime_ns}".encode())
    return h.hexdigest()[:16]


def load(last_day: str, raw: Path = RAW, root: Path = BOOK_ROOT, cache: bool = True, log=print) -> Data:
    """Every dataset through last_day. Cached as derived arrays (data/riskbrake/cache, gitignored) keyed by the file
    names and sizes, so a rerun on the same files doesn't reread the zips."""
    key = _fingerprint(last_day, raw, root) if cache else ""
    path = CACHE / f"{last_day}-{key}.npz"
    if cache and path.exists():
        z = np.load(path, allow_pickle=False)
        meta = json.loads(str(z["meta"]))
        grids = {}
        for g in ("k1m", "metrics", "premium", "mark", "index", "spot"):
            m = meta[g]
            grids[g] = Grid(m["t0"], m["step"], {c: z[f"{g}.{c}"] for c in m["cols"]}, m["qa"])
        dp = Depth({s: z[f"depth.t.{s}"] for s in SYMBOLS}, {s: z[f"depth.d1.{s}"] for s in SYMBOLS},
                   {s: z[f"depth.sides.{s}"] for s in SYMBOLS}, meta["depth"])
        return Data(last_day, depth=dp, **grids)
    t = time.time()
    k1m = load_klines("k1m", last_day, raw=raw)
    log(f"  1m klines read ({time.time() - t:.0f} s)")
    met = load_metrics(last_day, raw=raw)
    log(f"  metrics read ({time.time() - t:.0f} s)")
    hourly = {ds: load_klines(ds, last_day, raw=raw) for ds in ("premium", "mark", "index", "spot")}
    dp = load_depth(last_day, root)
    log(f"  hourly and depth read ({time.time() - t:.0f} s)")
    d = Data(last_day, k1m, met, depth=dp, **hourly)
    if cache:
        CACHE.mkdir(parents=True, exist_ok=True)
        arrays, meta = {}, {}
        for g in ("k1m", "metrics", "premium", "mark", "index", "spot"):
            gr = getattr(d, g)
            meta[g] = {"t0": gr.t0, "step": gr.step, "cols": list(gr.cols), "qa": gr.qa}
            arrays.update({f"{g}.{c}": v for c, v in gr.cols.items()})
        for s in SYMBOLS:
            arrays.update({f"depth.t.{s}": dp.t[s], f"depth.d1.{s}": dp.d1[s], f"depth.sides.{s}": dp.sides[s]})
        meta["depth"] = dp.qa
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez_compressed(tmp, meta=np.array(json.dumps(meta, default=str)), **arrays)
        tmp.replace(path)
    return d
