"""Does the pipeline find nothing where there is nothing, and find a magnet where one is planted?

Null: shuffle whole 5m bars (each bar keeps its high/low/close/VWAP/mark ratios to its open), chain
them into a new price path, keep OI and taker share in their real order. The map then has no causal
link to future prices, so H1 excess and H2 MSE reduction should be about zero.

Planted: the same shuffled path, but every hour the generator looks at its own map (same rules as
H1) and, until the next hour, adds a drift of mu per bar toward the larger notable cluster
(mu = 0.1 x median |5m log return|), over ~2 years. The unchanged pipeline should then report a
positive excess with its interval above zero. If it does not, the test has no power and a null on
real data means nothing.

Both runs go through the same build_features() and eval_h1()/eval_h2() as the real data.
"""
from __future__ import annotations

import json
import math
import time

import numpy as np
import pandas as pd

from .build import BAR_MS, Grid, LiqMap, bar_entries, build_features, clear_bounds, h1_clusters, ms, oi_changes
from .config import OUT, assumption_sets, load_config, load_prereg
from .evaluate import SEED, eval_h1, eval_h2, quarter_starts
from .load import load_frame, load_funding

RATIO_COLS = ["c", "h", "l", "v", "mh", "ml"]


def bar_ratios(f: pd.DataFrame) -> np.ndarray:
    """Log ratios of close/high/low/vwap/mark high/mark low to the bar's open (missing -> 0)."""
    o = f["open"].to_numpy(float)
    mh = np.where(np.isfinite(f["mark_high"]), f["mark_high"], f["high"])
    ml = np.where(np.isfinite(f["mark_low"]), f["mark_low"], f["low"])
    r = np.column_stack([np.log(f[c].to_numpy(float) / o) for c in ("close", "high", "low", "vwap")]
                        + [np.log(mh / o), np.log(ml / o)])
    return np.nan_to_num(r, nan=0.0)


def path_frame(f: pd.DataFrame, r: np.ndarray, open0: float) -> pd.DataFrame:
    """Chain bar ratios into a price path; OI, taker share and volume stay in real order."""
    lc = np.log(open0) + np.concatenate([[0.0], np.cumsum(r[:-1, 0])])   # log open of each bar
    g = pd.DataFrame(index=f.index)
    g["open"] = np.exp(lc)
    g["close"] = np.exp(lc + r[:, 0])
    g["high"] = np.exp(lc + np.maximum.reduce([r[:, 1], r[:, 0], np.zeros(len(r))]))
    g["low"] = np.exp(lc + np.minimum.reduce([r[:, 2], r[:, 0], np.zeros(len(r))]))
    g["vwap"] = np.exp(lc + r[:, 3])
    g["mark_high"] = np.exp(lc + r[:, 4])
    g["mark_low"] = np.exp(lc + r[:, 5])
    g["mark_close"] = g["close"]
    for c in ("volume", "quote_volume", "taker_buy_volume", "tbs", "oi_end"):
        g[c] = f[c].to_numpy(float)
    return g


def planted_path(f: pd.DataFrame, r: np.ndarray, open0: float, params: dict, pre: dict, mu: float) -> tuple[pd.DataFrame, dict]:
    """Generate bar by bar; each hour, drift toward the larger notable cluster of the generator's own map."""
    grid = Grid.from_map_cfg(params)
    t = f.index.to_numpy(np.int64)
    n = len(t)
    d_oi, prev_oi, _ = oi_changes(f["oi_end"].to_numpy(float))
    tbs = f["tbs"].to_numpy(float)
    rr = r.copy()
    m = LiqMap(grid)
    lo_ = math.log(open0)
    direction, hours, drift_hours = 0, 0, 0
    for k in range(n):
        if t[k] % 3_600_000 == 0:
            c = h1_clusters(grid, m.L, m.S, m.scale, math.exp(lo_), pre["h1"])
            direction = 0
            if c["status"] == "sample" and c["mass_up"] != c["mass_down"]:
                direction = 1 if c["mass_up"] > c["mass_down"] else -1
            hours += 1
            drift_hours += direction != 0
        if direction:
            d = direction * mu
            rr[k, 0] += d
            rr[k, 3] += d / 2
            rr[k, 1] = max(rr[k, 1], rr[k, 0])
            rr[k, 2] = min(rr[k, 2], rr[k, 0])
            rr[k, 4] = max(rr[k, 4], rr[k, 0])
            rr[k, 5] = min(rr[k, 5], rr[k, 0])
        # the generator's map sees the bar it just made, exactly as build.run_map would
        ilo, ihi, ok = clear_bounds(grid, np.array([math.exp(lo_ + rr[k, 5])]), np.array([math.exp(lo_ + rr[k, 4])]))
        if ok[0]:
            m.clear(int(ilo[0]), int(ihi[0]))
        if d_oi[k] > 0:
            iL, aL, iS, aS = bar_entries(grid, params, np.array([math.exp(lo_ + rr[k, 3])]), tbs[k:k + 1], d_oi[k:k + 1])
            m.add(iL[0], aL[0], iS[0], aS[0])
        elif d_oi[k] < 0:
            m.decay(float(-d_oi[k] / prev_oi[k]))
        lo_ += rr[k, 0]
    return path_frame(f, rr, open0), {"hours": hours, "drift_hours": drift_hours}


