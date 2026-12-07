"""Map validity: does the rebuilt map put liquidations where they really happen?

Separate from the pre-registered H1/H2 (added 27 Nov 2026 at the owner's request, after the main run).
For every 5m bar the map state *before* the bar says whether the bar's mark-price range reaches a
notable band (H1 rule: >= 3x the mean band mass within +-15% of the bar's open): long bands below the
open (reached by the mark low) or short bands above (reached by the mark high). Crossing bars are
compared with bars of the same size that cross none: cells of ln(range) in 0.05 bins x body share
|return|/range in quarters x direction; the effect is the crossing-weighted mean of within-cell
differences, with a moving-block bootstrap over days. A balance check reports how far crossing bars
still differ from their controls in range and |return| inside the cells.

The first run (27 Nov 2026) used |return| decile x range decile cells. 95% of crossing bars fell in
the top range decile and had about twice the range of their controls, so the effect mostly measured
bar size. The cells were refined before anything was reported; the first run's numbers are named in
the report.

Outcomes:
1. OI drop in the bar (bp of OI), full history. A proxy: liquidations close positions, so OI falls.
   A 5m OI change beyond +-20% is a data error, not an outcome (2021-05-22 05:15-05:30: the feed came
   back from an outage at 2,772 and ramped to 28,000; real cascades peak near 13%).
2. Binance COIN-M BTCUSD_PERP liquidation snapshots (Vision, 2023-06-25 .. 2024-10-14): seconds per
   bar with at least one liquidation on the side the map predicts. The source is capped at one order
   per second, so sizes are not summed. COIN-M is a different contract from the USDT-M map.
3. Tardis free first-of-month days (Binance USD-M, capped; Bybit, complete): the same, PRIVATE
   (Tardis terms cl. 9.2), written only to out/ and report/private/ (both gitignored).
"""
from __future__ import annotations

import gzip
import io
import json
import math
import time
import zipfile

import numpy as np
import pandas as pd

from .build import BAND_BINS, Grid, LiqMap, bar_entries, clear_bounds, oi_changes
from .config import OUT, RAW, REPORT, assumption_sets, load_config, load_prereg
from .evaluate import SEED
from .load import BAR_MS, load_frame

BLOCK_DAYS = 7
REPS = 2000
LR_BIN = 0.05           # ln(range) bin width: crossing bars and controls differ in range by at most ~5%
BODY_BINS = 4           # |return| / range in quarters
OI_ERR = 0.20           # a 5m OI change beyond +-20% is a data error
TARDIS_MIN_ROWS = 5     # a day with fewer rows is treated as a coverage gap


# ------------------------------------------------------------------ per-bar crossings

def crossings(f: pd.DataFrame, params: dict, pre: dict) -> pd.DataFrame:
    """Replay the map; before each bar record whether its mark range reaches a notable band."""
    grid = Grid.from_map_cfg(params)
    h1 = pre["h1"]
    n = len(f)
    op = f["open"].to_numpy(float)
    ml = np.where(np.isfinite(f["mark_low"]), f["mark_low"], f["low"])
    mh = np.where(np.isfinite(f["mark_high"]), f["mark_high"], f["high"])
    i_lo, i_hi, clear_ok = clear_bounds(grid, ml, mh)
    d_oi, prev_oi, _ = oi_changes(f["oi_end"].to_numpy(float))
    iL, aL, iS, aS = bar_entries(grid, params, f["vwap"].to_numpy(float), f["tbs"].to_numpy(float), d_oi)
    add_any = (aL.sum(1) > 0) | (aS.sum(1) > 0)
    dec = np.where(d_oi < 0, -d_oi / prev_oi, 0.0)
    crossL = np.zeros(n, bool)
    crossS = np.zeros(n, bool)
    massL = np.zeros(n)
    massS = np.zeros(n)
    m = LiqMap(grid)
    w = h1["notable_window"]
    for k in range(n):
        p = op[k]
        if clear_ok[k] and np.isfinite(p) and (m.hiL >= 0 or m.loS < grid.n):
            b0 = grid.first_band_centre_ge(p * (1 - w))
            b1 = grid.last_band_centre_le(p * (1 + w))
            s0, s1 = b0 * BAND_BINS, (b1 + 1) * BAND_BINS
            mean = (m.L[s0:s1].sum() + m.S[s0:s1].sum()) / (b1 - b0 + 1)
            if mean > 0:
                thr = h1["notable_ratio"] * mean
                lo_b = grid.first_band_centre_ge(ml[k])
                hi_b = grid.last_band_centre_le(p)
                if lo_b <= hi_b:
                    crossL[k] = bool((m.L[lo_b * BAND_BINS:(hi_b + 1) * BAND_BINS].reshape(-1, BAND_BINS).sum(1) >= thr).any())
                lo_b = grid.first_band_centre_ge(p)
                hi_b = grid.last_band_centre_le(mh[k])
                if lo_b <= hi_b:
                    crossS[k] = bool((m.S[lo_b * BAND_BINS:(hi_b + 1) * BAND_BINS].reshape(-1, BAND_BINS).sum(1) >= thr).any())
            # model liquidations in this bar: what the clear step is about to remove
            lo = max(int(i_lo[k]), 0)
            if lo <= m.hiL:
                massL[k] = m.L[lo:m.hiL + 1].sum() * m.scale
            hi = min(int(i_hi[k]), grid.n - 1)
            if hi >= m.loS:
                massS[k] = m.S[m.loS:hi + 1].sum() * m.scale
        if clear_ok[k]:
            m.clear(int(i_lo[k]), int(i_hi[k]))
        if add_any[k]:
            m.add(iL[k], aL[k], iS[k], aS[k])
        elif dec[k] > 0:
            m.decay(float(dec[k]))
    return pd.DataFrame({"crossL": crossL, "crossS": crossS, "massL": massL, "massS": massS}, index=f.index)


