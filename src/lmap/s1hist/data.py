"""S1 history data: Binance Vision 1m klines (BTC perp, BTC spot, ETH perp, SOL perp), BTC funding and 5m mark.

Download: monthly zips into new folders data/raw/s1hist_*, each checked against its .CHECKSUM (lmap.download's
fetch_one), never extracted. Load: zips read in memory; `load(last_day)` reads only monthly files up to that day's
month and drops every row after last_day 23:59, so a train run never holds test-period data.
Row i of every array is the 1m bar that starts at t0 + i minutes (UTC). Missing bars are NaN.
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import RAW, load_config
from ..load import KLINE_COLS, _ms, read_zip_csv

MIN_MS = 60_000
BAR5_MS = 300_000
GRID_START = "2020-11-01"
MONTHS = ("2020-11", "2026-10")
# name -> (folder under data/raw, Vision prefix)
SETS = {
    "perp": ("s1hist_btc_perp_1m", "data/futures/um/monthly/klines/BTCUSDT/1m/"),
    "spot": ("s1hist_btc_spot_1m", "data/spot/monthly/klines/BTCUSDT/1m/"),
    "eth": ("s1hist_eth_perp_1m", "data/futures/um/monthly/klines/ETHUSDT/1m/"),
    "sol": ("s1hist_sol_perp_1m", "data/futures/um/monthly/klines/SOLUSDT/1m/"),
}
MARK = ["carry_mark_5m_early", "mark_5m"]          # already on disk (day-trade and carry studies)
FUNDING = ["carry_funding_early", "funding"]


@dataclass
class Minutes:
    t0: int                   # ms of row 0
    O: np.ndarray             # BTC perp 1m open, high, low, close
    H: np.ndarray
    L: np.ndarray
    C: np.ndarray
    net: dict                 # "perp" / "spot" / "eth" / "sol" -> 2 * taker_buy_volume - volume, per bar
    MO5: np.ndarray           # mark-price open of the 5m bar starting at t0 + k * 5 min
    f_t: np.ndarray           # funding settlement times, ms (minute-rounded)
    f_rate: np.ndarray
    qa: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return self.O.size

    def index(self, ts: str) -> int:
        return int((pd.Timestamp(ts, tz="UTC").value // 10**6 - self.t0) // MIN_MS)


def ms(ts: str) -> int:
    return int(pd.Timestamp(ts, tz="UTC").value // 10**6)


# ---------------------------------------------------------------------------------------------- download
def plan(sets: dict = SETS) -> list[tuple[str, str, int]]:
    from ..download import list_prefix

    listing = load_config()["data"]["listing_url"]
    items = []
    for folder, prefix in sets.values():
        for key, size in list_prefix(listing, prefix):
            m = re.search(r"-(\d{4}-\d\d)\.zip$", key)
            if m and MONTHS[0] <= m.group(1) <= MONTHS[1]:
                items.append((folder, key, size))
    return items


def download(sets: dict = SETS) -> dict:
    """Fetch every 1m zip in range into its own data/raw/s1hist_* folder; verified files are skipped."""
    from ..download import fetch_one

    cfg = load_config()
    items = plan(sets)
    for folder in {f for f, _, _ in items}:
        (RAW / folder).mkdir(parents=True, exist_ok=True)
    print(f"{len(items)} zips, {sum(s for _, _, s in items) / 1e6:.1f} MB in range", flush=True)
    counts, failures = {}, []
    with ThreadPoolExecutor(max_workers=cfg["data"]["max_parallel"]) as ex:
        futs = [ex.submit(fetch_one, cfg["data"]["download_url"], f, k) for f, k, _ in items]
        for i, fu in enumerate(as_completed(futs), 1):
            try:
                key, status = fu.result()
            except Exception as e:
                key, status = "?", f"error:{type(e).__name__}"
            counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
            if status not in ("ok", "skip"):
                failures.append((key, status))
            if i % 50 == 0:
                print(f"  {i}/{len(items)} {counts}", flush=True)
    man = {"items": len(items), "bytes": sum(s for _, _, s in items), "counts": counts, "failures": failures,
           "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (RAW / "s1hist_manifest.json").write_text(json.dumps(man, indent=1))
    print("done", counts, f"failures={len(failures)}", flush=True)
    return man


# ---------------------------------------------------------------------------------------------- load
def _files(folder: str, last_month: str) -> list:
    out = []
    for p in sorted((RAW / folder).glob("*.zip")):
        m = re.search(r"-(\d{4}-\d\d)\.zip$", p.name)
        if m and m.group(1) <= last_month:
            out.append(p)
    return out


def _klines(folders: list[str], last_month: str, step_ms: int) -> pd.DataFrame:
    frames = [read_zip_csv(p, KLINE_COLS) for f in folders for p in _files(f, last_month)]
    if not frames:
        raise FileNotFoundError(f"no zips in {folders} (run `python -I -X utf8 -m lmap.s1hist download`)")
    df = pd.concat(frames, ignore_index=True)
    df["open_time"] = _ms(df["open_time"])
    df = df[df["open_time"] % step_ms == 0]
    df = df.drop_duplicates("open_time", keep="last").sort_values("open_time")
    return df.set_index("open_time")


def load(last_day: str, need: tuple = ("perp", "spot", "eth", "sol")) -> Minutes:
    """1m bars from GRID_START 00:00 through last_day 23:59 UTC, funding settled up to last_day 23:59:59."""
    last_month = last_day[:7]
    t0 = ms(GRID_START)
    end_ms = ms(last_day) + 86_400_000 - 1
    grid = np.arange(t0, end_ms + 1, MIN_MS, dtype=np.int64)
    qa: dict = {"grid": [GRID_START, last_day], "bars": int(grid.size)}
    net = {}
    O = H = L = C = None
    for name in need:
        kl = _klines([SETS[name][0]], last_month, MIN_MS)
        kl = kl[kl.index <= end_ms]
        r = kl.reindex(grid)
        v, tb = r["volume"].astype(float).to_numpy(), r["taker_buy_volume"].astype(float).to_numpy()
        net[name] = 2 * tb - v
        qa[f"{name}_missing"] = int(np.isnan(v).sum())
        qa[f"{name}_last_bar_ms"] = int(kl.index.max())
        if name == "perp":
            O, H, L, C = (r[c].astype(float).to_numpy() for c in ("open", "high", "low", "close"))
    grid5 = np.arange(t0, end_ms + 1, BAR5_MS, dtype=np.int64)
    mk = _klines(MARK, last_month, BAR5_MS)
    MO5 = mk["open"][mk.index <= end_ms].astype(float).reindex(grid5).to_numpy()
    fr = [read_zip_csv(p, ["calc_time", "funding_interval_hours", "last_funding_rate"])
          for f in FUNDING for p in _files(f, last_month)]
    fu = pd.concat(fr, ignore_index=True)
    fu["t"] = (_ms(fu["calc_time"]) + 30_000) // MIN_MS * MIN_MS
    fu = fu.drop_duplicates("t", keep="last").sort_values("t")
    fu = fu[(fu["t"] >= t0) & (fu["t"] <= end_ms)]
    qa.update({"mark5_missing": int(np.isnan(MO5).sum()), "funding_rows": int(len(fu)),
               "last_funding_ms": int(fu["t"].max())})
    return Minutes(t0, O, H, L, C, net, MO5, fu["t"].to_numpy(np.int64),
                   fu["last_funding_rate"].astype(float).to_numpy(), qa)