def score(h1: pd.DataFrame, h2: pd.DataFrame | None, pre: dict, lo: int, hi: int, fit_start: int) -> dict:
    first_q = quarter_starts(fit_start + 365 * 86_400_000, hi)[0]
    out = {"h1": eval_h1(h1, pre, lo, hi, first_q, fit_start)}
    if h2 is not None:
        out["h2"] = eval_h2(h2, pre, lo, hi, first_q, fit_start)
    for k in ("calibration_theory", "calibration_map", "coefficients"):
        out["h1"].pop(k, None)
    if "h2" in out:
        out["h2"].pop("coefficients", None)
    return out


def run(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    pre = load_prereg()
    f = load_frame()
    fu = load_funding()
    rng = np.random.default_rng(SEED)
    start = ms(pre["periods"]["train"][0])
    end = ms(pre["periods"]["test"][1], end_of_day=True)
    first = int(f.index[0])
    open0 = float(f["open"].iloc[0])
    r = bar_ratios(f)
    perm = rng.permutation(len(r))
    rs = r[perm]
    res = {"seed": SEED, "null": {}, "planted": {}}

    # Null over the whole span (train + test dates, same OI series).
    g_null = path_frame(f, rs, open0)
    for params in assumption_sets(cfg):
        t0 = time.time()
        h1, h2, _ = build_features(g_null, fu, params, pre, start, end)
        res["null"][params["name"]] = score(h1, h2, pre, start, end, start)
        e = res["null"][params["name"]]["h1"]["excess_hit_rate"]
        print(f"null    {params['name']:16s} H1 excess {e['point']:+.4f} [{e['lo']:+.4f}, {e['hi']:+.4f}] "
              f"n={res['null'][params['name']]['h1']['n_resolved']}  ({time.time() - t0:.0f} s)", flush=True)

    # Planted magnet over ~2 years (3-month burn-in, then 2 years of samples).
    p_end_day = (pd.Timestamp(pre["periods"]["train"][0]) + pd.DateOffset(years=2) - pd.Timedelta(days=1)).date()
    p_end = ms(str(p_end_day), end_of_day=True)
    span = f.index.to_numpy(np.int64) < p_end + 8 * 86_400_000          # + room for 7-day outcomes
    fs, rs_span = f[span], rs[span]
    lr = np.abs(rs_span[:, 0])
    mu = 0.1 * float(np.median(lr[lr > 0]))
    res["planted_mu"] = mu
    res["planted_period"] = [pre["periods"]["train"][0], str(p_end_day)]
    # x1 is the pre-registered check. x3 and x10 are an added power curve (not pre-registered):
    # how strong would a magnet have to be for this test to see it?
    res["power"] = {}
    for mult in (1, 3, 10):
        for params in assumption_sets(cfg):
            t0 = time.time()
            g, info = planted_path(fs, rs_span, open0, params, pre, mu * mult)
            h1, _, _ = build_features(g, fu, params, pre, start, p_end)
            out = score(h1, None, pre, start, p_end, start)
            out["generator"] = info
            if mult == 1:
                res["planted"][params["name"]] = out
            else:
                res["power"].setdefault(f"x{mult}", {})[params["name"]] = out
            e = out["h1"]["excess_hit_rate"]
            print(f"planted x{mult:<2d} {params['name']:16s} H1 excess {e['point']:+.4f} [{e['lo']:+.4f}, {e['hi']:+.4f}] "
                  f"n={out['h1']['n_resolved']} drift hours {info['drift_hours']}/{info['hours']}  "
                  f"({time.time() - t0:.0f} s)", flush=True)
    res["first_bar_ms"] = first
    OUT.mkdir(exist_ok=True)
    (OUT / "synthetic.json").write_text(json.dumps(res, indent=1))
    return res
