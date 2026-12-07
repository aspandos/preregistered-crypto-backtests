"""Carry backtest data: download (only what the owner approved) and one aligned 5m frame.

Files go to their own folders under data/raw/carry_* so the liquidation-map pipeline, which reads whole
folders (klines_5m, mark_5m, funding), sees exactly what it saw before. Raw zips are read in memory with
lmap.load's readers, never extracted.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import RAW, load_config
from ..download import fetch_one, list_prefix
from ..load import read_funding, read_klines

BAR_MS = 300_000
# Set A (required). Months are inclusive; Vision's perp files start in 2020-01.
VISION = {
    "carry_spot_5m": ("data/spot/monthly/klines/BTCUSDT/5m/", "2019-09", "2026-10"),
    "carry_perp_5m_early": ("data/futures/um/monthly/klines/BTCUSDT/5m/", "2019-09", "2020-07"),
    "carry_mark_5m_early": ("data/futures/um/monthly/markPriceKlines/BTCUSDT/5m/", "2019-09", "2020-07"),
    "carry_funding_early": ("data/futures/um/monthly/fundingRate/BTCUSDT/", "2019-09", "2020-07"),
}
REST_DIR = RAW / "carry_rest_2019"
REST_START, REST_END = 1568073600000, 1577836799999      # 2019-09-10 00:00 .. 2019-12-31 23:59:59.999 UTC
UA = {"User-Agent": "lmap-research/0.1 (personal backtest)"}


def _months(prefix: str, lo: str, hi: str, listing: str) -> list[str]:
    keys = []
    for key, _ in list_prefix(listing, prefix):
        m = re.search(r"-(\d{4}-\d\d)\.zip$", key)
        if m and lo <= m.group(1) <= hi:
            keys.append(key)
    return keys


def download(with_rest: bool = False, with_quarterly: bool = False) -> int:
    """Set A always; B (REST, Sep-Dec 2019) and C (quarterly klines) only when asked for by flag."""
    cfg = load_config()["data"]
    jobs = []
    for ds, (prefix, lo, hi) in VISION.items():
        (RAW / ds).mkdir(parents=True, exist_ok=True)
        jobs += [(ds, k) for k in _months(prefix, lo, hi, cfg["listing_url"])]
    if with_quarterly:
        (RAW / "carry_quarterly_5m").mkdir(parents=True, exist_ok=True)
        for sym in quarterly_symbols(cfg["listing_url"]):
            jobs += [("carry_quarterly_5m", k) for k in
                     _months(f"data/futures/um/monthly/klines/{sym}/5m/", "2019-01", "2026-10", cfg["listing_url"])]
    print(f"{len(jobs)} zips", flush=True)
    with ThreadPoolExecutor(max_workers=cfg["max_parallel"]) as ex:
        res = list(ex.map(lambda j: fetch_one(cfg["download_url"], *j), jobs))
    bad = [r for r in res if r[1] not in ("ok", "skip")]
    print("vision:", {s: sum(1 for _, x in res if x == s) for s in {x for _, x in res}}, "failures:", bad[:5], flush=True)
    if with_rest:
        fetch_rest_2019()
    return 1 if bad else 0


def quarterly_symbols(listing: str) -> list[str]:
    q = urllib.parse.urlencode({"prefix": "data/futures/um/monthly/klines/", "delimiter": "/"})
    req = urllib.request.Request(f"{listing}?{q}", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        xml = r.read().decode()
    syms = re.findall(r"<Prefix>data/futures/um/monthly/klines/(BTCUSDT_\d{6})/</Prefix>", xml)
    return [s for s in syms if s[-6:] <= "261231"]


def _rest(path: str, **q) -> list:
    url = f"{load_config()['live']['rest_url']}{path}?" + urllib.parse.urlencode({"symbol": "BTCUSDT", **q})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)
    return []


def fetch_rest_2019() -> None:
    """Set B: Binance public REST, no key, no checksum. Saved as JSON with our own SHA-256 in a manifest."""
    REST_DIR.mkdir(parents=True, exist_ok=True)
    out = {"funding": _rest("/fapi/v1/fundingRate", startTime=REST_START, endTime=REST_END, limit=1000)}
    for name, path in (("klines", "/fapi/v1/klines"), ("mark", "/fapi/v1/markPriceKlines")):
        rows, s = [], REST_START - 2 * 86_400_000         # the perp listed 8 Sep; take from then
        while s <= REST_END:
            r = _rest(path, interval="5m", startTime=s, endTime=REST_END, limit=1500)
            if not r:
                break
            rows += r
            s = int(r[-1][0]) + BAR_MS
            time.sleep(0.25)                               # polite
        out[name] = rows
    manifest = {}
    for name, rows in out.items():
        p = REST_DIR / f"{name}.json"
        p.write_text(json.dumps(rows))
        manifest[name] = {"rows": len(rows), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    manifest["fetched_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (REST_DIR / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print("rest 2019:", manifest, flush=True)


# ---- loading ----------------------------------------------------------------------------------------
@dataclass
class Market:
    t: np.ndarray            # bar open time, ms, complete 5m grid
    spot: np.ndarray         # spot close
    perp: np.ndarray         # perp close
    mark_open: np.ndarray
    mark_high: np.ndarray
    mark_close: np.ndarray
    f_t: np.ndarray          # funding times (minute-rounded ms)
    f_rate: np.ndarray
    f_src: np.ndarray        # "vision" or "rest"
    qa: dict

    def slice_until(self, end_ms: int) -> "Market":
        """Drop every bar and funding after end_ms: the tuning run never holds held-out data in memory."""
        k = int(np.searchsorted(self.t, end_ms, side="right"))
        j = int(np.searchsorted(self.f_t, end_ms, side="right"))
        return Market(self.t[:k], self.spot[:k], self.perp[:k], self.mark_open[:k], self.mark_high[:k],
                      self.mark_close[:k], self.f_t[:j], self.f_rate[:j], self.f_src[:j], {**self.qa, "sliced_until": end_ms})


def _klines(folders: list[str]) -> pd.DataFrame:
    frames = [read_klines(RAW / f)[0] for f in folders if (RAW / f).exists() and any((RAW / f).glob("*.zip"))]
    df = pd.concat(frames)
    return df[~df.index.duplicated(keep="last")].sort_index()


def _rest_klines(name: str) -> pd.DataFrame | None:
    p = REST_DIR / f"{name}.json"
    if not p.exists():
        return None
    rows = json.loads(p.read_text())
    df = pd.DataFrame([r[:5] for r in rows], columns=["open_time", "open", "high", "low", "close"]).astype(float)
    df["open_time"] = df["open_time"].astype("int64")
    return df.set_index("open_time")


def load_market(start_ms: int, end_ms: int) -> Market:
    perp = _klines(["carry_perp_5m_early", "klines_5m"])
    mark = _klines(["carry_mark_5m_early", "mark_5m"])
    spot = _klines(["carry_spot_5m"])
    for name, df in (("klines", perp), ("mark", mark)):
        r = _rest_klines(name)
        if r is not None:
            merged = pd.concat([r[["open", "high", "low", "close"]], df[["open", "high", "low", "close"]]])
            merged = merged[~merged.index.duplicated(keep="last")].sort_index()
            if name == "klines":
                perp = merged
            else:
                mark = merged
    grid = np.arange(start_ms // BAR_MS * BAR_MS, end_ms + 1, BAR_MS, dtype=np.int64)
    s = spot["close"].astype(float).reindex(grid)
    p = perp["close"].astype(float).reindex(grid)
    ph = perp["high"].astype(float).reindex(grid)
    mo, mh, mc = (mark[c].astype(float).reindex(grid) for c in ("open", "high", "close"))
    qa = {"bars": len(grid), "spot_missing": int(s.isna().sum()), "perp_missing": int(p.isna().sum()),
          "mark_missing": int(mc.isna().sum()),
          "first_spot": int(spot.index.min()) if len(spot) else None,
          "first_perp": int(perp.index.min()), "first_mark": int(mark.index.min())}
    # Missing bars: closes carry forward (flagged in qa); a missing mark high falls back to the perp high
    # (the last price spikes at least as far as the mark), then to the mark close.
    s, p = s.ffill(), p.ffill()
    mh = mh.fillna(ph).fillna(mc).ffill()
    mc = mc.fillna(p).ffill()
    mo = mo.fillna(mc.shift(1)).fillna(mc)
    fu = [read_funding(RAW / f)[0] for f in ("carry_funding_early", "funding") if (RAW / f).exists()
          and any((RAW / f).glob("*.zip"))]
    fu = pd.concat(fu) if fu else pd.DataFrame(columns=["calc_time", "last_funding_rate"])
    fu = pd.DataFrame({"t": fu["calc_time"].astype("int64"), "rate": fu["last_funding_rate"].astype(float), "src": "vision"})
    rf = REST_DIR / "funding.json"
    if rf.exists():
        r = json.loads(rf.read_text())
        fu = pd.concat([pd.DataFrame({"t": [int(x["fundingTime"]) for x in r],
                                      "rate": [float(x["fundingRate"]) for x in r], "src": "rest"}), fu])
    fu["t"] = (fu["t"] + 30_000) // 60_000 * 60_000
    fu = fu.drop_duplicates("t", keep="last").sort_values("t")
    fu = fu[(fu["t"] >= grid[0]) & (fu["t"] <= grid[-1])]
    qa["funding_rows"] = len(fu)
    qa["funding_rest_rows"] = int((fu["src"] == "rest").sum())
    valid = ~(s.isna() | p.isna() | mh.isna())
    if not valid.all():
        qa["leading_bars_without_prices"] = int((~valid).sum())
    return Market(grid, s.to_numpy(), p.to_numpy(), mo.to_numpy(), mh.to_numpy(), mc.to_numpy(),
                  fu["t"].to_numpy(np.int64), fu["rate"].to_numpy(float), fu["src"].to_numpy(str), qa)
