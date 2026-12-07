"""Phase 1 tables (pumps/anatomy_plan.toml): pump counts, the week before against controls, base rates by feature
and for the look-alike setups, what happens after, shape signatures and whether a pump can be caught after it starts.
Descriptive only; nothing here is a trading result."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS, Panel
from .features import FEATURES, V7_FLOOR, Events, Feat, find_events, label_ret, lag, near_mask

THRESHOLDS = (0.30, 0.50, 1.00)
PRIMARY = 0.50
FLOORS = (250_000.0, 1_000_000.0, 5_000_000.0)
N_CONTROLS = 20
SEED = 0
AFTER_H = (1, 4, 24, 72, 168)
CATEGORICAL = ("hour", "weekday", "f_int")
BLOCK_DAYS = 7


def years(p: Panel, rows: np.ndarray) -> np.ndarray:
    return pd.to_datetime(p.t0 + np.asarray(rows, np.int64) * HOUR_MS, unit="ms", utc=True).year.to_numpy()


def stamp(p: Panel, row: int) -> str:
    return pd.Timestamp(p.t0 + int(row) * HOUR_MS, unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------------------------------------- statistics helpers
def auc(a: np.ndarray, b: np.ndarray) -> float:
    """P(a random a > a random b), ties half: 0.5 = no difference."""
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if a.size == 0 or b.size == 0:
        return float("nan")
    r = pd.Series(np.concatenate([a, b])).rank(method="average").to_numpy()
    return float((r[:a.size].sum() - a.size * (a.size + 1) / 2) / (a.size * b.size))


def block_weights(n_days: int, rng: np.random.Generator, block: int = BLOCK_DAYS) -> np.ndarray:
    """Moving-block bootstrap over days: how often each day is drawn (blocks of `block` consecutive days)."""
    k = int(np.ceil(n_days / block))
    starts = rng.integers(0, max(n_days - block + 1, 1), k)
    days = (starts[:, None] + np.arange(block)[None, :]).ravel()[:n_days]
    return np.bincount(np.clip(days, 0, n_days - 1), minlength=n_days).astype(float)


def ratio_ci(hits: np.ndarray, n: np.ndarray, base_hits: np.ndarray | None = None, base_n: np.ndarray | None = None,
             reps: int = 2000, seed: int = SEED) -> dict:
    """Daily sums in; the rate sum(hits)/sum(n) and, with a base, the lift over the base rate, each with a 95%
    moving-block interval over days."""
    rng = np.random.default_rng(seed)
    rate = hits.sum() / max(n.sum(), 1)
    out = {"rate": float(rate)}
    rs, ls = [], []
    for _ in range(reps):
        w = block_weights(hits.size, rng)
        r = (w @ hits) / max(w @ n, 1)
        rs.append(r)
        if base_hits is not None:
            b = (w @ base_hits) / max(w @ base_n, 1)
            ls.append(r / b if b > 0 else np.nan)
    out["rate_ci"] = [float(np.nanquantile(rs, 0.025)), float(np.nanquantile(rs, 0.975))]
    if base_hits is not None:
        b = base_hits.sum() / max(base_n.sum(), 1)
        out["lift"] = float(rate / b) if b > 0 else float("nan")
        out["lift_ci"] = [float(np.nanquantile(ls, 0.025)), float(np.nanquantile(ls, 0.975))]
    return out


def q(x: np.ndarray, qs=(0.25, 0.5, 0.75)) -> list:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return [float(v) for v in np.quantile(x, qs)] if x.size else [float("nan")] * len(qs)


# ---------------------------------------------------------------------------------------------- counts
def event_counts(p: Panel, F: Feat, evs: dict) -> dict:
    elig = F.elig()
    ys = years(p, np.arange(p.n))
    coin_days = {int(y): float(elig[ys == y].sum() / 24.0) for y in np.unique(ys)}
    out = {"eligible_coin_days": coin_days,
           "eligible_coins_per_day_median": {int(y): float(np.median(elig[ys == y].sum(axis=1)))
                                             for y in np.unique(ys)}}
    for X, ev in evs.items():
        s = ev.studied
        ey = years(p, ev.t)
        per_year = {int(y): int(((ey == y) & s).sum()) for y in np.unique(ys)}
        floors = {}
        for fl in FLOORS:
            e2 = F.elig(fl)
            ok = (ev.t - 23 >= 0)
            floors[str(int(fl))] = int(np.sum(ok & e2[np.maximum(ev.t - 23, 0), ev.j]))
        out[str(X)] = {
            "crossings_all": int(ev.t.size), "studied": int(s.sum()), "not_eligible": int((~s).sum()),
            "repeat_closes": int(ev.repeats[s].sum()), "coins": int(np.unique(ev.j[s]).size),
            "per_year": per_year,
            "per_1000_coin_days": {y: (1000 * per_year[y] / coin_days[y] if coin_days[y] else float("nan"))
                                   for y in per_year},
            "studied_at_floor": floors,
            "events_per_coin_q": q(np.bincount(ev.j[s], minlength=len(p.symbols))[np.unique(ev.j[s])],
                                   (0.5, 0.9, 1.0)),
        }
    return out


# ---------------------------------------------------------------------------------------------- before: events vs controls
def controls(F: Feat, C: np.ndarray, ev: Events, n_ctrl: int = N_CONTROLS, seed: int = SEED,
             near: np.ndarray | None = None) -> tuple:
    """For each studied event: n_ctrl random eligible hours of the same coin (with replacement, in event order),
    more than 168 h from every +30% crossing's decision hour of that coin (or outside `near`, for dumps)."""
    elig = F.elig()
    near = near_mask(C, THRESHOLDS[0]) if near is None else near
    rng = np.random.default_rng(seed)
    rows, cols, owner = [], [], []
    cand_cache = {}
    idx = np.where(ev.studied)[0]
    for k in idx:
        j = int(ev.j[k])
        if j not in cand_cache:
            cand_cache[j] = np.where(elig[:, j] & ~near[:, j])[0]
        cand = cand_cache[j]
        if cand.size == 0:
            continue
        pick = rng.choice(cand, n_ctrl, replace=True)
        rows.append(pick)
        cols.append(np.full(n_ctrl, j))
        owner.append(np.full(n_ctrl, k))
    if not rows:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0, int)
    return np.concatenate(rows), np.concatenate(cols), np.concatenate(owner)


