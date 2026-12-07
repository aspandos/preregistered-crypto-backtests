"""Per-coin half-spread for the bookDepth cost model (docs/data-plan.md, "First use of bookDepth", "Spread"). Fitted on the b8
bookTicker sample (30 Nov 2026).

bookDepth has no best bid or ask, so the half-spread is the one cost part it can't measure. This module
1. measures it on the b8 sample (`ticker`): Vision bookTicker, one day a month per coin, 16 May 2023 to 16 Mar 2024;
2. fits a model on inputs that exist on every bookDepth day (`fit`): first-level depth, short-term volatility and
   tick/price;
3. writes a half-spread for every half-hour point of every bookDepth table (`apply`), labelled measured, fitted or
   floor, which `lmap.costs.book.cost` reads.

Measured half-spread at a point P (`reduce_ticker`): the book's state is sampled once a second (the last update with
transaction_time <= the second's stamp), and the half-spread (ask - bid) / (ask + bid) is averaged over the samples
stamped in [P - 30 min, P - 1 min], the depth's window (`lmap.costs.book`). The mean is over time, so it is the
expected half-spread of a market order sent at a random second; the median and 90th percentile are kept too. A point
is measured with at least MIN_SECONDS valid samples. Rows outside the file's UTC day, crossed books (ask <= bid) and
unparsable prices don't count; a crossed update makes the book unknown until the next good one.

Raw zips are untrusted: one CSV member, size- and ratio-capped, streamed in chunks from the zip (never extracted).
Anything published from the outputs is CC BY-NC-SA 4.0 with credit to Binance Vision.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import DATA, RAW

TICKER_FOLDER = RAW / "dp_bookTicker"
OUT_ROOT = DATA / "derived" / "spread"
TICKER_RE = re.compile(r"^(?P<s>[A-Za-z0-9_]+)-bookTicker-(?P<d>\d{4}-\d\d-\d\d)\.zip$")
TICKER_COLS = ["update_id", "best_bid_price", "best_bid_qty", "best_ask_price", "best_ask_qty", "transaction_time",
               "event_time"]
MAX_TICKER_CSV = 8 * 1024 ** 3      # the largest b8 CSV is 3.6 GB (ETHUSDT 2024-02-16); streamed, never held whole
MAX_RATIO = 40                      # zip-bomb guard: b8 files deflate 6 to 11 times
CHUNK_ROWS = 2_000_000
PX = 1e8                            # prices as integers in 1e-8 steps, for the tick
MIN_MS, HALF_MS, DAY_MS = 60_000, 1_800_000, 86_400_000
SEC_PER_HALF, SEC_IN_WINDOW = 1800, 1740    # a sample at second k of a half-hour counts if k <= 1740 (P - 1 min)
MIN_SECONDS = 870                   # half of the window's 1,741 samples
TICKER_VERSION = 1
# Price steps tried for the tick, in 1e-8 units: 1, 2 and 5 x 10^k. The tick is the largest step that at least
# TICK_SHARE of the prices sit on: a plain GCD falls to 0.01 on BTCUSDT 2024-02-16 (tick 0.10) because of a few
# off-grid rows, which this rule ignores.
TICK_STEPS = np.array(sorted(m * 10 ** e for m in (1, 2, 5) for e in range(0, 14)), dtype=np.int64)
TICK_SHARE = 0.99


def tick_from_counts(values: np.ndarray, counts: np.ndarray, share: float = TICK_SHARE) -> int | None:
    """The tick (1e-8 units) from integer prices and their counts: the largest step in TICK_STEPS that at least
    `share` of the counted prices are multiples of. None without prices."""
    values, counts = np.asarray(values, np.int64), np.asarray(counts, float)
    ok = values > 0
    values, counts = values[ok], counts[ok]
    if not len(values):
        return None
    total = counts.sum()
    for step in TICK_STEPS[::-1]:
        if step <= values.max() and counts[values % step == 0].sum() >= share * total:
            return int(step)
    return None


# ---------------------------------------------------------------------------------------------- bookTicker files
def ticker_listing(folder: Path = TICKER_FOLDER) -> dict[str, list[tuple[str, str, int]]]:
    """local symbol -> sorted [(date, name, size)] of the zips with their .zip.ok marker. Names only."""
    out: dict[str, list] = defaultdict(list)
    if not folder.is_dir():
        return {}
    entries = {e.name: e for e in os.scandir(folder)}
    for name, e in entries.items():
        m = TICKER_RE.match(name)
        if m and (name[:-4] + ".zip.ok") in entries:
            out[m.group("s")].append((m.group("d"), name, int(e.stat().st_size)))
    for v in out.values():
        v.sort()
    return dict(out)


def iter_ticker(path: Path, chunk_rows: int = CHUNK_ROWS):
    """Yield (transaction_time ms int64, bid float, ask float) chunks from one daily bookTicker zip, streamed."""
    with zipfile.ZipFile(path) as z:
        members = z.namelist()
        if len(members) != 1 or not members[0].endswith(".csv"):
            raise ValueError(f"{path.name}: unexpected members {members}")
        info = z.getinfo(members[0])
        if info.file_size > MAX_TICKER_CSV:
            raise ValueError(f"{path.name}: CSV too large ({info.file_size} bytes)")
        if info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
            raise ValueError(f"{path.name}: compression ratio {info.file_size / info.compress_size:.0f} too high")
        with z.open(members[0]) as f:
            first = f.peek(512)[:512].split(b"\n", 1)[0].strip()
            has_header = not first[:1].isdigit()
            if has_header and first.decode("ascii", "replace").split(",") != TICKER_COLS:
                raise ValueError(f"{path.name}: header {first[:200]!r}")
            reader = pd.read_csv(f, header=0 if has_header else None, names=TICKER_COLS,
                                 usecols=["best_bid_price", "best_ask_price", "transaction_time"],
                                 dtype={"best_bid_price": np.float64, "best_ask_price": np.float64,
                                        "transaction_time": np.int64},
                                 chunksize=chunk_rows, engine="c")
            for ch in reader:
                t = ch["transaction_time"].to_numpy(np.int64)
                t = np.where(t >= 10 ** 14, t // 1000, t)        # microseconds, if Vision ever switches
                yield t, ch["best_bid_price"].to_numpy(float), ch["best_ask_price"].to_numpy(float)


def reduce_ticker(chunks, day0: int) -> tuple[dict, dict]:
    """One day's bookTicker chunks -> per half-hour point P (48 a day, 00:30 to the next 00:00): the number of valid
    one-second samples in [P - 30 min, P - 1 min] and the mean, median and p90 half-spread (fractions of the mid),
    the mean full spread in price units of 1e-8; plus the day's tick (`tick_from_counts` over every bid and ask
    price) and QA.

    File order isn't time order: BTCUSDT 2024-02-16 interleaves two time-sorted halves of the day row by row. So
    each second keeps the latest row by transaction_time (file order breaks ties), whichever chunk it came in."""
    n_sec = DAY_MS // 1000
    bid = np.full(n_sec, np.nan)
    ask = np.full(n_sec, np.nan)
    kt = np.full(n_sec, -1, np.int64)                                # transaction_time of the row kept per second
    qa = {"rows": 0, "outside_day": 0, "crossed": 0, "bad_price": 0, "disorder": 0}
    price_counts: dict[int, int] = defaultdict(int)
    g, min_spread, first_t, end_t = 0, None, None, None
    for t, b, a in chunks:
        n = len(t)
        if not n:
            continue
        qa["rows"] += n
        d = np.diff(t)
        if (d < 0).any():
            qa["disorder"] += int((d < 0).sum())
            o = np.argsort(t, kind="stable")
            t, b, a = t[o], b[o], a[o]
        in_day = (t >= day0) & (t < day0 + DAY_MS)
        qa["outside_day"] += int((~in_day).sum())
        fin = np.isfinite(b) & np.isfinite(a) & (b > 0) & (a > 0)
        qa["bad_price"] += int((in_day & ~fin).sum())
        good = in_day & fin & (a > b)
        qa["crossed"] += int((in_day & fin & (a <= b)).sum())
        if good.any():
            ib = np.round(b[good] * PX).astype(np.int64)
            ia = np.round(a[good] * PX).astype(np.int64)
            u, c = np.unique(np.concatenate([ib, ia]), return_counts=True)
            for v, cc in zip(u.tolist(), c.tolist()):
                price_counts[v] += cc
            g = int(np.gcd.reduce(np.append(u, g)))
            ms = int((ia - ib).min())
            min_spread = ms if min_spread is None else min(min_spread, ms)
            tg = t[good]
            first_t = int(tg[0]) if first_t is None else min(first_t, int(tg[0]))
            end_t = int(tg[-1]) if end_t is None else max(end_t, int(tg[-1]))
        # the sample at second k (stamp day0 + k s) sees rows with t <= that stamp: k_row = ceil((t - day0) / 1000)
        rows = in_day & fin
        tr = t[rows]
        k = -((day0 - tr) // 1000)
        keep = k < n_sec
        k, tr, bb, aa = k[keep], tr[keep], b[rows][keep], a[rows][keep]
        if not len(k):
            continue
        last = np.flatnonzero(np.append(k[1:] != k[:-1], True))     # sorted by t: the last row of each second
        kk, tl = k[last], tr[last]
        newer = tl >= kt[kk]                                         # a later chunk may hold an earlier time
        kk, tl, bl, al = kk[newer], tl[newer], bb[last][newer], aa[last][newer]
        okb = al > bl
        bid[kk] = np.where(okb, bl, np.nan)                          # a crossed book is unknown until the next row
        ask[kk] = np.where(okb, al, np.nan)
        kt[kk] = tl
    seen = kt >= 0
    # forward fill the state to every second after the first row
    idx = np.where(seen, np.arange(n_sec), -1)
    np.maximum.accumulate(idx, out=idx)
    has = idx >= 0
    fb = np.where(has, bid[np.maximum(idx, 0)], np.nan)
    fa = np.where(has, ask[np.maximum(idx, 0)], np.nan)
    hs = (fa - fb) / (fa + fb)
    full = np.round((fa - fb) * PX)
    sec = np.arange(n_sec)
    inwin = sec % SEC_PER_HALF <= SEC_IN_WINDOW
    pidx = sec // SEC_PER_HALF + 1                                   # 1..48: P = day0 + pidx x 30 min
    out = {k: np.full(48, np.nan) for k in ("mean", "median", "p90", "spread_units")}
    out["n"] = np.zeros(48, np.int32)
    for j in range(1, 49):
        v = hs[inwin & (pidx == j)]
        s = full[inwin & (pidx == j)]
        ok = np.isfinite(v)
        out["n"][j - 1] = int(ok.sum())
        if ok.any():
            out["mean"][j - 1] = float(v[ok].mean())
            out["median"][j - 1] = float(np.median(v[ok]))
            out["p90"][j - 1] = float(np.quantile(v[ok], 0.9))
            out["spread_units"][j - 1] = float(s[ok].mean())
    out["t"] = day0 + np.arange(1, 49, dtype=np.int64) * HALF_MS
    pv = np.fromiter(price_counts.keys(), np.int64, len(price_counts))
    pc = np.fromiter(price_counts.values(), np.int64, len(price_counts))
    tick = tick_from_counts(pv, pc)
    off = int(pc[pv % tick != 0].sum()) if tick else None
    qa.update({"tick_units": tick, "gcd_units": g, "off_tick_prices": off, "min_spread_units": min_spread,
               "first_ms": first_t, "last_ms": end_t})
    return out, qa


def _day0(date: str) -> int:
    return int(pd.Timestamp(date, tz="UTC").value // 10 ** 6)


def ticker_path(root: Path, local: str, date: str) -> Path:
    return root / "ticker" / local / f"{date}.npz"


def build_ticker_day(local: str, date: str, name: str, size: int, folder: Path = TICKER_FOLDER,
                     root: Path = OUT_ROOT) -> dict:
    """Reduce one daily zip to data/derived/spread/ticker/<local>/<date>.npz (skipped if fresh)."""
    path = ticker_path(root, local, date)
    src = f"{name}:{size}"
    if path.exists():
        try:
            with np.load(path, allow_pickle=False) as z:
                meta = json.loads(str(z["meta"]))
            if meta.get("version") == TICKER_VERSION and meta.get("source") == src:
                return {"local": local, "date": date, "built": 0, "bad": None}
        except Exception:
            pass
    t0 = time.time()
    try:
        out, qa = reduce_ticker(iter_ticker(folder / name), _day0(date))
    except Exception as e:                                           # an untrusted file that doesn't parse
        return {"local": local, "date": date, "built": 0, "bad": f"{name}: {type(e).__name__}: {str(e)[:120]}"}
    meta = {"version": TICKER_VERSION, "local": local, "date": date, "source": src, "qa": qa,
            "seconds": round(time.time() - t0, 2), "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".tmp.npz")
    np.savez_compressed(tmp, meta=np.array(json.dumps(meta)), **out)
    os.replace(tmp, path)
    return {"local": local, "date": date, "built": 1, "bad": None, "seconds": meta["seconds"]}


def _worker_init() -> None:
    from ..movers.__main__ import below_normal
    below_normal()


def _ticker_task(a: tuple) -> dict:
    return build_ticker_day(*a)


def build_ticker(coins: list[str] | None = None, workers: int = 4, folder: Path = TICKER_FOLDER,
                 root: Path = OUT_ROOT, log=print) -> dict:
    """Every stale coin-day of the b8 sample, biggest files first, in parallel at BelowNormal."""
    idx = ticker_listing(folder)
    tasks = [(local, d, n, s, folder, root) for local in sorted(idx) if coins is None or local in coins
             for d, n, s in idx[local]]
    tasks.sort(key=lambda a: -a[3])
    total = {"tasks": len(tasks), "built": 0, "bad": [], "bytes": int(sum(a[3] for a in tasks))}
    t0, done_bytes = time.time(), 0

    def add(q: dict, i: int, size: int) -> None:
        nonlocal done_bytes
        done_bytes += size
        total["built"] += q["built"]
        if q["bad"]:
            total["bad"].append(q["bad"])
        if i % 50 == 0 or i == len(tasks):
            el = time.time() - t0
            left = el / max(done_bytes, 1) * (total["bytes"] - done_bytes)
            log(f"  {i}/{len(tasks)} days, {done_bytes / 1e9:.1f} of {total['bytes'] / 1e9:.1f} GB, {el / 60:.1f} min,"
                f" about {left / 60:.0f} min left", flush=True)

    if workers <= 1:
        _worker_init()
        for i, a in enumerate(tasks, 1):
            add(_ticker_task(a), i, a[3])
    else:
        with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
            futs = {ex.submit(_ticker_task, a): a[3] for a in tasks}
            for i, fut in enumerate(as_completed(futs), 1):
                add(fut.result(), i, futs[fut])
    total["seconds"] = round(time.time() - t0)
    return total


def ticker_qa(root: Path = OUT_ROOT) -> dict:
    """QA of the reduced b8 days: row counts summed, days with each fault, the tick rule against the plain GCD."""
    tot, days, n_tick_eq_gcd, n_tick_none, pts, pts_ok = defaultdict(int), defaultdict(int), 0, 0, 0, 0
    seconds = []
    paths = sorted((root / "ticker").glob("*/*.npz"))
    for path in paths:
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            n = z["n"]
        q = meta["qa"]
        for k in ("rows", "outside_day", "crossed", "bad_price", "disorder", "off_tick_prices"):
            tot[k] += int(q.get(k) or 0)
            days[k] += int(bool(q.get(k)))
        n_tick_eq_gcd += int(q["tick_units"] == q["gcd_units"])
        n_tick_none += int(q["tick_units"] is None)
        pts += len(n)
        pts_ok += int((n >= MIN_SECONDS).sum())
        seconds.append(meta.get("seconds", 0))
    return {"days": len(paths), "rows": tot["rows"], "sums": dict(tot), "days_with": dict(days),
            "days_tick_equals_gcd": n_tick_eq_gcd, "days_tick_unknown": n_tick_none, "points": pts,
            "points_measured": pts_ok, "cpu_seconds": round(float(np.sum(seconds)))}


def ticker_windows(root: Path = OUT_ROOT) -> pd.DataFrame:
    """Every reduced bookTicker point: coin, date, t (P, ms), n, mean, median, p90, spread_units, tick_units."""
    rows = []
    for path in sorted((root / "ticker").glob("*/*.npz")):
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            if meta.get("version") != TICKER_VERSION:
                continue
            d = {k: z[k] for k in ("t", "n", "mean", "median", "p90", "spread_units")}
        df = pd.DataFrame(d)
        df.insert(0, "date", meta["date"])
        df.insert(0, "coin", meta["local"])
        df["tick_units_bt"] = meta["qa"]["tick_units"]
        rows.append(df)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


# ---------------------------------------------------------------------------------------------- model inputs
# Inputs at a point P, none stamped at or after P - 1 min:
# - d1: first-level depth, the geometric mean of the +-1% medians of the measured sides at P (lmap.costs.book:
#   window [P - 30 min, P - 1 min], at least 30 snapshots, the frozen and stuck rules). The +-0.2% level exists only
#   from Nov 2026, never on a bookTicker day, so it can't be fitted and isn't used.
# - price and volatility, two variants (`VARIANTS`), one chosen by cross-validation on the fit months (`select`):
#   "1m": the 1m klines opened in [P - 30 min, P - 2 min] (closed by P - 1 min): the last close and the Parkinson
#         volatility of those bars (at least 15). The 1m files on disk end in Oct 2026.
#   "1h": the hourly klines closed by P - 1 min: the last close (up to 90 min old) and the Parkinson volatility of
#         the last 24 bars (at least 12). Monthly files to Oct 2026, then the movers forward run's daily files.
# - tick: per UTC day, from the hourly OHLC prices of the 7 days before it (`tick_from_counts`, at least 20 distinct
#   prices), so a tick change shows up within a day or so (coarser: up to 7 days).
K1H_MONTHLY = RAW / "movers_k1h"
K1H_DAILY = RAW / "movers_fwd_k1h"
K1M_MONTHLY = RAW / "dp_klines_1m"
K1M_DAILY = RAW / "dp_klines_1m_daily"   # Vision's daily 1m files (b11, the weekly top-up) for months not out yet
HOUR_MS = 3_600_000
VARIANTS = ("1h", "1m")
MIN_BARS = {"1m": 15, "1h": 12}
TICK_DAYS, TICK_MIN_DISTINCT = 7, 20
LN4 = 4.0 * math.log(2.0)


def _months(start_ms: int, end_ms: int) -> list[str]:
    a = pd.Timestamp(start_ms, unit="ms").to_period("M")       # naive = UTC
    b = pd.Timestamp(end_ms - 1, unit="ms").to_period("M")
    return [str(p) for p in pd.period_range(a, b, freq="M")]


def _read_kline_zip(path: Path) -> pd.DataFrame | None:
    from ..load import KLINE_COLS, read_zip_csv
    if not path.exists() or not (path.parent / (path.name + ".ok")).exists():
        return None
    try:
        df = read_zip_csv(path, KLINE_COLS)
    except Exception:
        return None
    out = pd.DataFrame({k: pd.to_numeric(df[k], errors="coerce") for k in ("open_time", "high", "low", "close")})
    out = out.dropna()
    out["open_time"] = out["open_time"].astype(np.int64)
    out["open_time"] = np.where(out["open_time"] >= 10 ** 14, out["open_time"] // 1000, out["open_time"])
    return out


def read_klines(local: str, interval: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    """Bars of one coin opened in [start_ms, end_ms): monthly files, and the daily files where a month has no monthly
    file (1m: Vision's daily 1m files; 1h: the movers forward files). Sorted by open_time, duplicates dropped (the
    last wins)."""
    monthly, daily_dir = (K1M_MONTHLY, K1M_DAILY) if interval == "1m" else (K1H_MONTHLY, K1H_DAILY)
    parts = []
    for m in _months(start_ms, end_ms):
        df = _read_kline_zip(monthly / f"{local}-{interval}-{m}.zip")
        if df is None:
            days = pd.date_range(f"{m}-01", periods=pd.Period(m).days_in_month, freq="D")
            lo, hi = pd.Timestamp(start_ms, unit="ms").normalize(), pd.Timestamp(end_ms - 1, unit="ms")
            daily = [_read_kline_zip(daily_dir / f"{local}-{interval}-{d:%Y-%m-%d}.zip") for d in days if lo <= d <= hi]
            daily = [x for x in daily if x is not None]
            df = pd.concat(daily, ignore_index=True) if daily else None
        if df is not None:
            parts.append(df)
    if not parts:
        return pd.DataFrame({"open_time": np.zeros(0, np.int64), "high": [], "low": [], "close": []})
    df = pd.concat(parts, ignore_index=True)
    df = df[(df["open_time"] >= start_ms) & (df["open_time"] < end_ms)]
    return df.drop_duplicates("open_time", keep="last").sort_values("open_time").reset_index(drop=True)


def _parkinson_terms(df: pd.DataFrame) -> np.ndarray:
    h, lo = df["high"].to_numpy(float), df["low"].to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.log(h / lo)
    return np.where(np.isfinite(r) & (lo > 0), r * r, np.nan)


def bar_features(bars: pd.DataFrame, P: np.ndarray, interval: str) -> tuple[np.ndarray, np.ndarray]:
    """(price, vol) at each point P from one coin's bars (see the block comment): only bars closed by P - 1 min."""
    o = bars["open_time"].to_numpy(np.int64)
    c = bars["close"].to_numpy(float)
    r2 = _parkinson_terms(bars)
    good = np.isfinite(r2)
    cs = np.concatenate([[0.0], np.cumsum(np.where(good, r2, 0.0))])
    cn = np.concatenate([[0], np.cumsum(good)])
    if interval == "1m":
        hi = P - 2 * MIN_MS                       # last open allowed
        lo_open = P - 30 * MIN_MS
        stale = 30 * MIN_MS
    else:
        hi = P - MIN_MS - HOUR_MS
        lo_open = hi - 23 * HOUR_MS
        stale = 6 * HOUR_MS
    j = np.searchsorted(o, hi, side="right")      # bars [i0, j) are in the window
    i0 = np.searchsorted(o, lo_open, side="left")
    n = cn[j] - cn[i0]
    with np.errstate(invalid="ignore", divide="ignore"):
        vol = np.sqrt((cs[j] - cs[i0]) / (np.maximum(n, 1) * LN4))
    vol = np.where(n >= MIN_BARS[interval], vol, np.nan)
    last = j - 1
    okp = (last >= 0) & (o[np.maximum(last, 0)] >= hi - stale) if len(o) else np.zeros(len(P), bool)
    price = np.where(okp, c[np.maximum(last, 0)] if len(o) else np.nan, np.nan)
    return price, vol


