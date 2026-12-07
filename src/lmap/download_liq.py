"""Download real liquidation samples for validating the rebuilt map (owner approved 27 Nov 2026, ~3 MB).

1. Binance Vision COIN-M BTCUSD_PERP daily liquidationSnapshot, 2023-06-25 .. 2024-10-14
   (SHA-256 checked; Vision Dataset Terms, CC BY-NC-SA 4.0). Binance caps the source stream at one
   liquidation per second, so counts per second are reliable but sizes undercount in cascades.
2. Tardis.dev free first-of-month samples, liquidations for binance-futures (capped like above) and
   bybit (all liquidations), BTCUSDT, 2020-09-01 .. 2026-11-01. No key needed. Tardis terms cl. 9.2:
   no redistribution of the data or data derived from it, so results from these stay private.

Run: .venv\\Scripts\\python.exe -I -X utf8 -m lmap.download_liq
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request

from .config import RAW
from .download import fetch_one, list_prefix

VISION_LISTING = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
VISION_BASE = "https://data.binance.vision"
CM_PREFIX = "data/futures/cm/daily/liquidationSnapshot/BTCUSD_PERP/"
TARDIS = "https://datasets.tardis.dev/v1/{ex}/liquidations/{y}/{m:02d}/01/BTCUSDT.csv.gz"
TARDIS_EXCHANGES = {"binance-futures": "tardis_binance_futures_liq", "bybit": "tardis_bybit_liq"}


def months(start=(2020, 9), end=(2026, 11)):
    y, m = start
    while (y, m) <= end:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def run() -> dict:
    report = {}
    # 1. Binance COIN-M snapshots
    keys = [k for k, _ in list_prefix(VISION_LISTING, CM_PREFIX) if k.endswith(".zip")]
    (RAW / "liq_binance_cm").mkdir(parents=True, exist_ok=True)
    counts = {}
    for k in keys:
        _, status = fetch_one(VISION_BASE, "liq_binance_cm", k)
        counts[status] = counts.get(status, 0) + 1
    report["liq_binance_cm"] = counts
    print("binance cm", counts, flush=True)
    # 2. Tardis first-of-month samples (no published checksum: record our own SHA-256)
    for ex, folder in TARDIS_EXCHANGES.items():
        d = RAW / folder
        d.mkdir(parents=True, exist_ok=True)
        manifest_p = d / "sha256.json"
        manifest = json.loads(manifest_p.read_text()) if manifest_p.exists() else {}
        counts = {}
        for y, m in months():
            name = f"{y}-{m:02d}-01.csv.gz"
            if name in manifest and (d / name).exists():
                counts["skip"] = counts.get("skip", 0) + 1
                continue
            url = TARDIS.format(ex=ex, y=y, m=m)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "lmap-research/0.1"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
            except Exception as e:
                counts[f"error:{type(e).__name__}"] = counts.get(f"error:{type(e).__name__}", 0) + 1
                continue
            if data[:2] != b"\x1f\x8b":
                counts["not-gzip"] = counts.get("not-gzip", 0) + 1
                continue
            (d / name).write_bytes(data)
            manifest[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "url": url}
            counts["ok"] = counts.get("ok", 0) + 1
            time.sleep(0.5)  # polite
        manifest_p.write_text(json.dumps(manifest, indent=1))
        report[folder] = counts
        print(ex, counts, flush=True)
    return report


if __name__ == "__main__":
    run()
