"""Point-in-time liquidation map and the H1/H2 feature snapshots, per assumption set.

No-lookahead contract (checked by tests/test_lookahead.py):
- Bar k covers [t_k, t_k + 5m); everything in row k is known when it closes.
- The map is updated bar by bar, in time order, with nothing but that bar's row.
- A decision at time tau uses the map state after the bar that closed at tau - 5m (one bar of
  publication delay for the OI snapshot) and the reference price p = close of the bar ending at tau.
  In the loop: after processing bar k, the decision time is tau = t_k + 10m and p = close[k + 1].
- Controls use bars that closed at or before tau; funding settled at or before tau - 5m.
- Outcomes (y_*, t_res) use only bars that open at or after tau. They are labels, stored beside the
  features, and evaluate.py fits on them only after they have resolved.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import CACHE, assumption_sets, load_config, load_prereg
from .load import BAR_MS, load_frame, load_funding

BAND_BINS = 5          # 0.25% bands = 5 bins of 0.05%
MAX_OI_GAP_BARS = 12   # an OI change across a longer gap is not applied (unknown timing)
H1_COLS = ["tau", "p", "status", "up", "down", "a", "b", "p0_up", "mass_up", "mass_down"]
EPS = 1e-9             # a level exactly at a bin-centre boundary counts as reached


@dataclass(frozen=True)
class Grid:
    """Fixed log-price grid. Bin i holds levels in [exp(lmin + i w), exp(lmin + (i+1) w)), centre at i + 0.5."""
    lmin: float
    w: float
    n: int

    @classmethod
    def from_map_cfg(cls, m: dict) -> "Grid":
        w = float(m["bin_width_log"])
        lmin = math.log(m["price_min"])
        n = math.ceil(math.log(m["price_max"] / m["price_min"]) / w)
        n += (-n) % BAND_BINS
        return cls(lmin, w, n)

    def index(self, price):
        return np.floor((np.log(price) - self.lmin) / self.w).astype(np.int64)

    def centre(self, i):
        return np.exp(self.lmin + (np.asarray(i) + 0.5) * self.w)

    def band_centre(self, b):
        return np.exp(self.lmin + (np.asarray(b) * BAND_BINS + BAND_BINS / 2) * self.w)

    # Inclusive bounds; EPS absorbs float noise when x sits exactly on a centre.
    def first_bin_centre_ge(self, x: float) -> int:
        return int(math.ceil((math.log(x) - self.lmin) / self.w - 0.5 - EPS))

    def last_bin_centre_le(self, x: float) -> int:
        return int(math.floor((math.log(x) - self.lmin) / self.w - 0.5 + EPS))

    def first_band_centre_ge(self, x: float) -> int:
        return int(math.ceil((math.log(x) - self.lmin) / (self.w * BAND_BINS) - 0.5 - EPS))

    def last_band_centre_le(self, x: float) -> int:
        return int(math.floor((math.log(x) - self.lmin) / (self.w * BAND_BINS) - 0.5 + EPS))


def liq_price(entry, lev, mm: float, side: str):
    """Isolated-margin liquidation price of a linear contract, ignoring fees and funding:
    long entry * (1 - 1/L + mm), short entry * (1 + 1/L - mm). Broadcasts like numpy."""
    lev = np.asarray(lev, dtype=float)
    if side == "long":
        return entry * (1 - 1 / lev + mm)
    if side == "short":
        return entry * (1 + 1 / lev - mm)
    raise ValueError(side)


def side_weights(tbs, side_split: str):
    """Weights of the long and short side of new contracts; both average 1."""
    tbs = np.asarray(tbs, dtype=float)
    if side_split == "even":
        return np.ones_like(tbs), np.ones_like(tbs)
    if side_split == "taker":
        t = np.clip(np.nan_to_num(tbs, nan=0.5), 0.0, 1.0)
        return 2 * t, 2 * (1 - t)
    raise ValueError(side_split)


class LiqMap:
    """Long-liquidation mass L and short-liquidation mass S (BTC) on the grid.

    Decay is a lazy global scale (actual = raw * scale), so a bar costs O(levels touched).
    """

    def __init__(self, grid: Grid):
        self.g = grid
        self.L = np.zeros(grid.n)
        self.S = np.zeros(grid.n)
        self.scale = 1.0
        self.hiL = -1          # every long bin above hiL is empty
        self.loS = grid.n      # every short bin below loS is empty

    def clear(self, i_lo: int, i_hi: int) -> None:
        """Long levels with centre >= mark low (bin >= i_lo) and short levels <= mark high (bin <= i_hi) are hit."""
        lo = max(i_lo, 0)
        if lo <= self.hiL:
            self.L[lo:self.hiL + 1] = 0.0
            self.hiL = lo - 1
        hi = min(i_hi, self.g.n - 1)
        if hi >= self.loS:
            self.S[self.loS:hi + 1] = 0.0
            self.loS = hi + 1

    def add(self, iL: np.ndarray, aL: np.ndarray, iS: np.ndarray, aS: np.ndarray) -> None:
        # Tiers are >= 0.4% apart, so the indices in one call are distinct and += is exact.
        inv = 1.0 / self.scale
        self.L[iL] += aL * inv
        self.S[iS] += aS * inv
        if len(iL):
            self.hiL = max(self.hiL, int(iL.max()))
        if len(iS):
            self.loS = min(self.loS, int(iS.min()))

    def decay(self, frac: float) -> None:
        """Closed contracts remove the same share of every open position (both sides)."""
        self.scale *= 1.0 - min(max(frac, 0.0), 0.999999)
        if self.scale < 1e-12:
            self.L *= self.scale
            self.S *= self.scale
            self.scale = 1.0

    def actual(self) -> tuple[np.ndarray, np.ndarray]:
        return self.L * self.scale, self.S * self.scale


def oi_changes(oi_end: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """Per bar: OI change since the last known snapshot and that snapshot (point in time).

    A change across a gap longer than MAX_OI_GAP_BARS is not applied (its timing is unknown).
    Nothing here looks forward: bar k uses oi_end[k] and earlier snapshots only.
    """
    n = len(oi_end)
    valid = ~np.isnan(oi_end)
    idx = np.where(valid, np.arange(n), -1)
    last = np.maximum.accumulate(idx)                     # last valid index at or before k
    prev = np.concatenate([[-1], last[:-1]])              # last valid index before k
    ok = valid & (prev >= 0) & (np.arange(n) - prev <= MAX_OI_GAP_BARS)
    prev_oi = np.where(prev >= 0, oi_end[np.maximum(prev, 0)], np.nan)
    d = np.where(ok, oi_end - prev_oi, 0.0)
    skipped = int((valid & (prev >= 0) & ~ok).sum())
    return d, prev_oi, skipped


def bar_entries(grid: Grid, params: dict, vwap, tbs, d_oi):
    """Bin indices and masses that each bar adds (new contracts at the bar's VWAP)."""
    lev = np.asarray(params["leverage"], dtype=float)
    lw = np.asarray(params["leverage_weights"], dtype=float)
    mm = float(params["maintenance_margin"])
    vwap = np.asarray(vwap, dtype=float)
    new = np.where(np.asarray(d_oi) > 0, d_oi, 0.0) * float(params["leveraged_share"])
    new = np.where(np.isfinite(vwap), new, 0.0)
    wl, ws = side_weights(tbs, params["side_split"])
    v = np.where(np.isfinite(vwap), vwap, 1.0)
    pl = liq_price(v[:, None], lev, mm, "long")
    ps = liq_price(v[:, None], lev, mm, "short")
    iL, iS = grid.index(pl), grid.index(ps)
    aL = (new * wl)[:, None] * lw
    aS = (new * ws)[:, None] * lw
    aL = np.where((iL >= 0) & (iL < grid.n), aL, 0.0)
    aS = np.where((iS >= 0) & (iS < grid.n), aS, 0.0)
    return np.clip(iL, 0, grid.n - 1), aL, np.clip(iS, 0, grid.n - 1), aS


def clear_bounds(grid: Grid, mark_low, mark_high):
    """Per bar: first long bin with centre >= mark low, last short bin with centre <= mark high."""
    lo = np.ceil((np.log(mark_low) - grid.lmin) / grid.w - 0.5 - EPS)
    hi = np.floor((np.log(mark_high) - grid.lmin) / grid.w - 0.5 + EPS)
    ok = np.isfinite(lo) & np.isfinite(hi)
    return np.where(ok, lo, 0).astype(np.int64), np.where(ok, hi, 0).astype(np.int64), ok


# --------------------------------------------------------------------------------------------
# Features: pure functions of (map arrays, p). Used by the build loop, synthetic.py and the
# CoinGlass comparison.

def h1_clusters(grid: Grid, L: np.ndarray, S: np.ndarray, scale: float, p: float, h1: dict) -> dict:
    """Nearest notable short band above p and long band below p (pre-registered [h1] rules)."""
    w = h1["notable_window"]
    b0 = grid.first_band_centre_ge(p * (1 - w))
    b1 = grid.last_band_centre_le(p * (1 + w))
    Lb = L[b0 * BAND_BINS:(b1 + 1) * BAND_BINS].reshape(-1, BAND_BINS).sum(1) * scale
    Sb = S[b0 * BAND_BINS:(b1 + 1) * BAND_BINS].reshape(-1, BAND_BINS).sum(1) * scale
    mean = float((Lb + Sb).mean()) if len(Lb) else 0.0
    if mean <= 0:
        return {"status": "empty_map"}
    thr = h1["notable_ratio"] * mean
    bands = np.arange(b0, b1 + 1)
    centres = grid.band_centre(bands)
    up_ok = (centres >= p * (1 + h1["search_min"])) & (centres <= p * (1 + h1["search_max"])) & (Sb >= thr)
    dn_ok = (centres <= p / (1 + h1["search_min"])) & (centres >= p / (1 + h1["search_max"])) & (Lb >= thr)
    if not up_ok.any() or not dn_ok.any():
        return {"status": "no_pair"}
    u = int(np.flatnonzero(up_ok)[0])      # nearest above
    d = int(np.flatnonzero(dn_ok)[-1])     # nearest below
    up, down = float(centres[u]), float(centres[d])
    a, b = math.log(up / p), math.log(p / down)
    return {"status": "sample", "up": up, "down": down, "a": a, "b": b, "p0_up": b / (a + b),
            "mass_up": float(Sb[u]), "mass_down": float(Lb[d])}


def near_fraction(grid: Grid, L: np.ndarray, S: np.ndarray, p: float, width: float) -> float:
    """Share of all model liquidation mass with level centre in [p(1-width), p(1+width)]."""
    tot = L.sum() + S.sum()
    if tot <= 0:
        return float("nan")
    i0 = max(grid.first_bin_centre_ge(p * (1 - width)), 0)
    i1 = min(grid.last_bin_centre_le(p * (1 + width)), grid.n - 1)
    return float((L[i0:i1 + 1].sum() + S[i0:i1 + 1].sum()) / tot)


# --------------------------------------------------------------------------------------------

def sample_times(t: np.ndarray, every_ms: int, start_ms: int, end_ms: int) -> np.ndarray:
    lo = -(-max(start_ms, int(t[0])) // every_ms) * every_ms
    return np.arange(lo, end_ms, every_ms, dtype=np.int64)


def run_map(f: pd.DataFrame, params: dict, pre: dict, h1_times: np.ndarray, h2_times: np.ndarray,
            stop_ms: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict, LiqMap]:
    """Replay the bars in order; snapshot features at every decision time (see module docstring)."""
    grid = Grid.from_map_cfg(params)
    t = f.index.to_numpy(np.int64)
    n = len(t)
    close = f["close"].to_numpy(float)
    ml = np.where(np.isfinite(f["mark_low"]), f["mark_low"], f["low"])
    mh = np.where(np.isfinite(f["mark_high"]), f["mark_high"], f["high"])
    i_lo, i_hi, clear_ok = clear_bounds(grid, ml, mh)
    d_oi, prev_oi, skipped = oi_changes(f["oi_end"].to_numpy(float))
    iL, aL, iS, aS = bar_entries(grid, params, f["vwap"].to_numpy(float), f["tbs"].to_numpy(float), d_oi)
    add_any = (aL.sum(1) > 0) | (aS.sum(1) > 0)
    dec = np.where(d_oi < 0, -d_oi / prev_oi, 0.0)

    # bar k is followed by decision time t_k + 10m
    pos = {int(x): j for j, x in enumerate(t)}
    h1_at = {}
    for tau in h1_times:
        k = pos.get(int(tau) - 2 * BAR_MS)
        if k is not None:
            h1_at[k] = int(tau)
    h2_set = set(int(x) for x in h2_times)
    h1h = pre["h1"]

    m = LiqMap(grid)
    rows1, rows2 = [], []
    last = n - 1 if stop_ms is None else min(n - 1, int(np.searchsorted(t, stop_ms, "left")) - 1)
    for k in range(last + 1):
        if clear_ok[k]:
            m.clear(int(i_lo[k]), int(i_hi[k]))
        if add_any[k]:
            m.add(iL[k], aL[k], iS[k], aS[k])
        elif dec[k] > 0:
            m.decay(float(dec[k]))
        tau = h1_at.get(k)
        if tau is None or k + 1 >= n:
            continue
        p = close[k + 1]
        if not np.isfinite(p):
            rows1.append({"tau": tau, "p": np.nan, "status": "no_price"})
            continue
        c = h1_clusters(grid, m.L, m.S, m.scale, p, h1h)
        rows1.append({"tau": tau, "p": p, **c})
        if tau in h2_set:
            La, Sa = m.actual()
            rows2.append({"tau": tau, "p": p, "frac2": near_fraction(grid, La, Sa, p, 0.02),
                          "frac1": near_fraction(grid, La, Sa, p, 0.01),
                          "total_mass": float(La.sum() + Sa.sum())})
    h1 = pd.DataFrame(rows1, columns=H1_COLS)
    h2 = pd.DataFrame(rows2, columns=["tau", "p", "frac2", "frac1", "total_mass"])
    info = {"oi_gaps_skipped": skipped, "bars": n}
    return h1, h2, info, m


# --------------------------------------------------------------------------------------------
# Outcomes: only bars that open at or after tau.

def h1_outcomes(f: pd.DataFrame, h1: pd.DataFrame, max_bars: int) -> pd.DataFrame:
    t = f.index.to_numpy(np.int64)
    hi = f["high"].to_numpy(float)
    lo = f["low"].to_numpy(float)
    """Labels beside the features: outcome (resolved / tie / unresolved / censored), y_up_first, t_res."""
    y = np.full(len(h1), np.nan)
    tres = np.full(len(h1), np.nan)
    outcome = np.full(len(h1), "", dtype=object)
    for r, (tau, up, dn, st) in enumerate(zip(h1["tau"], h1["up"], h1["down"], h1["status"])):
        if st != "sample":
            continue
        j0 = int(np.searchsorted(t, tau, "left"))       # first bar opening at or after tau
        j1 = min(j0 + max_bars, len(t))
        hu = np.flatnonzero(hi[j0:j1] >= up)
        hd = np.flatnonzero(lo[j0:j1] <= dn)
        ku = hu[0] if len(hu) else None
        kd = hd[0] if len(hd) else None
        if ku is None and kd is None:
            outcome[r] = "censored" if j0 + max_bars > len(t) else "unresolved"
            continue
        if ku is not None and kd is not None and ku == kd:
            outcome[r] = "tie"
            tres[r] = t[j0 + ku] + BAR_MS
            continue
        if kd is None or (ku is not None and ku < kd):
            y[r], k = 1.0, ku
        else:
            y[r], k = 0.0, kd
        outcome[r] = "resolved"
        tres[r] = t[j0 + k] + BAR_MS
    out = h1.copy()
    out["outcome"] = outcome
    out["y_up_first"] = y
    out["t_res"] = tres
    return out


def h2_controls(f: pd.DataFrame, funding: pd.DataFrame, times: np.ndarray) -> pd.DataFrame:
    """Controls at tau from bars closed at or before tau; funding settled at or before tau - 5m."""
    t = f.index.to_numpy(np.int64)
    hi, lo, cl = (f[c].to_numpy(float) for c in ("high", "low", "close"))
    oi = f["oi_end"].to_numpy(float)
    r = np.diff(np.log(cl), prepend=np.nan)
    ft, fr = funding["calc_time"].to_numpy(np.int64), funding["rate"].to_numpy(float)
    rows = []
    for tau in times:
        kc = int(np.searchsorted(t, tau, "left")) - 1   # bar ending at tau
        if kc < 2016 or t[kc] != tau - BAR_MS:
            continue
        h24, l24 = hi[kc - 287:kc + 1], lo[kc - 287:kc + 1]
        rv = r[kc - 2015:kc + 1]
        jf = int(np.searchsorted(ft, tau - BAR_MS, "right")) - 1
        oi_now, oi_then = oi[kc - 1], oi[kc - 1 - 288]   # snapshots at tau-5m and tau-24h-5m
        rows.append({
            "tau": int(tau),
            "c_range24": math.log(np.nanmax(h24) / np.nanmin(l24)) if np.isfinite(h24).sum() > 270 else np.nan,
            "c_rv7d": float(np.nanstd(rv)) if np.isfinite(rv).sum() > 1900 else np.nan,
            "c_abs_funding": abs(fr[jf]) if jf >= 0 else np.nan,
            "c_sign_funding": float(np.sign(fr[jf])) if jf >= 0 else np.nan,
            "c_oi_ratio": oi_now / oi_then if oi_now > 0 and oi_then > 0 else np.nan,
            "c_weekend": float(pd.Timestamp(int(tau), unit="ms", tz="UTC").weekday() >= 5),
        })
    return pd.DataFrame(rows)


def h2_target(f: pd.DataFrame, times: np.ndarray) -> pd.DataFrame:
    t = f.index.to_numpy(np.int64)
    hi, lo = f["high"].to_numpy(float), f["low"].to_numpy(float)
    rows = []
    for tau in times:
        j0 = int(np.searchsorted(t, tau, "left"))
        if j0 + 288 > len(t) or t[j0] != tau:
            continue
        h, l = hi[j0:j0 + 288], lo[j0:j0 + 288]
        ok = np.isfinite(h).sum() >= 274
        rows.append({"tau": int(tau), "y_range24": math.log(np.nanmax(h) / np.nanmin(l)) if ok else np.nan,
                     "t_res": int(tau) + 288 * BAR_MS})
    return pd.DataFrame(rows)


def build_features(f: pd.DataFrame, funding: pd.DataFrame, params: dict, pre: dict,
                   start_ms: int, end_ms: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """All features and labels for one assumption set over decision times in [start_ms, end_ms)."""
    t = f.index.to_numpy(np.int64)
    h1_times = sample_times(t, pre["h1"]["sample_every_hours"] * 3_600_000, start_ms, end_ms)
    h2_times = sample_times(t, 86_400_000, start_ms, end_ms)
    h1, h2m, info, _ = run_map(f, params, pre, h1_times, h2_times)
    h1 = h1_outcomes(f, h1, pre["h1"]["max_horizon_days"] * 288)
    h2 = h2m.merge(h2_controls(f, funding, h2_times), on="tau", how="inner").merge(
        h2_target(f, h2_times), on="tau", how="left")
    return h1, h2, info


def ms(date: str, end_of_day: bool = False) -> int:
    ts = pd.Timestamp(date, tz="UTC") + (pd.Timedelta(days=1) if end_of_day else pd.Timedelta(0))
    return int(ts.value // 1_000_000)


def run(only: str | None = None, cfg: dict | None = None) -> None:
    import json
    import time
    cfg = cfg or load_config()
    pre = load_prereg()
    f = load_frame()
    fu = load_funding()
    start = ms(pre["periods"]["train"][0])
    end = ms(pre["periods"]["test"][1], end_of_day=True)
    infos = {}
    for params in assumption_sets(cfg):
        if only and params["name"] != only:
            continue
        t0 = time.time()
        h1, h2, info = build_features(f, fu, params, pre, start, end)
        h1.to_csv(CACHE / f"h1_{params['name']}.csv", index=False)
        h2.to_csv(CACHE / f"h2_{params['name']}.csv", index=False)
        info["h1_status"] = h1["status"].value_counts().to_dict()
        info["h1_outcome"] = h1.loc[h1["status"] == "sample", "outcome"].value_counts().to_dict()
        info["h2_rows"] = len(h2)
        info["seconds"] = round(time.time() - t0, 1)
        infos[params["name"]] = info
        print(params["name"], info, flush=True)
    path = CACHE / "build_info.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    old.update(infos)
    path.write_text(json.dumps(old, indent=1))