def daily_ticks(bars_1h: pd.DataFrame, days: np.ndarray) -> np.ndarray:
    """Tick (1e-8 units, nan if unknown) per UTC day start in `days` (ms), from the hourly OHLC prices of the
    TICK_DAYS days before it (bars closed before the day starts)."""
    o = bars_1h["open_time"].to_numpy(np.int64)
    px = np.round(bars_1h[["high", "low", "close"]].to_numpy(float) * PX)
    out = np.full(len(days), np.nan)
    for i, d in enumerate(days):
        a = np.searchsorted(o, d - TICK_DAYS * DAY_MS, side="left")
        b = np.searchsorted(o, d - HOUR_MS, side="right")
        v = px[a:b].ravel()
        v = v[np.isfinite(v) & (v > 0)].astype(np.int64)
        u, cnt = np.unique(v, return_counts=True)
        if len(u) >= TICK_MIN_DISTINCT:
            tk = tick_from_counts(u, cnt)
            out[i] = np.nan if tk is None else tk
    return out


def depth_at(local: str, P: np.ndarray, book_root: Path | None = None) -> np.ndarray:
    """d1 at each point P (nan where no side is measured), from the bookDepth tables."""
    from . import book

    root = str(book_root or book.DERIVED)
    i_bid = int(np.flatnonzero(np.abs(book.LEVELS + 1.0) < book.PCT_TOL)[0])
    i_ask = int(np.flatnonzero(np.abs(book.LEVELS - 1.0) < book.PCT_TOL)[0])
    out = np.full(len(P), np.nan)
    months = pd.to_datetime(P - MIN_MS, unit="ms", utc=True).strftime("%Y-%m").to_numpy()
    for m in np.unique(months):
        tab = book._month_table(root, local, m)
        if tab is None:
            continue
        t, med, cnt, sn, frz, stk = tab
        sel = np.flatnonzero(months == m)
        i = np.searchsorted(t, P[sel])
        hit = (i < len(t)) & (t[np.minimum(i, len(t) - 1)] == P[sel])
        ii = i[hit]
        ok = book.side_ok(sn[ii], frz[ii], stk[ii])        # (k, 2): bids, asks
        logs = []
        for s, li in ((0, i_bid), (1, i_ask)):
            v = med[ii, li]
            good = ok[:, s] & (cnt[ii, li] >= book.MIN_SNAPSHOTS) & np.isfinite(v) & (v > 0)
            logs.append(np.where(good, np.log(np.where(good, v, 1.0)), np.nan))
        lg = np.vstack(logs)
        n_ok = np.isfinite(lg).sum(axis=0)
        m_log = np.where(n_ok > 0, np.where(np.isfinite(lg), lg, 0.0).sum(axis=0) / np.maximum(n_ok, 1), np.nan)
        res = np.full(len(sel), np.nan)
        res[np.flatnonzero(hit)] = np.exp(m_log)
        out[sel] = res
    return out


