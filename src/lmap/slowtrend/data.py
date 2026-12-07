"""Binance Vision spot 1h klines for BTCUSDT and ETHUSDT: size, download, load.

Months from 2020-11 (BTC) and 2021-01 (ETH) are already on disk in data/raw/fundcarry_spot_1h (the fundcarry B1
download). The earlier months back to 2017-08 go to data/raw/slowtrend_spot_1h, each zip checked against its
.CHECKSUM by lmap.download.fetch_one and never extracted. A month is read from the first folder that has it verified,
so nothing is counted twice. Raw files are untrusted: run this with `python -I -X utf8`.
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import RAW, ROOT, load_config

SYMBOLS = ("BTCUSDT", "ETHUSDT")
FIRST_MONTH = "2017-08"
NEW_DIR = "slowtrend_spot_1h"
OLD_DIR = "fundcarry_spot_1h"
DIRS = (OLD_DIR, NEW_DIR)               # read order: the fundcarry copy of a month wins
STATE = ROOT / "data" / "slowtrend"
HOUR_MS = 3_600_000
DAY_MS = 86_400_000


def ms(s: str) -> int:
    """UTC ms of an ISO time; a naive time is read as UTC (Timestamp.value is UTC ns either way)."""
    return int(pd.Timestamp(s).value // 1_000_000)


def _month(p: Path) -> str:
    m = re.search(r"-(\d{4}-\d\d)\.zip$", p.name)
    return m.group(1) if m else ""


def verified(folder: str, sym: str) -> dict[str, Path]:
    """month -> zip path for every verified (has .zip.ok) monthly 1h file of sym in data/raw/<folder>."""
    out = {}
    for p in sorted((RAW / folder).glob(f"{sym}-1h-*.zip")):
        mo = _month(p)
        if mo and p.name == f"{sym}-1h-{mo}.zip" and p.with_suffix(".zip.ok").exists():
            out[mo] = p
    return out


def plan(last_month: str = "2026-10") -> dict:
    """The Vision zips needed: every published month of BTCUSDT and ETHUSDT spot 1h from 2017-08 that is not
    already verified on disk. Lists the bucket only; downloads nothing. Writes data/slowtrend/plan.json."""
    from ..download import list_prefix
    cfg = load_config()["data"]
    items, have = [], {}
    for sym in SYMBOLS:
        on_disk = {}
        for d in DIRS:
            for mo, p in verified(d, sym).items():
                on_disk.setdefault(mo, p)
        have[sym] = sorted(on_disk)
        for key, size in list_prefix(cfg["listing_url"], f"data/spot/monthly/klines/{sym}/1h/"):
            m = re.search(rf"/{sym}-1h-(\d{{4}}-\d\d)\.zip$", key)
            if m and FIRST_MONTH <= m.group(1) <= last_month and m.group(1) not in on_disk:
                items.append({"symbol": sym, "month": m.group(1), "key": key, "bytes": size})
    res = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "folder": f"data/raw/{NEW_DIR}",
           "files": len(items), "bytes": sum(i["bytes"] for i in items),
           "per_symbol": {s: {"files": sum(1 for i in items if i["symbol"] == s),
                              "bytes": sum(i["bytes"] for i in items if i["symbol"] == s),
                              "months": [i["month"] for i in items if i["symbol"] == s][:1] +
                                        [i["month"] for i in items if i["symbol"] == s][-1:],
                              "on_disk": (have[s][:1] + have[s][-1:]), "on_disk_months": len(have[s])}
                          for s in SYMBOLS},
           "items": items}
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "plan.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def download() -> dict:
    """Fetch every zip in data/slowtrend/plan.json (only after the owner's yes to its size). Checksummed, resumable
    (verified files are skipped), never extracted. Writes data/slowtrend/download.json."""
    from ..download import fetch_one
    cfg = load_config()["data"]
    pl = json.loads((STATE / "plan.json").read_text(encoding="utf-8"))
    (RAW / NEW_DIR).mkdir(parents=True, exist_ok=True)
    counts, failures, t0 = {}, [], time.time()
    with ThreadPoolExecutor(max_workers=cfg["max_parallel"]) as ex:
        futs = [ex.submit(fetch_one, cfg["download_url"], NEW_DIR, i["key"]) for i in pl["items"]]
        for fu in as_completed(futs):
            try:
                key, status = fu.result()
            except Exception as e:      # network error after retries
                key, status = "?", f"error:{type(e).__name__}"
            counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
            if status not in ("ok", "skip"):
                failures.append((key, status))
    man = {"items": pl["files"], "bytes": pl["bytes"], "counts": counts, "failures": failures,
           "seconds": round(time.time() - t0), "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (STATE / "download.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    return man


# ---------------------------------------------------------------------------------------------- load
@dataclass
class Bars:
    """Hourly spot bars of the coins on one grid from t0; NaN where a bar is missing or had no trades."""
    t0: int
    symbols: list
    open: np.ndarray                    # (n, k)
    close: np.ndarray                   # (n, k)
    qa: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return self.open.shape[0]

    @property
    def t(self) -> np.ndarray:
        return self.t0 + np.arange(self.n, dtype=np.int64) * HOUR_MS


def _load_symbol(sym: str, last_month: str, t0: int, end_ms: int):
    from ..load import KLINE_COLS, _ms, read_zip_csv
    months = {}
    for d in DIRS:
        for mo, p in verified(d, sym).items():
            if FIRST_MONTH <= mo <= last_month:
                months.setdefault(mo, p)
    qa = {"files": len(months), "first_month": min(months) if months else None,
          "last_month": max(months) if months else None}
    if not months:
        return sym, None, qa
    df = pd.concat([read_zip_csv(months[m], KLINE_COLS) for m in sorted(months)], ignore_index=True)
    df["open_time"] = _ms(df["open_time"])
    qa["rows"] = int(len(df))
    qa["off_grid"] = int((df["open_time"] % HOUR_MS != 0).sum())
    df = df[(df["open_time"] % HOUR_MS == 0) & (df["open_time"] >= t0) & (df["open_time"] <= end_ms)]
    qa["duplicates"] = int(df["open_time"].duplicated().sum())
    df = df.drop_duplicates("open_time", keep="last")
    zero = df["count"].astype(float) <= 0
    qa["zero_trade_rows"] = int(zero.sum())
    df = df[~zero]
    idx = ((df["open_time"].to_numpy(np.int64) - t0) // HOUR_MS).astype(np.int64)
    return sym, (idx, df["open"].astype(float).to_numpy(), df["close"].astype(float).to_numpy()), qa


def load(last_day: str, first_day: str = "2017-08-01") -> Bars:
    """BTCUSDT and ETHUSDT spot 1h opens and closes, bar starts from first_day 00:00 to last_day 23:00 UTC. A run
    never loads a bar after its period's last day. A bar with no trades counts as missing."""
    t0 = ms(first_day + "T00:00:00Z")
    end_ms = ms(last_day + "T00:00:00Z") + DAY_MS - 1
    n = int((end_ms + 1 - t0) // HOUR_MS)
    o = np.full((n, len(SYMBOLS)), np.nan)
    c = np.full((n, len(SYMBOLS)), np.nan)
    qa = {}
    for j, sym in enumerate(SYMBOLS):
        _, bars, q = _load_symbol(sym, last_day[:7], t0, end_ms)
        qa[sym] = q
        if bars is None:
            continue
        idx, op, cl = bars
        o[idx, j], c[idx, j] = op, cl
        q["bars"] = int(np.isfinite(c[:, j]).sum())
        first = int(np.argmax(np.isfinite(c[:, j])))
        q["first_bar_utc"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime((t0 + first * HOUR_MS) / 1000))
        q["missing_after_first"] = int((~np.isfinite(c[first:, j])).sum())
    return Bars(t0, list(SYMBOLS), o, c, qa)
