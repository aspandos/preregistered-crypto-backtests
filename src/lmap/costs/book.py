"""Per-coin trading cost from Binance Vision bookDepth (docs/data-plan.md, "First use of bookDepth"). Built 30
Nov 2026.

Cost per side, three parts reported apart (`cost`):
- taker fee: the movers fee (lmap.movers.engine.Costs.fee, 5 bp), unchanged;
- half-spread: from lmap.costs.spread (3 Dec 2026), labelled measured (a b8 bookTicker day), fitted (the model on
  depth, volatility and tick/price) or floor (the movers' 2 bp, not measured, where an input is missing);
- walk: the average price offset of a market order of Q USDT walking one side of the book (`slippage`).

Table (`build`, one pass over the verified zips, BelowNormal): data/derived/bookdepth/<local>/<YYYY-MM>.npz per coin
and month of the source files. For each half-hour point P (:00, :30) and each level in LEVELS it holds the median and
the count of the cumulative notional over the snapshots stamped in [P - 30 min, P - 1 min]. Rules, shared with
volbot3's cache (`lmap.volbot3.cache.reduce_book_file`, checked by an agreement test; this reducer is written apart
on purpose, so the check means something):
- a snapshot at s goes to the point (s // 30 min + 1) x 30 min only if s % 30 min <= 29 min;
- only snapshots inside their file's UTC day count, so each point comes from one daily file (the 00:00 point from
  the previous day's file);
- for a duplicate (stamp, level) the last row wins; a negative or non-numeric notional is empty;
- a level matches within 1e-6 (in percent); other levels are counted and not used;
- the 30-snapshot validity rule is applied when a point is read, not in the table.

Faulty sides (version 2, 2 Dec 2026; docs/data-plan.md, "Frozen and stuck sides"). Vision's bookDepth has runs where
one side of the book sticks at a small constant (found by the liquidity study, `lmap.liquidity.past.frozen`):
- frozen: a snapshot whose 1% and 2% values on a side are equal (within 1e-6 relative + 1 USDT). That side of the
  snapshot is left out of every level's median and count, so a mostly frozen window falls under the 30-snapshot rule;
- stuck: a snapshot whose 1% value on a side equals the previous snapshot's exactly (the same fault after the 2% value
  has come back). Counted per point and side; a side whose clean snapshots are at least half stuck isn't measured.
Both are judged inside the point's own window, never from later rows, and on every coin. These two rules differ from
volbot3's reducer on purpose; on days without the fault the two still agree (`check`).

Reading at decision time T uses the latest point P <= T, so nothing stamped at or after T is read.
Raw zips are untrusted: read in memory with lmap.load.read_zip_csv (one CSV member, size-capped, never extracted);
unparsable rows are dropped and counted. Anything published from the table is CC BY-NC-SA 4.0 with credit to
Binance Vision.
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import DATA, RAW
from ..load import read_zip_csv

LEVELS = np.array([-5.0, -4.0, -3.0, -2.0, -1.0, -0.2, 0.2, 1.0, 2.0, 3.0, 4.0, 5.0])
PCT_TOL = 1e-6
MIN_MS, HALF_MS, DAY_MS = 60_000, 1_800_000, 86_400_000
MIN_SNAPSHOTS = 30
FROZEN_REL, FROZEN_ABS = 1e-6, 1.0   # lmap.liquidity.past.frozen's tolerance
STUCK_SHARE = 0.5                    # windows split at 0 and near 1 (measured 2 Dec 2026); 0.5 sits in the gap
SIDE_LEVELS = ((-1.0, -2.0), (1.0, 2.0))   # side 0 bids, side 1 asks: the 1% and 2% levels
VERSION = 2
DAY_KEYS = ("snapshots_bid", "snapshots_ask", "frozen_bid", "frozen_ask", "stuck_bid", "stuck_ask")
FOLDER = RAW / "dp_bookDepth"
DERIVED = DATA / "derived" / "bookdepth"
NAME_RE = re.compile(r"^(?P<s>[A-Za-z0-9_]+)-bookDepth-(?P<d>\d{4}-\d\d-\d\d)\.zip$")
COLS = ["timestamp", "percentage", "depth", "notional"]
HALF_SPREAD_FLOOR = 0.0002   # the movers' floor (lmap.movers.engine.Costs.floor), not measured


# ---------------------------------------------------------------------------------------------- one file
def _stamps(x: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Epoch ms and a parsed mask. Text is 'YYYY-MM-DD HH:MM:SS' UTC; numbers are epoch ms (or us, divided)."""
    if pd.api.types.is_numeric_dtype(x):
        v = pd.to_numeric(x, errors="coerce").to_numpy(float)
        ok = np.isfinite(v)
        out = np.where(ok, v, 0).astype(np.int64)
        out = np.where(out >= 10**14, out // 1000, out)
        return out, ok
    t = pd.to_datetime(x.astype(str), format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce")
    ok = ~t.isna().to_numpy()
    out = np.zeros(len(x), np.int64)
    # unit-safe: newer pandas parses text to us or s resolution, so astype(int64) isn't ns
    out[ok] = ((t[ok] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)).to_numpy(np.int64)
    return out, ok


def read_file(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """One daily zip -> stamp (ms), percentage, notional; rows with an unparsed stamp or percentage dropped."""
    df = read_zip_csv(path)
    header = all(c in df.columns for c in COLS)
    if not header:
        if not str(df.columns[0]).strip()[:1].isdigit():
            raise ValueError(f"{path.name}: header {list(df.columns)} lacks {COLS}")
        df = read_zip_csv(path, COLS)
    t, ok = _stamps(df["timestamp"])
    pct = pd.to_numeric(df["percentage"], errors="coerce").to_numpy(float)
    notional = pd.to_numeric(df["notional"], errors="coerce").to_numpy(float)
    ok &= np.isfinite(pct)
    return t[ok], pct[ok], notional[ok], {"rows": int(len(df)), "unparsed": int((~ok).sum()), "header": int(header)}


def reduce_file(t: np.ndarray, pct: np.ndarray, notional: np.ndarray, day0: int) -> tuple[dict, dict]:
    """One file's rows -> its half-hour points: t (k,), med (k, len(LEVELS)), cnt (k, len(LEVELS))."""
    n = len(t)
    dist = np.abs(pct[:, None] - LEVELS[None, :]) if n else np.zeros((0, len(LEVELS)))
    li = dist.argmin(axis=1) if n else np.zeros(0, np.int64)
    known = dist[np.arange(n), li] < PCT_TOL if n else np.zeros(0, bool)
    in_day = (t >= day0) & (t < day0 + DAY_MS)
    keep = in_day & known
    qa = {"outside_day": int((~in_day).sum()), "unknown_level": int((in_day & ~known).sum())}
    t, li, v = t[keep], li[keep], notional[keep].astype(float)
    # duplicate (stamp, level): the last row wins
    key = t * 16 + li
    _, first_in_rev = np.unique(key[::-1], return_index=True)
    last = np.sort(len(key) - 1 - first_in_rev)
    qa["duplicates"] = int(len(key) - len(last))
    t, li, v = t[last], li[last], v[last]
    bad = ~np.isfinite(v) | (v < 0)
    qa["empty_notional"] = int(bad.sum())
    v[bad] = np.nan
    # per snapshot and side: has a 1% value, frozen (1% == 2%), stuck (1% as in the previous snapshot)
    stamps, pos = np.unique(t, return_inverse=True)
    has, frz, stk = (np.zeros((len(stamps), 2), bool) for _ in range(3))
    for s, (l1, l2) in enumerate(SIDE_LEVELS):
        v1, v2 = np.full(len(stamps), np.nan), np.full(len(stamps), np.nan)
        for arr, lv in ((v1, l1), (v2, l2)):
            m = li == int(np.flatnonzero(np.abs(LEVELS - lv) < PCT_TOL)[0])
            arr[pos[m]] = v[m]
        has[:, s] = np.isfinite(v1)
        frz[:, s] = has[:, s] & np.isfinite(v2) & (np.abs(v1 - v2) <= FROZEN_REL * np.abs(v2) + FROZEN_ABS)
        stk[1:, s] = has[1:, s] & (v1[1:] == v1[:-1]) & ~frz[1:, s]
    side = (LEVELS[li] > 0).astype(np.int64)
    gone = frz[pos, side]
    v[gone] = np.nan                                  # a frozen side leaves the median and the count
    qa["frozen_rows"] = int(gone.sum())
    for s, name in enumerate(("bid", "ask")):
        qa[f"snapshots_{name}"] = int(has[:, s].sum())
        qa[f"frozen_{name}"] = int(frz[:, s].sum())
        qa[f"stuck_{name}"] = int(stk[:, s].sum())
    inside = t % HALF_MS <= HALF_MS - MIN_MS
    qa["in_last_minute"] = int((~inside).sum())
    b = (t[inside] // HALF_MS + 1) * HALF_MS
    li, v = li[inside], v[inside]
    points = np.unique(b)
    med = np.full((len(points), len(LEVELS)), np.nan)
    cnt = np.zeros((len(points), len(LEVELS)), np.int16)
    sides = {k: np.zeros((len(points), 2), np.int16) for k in ("sn", "frz", "stk")}
    if len(points):
        g = pd.DataFrame({"b": b, "li": li, "v": v}).groupby(["b", "li"])["v"]
        stats = g.agg(["median", "count"])
        rows = np.searchsorted(points, stats.index.get_level_values(0).to_numpy(np.int64))
        cols = stats.index.get_level_values(1).to_numpy(np.int64)
        med[rows, cols] = stats["median"].to_numpy(float)
        cnt[rows, cols] = stats["count"].to_numpy(np.int16)
        s_in = stamps % HALF_MS <= HALF_MS - MIN_MS
        s_rows = np.searchsorted(points, (stamps[s_in] // HALF_MS + 1) * HALF_MS)
        for k, flags in (("sn", has), ("frz", frz), ("stk", stk)):
            np.add.at(sides[k], s_rows, flags[s_in].astype(np.int16))
    qa["levels_02"] = int(np.isin(li, np.flatnonzero(np.abs(np.abs(LEVELS) - 0.2) < PCT_TOL)).any())
    return {"t": points.astype(np.int64), "med": med, "cnt": cnt, **sides}, qa


# ---------------------------------------------------------------------------------------------- table files
def listing(folder: Path = FOLDER) -> dict[str, list[tuple[str, str, int]]]:
    """local symbol -> sorted [(date, name, size)] of the zips with their .zip.ok marker. Names only."""
    out: dict[str, list] = defaultdict(list)
    if not folder.is_dir():
        return {}
    entries = {e.name: e for e in os.scandir(folder)}
    for name, e in entries.items():
        m = NAME_RE.match(name)
        if m and (name[:-4] + ".zip.ok") in entries:
            out[m.group("s")].append((m.group("d"), name, int(e.stat().st_size)))
    for v in out.values():
        v.sort()
    return dict(out)


def path_for(root: Path, local: str, month: str) -> Path:
    return root / local / f"{month}.npz"


def _sources(files: list) -> list[str]:
    return [f"{n}:{s}" for _, n, s in files]


def read_month(path: Path) -> tuple[dict, dict]:
    with np.load(path, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files if k != "meta"}
        meta = json.loads(str(z["meta"]))
    return arrays, meta


def is_fresh(path: Path, files: list) -> bool:
    if not path.exists():
        return False
    try:
        meta = read_month(path)[1]
    except Exception:
        return False
    return meta.get("version") == VERSION and meta.get("sources") == _sources(files)


def build_month(local: str, month: str, files: list, folder: Path = FOLDER, root: Path = DERIVED) -> dict:
    """Write one coin-month table from its daily zips (skipped if fresh). Unreadable zips are skipped and listed."""
    path = path_for(root, local, month)
    if is_fresh(path, files):
        return {"local": local, "month": month, "built": 0, "fresh": 1, "files_read": 0, "bad_files": []}
    t0 = time.time()
    parts, qa, bad, first02, days = [], defaultdict(int), [], None, {}
    for date, name, _ in files:
        try:
            t, pct, notional, rq = read_file(folder / name)
        except Exception as e:                       # an untrusted file that doesn't parse: skipped and listed
            bad.append(f"{name}: {type(e).__name__}")
            continue
        part, fq = reduce_file(t, pct, notional, int(pd.Timestamp(date, tz="UTC").value // 10**6))
        parts.append(part)
        for k, v in {**rq, **fq}.items():
            qa[k] += int(v)
        days[date] = [fq[k] for k in DAY_KEYS]
        if fq["levels_02"] and first02 is None:
            first02 = date
    keys = ("t", "med", "cnt", "sn", "frz", "stk")
    if parts:
        tt = np.concatenate([p["t"] for p in parts])
        order = np.argsort(tt, kind="stable")
        arrays = {k: np.concatenate([p[k] for p in parts])[order] for k in keys}
    else:
        arrays = {"t": np.zeros(0, np.int64), "med": np.zeros((0, len(LEVELS))),
                  "cnt": np.zeros((0, len(LEVELS)), np.int16),
                  **{k: np.zeros((0, 2), np.int16) for k in ("sn", "frz", "stk")}}
    meta = {"version": VERSION, "local": local, "month": month, "sources": _sources(files),
            "levels": LEVELS.tolist(), "first_day_with_0.2": first02, "qa": dict(qa), "bad_files": bad,
            "days": days, "day_keys": list(DAY_KEYS),
            "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t0, 2)}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".tmp.npz")
    np.savez_compressed(tmp, meta=np.array(json.dumps(meta)), **arrays)
    os.replace(tmp, path)
    return {"local": local, "month": month, "built": 1, "fresh": 0, "files_read": len(parts), "bad_files": bad}


def _worker_init() -> None:
    from ..movers.__main__ import below_normal
    below_normal()


def _task(a: tuple) -> dict:
    return build_month(*a)


def build(coins: list[str] | None = None, months: list[str] | None = None, workers: int = 4,
          folder: Path = FOLDER, root: Path = DERIVED, log=print) -> dict:
    """Every stale coin-month table (coins as local names; months as 'YYYY-MM'), in parallel at BelowNormal."""
    idx = listing(folder)
    tasks = []
    for local in sorted(idx) if coins is None else [c for c in coins if c in idx]:
        by_month = defaultdict(list)
        for f in idx[local]:
            by_month[f[0][:7]].append(f)
        tasks += [(local, m, fs, folder, root) for m, fs in sorted(by_month.items()) if months is None or m in months]
    total = {"tasks": len(tasks), "built": 0, "fresh": 0, "files_read": 0, "bad_files": []}
    t0 = time.time()

    def add(q: dict, done: int) -> None:
        for k in ("built", "fresh", "files_read"):
            total[k] += q[k]
        total["bad_files"] += q["bad_files"]
        if done % 200 == 0 or done == len(tasks):
            el = time.time() - t0
            log(f"  {done}/{len(tasks)} coin-months, {total['files_read']:,} files read, {el / 60:.1f} min, about "
                f"{el / done * (len(tasks) - done) / 60:.0f} min left")

    if workers <= 1:
        _worker_init()
        for i, a in enumerate(tasks, 1):
            add(_task(a), i)
    else:
        with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
            for i, fut in enumerate(as_completed([ex.submit(_task, a) for a in tasks]), 1):
                add(fut.result(), i)
    total["seconds"] = round(time.time() - t0)
    return total


# ---------------------------------------------------------------------------------------------- reading
def _ms(T) -> int:
    """Epoch ms from an int (ms) or a timestamp (naive means UTC)."""
    if isinstance(T, (int, np.integer)):
        return int(T)
    ts = pd.Timestamp(T)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return int(ts.value // 10**6)


@functools.lru_cache(maxsize=256)
def _month_table(root: str, local: str, month: str):
    path = path_for(Path(root), local, month)
    if not path.exists():
        return None
    a, meta = read_month(path)
    if meta.get("version") != VERSION:   # an older table has no fault counts: rebuild rather than misread it
        raise RuntimeError(f"{path} is table version {meta.get('version')}, not {VERSION}: run lmap.costs.book build")
    return a["t"], a["med"], a["cnt"], a["sn"], a["frz"], a["stk"]


def side_ok(sn: np.ndarray, frz: np.ndarray, stk: np.ndarray) -> np.ndarray:
    """[bids, asks] measured at a point: at least 30 snapshots left after the frozen ones, and under half of those
    stuck."""
    clean = sn.astype(int) - frz.astype(int)
    return (clean >= MIN_SNAPSHOTS) & (stk.astype(int) < STUCK_SHARE * clean)


def point(coin: str, T, root: Path = DERIVED) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """(med, cnt, ok) at the latest half-hour point P <= T: per level the median and count, and per side [bids, asks]
    whether it is measured (side_ok). None if the table has no such point. P comes from the daily file of the day
    holding P - 1 min, so its month table is that day's month."""
    from ..movers.data import local_symbol

    P = _ms(T) // HALF_MS * HALF_MS
    month = pd.Timestamp(P - MIN_MS, unit="ms", tz="UTC").strftime("%Y-%m")
    tab = _month_table(str(root), local_symbol(coin), month)
    if tab is None:
        return None
    t, med, cnt, sn, frz, stk = tab
    i = np.searchsorted(t, P)
    if i >= len(t) or t[i] != P:
        return None
    return med[i], cnt[i], side_ok(sn[i], frz[i], stk[i])


def walk(p: np.ndarray, d: np.ndarray, q: float) -> float | None:
    """Average price offset, as a fraction, of q USDT filled along one side's cumulative curve: the points (0, 0) and
    (p_i, d_i), p in percent ascending, d cumulative USDT; between two points the notional is spread evenly over
    price. In closed form band by band; inside the first band it is 0.5 x (q / d_1) x p_1. A band where d doesn't
    rise holds nothing (a lower median is clipped). None if q is beyond the last point (the trade doesn't fit)."""
    if q <= 0:
        return 0.0
    x0, d0, acc = 0.0, 0.0, 0.0
    for x1, d1 in zip(np.asarray(p, float) / 100.0, np.asarray(d, float)):
        if d1 > d0:
            take = min(q, d1) - d0
            acc += x0 * take + (x1 - x0) / (d1 - d0) * take * take / 2.0
            if q <= d1:
                return acc / q
            d0 = d1
        x0 = x1
    return None


def _side_sign(side) -> int:
    if side in ("buy", "long", 1, +1):
        return 1
    if side in ("sell", "short", -1):
        return -1
    raise ValueError(f"side must be buy or sell, not {side!r}")


def slippage(coin: str, T, side, Q: float, root: Path = DERIVED) -> float | None:
    """The walk part of the cost per side (a fraction) for a market order of Q USDT at decision time T (epoch ms or
    a UTC timestamp): the asks for a buy, the bids for a sell, read at the latest half-hour point P <= T. Levels with
    fewer than 30 snapshots in the window are left out. None when the side isn't measured there (frozen or stuck),
    no level is valid or Q doesn't fit."""
    pt = point(coin, T, root)
    if pt is None:
        return None
    med, cnt, ok = pt
    sign = _side_sign(side)
    if not ok[int(sign > 0)]:
        return None
    sel = (sign * LEVELS > 0) & (cnt >= MIN_SNAPSHOTS) & np.isfinite(med)
    if not sel.any():
        return None
    p, d = np.abs(LEVELS[sel]), med[sel]
    o = np.argsort(p)
    return walk(p[o], d[o], Q)


@dataclass(frozen=True)
class BookCost:
    fee: float
    half_spread: float
    walk: float
    spread_source: str = "floor"     # measured (a b8 bookTicker day), fitted (lmap.costs.spread) or floor (2 bp)

    @property
    def spread_measured(self) -> bool:
        return self.spread_source == "measured"

    @property
    def total(self) -> float:
        return self.fee + self.half_spread + self.walk


def cost(coin: str, T, side, Q: float, root: Path = DERIVED, spread_root: Path | None = None) -> BookCost | None:
    """Cost per side, parts apart: taker fee + half-spread + walk. The half-spread and its source come from
    lmap.costs.spread's applied table at the same point as the walk: measured, fitted, or the 2 bp floor (not
    measured) where the table has no value. None as slippage."""
    from ..movers.engine import Costs
    from . import spread

    w = slippage(coin, T, side, Q, root)
    if w is None:
        return None
    hs, src = spread.half_spread(coin, T, spread_root or spread.OUT_ROOT)
    return BookCost(fee=Costs.fee, half_spread=hs, walk=w, spread_source=src)


# ---------------------------------------------------------------------------------------------- checks and CLI
def check_against_volbot3(local: str, date: str, folder: Path = FOLDER) -> dict:
    """On one real daily file: this reducer's +-1% and +-2% medians and counts against volbot3's cache reducer."""
    from ..volbot3 import cache as vc
    from ..volbot3 import files as vf

    path = folder / f"{local}-bookDepth-{date}.zip"
    day0 = int(pd.Timestamp(date, tz="UTC").value // 10**6)
    t, pct, notional, _ = read_file(path)
    mine, _ = reduce_file(t, pct, notional, day0)
    df, _ = vf.read_book(path, "2099-12-31")
    theirs, _ = vc.reduce_book_file(df, day0, "cumulative", [float(x) for x in LEVELS])
    cols = [int(np.flatnonzero(np.abs(LEVELS - v) < PCT_TOL)[0]) for v in (1.0, 2.0, -1.0, -2.0)]
    rows = np.searchsorted(mine["t"], theirs["t"])
    found = (rows < len(mine["t"])) & (mine["t"][np.minimum(rows, len(mine["t"]) - 1)] == theirs["t"])
    rows = rows[found]
    m_med, m_cnt = mine["med"][rows][:, cols], mine["cnt"][rows][:, cols]
    t_med, t_cnt = theirs["med"][found], theirs["cnt"][found]
    same_med = np.allclose(m_med, t_med, rtol=1e-12, atol=1e-6, equal_nan=True)
    return {"file": path.name, "points_volbot3": int(len(theirs["t"])), "points_found": int(found.sum()),
            "medians_equal": bool(same_med), "counts_equal": bool((m_cnt == t_cnt).all())}


def faults(root: Path = DERIVED, share: float = 0.05) -> dict:
    """The fault list for every coin, from the built tables' day counts: data/derived/bookdepth/faults.csv with a row
    per coin-day where a side is at least `share` frozen or stuck (the liquidity study's 5% for its 50 coins)."""
    rows = []
    for path in sorted(root.glob("*/*.npz")):
        meta = read_month(path)[1]
        if meta.get("version") != VERSION:
            continue
        for day, vals in meta["days"].items():
            d = dict(zip(meta["day_keys"], vals))
            r = {"coin": meta["local"], "day": day}
            for s in ("bid", "ask"):
                n = max(d[f"snapshots_{s}"], 1)
                r[f"frozen_{s}"] = round(d[f"frozen_{s}"] / n, 4)
                r[f"stuck_{s}"] = round(d[f"stuck_{s}"] / n, 4)
            if max(r[k] for k in r if k[:3] in ("fro", "stu")) >= share:
                rows.append(r)
    df = pd.DataFrame(rows, columns=["coin", "day", "frozen_bid", "frozen_ask", "stuck_bid", "stuck_ask"])
    df.to_csv(root / "faults.csv", index=False)
    frozen = df[(df["frozen_bid"] >= share) | (df["frozen_ask"] >= share)]
    return {"file": str(root / "faults.csv"), "coin_days": int(len(df)), "coin_days_frozen": int(len(frozen)),
            "coins_frozen": int(frozen["coin"].nunique()), "coin_days_stuck_only": int(len(df) - len(frozen))}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="lmap.costs.book")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="every stale coin-month table, at BelowNormal")
    b.add_argument("--coins", nargs="*")
    b.add_argument("--months", nargs="*")
    b.add_argument("--workers", type=int, default=4)
    tm = sub.add_parser("time", help="build one coin-month in this process and time it")
    tm.add_argument("coin")
    tm.add_argument("month")
    c = sub.add_parser("check", help="agreement with volbot3's reducer on real daily files")
    c.add_argument("coin")
    c.add_argument("dates", nargs="+")
    f = sub.add_parser("faults", help="coin-days with frozen or stuck sides, every coin, from the built tables")
    f.add_argument("--share", type=float, default=0.05)
    s = sub.add_parser("show", help="cost parts for one trade")
    s.add_argument("coin")
    s.add_argument("T")
    s.add_argument("side")
    s.add_argument("Q", type=float)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(json.dumps(build(a.coins, a.months, a.workers), indent=1))
    elif a.cmd == "time":
        from ..movers.__main__ import below_normal
        below_normal()
        files = [f for f in listing().get(a.coin, []) if f[0][:7] == a.month]
        path = path_for(DERIVED, a.coin, a.month)
        if path.exists():
            path.unlink()
        t0 = time.time()
        q = build_month(a.coin, a.month, files)
        el = time.time() - t0
        meta = read_month(path)[1]
        print(json.dumps({**q, "seconds": round(el, 2), "per_file_s": round(el / max(len(files), 1), 4),
                          "qa": meta["qa"], "first_day_with_0.2": meta["first_day_with_0.2"],
                          "table_bytes": path.stat().st_size}, indent=1))
    elif a.cmd == "check":
        for d in a.dates:
            print(json.dumps(check_against_volbot3(a.coin, d)))
    elif a.cmd == "faults":
        print(json.dumps(faults(share=a.share), indent=1))
    elif a.cmd == "show":
        r = cost(a.coin, a.T, a.side, a.Q)
        print("no measured cost" if r is None else
              f"fee {r.fee * 1e4:.2f} bp + half-spread {r.half_spread * 1e4:.2f} bp ({r.spread_source}) + walk "
              f"{r.walk * 1e4:.3f} bp = {r.total * 1e4:.2f} bp a side")


if __name__ == "__main__":
    main(sys.argv[1:])