def features(local: str, P: np.ndarray, variants=VARIANTS, book_root: Path | None = None) -> pd.DataFrame:
    """Model inputs at points P of one coin: d1, tick_units, and price_<v>, vol_<v> for each variant."""
    P = np.asarray(P, np.int64)
    if not len(P):
        return pd.DataFrame()
    lo, hi = int(P.min()) - (TICK_DAYS + 2) * DAY_MS, int(P.max()) + 1
    h1 = read_klines(local, "1h", lo, hi)
    out = {"t": P, "d1": depth_at(local, P, book_root)}
    day = (P - MIN_MS) // DAY_MS * DAY_MS
    ud, inv = np.unique(day, return_inverse=True)
    out["tick_units"] = daily_ticks(h1, ud)[inv]
    for v in variants:
        bars = h1 if v == "1h" else read_klines(local, "1m", int(P.min()) - HOUR_MS, hi)
        out[f"price_{v}"], out[f"vol_{v}"] = bar_features(bars, P, v)
    return pd.DataFrame(out)


def design(df: pd.DataFrame, variant: str) -> tuple[np.ndarray, np.ndarray]:
    """(X with an intercept column, ok mask): log tick/price, log d1, log vol."""
    tp = df["tick_units"].to_numpy(float) / PX / df[f"price_{variant}"].to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        cols = [np.log(tp), np.log(df["d1"].to_numpy(float)), np.log(df[f"vol_{variant}"].to_numpy(float))]
    X = np.column_stack([np.ones(len(df))] + cols)
    return X, np.isfinite(X).all(axis=1)