def before_table(F: Feat, ev: Events, crow, ccol, cown, reps: int = 300, seed: int = SEED) -> dict:
    s = np.where(ev.studied)[0]
    h, j = ev.t[s] - 23, ev.j[s]
    day_e = h // 24
    day_c = crow // 24
    n_days = int(max(day_e.max(initial=0), day_c.max(initial=0)) + 1)
    rng = np.random.default_rng(seed)
    W = [block_weights(n_days, rng) for _ in range(reps)]
    out = {}
    for name in FEATURES:
        if name in ("hour", "weekday"):
            continue
        a = F.X[name][h, j].astype(float)
        b = F.X[name][crow, ccol].astype(float)
        boot = []
        for w in W:
            ia = np.repeat(np.arange(a.size), w[day_e].astype(int))
            ib = np.repeat(np.arange(b.size), w[day_c].astype(int))
            boot.append(auc(a[ia], b[ib]))
        out[name] = {"events_q": q(a), "controls_q": q(b), "auc": auc(a, b),
                     "auc_ci": [float(np.nanquantile(boot, 0.025)), float(np.nanquantile(boot, 0.975))],
                     "events_finite": int(np.isfinite(a).sum()), "controls_finite": int(np.isfinite(b).sum())}
    return out


# ---------------------------------------------------------------------------------------------- base rates
def hazard(F: Feat, C: np.ndarray, Y: np.ndarray, thresholds=THRESHOLDS) -> dict:
    """P(Y_X | decile of each feature) over every eligible coin-hour with a label, X in thresholds."""
    elig = F.elig()
    m = elig & np.isfinite(Y)
    r, c = np.where(m)
    y = Y[r, c]
    hits = {str(X): (y >= X) for X in thresholds}
    out = {"coin_hours": int(r.size), "base": {k: float(v.mean()) for k, v in hits.items()}}
    for name in FEATURES:
        x = F.X[name][r, c].astype(float)
        fin = np.isfinite(x)
        if name in CATEGORICAL:
            vals = np.unique(x[fin])
            if name == "f_int":
                vals = vals[np.isin(vals, (1.0, 2.0, 4.0, 8.0))]
            rows = []
            for v in vals:
                mm = fin & (x == v)
                rows.append({"bin": float(v), "n": int(mm.sum()),
                             **{k: float(hh[mm].mean()) if mm.any() else float("nan") for k, hh in hits.items()}})
            out[name] = {"kind": "categorical", "rows": rows, "finite": int(fin.sum())}
            continue
        if fin.sum() < 1000:
            continue
        edges = np.unique(np.quantile(x[fin], np.linspace(0, 1, 11)[1:-1]))
        b = np.searchsorted(edges, x[fin], side="right")
        rows = []
        lo_edges = np.concatenate([[x[fin].min()], edges])
        hi_edges = np.concatenate([edges, [x[fin].max()]])
        for k in range(edges.size + 1):
            mm = b == k
            rows.append({"bin": k + 1, "lo": float(lo_edges[k]), "hi": float(hi_edges[k]), "n": int(mm.sum()),
                         **{kk: float(hh[fin][mm].mean()) if mm.any() else float("nan") for kk, hh in hits.items()}})
        out[name] = {"kind": "decile", "rows": rows, "finite": int(fin.sum()),
                     "base_finite": {k: float(hh[fin].mean()) for k, hh in hits.items()}}
    return out


