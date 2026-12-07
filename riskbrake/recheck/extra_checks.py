"""Two checks the real periods can't give, for the risk-brake recheck (riskbrake/recheck/recompute.md).

    .venv\\Scripts\\python.exe -I -X utf8 riskbrake\\recheck\\extra_checks.py

1. Fill fallbacks on synthetic prices. Neither committed period had a missing fill bar, so the fallback rules
   ([riskbrake] fill_fallback, amendment 2's "a coin with no fill bar keeps its holding and its last traded target;
   it is valued at its last close before the fill") never ran on real data. Here synthetic spot 1h bars with planted
   gaps are traded by this folder's book (recompute.py) and by the engine (lmap.riskbrake.book), and the two are
   compared fill by fill. This is the one place the recheck imports the engine: as the thing being checked.
2. A spot check of the bookDepth cost table: a sample of days is reduced again from the raw daily zips (read in
   memory with lmap.load.read_zip_csv, never extracted) by the rules in lmap.costs.book's docstring, written here
   apart, and compared with data/derived/bookdepth. Plus the size of the half-spread and walk in the committed books.

Outputs riskbrake/recheck/extra_checks.json. Paper only; not advice.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recompute as rc  # noqa: E402

ROOT = rc.ROOT
OUT = ROOT / "riskbrake" / "recheck" / "extra_checks.json"
H, DAY = rc.H, rc.DAY


# ---------------------------------------------------------------------------------------------- 1. fallbacks
def synthetic(seed: int = 7, days: int = 200, start: str = "2021-03-01") -> tuple[int, np.ndarray, np.ndarray, list]:
    """Hourly spot bars for two coins (all before 2023, so every fill costs the flat 0.12%), with a crash in each coin
    to fire stops, and gaps planted around fills, stop checks and the final sale."""
    rng = np.random.default_rng(seed)
    t0 = rc.ms(start)
    n = (days + 3) * 24
    lr = rng.normal(0.0, 0.008, (n, 2))
    lr[60 * 24:63 * 24, 0] -= 0.006               # coin 0 falls about 35% over days 60 .. 62
    lr[100 * 24:102 * 24, 1] -= 0.008             # coin 1 falls about 32% over days 100 .. 101
    close = np.array([30000.0, 2000.0]) * np.exp(np.cumsum(lr, axis=0))
    open_ = np.vstack([close[:1] / np.exp(lr[:1]), close[:-1]]) * np.exp(rng.normal(0, 0.0005, (n, 2)))
    gaps = []

    def gap(day: int, hour: int, hours: int, coin: int, why: str):
        r = day * 24 + hour
        open_[r:r + hours, coin] = np.nan
        close[r:r + hours, coin] = np.nan
        gaps.append({"from": rc.day_str(t0 + r * H) + " %02d:00" % hour, "hours": hours, "coin": coin, "why": why})

    gap(10, 1, 1, 0, "the 01:00 bar: fill at 02:00")
    gap(20, 1, 7, 1, "01:00 .. 07:00: fill at 08:00")
    gap(30, 1, 24, 0, "no bar in the 24 hours: no fill, holding kept")
    gap(44, 23, 3, 0, "the 23:00 bar before a decision and the 00:00 and 01:00 bars: stop check and fill on carried bars")
    gap(44, 23, 3, 1, "the same for coin 1")
    gap(61, 1, 30, 0, "inside the crash: the 01:00 fill and the next day's missing")
    gap(70, 0, 72, 0, "three days without coin 0: no fills, marks carried")
    gap(101, 1, 23, 1, "coin 1 in its crash: fill at the last hour of the window")
    gap(days, 1, 2, 1, "the final sale of coin 1 at 03:00")
    return t0, open_, close, gaps


def levels(days: int, seed: int = 11) -> np.ndarray:
    """A level path that changes on the gap days, so each gap meets a wanted trade."""
    rng = np.random.default_rng(seed)
    L = np.empty(days)
    j, cur = 0, 1.0
    while j < days:
        k = int(rng.integers(2, 6))
        L[j:j + k] = cur
        cur = float(rng.choice([x for x in (0.0, 0.5, 1.0) if x != cur]))
        j += k
    for j, x in ((9, 1.0), (10, 0.5), (19, 1.0), (20, 0.0), (29, 1.0), (30, 0.0), (31, 0.0), (44, 1.0), (45, 0.5),
                 (69, 1.0), (70, 0.5), (71, 0.0), (72, 1.0), (101, 0.5), (102, 1.0)):
        L[j] = x
    L[150:153] = np.nan                           # no decision: holdings kept
    return L


def engine_rows(b) -> tuple[list, list]:
    fills = [(int(f[0]), int(f[1]), int(f[2]), float(f[3]), float(f[4])) for f in b.fills]
    stops = [(int(s[0]), int(s[1]), float(s[2]), float(s[3])) for s in b.stops]
    return fills, stops


def mine_rows(res) -> tuple[list, list]:
    fills = [(f["j"], rc.SYMS.index(f["coin"]), f["side"], f["notional"], f["price"]) for f in res.fills]
    stops = [(s["j"], rc.SYMS.index(s["coin"]), s["avg_price"], s["last_close"]) for s in res.stops]
    return fills, stops


def same_rows(a: list, b: list) -> tuple[bool, float]:
    if len(a) != len(b):
        return False, math.inf
    worst = 0.0
    for x, y in zip(a, b):
        if x[:3] != y[:3]:
            return False, math.inf
        worst = max([worst] + [rc.rel(p, q) for p, q in zip(x[3:], y[3:])])
    return worst < 1e-12, worst


def fallback_check() -> dict:
    from lmap.riskbrake import book as E
    days = 200
    t0, o, c, gaps = synthetic(days=days)
    D = t0 + np.arange(days + 1, dtype=np.int64) * DAY
    L = levels(days)
    px = rc.Prices(t0, o, c, pd.DataFrame(c).ffill().to_numpy())
    m = E.market(D, t0, o, c)
    cases = {"book (stop, band 0.10)": ({}, {}),
             "cash at 4%": ({"cash_rate": 0.04}, {"cash_rate": 0.04}),
             "costs x 2": ({}, {}, 2.0),
             "coin 0 alone (band 0.20)": ({"coins": (0,), "weight": 1.0, "band": 0.20},
                                          {"coins": [0], "weight": 1.0, "band": 0.20}),
             "coin 1 alone (band 0.20)": ({"coins": (1,), "weight": 1.0, "band": 0.20},
                                          {"coins": [1], "weight": 1.0, "band": 0.20}),
             "ALWAYS_IN": ({}, {}, 1.0, np.ones(days)),
             "HOLD": None}
    out = {"gaps": gaps, "days": days, "cases": {}}
    no_bar = [(j, i) for j in range(days + 1) for i in range(2) if px.fill(int(D[j]), i)[1] < 0]
    late = [(j, i, (px.fill(int(D[j]), i)[1] - int(D[j])) // H) for j in range(days + 1) for i in range(2)
            if px.fill(int(D[j]), i)[1] > int(D[j]) + H]
    out["no_fill_bar"] = [(rc.day_str(D[j]), rc.SYMS[i]) for j, i in no_bar]
    out["fallback_fills"] = [(rc.day_str(D[j]), rc.SYMS[i], f"+{h} h") for j, i, h in late]
    for name, case in cases.items():
        if case is None:
            mine = rc.book(px, D, np.ones(days), rc.CostModel(), hold=True)
            eng = E.hold(m, [0.5, 0.5], E.Costs())
        else:
            kw_m, kw_e = case[0], case[1]
            mult = case[2] if len(case) > 2 else 1.0
            LL = case[3] if len(case) > 3 else L
            mine = rc.book(px, D, LL, rc.CostModel(mult=mult), **kw_m)
            eng = E.simulate(m, LL, E.Costs(mult=mult), **kw_e)
        ef, es = engine_rows(eng)
        mf, ms_ = mine_rows(mine)
        et, ev = E.marks(m, eng)
        f_ok, f_rel = same_rows(mf, ef)
        s_ok, s_rel = same_rows(ms_, es)
        out["cases"][name] = {
            "fills": [len(mf), len(ef)], "fills_equal": f_ok, "fills_max_rel_diff": f_rel,
            "stops": [len(ms_), len(es)], "stops_equal": s_ok,
            "nav_max_rel_diff": float(np.max(np.abs(mine.V - eng.V) / eng.V)),
            "marks_equal_times": bool(mine.t.size == et.size and (mine.t == et).all()),
            "marks_max_rel_diff": float(np.max(np.abs(mine.v - ev) / ev)) if mine.t.size == et.size else None,
            "engine_no_fill_count": int(eng.no_fill),
            "fills_on_fallback_bars": sum(1 for f in mine.fills
                                          if px.fill(rc.ms(f["date"]), rc.SYMS.index(f["coin"]))[1] > rc.ms(f["date"]) + H)}
    return out


# ---------------------------------------------------------------------------------------------- 2. the cost table
LEVELS = np.array([-5.0, -4.0, -3.0, -2.0, -1.0, -0.2, 0.2, 1.0, 2.0, 3.0, 4.0, 5.0])


def reduce_day(path: Path, day0: int) -> dict:
    """One raw bookDepth day -> per half-hour point the median and count of each level's notional, and per side the
    snapshots with a 1% value, the frozen ones (1% and 2% equal within 1e-6 relative + 1 USDT; left out of that
    side's medians and counts) and the stuck ones (1% equal to the previous snapshot's, not frozen). A snapshot at s
    goes to the point (s // 30 min + 1) x 30 min if s % 30 min <= 29 min; only stamps inside the file's day; for a
    duplicate (stamp, level) the last row wins; a negative or non-numeric notional is empty."""
    from lmap.load import read_zip_csv
    df = read_zip_csv(path)
    if "timestamp" not in df.columns:
        df = read_zip_csv(path, ["timestamp", "percentage", "depth", "notional"])
    ts = df["timestamp"]
    if pd.api.types.is_numeric_dtype(ts):
        t = pd.to_numeric(ts, errors="coerce").to_numpy(float)
        t = np.where(t >= 1e14, t // 1000, t)
    else:
        tt = pd.to_datetime(ts.astype(str), format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce")
        t = ((tt - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(milliseconds=1)).to_numpy(float)
    pct = pd.to_numeric(df["percentage"], errors="coerce").to_numpy(float)
    v = pd.to_numeric(df["notional"], errors="coerce").to_numpy(float)
    rows = {}
    for k in range(len(t)):                       # (stamp, level) -> notional, the last row wins
        if not (np.isfinite(t[k]) and np.isfinite(pct[k])):
            continue
        s = int(t[k])
        if not day0 <= s < day0 + DAY:
            continue
        li = np.flatnonzero(np.abs(LEVELS - pct[k]) < 1e-6)
        if li.size == 0:
            continue
        x = v[k]
        rows[(s, int(li[0]))] = x if np.isfinite(x) and x >= 0 else math.nan
    stamps = sorted({s for s, _ in rows})
    i1 = {-1: 4, 1: 7}
    i2 = {-1: 3, 1: 8}
    flags = {}
    prev = {-1: None, 1: None}
    for s in stamps:
        f = {}
        for side in (-1, 1):
            a, b = rows.get((s, i1[side]), math.nan), rows.get((s, i2[side]), math.nan)
            has = np.isfinite(a)
            frz = bool(has and np.isfinite(b) and abs(a - b) <= 1e-6 * abs(b) + 1.0)
            stk = bool(has and prev[side] is not None and a == prev[side] and not frz)
            prev[side] = a
            f[side] = (bool(has), frz, stk)
        flags[s] = f
    pts: dict = {}
    for (s, li), x in rows.items():
        if s % 1_800_000 > 1_740_000:
            continue
        P = (s // 1_800_000 + 1) * 1_800_000
        side = 1 if LEVELS[li] > 0 else -1
        if flags[s][side][1]:
            x = math.nan                          # a frozen side leaves the median and the count
        pts.setdefault(P, {}).setdefault(li, []).append(x)
    out = {}
    for P, by in pts.items():
        med = np.full(12, np.nan)
        cnt = np.zeros(12, int)
        for li, xs in by.items():
            a = np.array([x for x in xs if np.isfinite(x)])
            cnt[li] = a.size
            if a.size:
                med[li] = np.median(a)
        side_counts = np.zeros((3, 2), int)
        for s in stamps:
            if s % 1_800_000 <= 1_740_000 and (s // 1_800_000 + 1) * 1_800_000 == P:
                for c, side in ((0, -1), (1, 1)):
                    for r in range(3):
                        side_counts[r, c] += flags[s][side][r]
        out[P] = (med, cnt, side_counts)
    return out


def table_check(sample: list) -> dict:
    from lmap.costs.book import read_month
    rows, worst, n_pts, bad = [], 0.0, 0, 0
    for sym, day in sample:
        path = ROOT / "data" / "raw" / "dp_bookDepth" / f"{sym}-bookDepth-{day}.zip"
        if not path.exists():
            rows.append({"coin": sym, "day": day, "missing_raw": True})
            continue
        day0 = rc.ms(day)
        mine = reduce_day(path, day0)
        a, _ = read_month(ROOT / "data" / "derived" / "bookdepth" / sym / f"{day[:7]}.npz")
        diffs, pts = 0, 0
        for P, (med, cnt, sc) in mine.items():
            hit = np.flatnonzero(a["t"] == P)
            pts += 1
            if hit.size != 1:
                diffs += 1
                continue
            r = int(hit[0])
            tm, tc = a["med"][r], a["cnt"][r]
            same_med = bool(np.all((tm == med) | (np.isnan(tm) & np.isnan(med))))
            same_cnt = bool(np.all(tc.astype(int) == cnt))
            same_sides = bool(np.all(np.vstack([a["sn"][r], a["frz"][r], a["stk"][r]]).astype(int) == sc))
            if not (same_med and same_cnt and same_sides):
                diffs += 1
            fin = np.isfinite(tm) & np.isfinite(med)
            if fin.any():
                worst = max(worst, float(np.max(np.abs(tm[fin] - med[fin]) / np.maximum(np.abs(tm[fin]), 1e-12))))
        n_pts += pts
        bad += diffs
        rows.append({"coin": sym, "day": day, "points": pts, "points_differing": diffs})
    return {"days": rows, "points": n_pts, "points_differing": bad, "max_rel_median_diff": worst}


def _t_ms(x) -> np.ndarray:
    t = pd.to_numeric(x, errors="coerce").to_numpy(float)
    return np.where(t >= 1e14, t // 1000, t)


def loader_check() -> dict:
    """The loader's grids that levels.py reads (1m perp klines, metrics, premium, mark, index) against a sample of the
    raw zips, read here with lmap.load.read_zip_csv: every raw row on the grid must hold the raw open and close
    (metrics: the raw value), or be missing where the rules drop it (no trades, a non-positive price or value).
    For a duplicated stamp the last row counts."""
    from lmap.load import KLINE_COLS, read_zip_csv
    from lmap.riskbrake.data import load
    d = load("2026-10-31", log=lambda s: None)
    raw = ROOT / "data" / "raw"
    out = {}
    plan = {"k1m": ("dp_klines_1m", "1m", 60_000, ["2020-03", "2021-05", "2022-06", "2023-03", "2024-08", "2025-04", "2026-10"]),
            "premium": ("dp_premium_1h", "1h", H, ["2020-03", "2022-06", "2024-08", "2026-10"]),
            "mark": ("dp_mark_1h", "1h", H, ["2020-03", "2022-06", "2024-08", "2026-10"]),
            "index": ("dp_index_1h", "1h", H, ["2020-03", "2022-06", "2024-08", "2026-10"])}
    for ds, (folder, iv, step, months) in plan.items():
        g = getattr(d, ds)
        rows = bad = dropped = 0
        files = []
        for s, sym in enumerate(rc.SYMS):
            for mo in months:
                p = raw / folder / f"{sym}-{iv}-{mo}.zip"
                if not p.exists():
                    continue
                files.append(p.name)
                df = read_zip_csv(p, KLINE_COLS)
                t = _t_ms(df["open_time"])
                o = pd.to_numeric(df["open"], errors="coerce").to_numpy(float)
                c = pd.to_numeric(df["close"], errors="coerce").to_numpy(float)
                n = pd.to_numeric(df["count"], errors="coerce").to_numpy(float)
                last = {}
                for k in range(len(t)):
                    if np.isfinite(t[k]) and int(t[k]) % step == 0:
                        last[int(t[k])] = k
                for tt, k in last.items():
                    r = (tt - g.t0) // step
                    if not 0 <= r < g.n:
                        continue
                    rows += 1
                    keep = np.isfinite(o[k]) and np.isfinite(c[k])
                    if ds != "premium":
                        keep = keep and o[k] > 0 and c[k] > 0
                    if ds == "k1m":
                        keep = keep and n[k] > 0
                    go, gc = g.cols["open"][r, s], g.cols["close"][r, s]
                    if keep:
                        bad += int(not (go == o[k] and gc == c[k]))
                    else:
                        dropped += 1
                        bad += int(np.isfinite(gc))
        out[ds] = {"files": files, "raw_rows_on_grid": rows, "dropped_by_rule": dropped, "mismatches": bad}
    g = d.metrics
    cols = {"oi": "sum_open_interest", "crowd": "count_long_short_ratio", "taker": "sum_taker_long_short_vol_ratio"}
    rows = bad = dropped = 0
    files = []
    for s, sym in enumerate(rc.SYMS):
        for day in ("2021-01-15", "2022-01-05", "2022-06-13", "2023-09-01", "2025-02-03", "2026-10-30"):
            p = raw / "dp_metrics" / f"{sym}-metrics-{day}.zip"
            if not p.exists():
                continue
            files.append(p.name)
            df = read_zip_csv(p)
            ct = df["create_time"]
            if pd.api.types.is_numeric_dtype(ct):
                t = _t_ms(ct)
            else:
                tt = pd.to_datetime(ct.astype(str), format="%Y-%m-%d %H:%M:%S", utc=True, errors="coerce")
                t = ((tt - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(milliseconds=1)).to_numpy(float)
            last = {}
            for k in range(len(t)):
                if np.isfinite(t[k]) and int(t[k]) % 300_000 == 0:
                    last[int(t[k])] = k
            for tt, k in last.items():
                r = (tt - g.t0) // 300_000
                for key, col in cols.items():
                    x = pd.to_numeric(df[col].iloc[k:k + 1], errors="coerce").to_numpy(float)[0]
                    gv = g.cols[key][r, s]
                    rows += 1
                    if np.isfinite(x) and x > 0:
                        bad += int(gv != x)
                    else:
                        dropped += 1
                        bad += int(np.isfinite(gv))
    out["metrics"] = {"files": files, "raw_values_on_grid": rows, "dropped_by_rule": dropped, "mismatches": bad}
    return out



def cost_size() -> dict:
    """How much of the committed books' cost the measured parts make: the mean half-spread + walk over the fills from
    2023, from recompute.json (ALWAYS_IN and the three versions, both periods)."""
    r = json.loads((ROOT / "riskbrake" / "recheck" / "recompute.json").read_text(encoding="utf-8"))
    extra, kinds = [], {}
    for P in r["periods"].values():
        for f in P["always_in_vs_hold"]["fills"]:
            if f["kind"] != "flat":
                extra.append(f["rate"] - rc.FEE)
                kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
    a = np.array(extra)
    return {"fills": int(a.size), "kinds": kinds, "mean_bp": float(a.mean() * 1e4), "max_bp": float(a.max() * 1e4)}


def main() -> int:
    try:
        from lmap.movers.__main__ import below_normal
        print("priority BelowNormal:", below_normal(), flush=True)
    except Exception as e:
        print("priority unchanged:", type(e).__name__, flush=True)
    t = time.time()
    rep = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    rep["fallbacks"] = fallback_check()
    print("fallbacks:", {k: (v["fills_equal"], v["stops_equal"], f"{v['nav_max_rel_diff']:.1e}")
                         for k, v in rep["fallbacks"]["cases"].items()}, flush=True)
    sample = [("BTCUSDT", "2023-01-02"), ("ETHUSDT", "2023-06-12"), ("BTCUSDT", "2024-03-05"),
              ("ETHUSDT", "2024-08-05"), ("BTCUSDT", "2025-04-07"), ("ETHUSDT", "2025-10-10"),
              ("BTCUSDT", "2026-02-02"), ("ETHUSDT", "2026-10-20")]
    rep["cost_table"] = table_check(sample)
    print("cost table:", rep["cost_table"], flush=True)
    rep["cost_size_in_alwaysin_fills"] = cost_size()
    print("cost size:", rep["cost_size_in_alwaysin_fills"], flush=True)
    rep["loader_against_raw"] = loader_check()
    print("loader:", {k: {x: v[x] for x in v if x != "files"} for k, v in rep["loader_against_raw"].items()}, flush=True)
    rep["seconds"] = round(time.time() - t)
    OUT.write_text(json.dumps(rc.clean(rep), indent=1), encoding="utf-8")
    print(f"written {OUT.relative_to(ROOT)} ({rep['seconds']} s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