def tick_price(df: pd.DataFrame, variant: str) -> np.ndarray:
    return df["tick_units"].to_numpy(float) / PX / df[f"price_{variant}"].to_numpy(float)


# ---------------------------------------------------------------------------------------------- the model
# log(half-spread) = b0 + b1 log(tick/price) + b2 log(d1) + b3 log(vol) + u_coin, by least squares over the measured
# points. u_coin: the coin's mean residual over its sample days, shrunk to 0 by empirical Bayes (method of moments
# on coin-day mean residuals), so a coin with one day moves less than one with ten; 0 for a coin outside the sample.
# The prediction is exp(...) x S, with S the mean of exp(residual) (Duan's smearing: the target is the mean
# half-spread, and exp of a mean log is below it), and never below half a tick: max(that, 0.5 x tick/price).
FIT_MONTHS = ("2023-05", "2023-06", "2023-07", "2023-08", "2023-09", "2023-10", "2023-11", "2023-12")
HELD_OUT_MONTHS = ("2024-01", "2024-02", "2024-03")
SELECT_MARGIN = 0.05     # "1m" is chosen only if its CV error is more than 5% below "1h" (fixed before any CV)
MODEL_VERSION = 1
SOURCES = ("floor", "fitted", "measured")   # the stored label: 0, 1, 2


