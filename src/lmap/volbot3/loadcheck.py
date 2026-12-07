"""volbot3 load check ([volbot3.data].load_check), after the download and before any input is computed.

Per dataset: files and coins by year (names only), missing days (from names: inside each coin's first-to-last span,
and Vision-listed files not on disk), and from a seeded sample of files opened in memory: the columns, whether there
is a header, the stamp format and spacing, stamps outside the file's day, and for bookDepth the percentage levels
and whether notional grows with |percentage| on every snapshot (cumulative) or not (per band). Then the share of
volbot's rows in 2023-24 (row keys only, lmap.volbot3.inputs.row_keys) inside the coverage rule.

For amendments a2 and a3 it also counts, in the sampled bookDepth files, the frozen sides (1% and 2% notional equal)
and the stuck side-windows (at least half of the clean snapshots repeat the previous 1% value); counts only, the rules
themselves are applied by the cache and the inputs.

No input, signal, target or return is computed. If the +-1% or +-2% bookDepth level is missing, the result says
levels_ok false and the cache and runs refuse until a dated amendment changes the book rule.

Cumulative or per band, decided here before any depth is used: on each sampled snapshot and side, notional ordered by
|percentage| either never falls (consistent with cumulative) or falls somewhere (impossible for cumulative). If at most
0.1% of the sampled side-snapshots fall: cumulative. If at least 1% fall: per band. In between: undecided, and the
cache refuses (an amendment decides).
"""
from __future__ import annotations

import json
import time
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from ..config import DATA, RAW, ROOT
from ..movers.data import DAY_MS, HOUR_MS, local_symbol, ms
from ..volbot.data import load
from . import files as Fi
from .cache import PCT_TOL, frozen_sides, reduce_book_file, snapshot_values
from .inputs import coverage, row_keys, stuck_mask

LOAD_CHECK = ROOT / "volbot3" / "load_check.json"
LISTING = DATA / "dataplan" / "listing.jsonl"
VISION_DS = {"metrics": "metrics", "premium": "premium_1h", "book": "bookDepth"}
CUMULATIVE_MAX_FALL, PER_BAND_MIN_FALL = 0.001, 0.01
REQUIRED_LEVELS = (-2.0, -1.0, 1.0, 2.0)


def _gaps(dates: list[str], monthly: bool) -> int:
    """Days (or months) inside the coin's first-to-last span without a file."""
    if len(dates) < 2:
        return 0
    unit = "datetime64[M]" if monthly else "datetime64[D]"
    a = np.array(dates, dtype=unit).astype(np.int64)
    return int(a[-1] - a[0] + 1 - np.unique(a).size)


def _vision_listed(ds: str, last_day: str, first_day: str) -> dict[str, set]:
    if not LISTING.exists():
        return {}
    out = defaultdict(set)
    for line in LISTING.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["ds"] != VISION_DS[ds]:
            continue
        loc = local_symbol(r["vsym"])
        for nm in r["names"]:
            local = loc + nm[len(r["vsym"]):] if nm.startswith(r["vsym"] + "-") else nm
            dt = Fi.file_date(ds, local)
            if dt and Fi.within(ds, dt, last_day) and dt >= first_day[:len(dt)]:
                out[loc].add(dt)
    return out