def bar_cells(f: pd.DataFrame) -> tuple[np.ndarray, pd.DataFrame]:
    """Cell id per bar: ln(range) bin x body-share quarter x direction; -1 if unusable (or zero range)."""
    ret = np.log(f["close"] / f["open"]).to_numpy()
    rng = np.log(f["high"] / f["low"]).to_numpy()
    ok = np.isfinite(ret) & np.isfinite(rng) & (rng > 0)
    safe = np.where(ok, rng, 1.0)
    lb = np.floor(np.log(safe) / LR_BIN).astype(np.int64)
    lb = lb - (lb[ok].min() if ok.any() else 0)
    body = np.clip((np.abs(ret) / safe * BODY_BINS).astype(np.int64), 0, BODY_BINS - 1)
    up = (ret > 0).astype(np.int64)
    cell = np.where(ok, (lb * BODY_BINS + body) * 2 + up, -1)
    return cell, pd.DataFrame({"ret": ret, "range": rng}, index=f.index)


def matched_effect(y: np.ndarray, treat: np.ndarray, cell: np.ndarray, day: np.ndarray,
                   block_days: int = BLOCK_DAYS, reps: int = REPS, seed: int = SEED) -> dict:
    """Mean over treated bars of (y - mean y of untreated bars in the same cell), block-bootstrapped by day."""
    ok = np.isfinite(y) & (cell >= 0)
    treat = np.asarray(treat, bool)
    if not (ok & treat).any() or not (ok & ~treat).any():
        nan = float("nan")
        return {"effect": nan, "control_mean": nan, "treated_mean": nan, "n_treated": int((ok & treat).sum()),
                "n_control": int((ok & ~treat).sum()), "days": 0, "lo": nan, "hi": nan}
    y, treat, cell, day = y[ok], treat[ok], cell[ok], day[ok]
    days, dix = np.unique(day, return_inverse=True)
    keep = np.isin(cell, np.unique(cell[treat]))             # cells without a crossing bar add nothing
    y, treat, cell, dix = y[keep], treat[keep], cell[keep], dix[keep]
    cell = np.unique(cell, return_inverse=True)[1]
    nd, nc = len(days), int(cell.max()) + 1
    A = np.zeros((nd, nc, 4))
    np.add.at(A, (dix, cell, 0), treat)
    np.add.at(A, (dix, cell, 1), np.where(treat, y, 0.0))
    np.add.at(A, (dix, cell, 2), ~treat)
    np.add.at(A, (dix, cell, 3), np.where(treat, 0.0, y))

    def stat(S: np.ndarray) -> tuple[float, float]:
        nt, st, nc_, sc = S[..., 0], S[..., 1], S[..., 2], S[..., 3]
        use = (nt > 0) & (nc_ > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            diff = np.where(use, st / nt - sc / nc_, 0.0)
            ctrl = np.where(use, sc / nc_, 0.0)
        wt = np.where(use, nt, 0.0)
        tot = wt.sum(-1)
        with np.errstate(divide="ignore", invalid="ignore"):   # a resample with no matched crossing bar -> NaN, dropped
            return (diff * wt).sum(-1) / tot, (ctrl * wt).sum(-1) / tot

    tot = A.sum(0)
    eff, base = stat(tot)
    out = {"effect": float(eff), "control_mean": float(base), "treated_mean": float(eff + base),
           "n_treated": int(tot[:, 0].sum()), "n_treated_matched": int(tot[tot[:, 2] > 0, 0].sum()),
           "n_control": int(tot[:, 2].sum()), "days": nd}
    if nd < 3 or reps <= 0:
        return out | {"lo": float("nan"), "hi": float("nan")}
    B = min(block_days, nd)
    cs = np.concatenate([np.zeros((1, nc, 4)), np.cumsum(A, 0)])
    n_full, rem = divmod(nd, B)
    rng = np.random.default_rng(seed)
    boots = np.empty(reps)
    for r in range(reps):
        s = rng.integers(0, nd - B + 1, n_full)
        S = (cs[s + B] - cs[s]).sum(0)
        if rem:
            s2 = rng.integers(0, nd - rem + 1)
            S = S + cs[s2 + rem] - cs[s2]
        boots[r] = stat(S)[0]
    boots = boots[np.isfinite(boots)]
    if not len(boots):
        return out | {"lo": float("nan"), "hi": float("nan")}
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return out | {"lo": float(lo), "hi": float(hi)}


# ------------------------------------------------------------------ real liquidation sources

def liq_seconds(times_ms: np.ndarray, long_liq: np.ndarray, grid_t: np.ndarray) -> pd.DataFrame:
    """Per 5m bar: seconds with >= 1 long liquidation and with >= 1 short liquidation."""
    out = {}
    for name, sel in (("liq_long_s", long_liq), ("liq_short_s", ~long_liq)):
        sec = np.unique(times_ms[sel] // 1000)
        bar = (sec * 1000) // BAR_MS * BAR_MS
        b, c = np.unique(bar, return_counts=True)
        out[name] = pd.Series(c, index=b).reindex(grid_t, fill_value=0).to_numpy()
    return pd.DataFrame(out, index=grid_t)


def read_coinm() -> tuple[pd.DataFrame, list[str]]:
    """COIN-M snapshots: side SELL = forced sell = a long was liquidated."""
    rows, days = [], []
    files = sorted((RAW / "liq_binance_cm").glob("*.zip"))
    if not files:
        return pd.DataFrame({"t": np.array([], np.int64), "long_liq": np.array([], bool)}), []
    for p in files:
        with zipfile.ZipFile(p) as z:
            (name,) = z.namelist()
            if z.getinfo(name).file_size > 64 * 1024 * 1024:
                raise ValueError(f"{p.name}: too large")
            d = pd.read_csv(io.BytesIO(z.read(name)))
        d = d.drop_duplicates()
        rows.append(pd.DataFrame({"t": d["time"].astype("int64"), "long_liq": d["side"].astype(str).str.upper() == "SELL"}))
        days.append(p.stem[-10:])                         # ...-liquidationSnapshot-YYYY-MM-DD
    return pd.concat(rows, ignore_index=True), days


def read_tardis(folder: str) -> tuple[pd.DataFrame, list[str]]:
    """Tardis normalised liquidations: side 'sell' = a long was liquidated (checked against returns below)."""
    rows, days = [], []
    for p in sorted((RAW / folder).glob("*.csv.gz")):
        raw = gzip.open(p).read(256 * 1024 * 1024 + 1)
        if len(raw) > 256 * 1024 * 1024:
            raise ValueError(f"{p.name}: too large")
        if not raw.strip():                               # empty file: no data that day (not zero liquidations)
            continue
        d = pd.read_csv(io.BytesIO(raw))
        if len(d) < TARDIS_MIN_ROWS:                      # partial coverage: no data that day
            continue
        t = d["timestamp"].astype("int64")
        t = t // 1000 if t.iloc[0] > 10**14 else t       # microseconds -> ms
        rows.append(pd.DataFrame({"t": t, "long_liq": d["side"].astype(str).str.lower() == "sell"}))
        days.append(p.name[:10])
    return (pd.concat(rows, ignore_index=True) if rows else pd.DataFrame({"t": [], "long_liq": []})), days


def side_check(liq: pd.DataFrame, ret: np.ndarray) -> dict:
    """Do 'long liquidation' seconds come with falling prices? (sign check of the side convention)"""
    ok = (liq["liq_long_s"] + liq["liq_short_s"]).to_numpy() > 0
    if ok.sum() < 20:
        return {"bars": int(ok.sum())}
    down = ret[ok] < 0
    lg = liq["liq_long_s"].to_numpy()[ok]
    sh = liq["liq_short_s"].to_numpy()[ok]
    return {"bars": int(ok.sum()), "long_share_in_down_bars": float(lg[down].sum() / max(lg[down].sum() + sh[down].sum(), 1)),
            "long_share_in_up_bars": float(lg[~down].sum() / max(lg[~down].sum() + sh[~down].sum(), 1))}


def side_effects(liq: pd.DataFrame, cr: pd.DataFrame, cell: np.ndarray, day: np.ndarray, sel: np.ndarray,
                 reps: int, block: int) -> dict:
    out = {}
    for side, tr, col in (("long", "crossL", "liq_long_s"), ("short", "crossS", "liq_short_s")):
        y = liq[col].to_numpy(float)
        out[side] = matched_effect(np.where(sel, y, np.nan), cr[tr].to_numpy(), cell, day, block, reps)
    y = (liq["liq_long_s"] + liq["liq_short_s"]).to_numpy(float)
    t = (cr["crossL"] | cr["crossS"]).to_numpy()
    out["either"] = matched_effect(np.where(sel, y, np.nan), t, cell, day, block, reps)
    return out


def run(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    pre = load_prereg()
    f = load_frame()
    t = f.index.to_numpy(np.int64)
    day = t // 86_400_000
    cell, _ = bar_cells(f)
    oi = f["oi_end"].to_numpy(float)
    prev = np.concatenate([[np.nan], oi[:-1]])
    chg = np.log(oi / prev)
    oi_err = np.abs(chg) > math.log(1 + OI_ERR)               # data errors (see module docstring)
    oi_drop_bp = np.where(oi_err, np.nan, -chg * 1e4)          # positive = OI fell during the bar
    with np.errstate(divide="ignore"):
        lrng = np.log(np.log(f["high"] / f["low"]).to_numpy())  # -inf for zero-range bars, dropped later
    aret = np.abs(np.log(f["close"] / f["open"]).to_numpy())
    start = int(pd.Timestamp(cfg["data"]["metrics_start"], tz="UTC").value // 1_000_000)
    in_hist = t >= start + 7 * 86_400_000                      # skip the first map week

    cm, cm_days = read_coinm()
    cm_liq = liq_seconds(cm["t"].to_numpy(np.int64), cm["long_liq"].to_numpy(bool), t)
    cm_day_ms = np.array([pd.Timestamp(d, tz="UTC").value // 1_000_000 for d in cm_days], dtype=np.int64)
    in_cm = np.isin(day * 86_400_000, cm_day_ms)
    ret = np.log(f["close"] / f["open"]).to_numpy()

    tardis = {}
    for name, folder in (("binance_usdm", "tardis_binance_futures_liq"), ("bybit", "tardis_bybit_liq")):
        td, td_days = read_tardis(folder)
        if not len(td_days):
            continue
        liq = liq_seconds(td["t"].to_numpy(np.int64), td["long_liq"].to_numpy(bool), t)
        dms = np.array([pd.Timestamp(d, tz="UTC").value // 1_000_000 for d in td_days], dtype=np.int64)
        tardis[name] = (liq, np.isin(day * 86_400_000, dms) & in_hist, td_days)

    res = {"public": {"matching": f"ln(range) bins of {LR_BIN} x body share in {BODY_BINS} bins x direction",
                      "oi_data_error_bars": [str(pd.Timestamp(int(x), unit="ms", tz="UTC")) for x in t[oi_err]],
                      "coinm_days": len(cm_days), "coinm_range": [cm_days[0], cm_days[-1]] if cm_days else None,
                      "coinm_side_check": side_check(cm_liq[in_cm], ret[in_cm]), "sets": {}},
           "private": {"note": "Tardis-derived: private (Tardis terms cl. 9.2). Do not share.", "sets": {},
                       "side_check": {k: side_check(v[0][v[1]], ret[v[1]]) for k, v in tardis.items()},
                       "days": {k: len(v[2]) for k, v in tardis.items()}}}
    for params in assumption_sets(cfg):
        t0 = time.time()
        cr = crossings(f, params, pre)
        crosses = (cr["crossL"] | cr["crossS"]).to_numpy()
        oi_sel = np.where(in_hist, oi_drop_bp, np.nan)
        hist = lambda y: np.where(in_hist, y, np.nan)
        pub = {"bars": int(in_hist.sum()), "share_bars_crossing": float(crosses[in_hist].mean()),
               # balance: crossing minus matched controls inside the cells (0 = same size); no CI needed
               "balance_log_range": matched_effect(hist(lrng), crosses, cell, day, reps=0)["effect"],
               "balance_abs_ret": matched_effect(hist(aret), crosses, cell, day, reps=0)["effect"],
               "oi_drop_bp": matched_effect(oi_sel, crosses, cell, day),
               "oi_drop_bp_long_side": matched_effect(oi_sel, cr["crossL"].to_numpy(), cell, day),
               "oi_drop_bp_short_side": matched_effect(oi_sel, cr["crossS"].to_numpy(), cell, day),
               "coinm_liq_seconds": side_effects(cm_liq, cr, cell, day, in_cm, REPS, BLOCK_DAYS)}
        # dose: does more model mass cleared in a bar go with a bigger OI drop? (Spearman, bars with any)
        mass = (cr["massL"] + cr["massS"]).to_numpy()
        sel = in_hist & (mass > 0) & np.isfinite(oi_drop_bp)
        if sel.sum() > 100:
            a = pd.Series(mass[sel]).rank().to_numpy()
            b = pd.Series(oi_drop_bp[sel]).rank().to_numpy()
            pub["spearman_cleared_mass_vs_oi_drop"] = float(np.corrcoef(a, b)[0, 1])
            rr = pd.Series(np.log(f["high"] / f["low"]).to_numpy()[sel]).rank().to_numpy()
            pub["spearman_range_vs_oi_drop_same_bars"] = float(np.corrcoef(rr, b)[0, 1])
        res["public"]["sets"][params["name"]] = pub
        priv = {}
        for name, (liq, sel_d, _) in tardis.items():
            priv[name] = side_effects(liq, cr, cell, day, sel_d, REPS, 1)   # one-day blocks: days are a month apart
        res["private"]["sets"][params["name"]] = priv
        e = pub["oi_drop_bp"]
        c = pub["coinm_liq_seconds"]["either"]
        print(f"validity {params['name']:16s} OI drop {e['effect']:+.2f} bp [{e['lo']:+.2f}, {e['hi']:+.2f}] "
              f"(control {e['control_mean']:+.2f}, n={e['n_treated']})  COIN-M liq s {c['effect']:+.3f} "
              f"[{c['lo']:+.3f}, {c['hi']:+.3f}] (control {c['control_mean']:.3f})  balance ln range "
              f"{pub['balance_log_range']:+.3f}  ({time.time() - t0:.0f} s)", flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / "validity.json").write_text(json.dumps(res["public"], indent=1))
    (OUT / "validity_private.json").write_text(json.dumps(res["private"], indent=1))
    write_private(res["private"])
    return res


def write_private(priv: dict) -> None:
    """Private appendix for Tardis-derived numbers. report/private/ is gitignored; never share it."""
    d = REPORT / "private"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for s, v in priv["sets"].items():
        for src, e in v.items():
            for side in ("long", "short", "either"):
                r = e[side]
                rows.append(f"<tr><td>{s}</td><td>{src}</td><td>{side}</td><td>{r['n_treated']}</td>"
                            f"<td>{r['control_mean']:.3f}</td><td>{r['treated_mean']:.3f}</td>"
                            f"<td>{r['effect']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}]</td></tr>")
    html = ("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,"
            "initial-scale=1'><title>Private Tardis appendix</title><style>body{font:14px system-ui,sans-serif;"
            "margin:24px 16px;max-width:960px}table{border-collapse:collapse}td,th{padding:4px 8px;border-bottom:1px solid #ddd;"
            "text-align:right}td:first-child,td:nth-child(2),td:nth-child(3){text-align:left}.w{background:#fff4d6;"
            "padding:8px 12px;border-radius:6px}</style></head><body>"
            "<p class=w><b>PRIVATE.</b> Derived from Tardis.dev free samples; Tardis terms cl. 9.2 forbid redistributing "
            "the data or anything derived from it. Do not publish or share this page.</p>"
            "<h1>Map validity cross-check on Tardis days</h1>"
            f"<p>Days: {json.dumps(priv['days'])}. Side convention check (share of long liquidations in down / up bars): "
            f"{json.dumps(priv['side_check'])}</p>"
            "<p>Seconds per 5m bar with at least one liquidation on the predicted side; crossing bars vs bars of the same "
            "size that cross no notable band. One-day bootstrap blocks. About 75 days: a cross-check, not evidence. "
            "Binance USD-M is capped at one liquidation per second; Bybit is complete.</p>"
            "<table><tr><th>Set</th><th>Source</th><th>Side</th><th>Crossing bars</th><th>Control mean s</th>"
            "<th>Crossing mean s</th><th>Difference [95% CI]</th></tr>" + "".join(rows) + "</table></body></html>")
    (d / "index.html").write_text(html, encoding="utf-8")