def sample_table(root: Path = OUT_ROOT, workers: int = 4, log=print) -> pd.DataFrame:
    """Measured points of the b8 sample (n >= MIN_SECONDS) with every variant's inputs; saved as sample.csv.gz."""
    w = ticker_windows(root)
    w = w[(w["n"] >= MIN_SECONDS) & (w["mean"] > 0)].reset_index(drop=True)
    coins = sorted(w["coin"].unique())
    parts = []
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
        futs = {ex.submit(features, c, w.loc[w["coin"] == c, "t"].to_numpy(np.int64)): c for c in coins}
        for i, fut in enumerate(as_completed(futs), 1):
            f = fut.result()
            f.insert(0, "coin", futs[fut])
            parts.append(f)
            if i % 50 == 0 or i == len(coins):
                log(f"  inputs: {i}/{len(coins)} coins, {(time.time() - t0) / 60:.1f} min", flush=True)
    feats = pd.concat(parts, ignore_index=True)
    df = w.merge(feats, on=["coin", "t"], how="left")
    df["month"] = df["date"].str[:7]
    df.to_csv(root / "sample.csv.gz", index=False)
    return df


def coin_offsets(day: pd.DataFrame) -> tuple[dict, float, float]:
    """Empirical-Bayes coin offsets from coin-day mean residuals (columns coin, r): sigma2 is the pooled variance of
    a coin's day means around its own mean, tau2 the variance of the coin means beyond what sigma2 explains; a coin
    with n days keeps the share n tau2 / (n tau2 + sigma2) of its mean residual."""
    g = day.groupby("coin")["r"]
    n_c, m_c, v_c = g.size(), g.mean(), g.var(ddof=1)
    dof = (n_c - 1).clip(lower=0)
    sigma2 = float((v_c.fillna(0) * dof).sum() / max(dof.sum(), 1))
    tau2 = max(float(m_c.var(ddof=1)) - float((sigma2 / n_c).mean()), 0.0) if len(m_c) > 1 else 0.0
    shrink = n_c * tau2 / (n_c * tau2 + sigma2) if sigma2 > 0 else n_c * 0 + 1.0
    return {k: float(v) for k, v in (m_c * shrink).items()}, sigma2, tau2


def fit(df: pd.DataFrame, variant: str) -> dict:
    """The model on the measured points in df (see the block comment)."""
    X, ok = design(df, variant)
    y = np.log(df["mean"].to_numpy(float))
    ok &= np.isfinite(y)
    beta, *_ = np.linalg.lstsq(X[ok], y[ok], rcond=None)
    r = y[ok] - X[ok] @ beta
    dd = pd.DataFrame({"coin": df["coin"].to_numpy()[ok], "date": df["date"].to_numpy()[ok], "r": r})
    day = dd.groupby(["coin", "date"])["r"].mean().reset_index()
    offsets, sigma2, tau2 = coin_offsets(day)
    n_c = day.groupby("coin").size()
    r2 = r - dd["coin"].map(offsets).to_numpy(float)
    return {"version": MODEL_VERSION, "variant": variant, "beta": [float(b) for b in beta],
            "terms": ["1", "log tick/price", "log d1", f"log vol_{variant}"],
            "offsets": {k: float(v) for k, v in offsets.items()}, "smear": float(np.mean(np.exp(r2))),
            "sigma2_day": sigma2, "tau2_coin": tau2, "points": int(ok.sum()), "coins": int(len(n_c)),
            "coin_days": int(len(day)), "months": sorted(df["month"].unique().tolist()) if "month" in df else None,
            "residual_sd": float(np.std(r2))}