SETUPS = {
    "quiet": lambda X: (X["cmp_7_30"] <= 0.75) & (np.abs(X["r7d"]) <= 0.10),
    "quiet_lowvol": lambda X: (X["cmp_7_30"] <= 0.75) & (np.abs(X["r7d"]) <= 0.10) & (X["vol_7_30"] <= 0.8),
    "quiet_lowvol_negfund": lambda X: ((X["cmp_7_30"] <= 0.75) & (np.abs(X["r7d"]) <= 0.10) & (X["vol_7_30"] <= 0.8)
                                       & (X["f_mean7"] < 0)),
    "negfund": lambda X: X["f_mean7"] < 0,
}


def setups(F: Feat, Y: np.ndarray, evs: dict, defs: dict = SETUPS, thresholds=THRESHOLDS,
           Xd: dict | None = None) -> dict:
    """Base rate, lift and recall of each setup in defs; Xd (default F.X) is what the setup lambdas read."""
    Xd = F.X if Xd is None else Xd
    elig = F.elig()
    m = elig & np.isfinite(Y)
    n_days = Y.shape[0] // 24 + 1
    day = (np.arange(Y.shape[0]) // 24)
    out = {}
    base_n = np.bincount(day, weights=m.sum(axis=1), minlength=n_days)
    for name, f in defs.items():
        with np.errstate(invalid="ignore"):
            sm = f(Xd) & m
        res = {"coin_hours": int(sm.sum()), "share_of_coin_hours": float(sm.sum() / max(m.sum(), 1))}
        n_s = np.bincount(day, weights=sm.sum(axis=1), minlength=n_days)
        for X in thresholds:
            with np.errstate(invalid="ignore"):
                hit_all = m & (Y >= X)
                hit_s = sm & (Y >= X)
            hb = np.bincount(day, weights=hit_all.sum(axis=1), minlength=n_days)
            hs = np.bincount(day, weights=hit_s.sum(axis=1), minlength=n_days)
            res[str(X)] = ratio_ci(hs, n_s, hb, base_n)
            ev = evs[X]
            s = ev.studied
            with np.errstate(invalid="ignore"):
                flag = f({k: v[ev.t[s] - 23, ev.j[s]] for k, v in Xd.items()})
            res[str(X)]["recall"] = float(np.mean(flag)) if flag.size else float("nan")
        out[name] = res
    base = {}
    for X in thresholds:
        with np.errstate(invalid="ignore"):
            hb = np.bincount(day, weights=(m & (Y >= X)).sum(axis=1), minlength=n_days)
        base[str(X)] = ratio_ci(hb, base_n)
    out["all_eligible"] = {"coin_hours": int(m.sum()), **base}
    return out


# ---------------------------------------------------------------------------------------------- after and shape
def after(p: Panel, ev: Events) -> dict:
    C = p.C
    n = C.shape[0]
    s = np.where(ev.studied)[0]
    rets = {k: [] for k in AFTER_H}
    cont, gb7, half_h, full_h, peak_gain, peak_h = [], [], [], [], [], []
    for i in s:
        t, j = int(ev.t[i]), int(ev.j[i])
        c0, ref = C[t, j], C[t - 24, j]
        for k in AFTER_H:
            rets[k].append(C[t + k, j] / c0 - 1 if t + k < n else np.nan)
        seg = C[t + 1:min(t + 25, n), j]
        cont.append(np.nanmax(seg) / c0 - 1 if np.isfinite(seg).any() and t + 24 < n else np.nan)
        gb7.append(float(C[t + 168, j] < c0) if t + 168 < n and np.isfinite(C[t + 168, j]) else np.nan)
        fut = C[t + 1:min(t + 721, n), j]
        if t + 720 >= n:
            half_h.append(np.nan)
            full_h.append(np.nan)
        else:
            lvl_half = ref + 0.5 * (c0 - ref)
            hh = np.where(fut <= lvl_half)[0]
            ff = np.where(fut <= ref)[0]
            half_h.append(float(hh[0] + 1) if hh.size else np.inf)
            full_h.append(float(ff[0] + 1) if ff.size else np.inf)
        win_ = C[t - 23:min(t + 73, n), j]
        if np.isfinite(win_).any() and t + 72 < n:
            k = int(np.nanargmax(win_))
            peak_gain.append(win_[k] / ref - 1)
            peak_h.append(k - 23)
        else:
            peak_gain.append(np.nan)
            peak_h.append(np.nan)
    half_h, full_h = np.asarray(half_h), np.asarray(full_h)
    fin = np.isfinite(half_h) | np.isinf(half_h)

    def share_within(x, hrs):
        ok = ~np.isnan(x)
        return float(np.mean(x[ok] <= hrs)) if ok.any() else float("nan")

    out = {"events": int(s.size),
           "ret_after_q": {str(k): q(np.asarray(v)) for k, v in rets.items()},
           "ret_after_mean": {str(k): float(np.nanmean(v)) for k, v in rets.items()},
           "share_down_after": {str(k): float(np.nanmean(np.asarray(v) < 0)) for k, v in rets.items()},
           "missing_after_168": int(np.isnan(np.asarray(rets[168])).sum()),
           "continuation_q": q(np.asarray(cont), (0.25, 0.5, 0.75, 0.9)),
           "continuation_share_10pct": float(np.nanmean(np.asarray(cont) >= 0.10)),
           "below_detection_after_7d": float(np.nanmean(gb7)),
           "half_giveback_within": {h: share_within(half_h, h) for h in (24, 72, 168, 720)},
           "full_roundtrip_within": {h: share_within(full_h, h) for h in (24, 72, 168, 720)},
           "half_giveback_median_h": float(np.median(half_h[fin])) if fin.any() else float("nan"),
           "peak_gain_q": q(np.asarray(peak_gain)),
           "peak_hours_after_detection_q": q(np.asarray(peak_h), (0.25, 0.5, 0.75)),
           "evaluable_30d": int(fin.sum())}
    return out


def signatures(p: Panel, F: Feat, evs: dict, X: float = PRIMARY) -> dict:
    C = p.C
    n = C.shape[0]
    ev = evs[X]
    s = np.where(ev.studied)[0]
    b = p.symbols.index("BTCUSDT") if "BTCUSDT" in p.symbols else None
    all_t = ev.t[ev.studied]
    rows = []
    for i in s:
        t, j = int(ev.t[i]), int(ev.j[i])
        h = t - 23
        seg = C[t - 24:t + 1, j]
        lr = np.log(seg[1:] / seg[:-1])
        total = np.log(C[t, j] / C[t - 24, j])
        big = np.nanmax(lr) if np.isfinite(lr).any() else np.nan
        kb = int(np.nanargmax(lr)) if np.isfinite(lr).any() else 0
        btc = C[t, b] / C[t - 24, b] - 1 if b is not None else np.nan
        others = int(np.sum(np.abs(all_t - t) <= 24)) - 1
        fut = C[t + 1:min(t + 73, n), j]
        rt = bool(np.any(fut <= C[t - 24, j])) if t + 72 < n else None
        rows.append({
            "i": int(i), "symbol": p.symbols[j], "detect_utc": stamp(p, t), "gain24": float(C[t, j] / C[t - 24, j] - 1),
            "one_candle": bool(big >= 0.5 * total), "biggest_bar_share": float(big / total) if total > 0 else np.nan,
            "squeeze_possible": bool(F.X["f_last8"][h, j] < 0),
            "funding_known": bool(np.isfinite(F.X["f_last8"][h, j])),
            "volume_led": bool(F.X["vol_1_7"][h, j] >= 2),
            "young": bool(F.X["age_days"][h, j] <= 30),
            "market_wide": bool((np.isfinite(btc) and btc >= 0.05) or others >= 5),
            "rebound": bool(F.X["r7d"][h, j] <= -0.20),
            "round_trip_72h": rt,
            "burst_row": h + kb,
        })
    df = pd.DataFrame(rows)
    flags = ["one_candle", "squeeze_possible", "volume_led", "young", "market_wide"]
    out = {"events": int(len(df)), "share": {f: float(df[f].mean()) for f in flags}}
    rt = df["round_trip_72h"].dropna().astype(bool)
    out["share"]["round_trip_72h"] = float(rt.mean()) if len(rt) else float("nan")
    out["share_funding_known"] = float(df["funding_known"].mean())
    combo = df.groupby(["one_candle", "squeeze_possible", "volume_led"]).size()
    out["combos"] = [{"one_candle": bool(a), "squeeze_possible": bool(b_), "volume_led": bool(c), "n": int(v)}
                     for (a, b_, c), v in combo.items()]
    rr = df.dropna(subset=["round_trip_72h"])
    out["round_trip_by"] = {f: {"yes": float(rr.loc[rr[f], "round_trip_72h"].astype(bool).mean())
                                if rr[f].any() else float("nan"),
                                "no": float(rr.loc[~rr[f], "round_trip_72h"].astype(bool).mean())
                                if (~rr[f]).any() else float("nan")} for f in flags}
    t_ms = p.t0 + df["burst_row"].to_numpy(np.int64) * HOUR_MS
    hours = (t_ms // HOUR_MS) % 24
    wd = ((t_ms // (24 * HOUR_MS)) + 3) % 7
    out["burst_hour_share"] = (np.bincount(hours, minlength=24) / max(len(df), 1)).tolist()
    out["burst_weekday_share"] = (np.bincount(wd, minlength=7) / max(len(df), 1)).tolist()
    solo = ~df["market_wide"].to_numpy(bool)
    out["burst_hour_share_not_market_wide"] = (np.bincount(hours[solo], minlength=24) / max(solo.sum(), 1)).tolist()
    out["burst_weekday_share_not_market_wide"] = (np.bincount(wd[solo], minlength=7) / max(solo.sum(), 1)).tolist()
    out["share"]["rebound"] = float(df["rebound"].mean())
    out["biggest_bar_share_q"] = q(df["biggest_bar_share"].to_numpy(float))
    top = df.sort_values("gain24", ascending=False).head(15)
    out["examples_top15"] = top[["symbol", "detect_utc", "gain24", "one_candle", "squeeze_possible", "volume_led",
                                 "young", "market_wide", "round_trip_72h"]].to_dict("records")
    return out


def catch_it(p: Panel, ev: Events, levels=(0.10, 0.20)) -> dict:
    """[catch_it]: the first close at +D over C[t-24] inside the window, and what was left after it."""
    C, O = p.C, p.O
    n = C.shape[0]
    s = np.where(ev.studied)[0]
    out = {}
    for D in levels:
        same_bar, left_max, hold24, k_before = [], [], [], []
        for i in s:
            t, j = int(ev.t[i]), int(ev.j[i])
            ref = C[t - 24, j]
            seg = C[t - 23:t + 1, j] / ref - 1
            kk = np.where(seg >= D)[0]
            k = t - 23 + int(kk[0])
            same_bar.append(k == t)
            k_before.append(t - k)
            if k + 25 < n:
                fut = C[k + 1:t + 25, j]
                left_max.append(np.nanmax(fut) / C[k, j] - 1 if np.isfinite(fut).any() else np.nan)
                o1, o2 = O[k + 1, j], O[k + 25, j]
                hold24.append(o2 / o1 - 1 if np.isfinite(o1) and np.isfinite(o2) else np.nan)
            else:
                left_max.append(np.nan)
                hold24.append(np.nan)
        lm, h24 = np.asarray(left_max), np.asarray(hold24)
        out[str(D)] = {"events": int(s.size), "same_bar_as_X": float(np.mean(same_bar)),
                       "hours_before_detection_q": q(np.asarray(k_before, float)),
                       "left_max_q": q(lm, (0.25, 0.5, 0.75, 0.9)),
                       "left_max_share_10pct": float(np.nanmean(lm >= 0.10)),
                       "hold24_gross_mean": float(np.nanmean(h24)), "hold24_gross_q": q(h24),
                       "hold24_share_up": float(np.nanmean(h24 > 0))}
    return out


def chase(p: Panel, F: Feat, levels=(0.10, 0.20, 0.30), X: float = PRIMARY) -> dict:
    """Amendment a1: the catch_it table without hindsight. Every first close at +D over 24 h (eligible at t - 23,
    repeats within 168 h merged), whether or not a pump followed: the share that went on to a close at +X over the
    same reference C[t - 24] within the next 24 h, the share with a further +20% close over C[t], and the gross
    24 h hold from the next open, O[t + 25] / O[t + 1] - 1 (no costs)."""
    C, O = p.C, p.O
    n = C.shape[0]
    elig = F.elig()
    out = {}
    for D in levels:
        ev = find_events(C, elig, D)
        s = np.where(ev.studied)[0]
        reach, further, hold = [], [], []
        for i in s:
            t, j = int(ev.t[i]), int(ev.j[i])
            if t + 25 >= n:
                continue
            fut = C[t + 1:t + 25, j]
            mx = np.nanmax(fut) if np.isfinite(fut).any() else np.nan
            reach.append(mx >= (1 + X) * C[t - 24, j] if np.isfinite(mx) else np.nan)
            further.append(mx >= 1.2 * C[t, j] if np.isfinite(mx) else np.nan)
            o1, o2 = O[t + 1, j], O[t + 25, j]
            hold.append(o2 / o1 - 1 if np.isfinite(o1) and np.isfinite(o2) else np.nan)
        reach, further, hold = (np.asarray(v, float) for v in (reach, further, hold))
        out[str(D)] = {"events": int(s.size), "evaluable": int(np.isfinite(reach).sum()),
                       "share_reached_X": float(np.nanmean(reach)), "share_further_20pct": float(np.nanmean(further)),
                       "hold24_gross_mean": float(np.nanmean(hold)), "hold24_gross_q": q(hold),
                       "hold24_share_up": float(np.nanmean(hold > 0))}
    return out


def year_split(p: Panel, F: Feat, Y: np.ndarray, thresholds=THRESHOLDS) -> dict:
    elig = F.elig()
    ys = years(p, np.arange(p.n))
    out = {}
    for y in np.unique(ys):
        m = elig[ys == y] & np.isfinite(Y[ys == y])
        yy = Y[ys == y][m]
        out[int(y)] = {"coin_hours": int(m.sum()), **{str(X): float(np.mean(yy >= X)) if yy.size else float("nan")
                                                      for X in thresholds}}
    return out


def run(p: Panel, F: Feat, log=print) -> dict:
    C = p.C
    elig = F.elig()
    evs = {X: find_events(C, elig, X) for X in THRESHOLDS}
    log("events " + ", ".join(f"{X}: {int(e.studied.sum())}" for X, e in evs.items()))
    Y = label_ret(C, 24)
    res = {"counts": event_counts(p, F, evs)}
    log("counts done")
    ev = evs[PRIMARY]
    crow, ccol, cown = controls(F, C, ev)
    res["before"] = before_table(F, ev, crow, ccol, cown)
    res["before_n"] = {"events": int(ev.studied.sum()), "controls": int(crow.size)}
    log("before done")
    res["hazard"] = hazard(F, C, Y)
    res["hazard_by_year"] = year_split(p, F, Y)
    log("hazard done")
    res["setups"] = setups(F, Y, evs)
    log("setups done")
    res["after"] = {str(X): after(p, e) for X, e in evs.items()}
    res["signatures"] = signatures(p, F, evs)
    res["catch_it"] = catch_it(p, ev)
    res["chase"] = chase(p, F)
    log("after, signatures, catch_it, chase done")
    res["qa"] = {**F.qa, **{k: v for k, v in p.qa.items() if k != "symbols_without_funding"}}
    return res
