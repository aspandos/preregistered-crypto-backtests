"""Independent recomputation of the risk brake's readings, ranks, scores and levels, EARNED's yearly refits and the
06:00, 12:00 and 18:00 decision hours (riskbrake/preregistration.toml, amendment 2 included).

    .venv\\Scripts\\python.exe -I -X utf8 riskbrake\\recheck\\levels.py

Written from the rules text. It imports nothing from lmap.riskbrake.readings, .book, .pipeline or .run. Inputs:
lmap.riskbrake.data.load (the loader's cached grids of 1m perp klines, metrics snapshots and premium, mark, index and
spot 1h bars; one load per period, through its last day), and for the thin reading the cost model's bookDepth tables
read here with lmap.costs.book.read_month and side_ok (the loader's own d1 is only compared). The book of each level
series is recompute.py's (this folder), itself checked against the committed NAV.

Compares with the committed results: the daily levels of VOL, ALL and EARNED (levels_daily), carried days, family
days in the score, the shares at full, half and cash, reading_stats, the earning details of every refit and the
decision hours. Outputs riskbrake/recheck/levels.json. Paper only; not advice.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recompute as rc  # noqa: E402  (this folder's book)

ROOT = rc.ROOT
OUT = ROOT / "riskbrake" / "recheck" / "levels.json"
H, DAY, M5, MIN = rc.H, rc.DAY, 300_000, 60_000
T_GRID = rc.ms("2020-01-01")
FAMILIES = {"candles": ["vol"], "futures": ["oi", "crowd", "sell"], "book": ["thin"], "premium": ["froth"],
            "spot": ["gap", "xgap"]}
FAM_ORDER = list(FAMILIES)
VERSIONS = {"VOL": ["candles"], "ALL": FAM_ORDER}
YEAR = 365


# ---------------------------------------------------------------------------------------------- readings
def _week(per_day: np.ndarray, j: np.ndarray) -> np.ndarray:
    """(len(j), 7, ...) values of the 7 days before each decision j (days j - 7 .. j - 1)."""
    return per_day[j[:, None] + np.arange(-7, 0)[None, :]]


def own_d1(sym: str, end: int) -> tuple[np.ndarray, np.ndarray]:
    """(P, d1) from the bookDepth tables: the geometric mean of the -1% (bids) and +1% (asks) medians over the sides
    side_ok calls measured and whose median is positive; NaN where none. Points P <= end."""
    from lmap.costs.book import LEVELS, VERSION, read_month, side_ok
    ib, ia = int(np.flatnonzero(LEVELS == -1.0)[0]), int(np.flatnonzero(LEVELS == 1.0)[0])
    ts, ds = [], []
    for path in sorted((ROOT / "data" / "derived" / "bookdepth" / sym).glob("*.npz")):
        a, meta = read_month(path)
        assert meta.get("version") == VERSION, (path, meta.get("version"))
        keep = a["t"] <= end
        if not keep.any():
            continue
        ok = side_ok(a["sn"][keep], a["frz"][keep], a["stk"][keep])
        med = a["med"][keep]
        v = np.column_stack([med[:, ib], med[:, ia]])
        use = ok & np.isfinite(v) & (v > 0)
        n = use.sum(axis=1)
        lg = np.where(use, np.log(np.where(use, v, 1.0)), 0.0).sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            ds.append(np.where(n > 0, np.exp(lg / np.maximum(n, 1)), np.nan))
        ts.append(a["t"][keep].astype(np.int64))
    t, d = np.concatenate(ts), np.concatenate(ds)
    o = np.argsort(t, kind="stable")
    return t[o], d[o]


def readings(data, offset_h: int, last_day: str, depth: dict) -> tuple[np.ndarray, dict]:
    """Decision times T (T_GRID + offset + j days, up to the last day) and each reading's (len(T), 2) values."""
    T0 = T_GRID + offset_h * H
    end = rc.ms(last_day) + DAY
    nT = (end - T0) // DAY + 1                       # decisions up to last_day + offset (the next day's 00:00 too)
    T = T0 + np.arange(nT, dtype=np.int64) * DAY
    j = np.arange(7, nT)
    out = {}
    # vol: squared 1m log returns of two consecutive bars inside the day
    c = data.k1m.cols["close"]
    assert data.k1m.t0 == T_GRID and data.k1m.step == MIN
    off = offset_h * 60
    nd = min((c.shape[0] - off) // 1440, nT - 1)
    lr = np.full(c.shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        lr[:-1] = np.diff(np.log(c), axis=0)
    blk = lr[off:off + nd * 1440].reshape(nd, 1440, 2)[:, :1439, :] ** 2
    cnt = np.isfinite(blk).sum(axis=1)
    DV = np.where(cnt >= 1296, np.nansum(blk, axis=1), np.nan)
    last_close = np.full((nd, 2), np.nan)            # the perp's last 1m close of each day (for thin)
    cb = c[off:off + nd * 1440].reshape(nd, 1440, 2)
    for s in range(2):
        fin = np.isfinite(cb[:, :, s])
        has = fin.any(axis=1)
        k = 1439 - np.argmax(fin[:, ::-1], axis=1)
        last_close[has, s] = cb[np.flatnonzero(has), k[has], s]
    vol = np.full((nT, 2), np.nan)
    jj = j[j <= nd]
    w = _week(DV, jj)
    nv = np.isfinite(w).sum(axis=1)
    with np.errstate(invalid="ignore"):
        vol[jj] = np.where(nv >= 6, np.sqrt(np.nansum(w, axis=1) / np.maximum(nv, 1)), np.nan)
    out["vol"] = vol
    # metrics: mean of ln over the snapshots stamped in [D - 7 d, D - 5 min]; 6 of the 7 days with 259 or more
    g = data.metrics
    assert g.t0 == T_GRID and g.step == M5
    off5 = offset_h * 12
    nd5 = min((g.n - off5) // 288, nT - 1)
    for name, col, sign in (("oi", "oi", 1.0), ("crowd", "crowd", 1.0), ("sell", "taker", -1.0)):
        x = g.cols[col][off5:off5 + nd5 * 288].reshape(nd5, 288, 2)
        with np.errstate(invalid="ignore", divide="ignore"):
            lx = np.log(x)
        n_day = np.isfinite(lx).sum(axis=1)
        s_day = np.nansum(lx, axis=1)
        r = np.full((nT, 2), np.nan)
        jj = j[j <= nd5]
        n7, s7 = _week(n_day, jj), _week(s_day, jj)
        good = (n7 >= 259).sum(axis=1) >= 6
        with np.errstate(invalid="ignore", divide="ignore"):
            r[jj] = np.where(good, sign * s7.sum(axis=1) / n7.sum(axis=1), np.nan)
        out[name] = r
    # hourly: froth, gap, xgap over the 168 bars opened in [D - 7 d, D); 151 or more
    def hourly(name):
        gg = getattr(data, name)
        assert gg.t0 == T_GRID and gg.step == H
        return gg.cols["close"]
    pr, mk, sp, ix = hourly("premium"), hourly("mark"), hourly("spot"), hourly("index")
    with np.errstate(invalid="ignore", divide="ignore"):
        series = {"froth": pr, "gap": np.abs(np.log(mk / sp)), "xgap": np.abs(np.log(sp / ix))}
    for name, x in series.items():
        r = np.full((nT, 2), np.nan)
        rows = ((T - T_GRID) // H).astype(np.int64)
        ok = (rows - 168 >= 0) & (rows <= x.shape[0])
        idx = rows[ok][:, None] + np.arange(-168, 0)[None, :]
        win = x[idx]
        n = np.isfinite(win).sum(axis=1)
        with np.errstate(invalid="ignore"):
            r[ok] = np.where(n >= 151, np.nansum(win, axis=1) / np.maximum(n, 1), np.nan)
        out[name] = r
    # thin: day value = median d1 over P = X + 00:30 .. X + 24:00 (24 or more) / the day's last 1m close
    thin = np.full((nT, 2), np.nan)
    for s, sym in enumerate(rc.SYMS):
        P, d1 = depth[sym]
        day = (P - T0 - 1) // DAY                    # P in (X, X + 24 h]
        keep = (day >= 0) & (day < nd) & np.isfinite(d1)
        dv = np.full(nd, np.nan)
        if keep.any():
            dd, vv = day[keep], d1[keep]
            o = np.argsort(dd, kind="stable")
            dd, vv = dd[o], vv[o]
            starts = np.flatnonzero(np.r_[True, dd[1:] != dd[:-1]])
            for a, b in zip(starts, np.r_[starts[1:], dd.size]):
                if b - a >= 24:
                    dv[dd[a]] = np.median(vv[a:b]) / last_close[dd[a], s]
        jj = j[j <= nd]
        w = _week(dv, jj)
        nv = np.isfinite(w).sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            thin[jj, s] = np.where(nv >= 4, -np.log(np.nanmedian(np.where(nv[:, None] >= 4, w, 1.0), axis=1)), np.nan)
    out["thin"] = thin
    return T, out


# ---------------------------------------------------------------------------------------------- ranks, score, levels
def rank(x: np.ndarray) -> np.ndarray:
    """p(D) = (number of valid values on the 365 days before D below today's + half of those equal) / number valid;
    needs today's value and 300 or more valid. Days before the grid's first day count as not valid."""
    n = x.size
    xp = np.r_[np.full(YEAR, np.nan), x]
    W = sliding_window_view(xp, YEAR)[:n]            # row j: days j - 365 .. j - 1
    valid = np.isfinite(W)
    nv = valid.sum(axis=1)
    below = (W < x[:, None]).sum(axis=1)
    eq = (W == x[:, None]).sum(axis=1)
    ok = np.isfinite(x) & (nv >= 300)
    return np.where(ok, (below + 0.5 * eq) / np.maximum(nv, 1), np.nan)


def mean_existing(cols: list) -> np.ndarray:
    a = np.column_stack(cols)
    n = np.isfinite(a).sum(axis=1)
    with np.errstate(invalid="ignore"):
        return np.where(n > 0, np.nansum(a, axis=1) / np.maximum(n, 1), np.nan)


def family_ranks(R: dict) -> tuple[dict, dict, dict]:
    """book-level reading ranks, family ranks P_f and in-score flags."""
    book = {}
    for name, x in R.items():
        book[name] = mean_existing([rank(x[:, 0]), rank(x[:, 1])])
    P = {f: mean_existing([book[r] for r in rs]) for f, rs in FAMILIES.items()}
    ins = {}
    for f, p in P.items():
        cs = np.concatenate([[0], np.cumsum(np.isfinite(p))])
        idx = np.arange(p.size)
        past = cs[idx] - cs[np.maximum(idx - YEAR, 0)]        # days j - 365 .. j - 1 on which P_f existed
        ins[f] = np.isfinite(p) & (past >= 300)
    return book, P, ins


class Levels:
    """Raw and applied levels of a version whose family list may change by calendar year (EARNED)."""

    def __init__(self, T: np.ndarray, P: dict, ins: dict):
        self.T, self.P, self.ins = T, P, ins
        self._S: dict = {}

    def S(self, fams: tuple) -> np.ndarray:
        if fams not in self._S:
            self._S[fams] = mean_existing([self.P[f] for f in fams])
        return self._S[fams]

    def run(self, fams_of_day) -> dict:
        n = self.T.size
        raw = np.full(n, np.nan)
        carried = np.zeros(n, bool)
        used = {f: np.zeros(n, bool) for f in FAM_ORDER}
        prev = math.nan
        for j in range(n):
            fams = tuple(f for f in fams_of_day(j) if self.ins[f][j])
            lv = math.nan
            if fams:
                S = self.S(fams)
                past = S[max(j - YEAR, 0):j]
                past = past[np.isfinite(past)]
                if np.isfinite(S[j]) and past.size >= 300:
                    q80, q95 = np.quantile(past, 0.80), np.quantile(past, 0.95)
                    lv = 0.0 if S[j] > q95 else (0.5 if S[j] > q80 else 1.0)
                    for f in fams:
                        used[f][j] = True
            if not np.isfinite(lv) and np.isfinite(prev):
                lv, carried[j] = prev, True
            raw[j] = lv
            prev = lv
        applied = np.full(n, np.nan)
        W = sliding_window_view(raw, 7)
        ok = np.isfinite(W).all(axis=1)
        applied[6:] = np.where(ok, W.min(axis=1), np.nan)
        return {"raw": raw, "L": applied, "carried": carried, "used": used}


# ---------------------------------------------------------------------------------------------- earning
def year_of(t: int) -> int:
    return int(rc.day_str(t)[:4])


def refit(px, T: np.ndarray, lv: Levels, vol_L: np.ndarray, ins: dict, year: int, costs) -> dict:
    """The 1 Jan refit of `year`: for each candidate family f, the pair {candles, f} against VOL in both halves of
    the window of days before the refit on which f was in the score."""
    R = rc.ms(f"{year}-01-01")
    before = np.flatnonzero(T < R)
    out = {"refit_utc": f"{year}-01-01T00:00Z", "candidates": {}, "families": []}
    for f in FAM_ORDER[1:]:
        days = before[ins[f][before]]
        c = {"candidate": False, "in_score_days": int(days.size)}
        if days.size:
            win = np.arange(days[0], before[-1] + 1)
            c["window"] = [rc.day_str(T[win[0]]), rc.day_str(T[win[-1]])]
            if days.size >= 730:
                c["candidate"] = True
                pair_L = lv.run(lambda j, f=f: ("candles", f))["L"]
                n = win.size
                halves = []
                for part, D_idx in (("first", np.r_[win[:n // 2], win[n // 2]]), ("second", win[n // 2:])):
                    D = T[D_idx]
                    h = {}
                    for name, L in (("pair", pair_L), ("VOL", vol_L)):
                        res = rc.book(px, D, L[D_idx[:-1]], costs, before=R)
                        h[name] = {"total_return": float(res.V[-1] / res.V[0] - 1), "max_drawdown": rc.max_dd(res.v),
                                   "first": rc.day_str(D[0]), "sale": rc.day_str(D[-1]) + " %02d:00" % (((D[-1] % DAY) // H + 1) % 24)}
                    h["better"] = bool(h["pair"]["max_drawdown"] < h["VOL"]["max_drawdown"]
                                       and h["pair"]["total_return"] >= h["VOL"]["total_return"])
                    halves.append(h)
                c["halves"] = halves
                c["earned"] = all(x["better"] for x in halves)
                if c["earned"]:
                    out["families"].append(f)
        out["candidates"][f] = c
    return out


# ---------------------------------------------------------------------------------------------- one clock
def build(data, px, offset_h: int, last_day: str, depth: dict, costs, years) -> dict:
    T, R = readings(data, offset_h, last_day, depth)
    book_r, P, ins = family_ranks(R)
    lv = Levels(T, P, ins)
    out = {"T": T, "R": R, "book_rank": book_r, "P": P, "ins": ins}
    vol = lv.run(lambda j: ("candles",))
    allv = lv.run(lambda j: tuple(FAM_ORDER))
    earning, earned = {}, {}
    for y in years:
        earning[str(y)] = refit(px, T, lv, vol["L"], ins, y, costs)
        earned[y] = earning[str(y)]["families"]
    yr = np.array([year_of(t) for t in T])
    earned_v = lv.run(lambda j: ("candles", *[f for f in FAM_ORDER if f in earned.get(int(yr[j]), [])]))
    out.update({"VOL": vol, "ALL": allv, "EARNED": earned_v, "earning": earning, "earned": earned})
    return out


def period_days(T: np.ndarray, first: int, last_day: str) -> tuple[int, int]:
    """(j_first, j_exit): the first Monday decision at or after `first`, and the Monday of the last exit fill whose
    fill is at or before 23:00 of the last day, whole weeks."""
    mon = np.array([rc.pd.Timestamp(int(t), unit="ms", tz="UTC").day_of_week == 0 for t in T])
    j0 = int(np.flatnonzero(mon & (T >= first))[0])
    lim = rc.ms(last_day) + 23 * H
    ex = [j for j in range(j0, T.size, 7) if T[j] + H <= lim]
    return j0, ex[-1]


# ---------------------------------------------------------------------------------------------- comparisons
def cmp_levels(name: str, T: np.ndarray, L: np.ndarray, ref_dates: list, ref_L: list) -> dict:
    idx = {rc.day_str(t): j for j, t in enumerate(T)}
    bad = []
    for d, x in zip(ref_dates, ref_L):
        mine = L[idx[d]]
        same = (x is None and not np.isfinite(mine)) or (x is not None and mine == x)
        if not same:
            bad.append({"date": d, "recomputed": None if not np.isfinite(mine) else float(mine), "committed": x})
    return {"days": len(ref_dates), "equal": len(ref_dates) - len(bad), "mismatches": bad[:20]}


def near(a, b, tol=1e-12) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= tol * max(1.0, abs(b))


def cmp_earning(mine: dict, ref: dict) -> dict:
    rows, worst = [], 0.0
    for y, r in ref.items():
        m = mine.get(y)
        if m is None:
            rows.append({"year": y, "missing": True})
            continue
        ok = m["families"] == r["families"] and m["refit_utc"] == r["refit_utc"]
        for f, rc_ in r["candidates"].items():
            mc = m["candidates"][f]
            for k in ("candidate", "in_score_days", "window", "earned"):
                if rc_.get(k) != mc.get(k):
                    ok = False
                    rows.append({"year": y, "family": f, "key": k, "recomputed": mc.get(k), "committed": rc_.get(k)})
            for hm, hr in zip(mc.get("halves", []), rc_.get("halves", [])):
                ok &= hm["better"] == hr["better"]
                for side in ("pair", "VOL"):
                    for k in ("first", "sale"):
                        if hm[side][k] != hr[side][k]:
                            ok = False
                            rows.append({"year": y, "family": f, "key": f"{side}.{k}", "recomputed": hm[side][k],
                                         "committed": hr[side][k]})
                    for k in ("total_return", "max_drawdown"):
                        worst = max(worst, rc.rel(hm[side][k], hr[side][k]))
        rows.append({"year": y, "families": m["families"], "all_equal": bool(ok)})
    return {"rows": rows, "max_rel_diff_half_numbers": worst}


def reading_stats(B: dict, j0: int, j1: int, versions: dict) -> dict:
    sl = slice(j0, j1)
    out = {"readings": {}, "families": {}, "rank_correlation": {}}
    for name, x in B["R"].items():
        br = B["book_rank"][name][sl]
        fin = np.isfinite(br)
        out["readings"][name] = {"valid_days": {s: int(np.isfinite(x[sl, i]).sum()) for i, s in enumerate(rc.SYMS)},
                                 "book_rank_days": int(fin.sum()),
                                 "share_rank_above_0.80": float((br[fin] > 0.80).mean()) if fin.any() else None}
    for f in FAM_ORDER:
        p = B["P"][f][sl]
        fin = np.isfinite(p)
        out["families"][f] = {"days": int(fin.sum()), "in_score_days": int(B["ins"][f][sl].sum()),
                              "share_above_0.80": float((p[fin] > 0.80).mean()) if fin.any() else None}
    from itertools import combinations
    for a, b in combinations(FAM_ORDER, 2):
        x, y = B["P"][a][sl], B["P"][b][sl]
        both = np.isfinite(x) & np.isfinite(y)
        key = "~".join(sorted((a, b)))
        if both.sum() > 2:
            pear = float(np.corrcoef(x[both], y[both])[0, 1])
            sx, sy = (rc.pd.Series(v[both]).rank().to_numpy() for v in (x, y))
            out["rank_correlation"][key] = {"pearson": pear, "spearman": float(np.corrcoef(sx, sy)[0, 1])}
    out["versions"] = {}
    for v, lv in versions.items():
        L = lv["L"][sl]
        out["versions"][v] = {"carried_days": int(lv["carried"][sl].sum()),
                              "families_in_score_days": {f: int(lv["used"][f][sl].sum()) for f in FAM_ORDER},
                              "levels": {"full": float((L == 1).mean()), "half": float((L == 0.5).mean()),
                                         "cash": float((L == 0).mean())}}
    return out


def cmp_stats(mine: dict, r: dict) -> dict:
    out, worst = {"mismatches": []}, 0.0
    ref = r["reading_stats"]
    for name, m in mine["readings"].items():
        rr = ref["readings"][name]
        for k in ("valid_days", "book_rank_days"):
            if m[k] != rr[k]:
                out["mismatches"].append({"reading": name, "key": k, "recomputed": m[k], "committed": rr[k]})
        worst = max(worst, rc.rel(m["share_rank_above_0.80"], rr["share_rank_above_0.80"]))
    for f, m in mine["families"].items():
        rr = ref["families"][f]
        for k in ("days", "in_score_days"):
            if m[k] != rr[k]:
                out["mismatches"].append({"family": f, "key": k, "recomputed": m[k], "committed": rr[k]})
        if m["share_above_0.80"] is not None:
            worst = max(worst, rc.rel(m["share_above_0.80"], rr["share_above_0.80"]))
    corr = {"pearson": 0.0, "spearman": 0.0}
    for k, v in ref["rank_correlation"].items():
        for how in corr:
            corr[how] = max(corr[how], abs(mine["rank_correlation"][k][how] - v))
    out["rank_correlation_max_abs_diff"] = corr
    for v, m in mine["versions"].items():
        rv = r["versions"][v]
        if m["carried_days"] != rv["carried_days"] or m["families_in_score_days"] != rv["families_in_score_days"]:
            out["mismatches"].append({"version": v, "recomputed": m, "committed": {k: rv[k] for k in (
                "carried_days", "families_in_score_days")}})
        worst = max(worst, max(rc.rel(m["levels"][k], rv["levels"][k]) for k in ("full", "half", "cash")))
    out["max_rel_diff_shares"] = worst
    return out


# ---------------------------------------------------------------------------------------------- main
def main() -> int:
    try:
        from lmap.movers.__main__ import below_normal
        print("priority BelowNormal:", below_normal(), flush=True)
    except Exception as e:
        print("priority unchanged:", type(e).__name__, flush=True)
    from lmap.riskbrake.data import load
    t_start = time.time()
    costs = rc.CostModel()
    report = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "periods": {}}
    for step in ("train", "seen"):
        r = json.loads((ROOT / "riskbrake" / f"results_{step}.json").read_text(encoding="utf-8"))
        last_day = r["period"][1]
        data = load(last_day, log=lambda s: print(s, flush=True))
        px = rc.load_prices(last_day)
        end = rc.ms(last_day) + DAY
        depth = {s: own_d1(s, end) for s in rc.SYMS}
        dq = {}
        for s in rc.SYMS:                            # the loader's d1 against this file's
            Pm, dm = depth[s]
            Pl, dl = data.depth.t[s], data.depth.d1[s]
            same_t = Pm.size == Pl.size and bool((Pm == Pl).all())
            dq[s] = {"points": int(Pm.size), "times_equal": same_t,
                     "d1_mismatches": int((~((dm == dl) | (np.isnan(dm) & np.isnan(dl)))).sum()) if same_t else None}
        print(f"{step}: data loaded ({time.time() - t_start:.0f} s); d1 {dq}", flush=True)
        years = [int(y) for y in r["earning"]]
        P = {"last_day": last_day, "d1_against_loader": dq, "hours": {}}
        for h in (0, 6, 12, 18):
            B = build(data, px, h, last_day, depth, costs, years)
            T = B["T"]
            first = rc.ms(r["first_decision"]) + h * H
            j0, j1 = period_days(T, first, last_day)
            o = {"first_decision": rc.day_str(T[j0]), "last_exit": rc.day_str(T[j1]), "weeks": (j1 - j0) // 7,
                 "earned_families_by_year": {str(y): B["earned"][y] for y in years}}
            if h == 0:
                assert o["first_decision"] == r["first_decision"], (o["first_decision"], r["first_decision"])
                o["earning"] = cmp_earning(B["earning"], r["earning"])
                o["earned_equal"] = o["earned_families_by_year"] == r["earned_families_by_year"]
                o["levels"] = {v: cmp_levels(v, T, B[v]["L"], r["levels_daily"]["dates"], r["levels_daily"][v])
                               for v in ("VOL", "ALL", "EARNED")}
                st = reading_stats(B, j0, j1, {v: B[v] for v in ("VOL", "ALL", "EARNED")})
                o["reading_stats"] = cmp_stats(st, r)
                o["reading_stats_recomputed"] = st
                # the first train decision: the first Monday on which VOL has an applied level
                if step == "train":
                    jv = int(np.flatnonzero(np.isfinite(B["VOL"]["L"]))[0])
                    o["vol_first_applied_level"] = rc.day_str(T[jv])
            else:
                D = T[j0:j1 + 1]
                ref = r["decision_hours"][f"{h:02d}:00"]
                res = {}
                for v in ("VOL", "ALL", "EARNED"):
                    s = rc.stats(D, rc.book(px, D, B[v]["L"][j0:j1], costs))
                    res[v] = {k: s[k] for k in ("cagr", "max_drawdown", "calmar")}
                s = rc.stats(D, rc.book(px, D, np.ones(j1 - j0), costs, hold=True))
                res["HOLD"] = {k: s[k] for k in ("cagr", "max_drawdown", "calmar")}
                o["books"] = res
                o["max_rel_diff"] = {v: rc.worst_rel(res[v], ref[v], ("cagr", "max_drawdown", "calmar")) for v in res}
            P["hours"][f"{h:02d}:00"] = o
            print(f"  {step} {h:02d}:00 done ({time.time() - t_start:.0f} s)", flush=True)
        report["periods"][step] = P
    report["seconds"] = round(time.time() - t_start)
    OUT.write_text(json.dumps(rc.clean(report), indent=1), encoding="utf-8")
    print(f"written {OUT.relative_to(ROOT)} ({report['seconds']} s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
