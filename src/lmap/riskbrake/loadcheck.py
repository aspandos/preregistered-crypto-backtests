"""The load check of [riskbrake.data] load_check: per dataset the columns, the stamp format and spacing, missing days
and bars, and for the depth tables the share of unmeasured points, for BTCUSDT and ETHUSDT through 31 Oct 2026.
No reading, rank, level or return is computed. Writes riskbrake/loadcheck.json and riskbrake/loadcheck.md."""
from __future__ import annotations

import json
import time
import zipfile

import numpy as np
import pandas as pd

from ..config import ROOT
from . import data as Dm

OUT = ROOT / "riskbrake"
LAST_DAY = "2026-10-31"


def _first_line(ds: str, sym: str) -> str | None:
    fl, _ = Dm.files(ds, sym, Dm.FIRST_DAY, LAST_DAY)
    for _, p in fl[-3:][::-1]:                   # the newest files: headers appeared in later years
        with zipfile.ZipFile(p) as z, z.open(z.namelist()[0]) as f:
            line = f.readline(400).decode("utf-8", "replace").strip()
        if not line[:1].isdigit():
            return line
    return None


def _per_year(grid: Dm.Grid, j: int, col: str = "close") -> dict:
    v = np.isfinite(grid.cols[col][:, j])
    if not v.any():
        return {}
    first = int(np.argmax(v))
    t = grid.t0 + np.arange(v.size, dtype=np.int64) * grid.step
    yr = pd.to_datetime(t[first:], unit="ms", utc=True).year.to_numpy()
    out = {}
    for y in np.unique(yr):
        m = yr == y
        out[str(y)] = {"expected": int(m.sum()), "missing": int((~v[first:][m]).sum())}
    return out


def _bars_per_day(grid: Dm.Grid, j: int, need: int, col: str = "close") -> dict:
    per = int(Dm.DAY_MS // grid.step)
    v = np.isfinite(grid.cols[col][:, j])
    nd = v.size // per
    cnt = v[: nd * per].reshape(nd, per).sum(axis=1)
    first = int(np.argmax(cnt > 0))
    c = cnt[first:]
    days = Dm.ms(Dm.FIRST_DAY) + (first + np.arange(c.size)) * Dm.DAY_MS
    low = np.flatnonzero(c < need)
    return {"days": int(c.size), "below": int(low.size), "threshold": need,
            "zero_days": int((c == 0).sum()),
            "below_list": [f"{Dm.utc(days[i], '%Y-%m-%d')}:{int(c[i])}" for i in low[:40]],
            "min": int(c.min()) if c.size else None}


def run() -> dict:
    t_start = time.time()
    d = Dm.load(LAST_DAY, cache=True, log=lambda m: print(m, flush=True))
    res = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "last_day": LAST_DAY,
           "note": "load check only: no reading, rank, level or return computed", "datasets": {}}
    hdr = {ds: {s: _first_line(ds, s) for s in Dm.SYMBOLS} for ds in ("k1m", "premium", "mark", "index", "spot")}
    for ds, need in (("k1m", 1297), ("premium", 22), ("mark", 22), ("index", 22), ("spot", 22)):
        g = getattr(d, ds)
        out = {}
        for j, s in enumerate(Dm.SYMBOLS):
            q = dict(g.qa[s])
            q["missing_files"] = q["missing_files"][:20] + (["..."] if len(q["missing_files"]) > 20 else [])
            out[s] = {"qa": q, "header_line": hdr[ds][s], "missing_bars_by_year": _per_year(g, j),
                      "bars_per_day": _bars_per_day(g, j, need)}
        res["datasets"][ds] = out
    g = d.metrics
    out = {}
    for j, s in enumerate(Dm.SYMBOLS):
        q = dict(g.qa[s])
        q["missing_files"] = q["missing_files"][:40]
        per = {}
        for k in Dm.METRICS_USED:
            per[k] = _bars_per_day(g, j, 259, col=k)
        out[s] = {"qa": q, "snapshots_per_day": per}
    res["datasets"]["metrics"] = out
    dp = d.depth
    out = {}
    for s in Dm.SYMBOLS:
        t, sides = dp.t[s], dp.sides[s]
        yr = pd.to_datetime(t, unit="ms", utc=True).year.to_numpy()
        by = {}
        for y in np.unique(yr):
            m = yr == y
            by[str(y)] = {"points": int(m.sum()), "no_side": round(float((sides[m] == 0).mean()), 4),
                          "one_side": round(float((sides[m] == 1).mean()), 4)}
        day = (t - Dm.HALF_MS) // Dm.DAY_MS
        u, cnt = np.unique(day[sides > 0], return_counts=True)
        all_days = np.arange(day.min(), day.max() + 1) if day.size else np.zeros(0, np.int64)
        per_day = dict(zip(u.tolist(), cnt.tolist()))
        short = [int(x) for x in all_days if per_day.get(int(x), 0) < 24]
        runs, start = [], None
        for i, x in enumerate(short):
            if start is None:
                start = x
            if i + 1 == len(short) or short[i + 1] != x + 1:
                runs.append(f"{Dm.utc(start * Dm.DAY_MS, '%Y-%m-%d')}..{Dm.utc(x * Dm.DAY_MS, '%Y-%m-%d')}")
                start = None
        out[s] = {"qa": dp.qa[s], "points": int(t.size), "no_side_share": round(float((sides == 0).mean()), 4),
                  "one_side_share": round(float((sides == 1).mean()), 4), "by_year": by,
                  "days_with_under_24_measured_points": len(short), "those_days": runs}
    res["datasets"]["depth"] = out
    res["seconds"] = round(time.time() - t_start)
    OUT.mkdir(exist_ok=True)
    (OUT / "loadcheck.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    from ..movers.__main__ import below_normal
    below_normal()
    r = run()
    print(json.dumps(r, indent=1, default=str)[:20000])
