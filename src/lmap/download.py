"""Download the Binance Vision files named in config.toml into data/raw/<dataset>/.

Every zip is checked against Binance's published SHA-256 (.CHECKSUM). Files already present
and verified are skipped, so a rerun only fetches what is new. Nothing is extracted to disk:
the loaders read CSVs straight out of the zips.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .config import RAW, load_config

UA = {"User-Agent": "lmap-research/0.1 (personal backtest)"}


def datasets(cfg: dict) -> dict[str, tuple[str, str, str]]:
    d = cfg["data"]
    sym = d["symbol"]
    km, end = d["klines_start_month"], d["end_date"]
    return {
        "metrics": (f"data/futures/um/daily/metrics/{sym}/", d["metrics_start"], end),
        "klines_5m": (f"data/futures/um/monthly/klines/{sym}/5m/", km, end[:7]),
        "mark_5m": (f"data/futures/um/monthly/markPriceKlines/{sym}/5m/", km, end[:7]),
        "funding": (f"data/futures/um/monthly/fundingRate/{sym}/", km, end[:7]),
    }


def _get(url: str, timeout: int = 60) -> bytes:
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("unreachable")


def list_prefix(listing_url: str, prefix: str) -> list[tuple[str, int]]:
    marker, out = "", []
    while True:
        q = {"prefix": prefix, "delimiter": "/"}
        if marker:
            q["marker"] = marker
        xml = _get(listing_url + "?" + urllib.parse.urlencode(q)).decode("utf-8")
        for m in re.finditer(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", xml, re.S):
            out.append((m.group(1), int(m.group(2))))
        if "<IsTruncated>true</IsTruncated>" not in xml:
            return out
        nm = re.search(r"<NextMarker>([^<]+)</NextMarker>", xml)
        marker = nm.group(1) if nm else out[-1][0]


def plan(cfg: dict) -> list[tuple[str, str, int]]:
    """(dataset, key, size) for every zip in range."""
    items = []
    for name, (prefix, lo, hi) in datasets(cfg).items():
        for key, size in list_prefix(cfg["data"]["listing_url"], prefix):
            m = re.search(r"-(\d{4}-\d\d(?:-\d\d)?)\.zip$", key)
            if m and lo <= m.group(1) <= hi:
                items.append((name, key, size))
    return items


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_one(base: str, dataset: str, key: str) -> tuple[str, str]:
    fname = key.rsplit("/", 1)[1]
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.zip", fname):
        return key, "bad-name"
    dest_dir = RAW / dataset
    dest = dest_dir / fname
    ok_marker = dest.with_suffix(".zip.ok")
    if dest.exists() and ok_marker.exists():
        return key, "skip"
    expected = _get(f"{base}/{key}.CHECKSUM").decode("ascii", "replace").split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return key, "bad-checksum-file"
    data = _get(f"{base}/{key}")
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    got = _sha256(tmp)
    if got != expected:
        tmp.unlink()
        return key, "sha-mismatch"
    tmp.replace(dest)
    ok_marker.write_text(expected)
    return key, "ok"


def run(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    items = plan(cfg)
    for name in {d for d, _, _ in items}:
        (RAW / name).mkdir(parents=True, exist_ok=True)
    total = sum(s for _, _, s in items)
    print(f"{len(items)} zips, {total / 1e6:.1f} MB in range", flush=True)
    counts: dict[str, int] = {}
    failures = []
    base = cfg["data"]["download_url"]
    with ThreadPoolExecutor(max_workers=cfg["data"]["max_parallel"]) as ex:
        futs = [ex.submit(fetch_one, base, d, k) for d, k, _ in items]
        for i, f in enumerate(as_completed(futs), 1):
            try:
                key, status = f.result()
            except Exception as e:  # network error after retries
                key, status = "?", f"error:{type(e).__name__}"
            counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
            if status not in ("ok", "skip"):
                failures.append((key, status))
            if i % 250 == 0:
                print(f"  {i}/{len(items)} {counts}", flush=True)
    manifest = {"items": len(items), "bytes": total, "counts": counts, "failures": failures,
                "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (RAW / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print("done", counts, f"failures={len(failures)}", flush=True)
    return manifest