def predict(model: dict, df: pd.DataFrame, coin: str | np.ndarray | None = None,
            offsets: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """(half-spread, ok) at the rows of df; coin is a name or a per-row array (default df["coin"])."""
    v = model["variant"]
    X, ok = design(df, v)
    coins = df["coin"].to_numpy() if coin is None else (np.full(len(df), coin) if isinstance(coin, str) else coin)
    u = np.array([model["offsets"].get(c, 0.0) for c in coins]) if offsets else np.zeros(len(df))
    with np.errstate(invalid="ignore", over="ignore"):
        hs = np.exp(np.where(ok[:, None], X, 0.0) @ np.asarray(model["beta"]) + u) * model["smear"]
        hs = np.maximum(hs, 0.5 * tick_price(df, v))
    ok &= np.isfinite(hs) & (hs > 0)
    return np.where(ok, hs, np.nan), ok


def score(df: pd.DataFrame, pred: np.ndarray) -> tuple[pd.DataFrame, dict]:
    """Per coin, over its points with a prediction: points, days, mean measured and predicted half-spread (bp), the
    median |log(pred / measured)| per point, the bias (mean pred - mean measured, bp) and the ratio of the means.
    Summary: medians and quantiles over coins (each coin counts once)."""
    ok = np.isfinite(pred)
    d = pd.DataFrame({"coin": df["coin"].to_numpy()[ok], "date": df["date"].to_numpy()[ok],
                      "meas": df["mean"].to_numpy(float)[ok] * 1e4, "pred": pred[ok] * 1e4})
    d["abslog"] = np.abs(np.log(d["pred"] / d["meas"]))
    g = d.groupby("coin")
    per = pd.DataFrame({"points": g.size(), "days": g["date"].nunique(), "meas_bp": g["meas"].mean(),
                        "pred_bp": g["pred"].mean(), "med_abs_log": g["abslog"].median()})
    per["bias_bp"] = per["pred_bp"] - per["meas_bp"]
    per["ratio"] = per["pred_bp"] / per["meas_bp"]
    lr = np.abs(np.log(per["ratio"]))
    summ = {"coins": int(len(per)), "points": int(ok.sum()), "points_without_prediction": int((~ok).sum()),
            "median_coin_med_abs_log": float(per["med_abs_log"].median()),
            "p75_coin_med_abs_log": float(per["med_abs_log"].quantile(0.75)),
            "p90_coin_med_abs_log": float(per["med_abs_log"].quantile(0.9)),
            "coins_mean_within_25pct": float((lr <= math.log(1.25)).mean()),
            "coins_mean_within_50pct": float((lr <= math.log(1.5)).mean()),
            "median_coin_abs_bias_bp": float(per["bias_bp"].abs().median()),
            "p90_coin_abs_bias_bp": float(per["bias_bp"].abs().quantile(0.9)),
            "median_coin_bias_bp": float(per["bias_bp"].median()),
            "median_coin_ratio": float(per["ratio"].median())}
    return per.reset_index(), summ


def cross_validate(df: pd.DataFrame, variant: str) -> dict:
    """Leave one fit month out: fit on the other fit months, score the month left out; points pooled over months."""
    fm = df[df["month"].isin(FIT_MONTHS)]
    preds = np.full(len(fm), np.nan)
    for m in FIT_MONTHS:
        test = (fm["month"] == m).to_numpy()
        if not test.any():
            continue
        mdl = fit(fm[~test], variant)
        preds[test] = predict(mdl, fm[test])[0]
    return score(fm, preds)[1]


def select(df: pd.DataFrame) -> dict:
    """Both variants cross-validated on the fit months only, compared on the points where both have inputs; the
    rule SELECT_MARGIN picks one. The held-out months aren't read here."""
    fm = df[df["month"].isin(FIT_MONTHS)]
    both = design(fm, "1h")[1] & design(fm, "1m")[1]
    res = {v: cross_validate(fm[both], v) for v in VARIANTS}
    e1h, e1m = res["1h"]["median_coin_med_abs_log"], res["1m"]["median_coin_med_abs_log"]
    chosen = "1m" if e1m < (1 - SELECT_MARGIN) * e1h else "1h"
    return {"rule": f"1m only if its median-coin CV error is more than {SELECT_MARGIN:.0%} below 1h's",
            "points_both": int(both.sum()), "cv": res, "chosen": chosen}


def held_out(df: pd.DataFrame, variant: str) -> tuple[dict, pd.DataFrame]:
    """Fit on FIT_MONTHS, score HELD_OUT_MONTHS once, with three baselines: the 2 bp floor, the model without coin
    offsets (as for a coin outside the sample), and persistence (the coin's mean measured half-spread on its last
    fit-month day, carried forward)."""
    from .book import HALF_SPREAD_FLOOR

    fit_df = df[df["month"].isin(FIT_MONTHS)]
    ho = df[df["month"].isin(HELD_OUT_MONTHS)].reset_index(drop=True)
    mdl = fit(fit_df, variant)
    p_model, ok = predict(mdl, ho)
    p_global = predict(mdl, ho, offsets=False)[0]
    last_day = fit_df.sort_values("date").groupby("coin")["date"].last()
    last_mean = fit_df.merge(last_day.rename("last"), left_on="coin", right_index=True)
    last_mean = last_mean[last_mean["date"] == last_mean["last"]].groupby("coin")["mean"].mean()
    p_persist = ho["coin"].map(last_mean).to_numpy(float)
    in_sample = ho["coin"].isin(mdl["offsets"]).to_numpy()
    base = ok & np.isfinite(p_persist)          # one set of points for every comparison
    out = {"variant": variant, "fit_months": list(FIT_MONTHS), "held_out_months": list(HELD_OUT_MONTHS),
           "fit": {k: mdl[k] for k in ("beta", "terms", "smear", "sigma2_day", "tau2_coin", "points", "coins",
                                        "coin_days", "residual_sd")},
           "points_held_out": int(len(ho)), "points_with_inputs": int(ok.sum()),
           "coins_held_out": int(ho["coin"].nunique()),
           "coins_new_in_held_out": int(ho.loc[~in_sample, "coin"].nunique()),
           "compared_points": int(base.sum()), "compared_coins": int(ho.loc[base, "coin"].nunique())}
    per_coin = None
    for name, p in (("model", p_model), ("model_without_coin_offset", p_global), ("persistence", p_persist),
                    ("floor_2bp", np.full(len(ho), HALF_SPREAD_FLOOR))):
        per, summ = score(ho, np.where(base, p, np.nan))
        out[name] = summ
        if name == "model":
            per_coin = per
        else:
            per_coin = per_coin.merge(per[["coin", "pred_bp", "med_abs_log"]].rename(
                columns={"pred_bp": f"pred_bp_{name}", "med_abs_log": f"med_abs_log_{name}"}), on="coin", how="left")
    new = ok & ~in_sample
    if new.any():
        out["model_coins_outside_fit"] = score(ho, np.where(new, p_model, np.nan))[1]
    # one-tick coins (measured mean spread under 1.5 ticks over their held-out points), where half a tick is most of
    # the answer, apart from the wider ones
    ticks = ho["spread_units"].to_numpy(float) / ho["tick_units_bt"].to_numpy(float)
    coin_ticks = pd.Series(ticks).groupby(ho["coin"].to_numpy()).mean()
    one = ho["coin"].map(coin_ticks < 1.5).to_numpy(bool)
    per_coin["mean_ticks"] = per_coin["coin"].map(coin_ticks)
    for grp, m in (("one_tick_coins", one), ("wider_coins", ~one)):
        out[grp] = {name: score(ho, np.where(base & m, p, np.nan))[1]
                    for name, p in (("model", p_model), ("persistence", p_persist),
                                    ("floor_2bp", np.full(len(ho), HALF_SPREAD_FLOOR)))}
    return out, per_coin


def tick_check(df: pd.DataFrame) -> dict:
    """The kline tick (hourly prices, 7 days before) against the bookTicker tick of the same day."""
    d = df.drop_duplicates(["coin", "date"])
    a, b = d["tick_units_bt"].to_numpy(float), d["tick_units"].to_numpy(float)
    has = np.isfinite(a) & np.isfinite(b)
    return {"coin_days": int(len(d)), "both_known": int(has.sum()), "equal": int((a[has] == b[has]).sum()),
            "kline_tick_larger": int((b[has] > a[has]).sum()), "kline_tick_smaller": int((b[has] < a[has]).sum()),
            "kline_tick_unknown": int((np.isfinite(a) & ~np.isfinite(b)).sum()),
            "unequal_examples": d.loc[has & (a != b), ["coin", "date", "tick_units_bt", "tick_units"]].head(12)
            .to_dict("records")}


# ---------------------------------------------------------------------------------------------- the applied table
# data/derived/spread/table/<local>/<YYYY-MM>.npz, one per bookDepth table and with its points: t, hs (the
# half-spread, a fraction of the mid) and src (0 floor, 1 fitted, 2 measured). Measured: a b8 bookTicker day with at
# least MIN_SECONDS valid samples in the point's window. Fitted: the model with every input. Floor: the movers' 2 bp,
# not measured, where an input is missing (no bookDepth side measured, no klines, no tick).
def table_path(root: Path, local: str, month: str) -> Path:
    return root / "table" / local / f"{month}.npz"


def model_path(root: Path = OUT_ROOT) -> Path:
    return root / "model.json"


def apply_coin(local: str, model: dict, root: Path = OUT_ROOT, book_root: Path | None = None) -> dict:
    """Write the half-spread table of every bookDepth month of one coin."""
    from . import book
    from .book import HALF_SPREAD_FLOOR

    broot = Path(book_root or book.DERIVED)
    months = sorted(p.stem for p in (broot / local).glob("*.npz") if not p.stem.endswith(".tmp"))
    tabs = {m: book._month_table(str(broot), local, m) for m in months}
    tabs = {m: v for m, v in tabs.items() if v is not None and len(v[0])}
    if not tabs:
        return {"local": local, "months": 0, "points": 0, "src": [0, 0, 0]}
    P = np.concatenate([v[0] for v in tabs.values()])
    f = features(local, P, variants=(model["variant"],), book_root=broot)
    hs, ok = predict(model, f, coin=local)
    src = np.where(ok, 1, 0).astype(np.int8)
    hs = np.where(ok, hs, HALF_SPREAD_FLOOR)
    # measured points override, from the b8 days of this coin
    for path in sorted((root / "ticker" / local).glob("*.npz")):
        with np.load(path, allow_pickle=False) as z:
            if json.loads(str(z["meta"])).get("version") != TICKER_VERSION:
                continue
            tt, n, mean = z["t"], z["n"], z["mean"]
        good = (n >= MIN_SECONDS) & np.isfinite(mean) & (mean > 0)
        i = np.searchsorted(P, tt[good])
        hit = (i < len(P)) & (P[np.minimum(i, len(P) - 1)] == tt[good])
        hs[i[hit]] = mean[good][hit]
        src[i[hit]] = 2
    counts = np.bincount(src, minlength=3)
    meta_base = {"version": MODEL_VERSION, "local": local, "variant": model["variant"],
                 "model_months": model.get("months"), "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    k = 0
    for m, v in tabs.items():
        n = len(v[0])
        sl = slice(k, k + n)
        k += n
        path = table_path(root, local, m)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez_compressed(tmp, meta=np.array(json.dumps({**meta_base, "month": m})), t=P[sl],
                            hs=hs[sl].astype(np.float64), src=src[sl],
                            tick_price=tick_price(f.iloc[sl], model["variant"]).astype(np.float32))
        os.replace(tmp, path)
    return {"local": local, "months": len(tabs), "points": int(len(P)), "src": [int(x) for x in counts]}


def _apply_task(a: tuple) -> dict:
    return apply_coin(*a)


def apply(coins: list[str] | None = None, workers: int = 4, root: Path = OUT_ROOT, log=print) -> dict:
    """Every coin with bookDepth tables, in parallel at BelowNormal; per-coin counts to apply_counts.csv."""
    from . import book

    model = json.loads(model_path(root).read_text())
    all_coins = sorted(p.name for p in book.DERIVED.iterdir() if p.is_dir())
    todo = [c for c in all_coins if coins is None or c in coins]
    rows, t0 = [], time.time()
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
        futs = [ex.submit(_apply_task, (c, model, root)) for c in todo]
        for i, fut in enumerate(as_completed(futs), 1):
            rows.append(fut.result())
            if i % 50 == 0 or i == len(todo):
                el = time.time() - t0
                log(f"  apply: {i}/{len(todo)} coins, {el / 60:.1f} min, about {el / i * (len(todo) - i) / 60:.0f} "
                    f"min left", flush=True)
    df = pd.DataFrame([{"coin": r["local"], "months": r["months"], "points": r["points"],
                        **dict(zip(SOURCES, r["src"]))} for r in rows]).sort_values("coin")
    if coins is None:
        df.to_csv(root / "apply_counts.csv", index=False)
    tot = df[list(SOURCES)].sum()
    return {"coins": int(len(df)), "points": int(df["points"].sum()), **{k: int(tot[k]) for k in SOURCES},
            "seconds": round(time.time() - t0)}


_TABLES: dict = {}


def half_spread(coin: str, T, root: Path = OUT_ROOT) -> tuple[float, str]:
    """(half-spread, source) at decision time T, read at the latest half-hour point P <= T like the walk
    (lmap.costs.book.point). Source is measured, fitted or floor; floor (the 2 bp, not measured) also where the
    applied table has no such point."""
    from ..movers.data import local_symbol
    from .book import HALF_SPREAD_FLOOR, _ms

    P = _ms(T) // HALF_MS * HALF_MS
    month = pd.Timestamp(P - MIN_MS, unit="ms", tz="UTC").strftime("%Y-%m")
    key = (str(root), local_symbol(coin), month)
    if key not in _TABLES:
        path = table_path(root, key[1], month)
        if path.exists():
            with np.load(path, allow_pickle=False) as z:
                if json.loads(str(z["meta"])).get("version") != MODEL_VERSION:
                    raise RuntimeError(f"{path} is version {json.loads(str(z['meta'])).get('version')}, not "
                                       f"{MODEL_VERSION}: run lmap.costs.spread apply")
                _TABLES[key] = (z["t"], z["hs"], z["src"])
        else:
            _TABLES[key] = None
        if len(_TABLES) > 512:
            _TABLES.pop(next(iter(_TABLES)))
    tab = _TABLES[key]
    if tab is None:
        return HALF_SPREAD_FLOOR, "floor"
    t, hs, src = tab
    i = np.searchsorted(t, P)
    if i >= len(t) or t[i] != P:
        return HALF_SPREAD_FLOOR, "floor"
    return float(hs[i]), SOURCES[int(src[i])]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="lmap.costs.spread")
    sub = ap.add_subparsers(dest="cmd", required=True)
    tk = sub.add_parser("ticker", help="reduce every stale b8 bookTicker day, at BelowNormal")
    tk.add_argument("--coins", nargs="*")
    tk.add_argument("--workers", type=int, default=4)
    tm = sub.add_parser("time", help="reduce one bookTicker day in this process and time it")
    tm.add_argument("coin")
    tm.add_argument("date")
    sm = sub.add_parser("sample", help="model inputs at every measured b8 point -> sample.csv.gz")
    sm.add_argument("--workers", type=int, default=4)
    sub.add_parser("select", help="cross-validate both variants on the fit months only -> select.json")
    sub.add_parser("heldout", help="fit on the fit months, score the held-out months once -> heldout.json")
    sub.add_parser("fit", help="the production model on every sample month, chosen variant -> model.json")
    ap_ = sub.add_parser("apply", help="the half-spread table for every bookDepth month, at BelowNormal")
    ap_.add_argument("--coins", nargs="*")
    ap_.add_argument("--workers", type=int, default=4)
    sh = sub.add_parser("show", help="the half-spread and its source at one time")
    sh.add_argument("coin")
    sh.add_argument("T")
    a = ap.parse_args(argv)

    def load_sample() -> pd.DataFrame:
        return pd.read_csv(OUT_ROOT / "sample.csv.gz", dtype={"coin": str, "date": str, "month": str})

    def save(name: str, obj: dict) -> None:
        (OUT_ROOT / name).write_text(json.dumps(obj, indent=1, default=str))
        print(json.dumps(obj, indent=1, default=str), flush=True)

    if a.cmd == "ticker":
        print(json.dumps(build_ticker(a.coins, a.workers), indent=1), flush=True)
    elif a.cmd == "sample":
        df = sample_table(workers=a.workers)
        save("sample_summary.json", {"ticker_qa": ticker_qa(), "points": int(len(df)),
                                     "coins": int(df["coin"].nunique()),
                                     "coin_days": int(df[["coin", "date"]].drop_duplicates().shape[0]),
                                     "inputs_complete": {v: int(design(df, v)[1].sum()) for v in VARIANTS},
                                     "tick_check": tick_check(df)})
    elif a.cmd == "select":
        _worker_init()
        save("select.json", select(load_sample()))
    elif a.cmd == "heldout":
        _worker_init()
        variant = json.loads((OUT_ROOT / "select.json").read_text())["chosen"]
        out, per = held_out(load_sample(), variant)
        per.to_csv(OUT_ROOT / "heldout_by_coin.csv", index=False)
        save("heldout.json", out)
    elif a.cmd == "fit":
        _worker_init()
        df = load_sample()
        variant = json.loads((OUT_ROOT / "select.json").read_text())["chosen"]
        mdl = fit(df[df["month"].isin(FIT_MONTHS + HELD_OUT_MONTHS)], variant)
        model_path().write_text(json.dumps(mdl, indent=1))
        print(json.dumps({k: v for k, v in mdl.items() if k != "offsets"}, indent=1))
    elif a.cmd == "apply":
        print(json.dumps(apply(a.coins, a.workers), indent=1), flush=True)
    elif a.cmd == "show":
        hs, src = half_spread(a.coin, a.T)
        print(f"{a.coin} at {a.T}: half-spread {hs * 1e4:.3f} bp ({src})")
    elif a.cmd == "time":
        _worker_init()
        f = [x for x in ticker_listing().get(a.coin, []) if x[0] == a.date][0]
        path = ticker_path(OUT_ROOT, a.coin, a.date)
        if path.exists():
            path.unlink()
        t0 = time.time()
        q = build_ticker_day(a.coin, a.date, f[1], f[2])
        el = time.time() - t0
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            n, mean = z["n"], z["mean"]
        print(json.dumps({**q, "seconds": round(el, 2), "zip_bytes": f[2], "qa": meta["qa"],
                          "points_measured": int((n >= MIN_SECONDS).sum()),
                          "half_spread_bp_median_point": round(float(np.nanmedian(mean)) * 1e4, 4)}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