def _names_part(ds: str, idx: dict, last_day: str, first_day: str) -> dict:
    monthly = not Fi.DAILY[ds]
    by_year = Counter()
    coins_by_year = defaultdict(set)
    firsts = []
    for loc, fs in idx.items():
        firsts.append(fs[0][0])
        for dt, _, _ in fs:
            by_year[dt[:4]] += 1
            coins_by_year[dt[:4]].add(loc)
    firsts.sort()
    listed = _vision_listed(ds, last_day, first_day)
    on_disk = {loc: {f[0] for f in fs} for loc, fs in idx.items()}
    not_on_disk = {loc: len(dts - on_disk.get(loc, set())) for loc, dts in listed.items()}
    return {"coins": len(idx), "files": sum(len(v) for v in idx.values()),
            "files_by_year": dict(sorted(by_year.items())),
            "coins_by_year": {y: len(c) for y, c in sorted(coins_by_year.items())},
            "first_date": firsts[0] if firsts else None,
            "median_coin_first_date": firsts[len(firsts) // 2] if firsts else None,
            "gaps_inside_coin_span": sum(_gaps([f[0] for f in fs], monthly) for fs in idx.values()),
            "coins_with_gaps": sum(1 for fs in idx.values() if _gaps([f[0] for f in fs], monthly)),
            "vision_listed_not_on_disk": {"files": int(sum(not_on_disk.values())),
                                          "coins": int(sum(1 for v in not_on_disk.values() if v)),
                                          "listing_found": bool(listed)} if LISTING.exists() else None}


def _sample(idx: dict, k: int, seed: int) -> list[tuple[str, str, str]]:
    """k files spread over years: (local, date, name), seeded."""
    rng = np.random.default_rng(seed)
    by_year = defaultdict(list)
    for loc, fs in sorted(idx.items()):
        for dt, nm, _ in fs:
            by_year[dt[:4]].append((loc, dt, nm))
    years = sorted(by_year)
    out = []
    for y in years:
        pool = by_year[y]
        take = min(len(pool), max(1, k // max(len(years), 1)))
        for i in rng.choice(len(pool), size=take, replace=False):
            out.append(pool[int(i)])
    return out


def _stamp_format(raw: pd.Series) -> str:
    if pd.api.types.is_numeric_dtype(raw):
        v = pd.to_numeric(raw, errors="coerce").dropna()
        return "epoch us" if len(v) and v.median() > 1e14 else "epoch ms"
    s = raw.astype(str)
    ok = pd.to_datetime(s, format=Fi.STAMP_FORMAT, errors="coerce").notna().mean() if len(s) else 0.0
    return f"text {Fi.STAMP_FORMAT} ({ok:.1%} parse)"


def _metrics_sample(sample, last_day) -> dict:
    cols, formats, header = Counter(), Counter(), Counter()
    rows = unparsed = on5 = outside = 0
    spacing = Counter()
    bad = []
    for loc, dt, nm in sample:
        p = RAW / Fi.FOLDER["metrics"] / nm
        try:
            raw = Fi.read_zip_csv(p)
            df, q = Fi.read_metrics(p, last_day)
        except Exception as e:
            bad.append(f"{nm}: {type(e).__name__}")
            continue
        cols[tuple(raw.columns)] += 1
        header[q["header"]] += 1
        formats[_stamp_format(raw.iloc[:, 0] if not q["header"] else raw["create_time"])] += 1
        rows += q["rows"]
        unparsed += q["unparsed"]
        t = np.sort(df["t"].to_numpy(np.int64))
        on5 += int((t % 300_000 == 0).sum())
        d0 = ms(dt)
        outside += int(((t < d0) | (t >= d0 + DAY_MS)).sum())
        u = np.unique(t)
        for k, v in Counter(np.diff(u) // 1000).most_common(3):
            spacing[f"{k} s"] += v
    return {"sampled_files": len(sample), "bad_files": bad, "columns": {", ".join(k): v for k, v in cols.items()},
            "header_share": header[True] / max(sum(header.values()), 1), "stamp_formats": dict(formats),
            "rows": rows, "unparsed_stamps": unparsed, "on_5min_grid_share": on5 / max(rows - unparsed, 1),
            "stamps_outside_file_day": outside, "spacing_most_common": dict(spacing.most_common(5)),
            "used_columns_present": all(all(c in k for c in Fi.METRICS_USED) for k in cols) if cols else False}


def _premium_sample(sample, last_day) -> dict:
    rows = unparsed = on_hour = outside = 0
    units, spacing = Counter(), Counter()
    bad = []
    for loc, dt, nm in sample:
        p = RAW / Fi.FOLDER["premium"] / nm
        try:
            raw = Fi.read_zip_csv(p, Fi.KLINE_COLS)
            df, q = Fi.read_premium(p, last_day)
        except Exception as e:
            bad.append(f"{nm}: {type(e).__name__}")
            continue
        units[_stamp_format(raw["open_time"])] += 1
        rows += q["rows"]
        unparsed += q["unparsed"]
        t = np.sort(df["t"].to_numpy(np.int64))
        on_hour += int((t % HOUR_MS == 0).sum())
        m0 = ms(dt + "-01")
        m1 = ms((pd.Timestamp(dt + "-01") + pd.offsets.MonthBegin(1)).strftime("%Y-%m-%d"))
        outside += int(((t < m0) | (t >= m1)).sum())
        for k, v in Counter(np.diff(np.unique(t)) // 1000).most_common(2):
            spacing[f"{k} s"] += v
    return {"sampled_files": len(sample), "bad_files": bad, "open_time_units": dict(units), "rows": rows,
            "unparsed_stamps": unparsed, "on_hour_grid_share": on_hour / max(rows - unparsed, 1),
            "stamps_outside_file_month": outside, "spacing_most_common": dict(spacing.most_common(3))}


def _book_sample(sample, last_day) -> dict:
    cols, formats, header, level_sets = Counter(), Counter(), Counter(), Counter()
    rows = unparsed = outside = 0
    spacing = Counter()
    side_snaps = side_falls = depth_falls = 0
    per_window = []
    bad = []
    frozen_n, frozen_files = Counter(), []
    stuck_n, stuck_files = Counter(), []
    for loc, dt, nm in sample:
        p = RAW / Fi.FOLDER["book"] / nm
        try:
            raw = Fi.read_zip_csv(p)
            df, q = Fi.read_book(p, last_day)
        except Exception as e:
            bad.append(f"{nm}: {type(e).__name__}")
            continue
        cols[tuple(raw.columns)] += 1
        header[q["header"]] += 1
        formats[_stamp_format(raw["timestamp"] if q["header"] else raw.iloc[:, 0])] += 1
        rows += q["rows"]
        unparsed += q["unparsed"]
        d0 = ms(dt)
        t = df["t"].to_numpy(np.int64)
        outside += int(((t < d0) | (t >= d0 + DAY_MS)).sum())
        level_sets[tuple(sorted(np.round(np.unique(df["pct"].to_numpy(float)), 6)))] += 1
        u = np.unique(t)
        for k, v in Counter(np.diff(u) // 1000).most_common(3):
            spacing[f"{k} s"] += v
        inside = u[(u >= d0) & (u < d0 + DAY_MS) & (u % 1_800_000 <= 1_740_000)]
        if inside.size:
            per_window += list(np.bincount(((inside - d0) // 1_800_000).astype(int), minlength=48))
        # does notional (and depth) ever fall with |percentage| on a side of a snapshot?
        for sign in (1, -1):
            s = df[np.sign(df["pct"]) == sign].assign(a=lambda x: x["pct"].abs()).sort_values(["t", "a"])
            if not len(s):
                continue
            same = s["t"].to_numpy()[1:] == s["t"].to_numpy()[:-1]
            dn = np.diff(s["notional"].to_numpy(float))
            dd = np.diff(s["depth"].to_numpy(float))
            fall = pd.Series(same & (dn < 0)).groupby(s["t"].to_numpy()[1:]).any()
            dfall = pd.Series(same & (dd < 0)).groupby(s["t"].to_numpy()[1:]).any()
            side_snaps += int(s["t"].nunique())
            side_falls += int(fall.sum())
            depth_falls += int(dfall.sum())
        # amendment a2's fault count (a side's 1% and 2% values equal), on cumulative values; reported, not a rule here
        v = snapshot_values(df[(t >= d0) & (t < d0 + DAY_MS)], "cumulative", [])
        fa, fb = frozen_sides(v)
        frozen_n["ask"] += int(fa.sum())
        frozen_n["bid"] += int(fb.sum())
        frozen_n["snapshots"] += int(len(v))
        if fa.any() or fb.any():
            frozen_files.append(f"{nm}: asks {int(fa.sum())}, bids {int(fb.sum())} of {len(v)}")
        # amendment a3's count: half-hour side-windows with at least half of their clean snapshots stuck
        part, _ = reduce_book_file(df, d0, "cumulative", [])
        sm = stuck_mask(part["cnt"], part["stuck"])
        for side, col in (("ask", 0), ("bid", 2)):
            stuck_n[f"{side}_windows"] += int((part["cnt"][:, col] > 0).sum())
            stuck_n[f"{side}_stuck"] += int(sm[:, col].sum())
        if sm.any():
            stuck_files.append(f"{nm}: asks {int(sm[:, 0].sum())}, bids {int(sm[:, 2].sum())} of {len(part['t'])}")
    union = sorted({lv for ls in level_sets for lv in ls})
    levels_ok = all(any(abs(lv - r) < PCT_TOL for lv in union) for r in REQUIRED_LEVELS)
    in_every = all(all(any(abs(lv - r) < PCT_TOL for lv in ls) for r in REQUIRED_LEVELS) for ls in level_sets)
    fall_share = side_falls / side_snaps if side_snaps else None
    if fall_share is None:
        mode = None
    elif fall_share <= CUMULATIVE_MAX_FALL:
        mode = "cumulative"
    elif fall_share >= PER_BAND_MIN_FALL:
        mode = "per_band"
    else:
        mode = "undecided"
    pw = np.array(per_window)
    return {"sampled_files": len(sample), "bad_files": bad, "columns": {", ".join(k): v for k, v in cols.items()},
            "header_share": header[True] / max(sum(header.values()), 1), "stamp_formats": dict(formats),
            "rows": rows, "unparsed_rows": unparsed, "stamps_outside_file_day": outside,
            "spacing_most_common": dict(spacing.most_common(5)),
            "level_sets": {", ".join(f"{x:g}" for x in k): v for k, v in level_sets.most_common(10)},
            "levels": union, "levels_ok": bool(levels_ok and level_sets), "required_levels_in_every_file": bool(in_every),
            "side_snapshots": side_snaps, "side_snapshots_where_notional_falls": side_falls,
            "side_snapshots_where_depth_falls": depth_falls, "notional_fall_share": fall_share, "mode": mode,
            "snapshots_per_window": {"median": float(np.median(pw)) if pw.size else None,
                                     "share_at_least_30": float((pw >= 30).mean()) if pw.size else None,
                                     "windows": int(pw.size)},
            "frozen_sides_a2": {"snapshots": frozen_n["snapshots"], "ask": frozen_n["ask"], "bid": frozen_n["bid"],
                                "files_with_any": len(frozen_files), "files": frozen_files[:30]},
            "stuck_windows_a3": {**{k: stuck_n[k] for k in ("ask_windows", "ask_stuck", "bid_windows", "bid_stuck")},
                                 "files_with_any": len(stuck_files), "files": stuck_files[:30]}}


def run(last_day: str = "2024-12-31", first_day: str = "2023-01-01", sample: int = 300, seed: int = 0,
        with_rows: bool = True, log=print) -> dict:
    t_start = time.time()
    res = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "last_day": last_day, "first_day": first_day,
           "sample_per_dataset": sample, "seed": seed, "datasets": {}}
    idxs = {}
    for ds in Fi.DATASETS:
        idx = Fi.listing(ds, last_day)
        idxs[ds] = idx
        part = _names_part(ds, idx, last_day, "0000-00-00")
        smp = _sample(idx, sample, seed)
        part.update({"metrics": _metrics_sample, "premium": _premium_sample, "book": _book_sample}[ds](smp, last_day))
        res["datasets"][ds] = part
        log(f"  {ds}: {part['coins']} coins, {part['files']:,} files, {time.time() - t_start:.0f} s")
    if with_rows:
        d = load(last_day)
        t0 = d.p.t0
        T, j = row_keys(d, T_min=int((ms(first_day) - t0) // HOUR_MS))
        files = {ds: {s: [f[0] for f in v] for s, v in Fi.by_symbol(idxs[ds], d.p.symbols).items()} for ds in Fi.DATASETS}
        cov = coverage(T, j, t0, d.p.symbols, files)
        cov_nb = coverage(T, j, t0, d.p.symbols, files, use_book=False)
        yr = pd.to_datetime(t0 + T.astype(np.int64) * HOUR_MS, unit="ms", utc=True).year.to_numpy()
        res["coverage"] = {str(y): {"volbot_rows": int((yr == y).sum()), "covered": int((cov & (yr == y)).sum()),
                                    "share": float(cov[yr == y].mean()) if (yr == y).any() else None,
                                    "share_without_book_part": float(cov_nb[yr == y].mean()) if (yr == y).any() else None}
                           for y in np.unique(yr)}
    res["seconds"] = round(time.time() - t_start)
    b = res["datasets"]["book"]
    res["verdict"] = ("stop: the +-1% or +-2% bookDepth level is missing; the book rule needs a dated amendment"
                      if not b["levels_ok"] else
                      f"stop: cumulative or per band is {b['mode']}; an amendment decides" if b["mode"] not in
                      ("cumulative", "per_band") else f"ok: bookDepth notional is {b['mode']}")
    return res


def write(res: dict) -> None:
    LOAD_CHECK.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
