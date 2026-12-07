"""Dump anatomy (pumps/watchlist.toml [dump] .. [dump_setups]), train only, descriptive: counts, the week before against
same-coin controls, base rates by input decile and for the setups, classes (market-wide, after a pump, fresh from
quiet trading, other) with what preceded each, what happens after, and chasing a first -10/-20% close.
The pump anatomy's functions (anatomy.py) do the shared tables; nothing here is a trading result."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS, Panel
from . import anatomy as A
from .features import Events, Feat, find_events, label_drop, near_mask, recent_pump

THRESHOLDS = (0.30, 0.50, 0.70)
PRIMARY = 0.30
CLASSES = ("market_wide", "post_pump", "fresh_quiet", "fresh_other")
MEDIANS = ("f_mean7", "f_last8", "r7d", "dist_lo30", "dist_hi30", "rv24", "vol_1_7", "age_days")


def crowded_cut(F: Feat, elig: np.ndarray) -> float:
    """[dump_precedents] crowded_longs: the 90th percentile of f_mean7 over every eligible coin-hour of the panel."""
    x = F.X["f_mean7"][elig].astype(float)
    x = x[np.isfinite(x)]
    return float(np.quantile(x, 0.90)) if x.size else float("nan")


def quiet(X: dict):
    return (X["cmp_7_30"] <= 0.75) & (np.abs(X["r7d"]) <= 0.10)


def setup_defs(cut: float) -> dict:
    return {
        "crowded_longs": lambda X: X["f_mean7"] >= cut,
        "run_up": lambda X: X["r7d"] >= 0.30,
        "crowded_run_up": lambda X: (X["f_mean7"] >= cut) & (X["r7d"] >= 0.30),
        "young": lambda X: X["age_days"] <= 30,
        "recent_pump": lambda X: X["recent_pump"] > 0,
        "quiet": quiet,
    }


def classify(p: Panel, F: Feat, ev: Events, cut: float, rp: np.ndarray) -> pd.DataFrame:
    """[dump_classes] for each studied event, in order: market_wide, post_pump, fresh_quiet, fresh_other; with the
    [dump_precedents] flags and the one-candle and burst-hour signatures."""
    C = p.C
    b = p.symbols.index("BTCUSDT") if "BTCUSDT" in p.symbols else None
    s = np.where(ev.studied)[0]
    all_t = ev.t[ev.studied]
    rows = []
    for i in s:
        t, j = int(ev.t[i]), int(ev.j[i])
        h = t - 23
        btc = C[t, b] / C[t - 24, b] - 1 if b is not None else np.nan
        others = int(np.sum(np.abs(all_t - t) <= 24)) - 1
        x = {k: float(F.X[k][h, j]) for k in F.X}
        with np.errstate(invalid="ignore"):
            q_ = bool(quiet(x))
        if (np.isfinite(btc) and btc <= -0.05) or others >= 5:
            cls = "market_wide"
        elif rp[h, j]:
            cls = "post_pump"
        elif q_:
            cls = "fresh_quiet"
        else:
            cls = "fresh_other"
        seg = C[t - 24:t + 1, j]
        with np.errstate(invalid="ignore", divide="ignore"):
            lr = np.log(seg[1:] / seg[:-1])
        total = np.log(C[t, j] / C[t - 24, j])
        fin = np.isfinite(lr)
        low = np.nanmin(lr) if fin.any() else np.nan
        kb = int(np.nanargmin(lr)) if fin.any() else 0
        rows.append({"i": int(i), "symbol": p.symbols[j], "detect_utc": A.stamp(p, t), "drop24": float(C[t, j] / C[t - 24, j] - 1),
                     "cls": cls, "btc24": float(btc), "others": others,
                     "crowded_longs": bool(x["f_mean7"] >= cut), "funding_known": bool(np.isfinite(x["f_mean7"])),
                     "longs_paying": bool(x["f_last8"] > 0), "run_up": bool(x["r7d"] >= 0.30),
                     "young": bool(x["age_days"] <= 30), "one_candle": bool(low <= 0.5 * total),
                     "burst_row": h + kb, **{f"x_{k}": x[k] for k in MEDIANS}})
    return pd.DataFrame(rows)


def after_dump(p: Panel, ev: Events, idx: np.ndarray) -> dict:
    """[dump_tables] after, from the detection close C[t]."""
    C = p.C
    n = C.shape[0]
    rets = {k: [] for k in A.AFTER_H}
    fall, bounce, below7, half_h, full_h = [], [], [], [], []
    for i in idx:
        t, j = int(ev.t[i]), int(ev.j[i])
        c0, ref = C[t, j], C[t - 24, j]
        for k in A.AFTER_H:
            rets[k].append(C[t + k, j] / c0 - 1 if t + k < n else np.nan)
        seg = C[t + 1:min(t + 25, n), j]
        ok = t + 24 < n and np.isfinite(seg).any()
        fall.append(np.nanmin(seg) / c0 - 1 if ok else np.nan)
        bounce.append(np.nanmax(seg) / c0 - 1 if ok else np.nan)
        below7.append(float(C[t + 168, j] < c0) if t + 168 < n and np.isfinite(C[t + 168, j]) else np.nan)
        if t + 720 >= n:
            half_h.append(np.nan)
            full_h.append(np.nan)
            continue
        fut = C[t + 1:t + 721, j]
        hh = np.where(fut >= c0 + 0.5 * (ref - c0))[0]
        ff = np.where(fut >= ref)[0]
        half_h.append(float(hh[0] + 1) if hh.size else np.inf)
        full_h.append(float(ff[0] + 1) if ff.size else np.inf)
    half_h, full_h, fall, bounce = (np.asarray(v, float) for v in (half_h, full_h, fall, bounce))

    def within(x, hrs):
        ok = ~np.isnan(x)
        return float(np.mean(x[ok] <= hrs)) if ok.any() else float("nan")

    return {"events": int(len(idx)),
            "ret_after_q": {str(k): A.q(np.asarray(v)) for k, v in rets.items()},
            "ret_after_mean": {str(k): float(np.nanmean(v)) if np.isfinite(v).any() else float("nan")
                               for k, v in rets.items()},
            "share_up_after": {str(k): float(np.nanmean(np.asarray(v) > 0)) if np.isfinite(v).any() else float("nan")
                               for k, v in rets.items()},
            "further_fall_q": A.q(fall, (0.1, 0.25, 0.5, 0.75)),
            "further_fall_share_10pct": float(np.nanmean(fall <= -0.10)) if np.isfinite(fall).any() else float("nan"),
            "bounce_q": A.q(bounce, (0.25, 0.5, 0.75, 0.9)),
            "bounce_share_10pct": float(np.nanmean(bounce >= 0.10)) if np.isfinite(bounce).any() else float("nan"),
            "below_detection_after_7d": float(np.nanmean(below7)) if np.isfinite(below7).any() else float("nan"),
            "half_recovery_within": {h: within(half_h, h) for h in (24, 72, 168, 720)},
            "full_recovery_within": {h: within(full_h, h) for h in (24, 72, 168, 720)},
            "evaluable_30d": int((~np.isnan(half_h)).sum())}


def chase_dump(p: Panel, F: Feat, levels=(0.10, 0.20), X: float = PRIMARY) -> dict:
    """[dump_tables] chase: every first close at -D over 24 h, dump or not."""
    C, O = p.C, p.O
    n = C.shape[0]
    elig = F.elig()
    out = {}
    for D in levels:
        ev = find_events(C, elig, D, down=True)
        reach, further, hold = [], [], []
        for i in np.where(ev.studied)[0]:
            t, j = int(ev.t[i]), int(ev.j[i])
            if t + 25 >= n:
                continue
            fut = C[t + 1:t + 25, j]
            mn = np.nanmin(fut) if np.isfinite(fut).any() else np.nan
            reach.append(mn <= (1 - X) * C[t - 24, j] if np.isfinite(mn) else np.nan)
            further.append(mn <= 0.8 * C[t, j] if np.isfinite(mn) else np.nan)
            o1, o2 = O[t + 1, j], O[t + 25, j]
            hold.append(o2 / o1 - 1 if np.isfinite(o1) and np.isfinite(o2) else np.nan)
        reach, further, hold = (np.asarray(v, float) for v in (reach, further, hold))
        out[str(D)] = {"events": int(ev.studied.sum()), "evaluable": int(np.isfinite(reach).sum()),
                       "share_reached_X": float(np.nanmean(reach)), "share_further_20pct": float(np.nanmean(further)),
                       "hold24_gross_mean": float(np.nanmean(hold)), "hold24_gross_q": A.q(hold),
                       "hold24_share_down": float(np.nanmean(hold < 0))}
    return out


def classes(p: Panel, ev: Events, df: pd.DataFrame) -> dict:
    out = {"events": int(len(df)), "share_funding_known": float(df["funding_known"].mean()) if len(df) else None}
    t_ms = p.t0 + df["burst_row"].to_numpy(np.int64) * HOUR_MS
    df = df.assign(burst_hour=(t_ms // HOUR_MS) % 24)
    for c in CLASSES:
        g = df[df["cls"] == c]
        res = {"n": int(len(g)), "share": float(len(g) / max(len(df), 1))}
        if len(g):
            for f in ("crowded_longs", "longs_paying", "run_up", "young", "one_candle"):
                res[f"share_{f}"] = float(g[f].mean())
            res["medians"] = {k: float(np.nanmedian(g[f"x_{k}"])) if g[f"x_{k}"].notna().any() else None
                              for k in MEDIANS}
            res["drop24_median"] = float(g["drop24"].median())
            res["per_year"] = {int(y): int(v) for y, v in
                               pd.to_datetime(g["detect_utc"]).dt.year.value_counts().sort_index().items()}
            res["after"] = after_dump(p, ev, g["i"].to_numpy(int))
        out[c] = res
    solo = df["cls"] != "market_wide"
    out["burst_hour_share"] = (np.bincount(df["burst_hour"], minlength=24) / max(len(df), 1)).tolist()
    out["burst_hour_share_not_market_wide"] = (np.bincount(df.loc[solo, "burst_hour"], minlength=24)
                                               / max(int(solo.sum()), 1)).tolist()
    out["share_one_candle"] = float(df["one_candle"].mean()) if len(df) else None
    top = df.sort_values("drop24").head(15)
    out["examples_top15"] = top[["symbol", "detect_utc", "drop24", "cls", "btc24", "crowded_longs", "run_up",
                                 "young"]].to_dict("records")
    return out


def run(p: Panel, F: Feat, log=print) -> dict:
    C = p.C
    elig = F.elig()
    evs = {X: find_events(C, elig, X, down=True) for X in THRESHOLDS}
    log("dump events " + ", ".join(f"{X}: {int(e.studied.sum())}" for X, e in evs.items()))
    Yd = label_drop(C, 24)
    res = {"counts": A.event_counts(p, F, evs)}
    ev = evs[PRIMARY]
    crow, ccol, cown = A.controls(F, C, ev, near=near_mask(C, THRESHOLDS[0], down=True))
    res["before"] = A.before_table(F, ev, crow, ccol, cown)
    res["before_n"] = {"events": int(ev.studied.sum()), "controls": int(crow.size)}
    log("before done")
    res["hazard"] = A.hazard(F, C, Yd, THRESHOLDS)
    res["hazard_by_year"] = A.year_split(p, F, Yd, THRESHOLDS)
    log("hazard done")
    cut = crowded_cut(F, elig)
    rp = recent_pump(C)
    Xd = {**F.X, "recent_pump": rp.astype(np.float32)}
    res["crowded_cut_f_mean7"] = cut
    res["setups"] = A.setups(F, Yd, evs, setup_defs(cut), THRESHOLDS, Xd)
    log("setups done")
    df = classify(p, F, ev, cut, rp)
    res["classes"] = classes(p, ev, df)
    res["after"] = {str(X): after_dump(p, e, np.where(e.studied)[0]) for X, e in evs.items()}
    res["chase"] = chase_dump(p, F)
    log("classes, after, chase done")
    res["qa"] = {**F.qa, **{k: v for k, v in p.qa.items() if k != "symbols_without_funding"}}
    return res
