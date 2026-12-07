"""Daily BTCUSDT perp aggTrades from Binance Vision (data/raw/s1sec_aggtrades) and settled funding (public REST).

Zips are checked against their .CHECKSUM by lmap.download.fetch_one and read in memory, never extracted.
"""
from __future__ import annotations

import io
import json
import re
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import RAW, load_config
from ..load import _ms

FOLDER = "s1sec_aggtrades"
FUND_FOLDER = "s1sec_funding"
PREFIX = "data/futures/um/daily/aggTrades/BTCUSDT/"
TEST_DAYS = [f"2026-11-{d:02d}" for d in range(1, 27)]
CHECK_DAYS = ["2024-12-30", "2024-12-31"]
MAX_CSV_BYTES = 3 * 1024 ** 3
FUNDING_URL = "https://fapi.binance.com/fapi/v1/fundingRate"


@dataclass
class Ticks:
    t: np.ndarray             # transact time, ms, sorted
    p: np.ndarray             # price
    q: np.ndarray             # signed base quantity: + taker buy, - taker sell
    start_ms: int             # 00:00 UTC of the first day
    end_ms: int               # 00:00 UTC after the last day
    f_t: np.ndarray = field(default_factory=lambda: np.array([], np.int64))
    f_rate: np.ndarray = field(default_factory=lambda: np.array([]))
    qa: dict = field(default_factory=dict)


def day_ms(day: str) -> int:
    return int(pd.Timestamp(day, tz="UTC").value // 10**6)


def download(days: list[str]) -> dict:
    from ..download import fetch_one, list_prefix

    cfg = load_config()
    want = set(days)
    items = [(k, size) for k, size in list_prefix(cfg["data"]["listing_url"], PREFIX)
             if (m := re.search(r"-(\d{4}-\d\d-\d\d)\.zip$", k)) and m.group(1) in want]
    keys = [k for k, _ in items]
    print(f"{len(items)} zips, {sum(size for _, size in items) / 1e6:.1f} MB", flush=True)
    (RAW / FOLDER).mkdir(parents=True, exist_ok=True)
    counts, failures = {}, []
    with ThreadPoolExecutor(max_workers=cfg["data"]["max_parallel"]) as ex:
        for fu in as_completed([ex.submit(fetch_one, cfg["data"]["download_url"], FOLDER, k) for k in keys]):
            try:
                key, status = fu.result()
            except Exception as e:
                key, status = "?", f"error:{type(e).__name__}"
            counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
            if status not in ("ok", "skip"):
                failures.append((key, status))
    man = {"wanted": len(days), "found": len(keys), "counts": counts, "failures": failures,
           "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (RAW / "s1sec_manifest.json").write_text(json.dumps(man, indent=1))
    print(man, flush=True)
    return man


def fetch_funding(first_day: str, last_day: str) -> list:
    """One public REST request (no key) for the settled rates in [first_day 00:00, last_day + 1 day)."""
    lo, hi = day_ms(first_day), day_ms(last_day) + 86_400_000 - 1
    url = f"{FUNDING_URL}?symbol=BTCUSDT&startTime={lo}&endTime={hi}&limit=1000"
    req = urllib.request.Request(url, headers={"User-Agent": "lmap-research/0.1 (personal backtest)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.loads(r.read().decode("utf-8"))
    (RAW / FUND_FOLDER).mkdir(parents=True, exist_ok=True)
    (RAW / FUND_FOLDER / f"funding_{first_day}_{last_day}.json").write_text(json.dumps(rows))
    return rows


def read_day(path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with zipfile.ZipFile(path) as z:
        members = z.namelist()
        if len(members) != 1 or not members[0].endswith(".csv"):
            raise ValueError(f"{path.name}: unexpected members {members}")
        if z.getinfo(members[0]).file_size > MAX_CSV_BYTES:
            raise ValueError(f"{path.name}: CSV too large")
        raw = z.read(members[0])
    header = 0 if not raw[:64].lstrip()[:1].isdigit() else None
    df = pd.read_csv(io.BytesIO(raw), header=header, usecols=[1, 2, 5, 6])
    df.columns = ["price", "qty", "time", "maker"]
    maker = df["maker"].astype(str).str.strip().str.lower().eq("true").to_numpy()
    q = df["qty"].astype(float).to_numpy()
    return _ms(df["time"]).to_numpy(np.int64), df["price"].astype(float).to_numpy(), np.where(maker, -q, q)


def load(days: list[str], funding: bool = True) -> Ticks:
    ts, ps, qs, per_day = [], [], [], {}
    for d in days:
        path = RAW / FOLDER / f"BTCUSDT-aggTrades-{d}.zip"
        t, p, q = read_day(path)
        ts.append(t), ps.append(p), qs.append(q)
        per_day[d] = int(t.size)
    t, p, q = np.concatenate(ts), np.concatenate(ps), np.concatenate(qs)
    o = np.argsort(t, kind="stable")
    t, p, q = t[o], p[o], q[o]
    start, end = day_ms(days[0]), day_ms(days[-1]) + 86_400_000
    keep = (t >= start) & (t < end)
    t, p, q = t[keep], p[keep], q[keep]
    secs = np.unique(t // 1000)
    gaps = np.diff(t)
    big = np.flatnonzero(gaps > 60_000)
    qa = {"days": [days[0], days[-1]], "trades_per_day": per_day, "trades": int(t.size),
          "seconds_without_trade": int((end - start) // 1000 - secs.size),
          "gaps_over_60s": [[int(t[i]), int(gaps[i])] for i in big[:50]], "n_gaps_over_60s": int(big.size)}
    tk = Ticks(t, p, q, start, end, qa=qa)
    if funding:
        f = RAW / FUND_FOLDER / f"funding_{days[0]}_{days[-1]}.json"
        rows = json.loads(f.read_text()) if f.exists() else fetch_funding(days[0], days[-1])
        tk.f_t = np.array([(int(r["fundingTime"]) + 30_000) // 60_000 * 60_000 for r in rows], np.int64)
        tk.f_rate = np.array([float(r["fundingRate"]) for r in rows])
        qa["funding_rows"] = int(tk.f_t.size)
    return tk
