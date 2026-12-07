"""The data plan: size every Binance Vision dataset for the frozen coin universe
(movers/universe.json) from the bucket listing, build one download plan per batch, and download a
batch with the project's checksummed, resumable pattern.

    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.dataplan size              # listing -> data/dataplan/
    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.dataplan plan <batch>      # -> data/dataplan/plan_<batch>.json
    .venv\\Scripts\\python.exe -I -X utf8 -m lmap.dataplan download <batch>

- Files go to data/raw/dp_<dataset>/ under their Vision names; the five non-ASCII universe symbols are stored as
  u_<hex> (lmap.movers.data.local_symbol). Nothing is extracted.
- Every zip is checked against Binance's published SHA-256 (.CHECKSUM) and gets a .zip.ok marker holding it, so a
  rerun skips verified files and resumes.
- Files already verified in an older folder (REUSE) are hard-linked into the new folder, not fetched again.
- The download runs at BelowNormal (lower_priority) with a cap on requests and bytes a second.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
from pathlib import Path

from .config import DATA, RAW, ROOT, load_config

DP = DATA / "dataplan"
LISTING = DP / "listing.jsonl"
SUMMARY = DP / "summary.json"
UNIVERSE = ROOT / "movers" / "universe.json"
DATE_RE = re.compile(r"-(\d{4}-\d\d(?:-\d\d)?)\.zip$")

# name -> (Vision prefix with {s} for the symbol, "daily"/"monthly", market)
DATASETS = {
    "metrics": ("data/futures/um/daily/metrics/{s}/", "daily", "perp"),
    "bookDepth": ("data/futures/um/daily/bookDepth/{s}/", "daily", "perp"),
    "bookTicker": ("data/futures/um/daily/bookTicker/{s}/", "daily", "perp"),
    "premium_1h": ("data/futures/um/monthly/premiumIndexKlines/{s}/1h/", "monthly", "perp"),
    "mark_1h": ("data/futures/um/monthly/markPriceKlines/{s}/1h/", "monthly", "perp"),
    "index_1h": ("data/futures/um/monthly/indexPriceKlines/{s}/1h/", "monthly", "perp"),
    "klines_5m": ("data/futures/um/monthly/klines/{s}/5m/", "monthly", "perp"),
    "klines_1m": ("data/futures/um/monthly/klines/{s}/1m/", "monthly", "perp"),
    "aggTrades": ("data/futures/um/monthly/aggTrades/{s}/", "monthly", "perp"),
    "spot_1h": ("data/spot/monthly/klines/{s}/1h/", "monthly", "spot"),
}

# Verified files already on disk, by dataset (folders under data/). Same Vision file names, same content.
REUSE = {
    "metrics": ["raw/metrics", "alt/ETHUSDT/raw/metrics", "alt/SOLUSDT/raw/metrics"],
    "klines_5m": ["raw/klines_5m", "raw/carry_perp_5m_early", "alt/ETHUSDT/raw/klines_5m",
                  "alt/SOLUSDT/raw/klines_5m"],
    "klines_1m": ["raw/s1hist_btc_perp_1m", "raw/s1hist_eth_perp_1m", "raw/s1hist_sol_perp_1m"],
    "spot_1h": ["raw/fundcarry_spot_1h"],
}

# The batches (sized 29 Nov 2026). dataset -> "top": N by Oct 2026 quote volume (absent = every coin with files) and
# "from": the first date kept.
BATCHES: dict[str, dict] = {
    "b1_premium_mark_index": {"datasets": {"premium_1h": {}, "mark_1h": {}, "index_1h": {}}},
    "b2_metrics": {"datasets": {"metrics": {}}},
    "b3_klines_5m": {"datasets": {"klines_5m": {}}},
    # every coin, all dates (29 Nov 2026), instead of a top 50, because coins chosen by Oct 2026 volume put hindsight
    # into a 2023-24 test (volbot3/PLAN.md)
    "b4_bookdepth_all": {"datasets": {"bookDepth": {}}},
    "b5_klines_1m": {"datasets": {"klines_1m": {}}},
    "b6_spot_1h": {"datasets": {"spot_1h": {}}},
    "b7_aggtrades_top10": {"datasets": {"aggTrades": {"top": 10, "from": "2024-01"}}},
    # one day a month per coin of the raw best bid/ask (published 16 May 2023 to 30 Mar 2024), to measure spreads for
    # the bookDepth cost model (29 Nov 2026). "day_of_month": the
    # file of that day, else the earliest later day of the same month (a fixed rule, chosen before any file was read)
    "b8_bookticker_sample": {"datasets": {"bookTicker": {"day_of_month": 16}}},
    # the Nov 2026 1m klines of the 515 coins with Nov 2026 bookDepth files in the listing, so the half-spread model
    # (lmap.costs.spread, 1m variant) fits November instead of the 2 bp floor (3 Dec 2026; about 0.75 GB)
    "b10_klines_1m_202611": {"month_files": {"dataset": "klines_1m", "month": "2026-11",
                                             "symbols": "bookDepth:2026-11"}},
}

# Monthly files published after the listing was made, fetched by exact key: dataset -> middle part
MONTH_DATASETS = {"klines_1m": "1m"}


def _log(msg: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}", flush=True)


# ---------------------------------------------------------------------------------------------- universe
def universe() -> list[str]:
    return sorted(json.loads(UNIVERSE.read_text(encoding="utf-8"))["symbols"])


def volume_rank(month: str = "2026-10") -> list[str]:
    """Universe symbols by quote volume in `month` (1h klines in data/raw/movers_k1h), highest first. Symbols with
    no file that month (delisted) follow, by name. Reads volumes only."""
    from .load import KLINE_COLS, read_zip_csv
    from .movers.data import local_symbol

    qv = {}
    for s in universe():
        p = RAW / "movers_k1h" / f"{local_symbol(s)}-1h-{month}.zip"
        if p.exists() and p.with_suffix(".zip.ok").exists():
            qv[s] = float(read_zip_csv(p, KLINE_COLS)["quote_volume"].astype(float).sum())
    ranked = sorted(qv, key=lambda s: -qv[s])
    return ranked + sorted(set(universe()) - set(qv))


def spot_map() -> dict[str, str]:
    """perp -> spot symbol on Vision, by fundcarry's pre-registered rule (identical name, then multiplier-stripped)."""
    from .fundcarry.bplan import map_spot, vision_spot_symbols

    spots = vision_spot_symbols(load_config()["data"]["listing_url"])
    out = {}
    for p in universe():
        m = map_spot(p, spots)
        if m:
            out[p] = m[0]
    return out


# ---------------------------------------------------------------------------------------------- size
def _list_one(listing_url: str, ds: str, perp: str, vsym: str) -> dict:
    from .download import list_prefix

    prefix = DATASETS[ds][0].format(s=vsym)
    names, sizes = [], []
    for key, size in list_prefix(listing_url, prefix):
        if key.endswith(".zip") and DATE_RE.search(key):
            names.append(key.rsplit("/", 1)[1])
            sizes.append(size)
    return {"ds": ds, "sym": perp, "vsym": vsym, "prefix": prefix, "names": names, "sizes": sizes}


def size(workers: int = 8, only: list[str] | None = None) -> None:
    """List every (dataset, symbol) folder on Vision into data/dataplan/listing.jsonl. Resumes: pairs already listed
    are skipped. Then writes the summary."""
    from .live_common import lower_priority

    lower_priority()
    DP.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    syms = universe()
    rank = volume_rank()
    (DP / "rank.json").write_text(json.dumps(rank), encoding="utf-8")
    smap = spot_map()
    (DP / "spot_map.json").write_text(json.dumps(smap, indent=0), encoding="utf-8")
    done = {(r["ds"], r["sym"]) for r in read_listing()}
    jobs = []
    for ds in only or list(DATASETS):
        for s in syms:
            vs = smap.get(s) if DATASETS[ds][2] == "spot" else s
            if vs and (ds, s) not in done:
                jobs.append((ds, s, vs))
    _log(f"listing {len(jobs)} folders ({len(done)} already listed), {workers} workers")
    t0, lock = time.time(), threading.Lock()
    with open(LISTING, "a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_list_one, cfg["data"]["listing_url"], ds, s, vs): (ds, s) for ds, s, vs in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                rec = f.result()
            except Exception as e:  # after list_prefix's retries; the next run lists it again
                _log(f"failed {futs[f]}: {type(e).__name__}: {e}")
                continue
            with lock:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
            if i % 200 == 0:
                _log(f"  {i}/{len(jobs)} {time.time() - t0:.0f} s")
    summarize()


def read_listing() -> list[dict]:
    if not LISTING.exists():
        return []
    out = {}
    for line in LISTING.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[(r["ds"], r["sym"])] = r
    return list(out.values())


def on_disk(ds: str) -> dict[str, str]:
    """Vision file name -> path of a verified copy already on disk (zip plus .zip.ok)."""
    out = {}
    for folder in REUSE.get(ds, []) + [f"raw/dp_{ds}"]:
        d = DATA / folder
        if d.is_dir():
            for p in d.glob("*.zip"):
                if p.with_suffix(".zip.ok").exists():
                    out.setdefault(p.name, str(p))
    return out


def summarize() -> dict:
    from .movers.data import local_symbol

    rank = json.loads((DP / "rank.json").read_text(encoding="utf-8"))
    pos = {s: i for i, s in enumerate(rank)}
    tiers = [10, 20, 50, 100, 200, len(rank)]
    rows = read_listing()
    out = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "universe": len(rank),
           "rank_month": "2026-10", "datasets": {}}
    for ds in DATASETS:
        rs = [r for r in rows if r["ds"] == ds]
        have = on_disk(ds)
        with_files = [r for r in rs if r["names"]]
        firsts = sorted(min(DATE_RE.search(n).group(1) for n in r["names"]) for r in with_files)
        lasts = sorted(max(DATE_RE.search(n).group(1) for n in r["names"]) for r in with_files)
        d = {"folders_listed": len(rs), "coins_with_files": len(with_files),
             "files": sum(len(r["names"]) for r in rs), "bytes": sum(sum(r["sizes"]) for r in rs),
             "first_date": firsts[0] if firsts else None, "median_coin_first_date":
             firsts[len(firsts) // 2] if firsts else None, "last_date": lasts[-1] if lasts else None,
             "on_disk_files": 0, "on_disk_bytes": 0, "tiers": {}}
        for r in rs:
            for n, sz in zip(r["names"], r["sizes"]):
                local = local_symbol(r["vsym"]) + n[len(r["vsym"]):] if n.startswith(r["vsym"] + "-") else n
                if local in have:
                    d["on_disk_files"] += 1
                    d["on_disk_bytes"] += sz
        for t in tiers:
            sel = [r for r in rs if pos.get(r["sym"], 10 ** 6) < t]
            d["tiers"][str(t)] = {"coins_with_files": sum(1 for r in sel if r["names"]),
                                  "files": sum(len(r["names"]) for r in sel),
                                  "bytes": sum(sum(r["sizes"]) for r in sel)}
        out["datasets"][ds] = d
    SUMMARY.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for ds, d in out["datasets"].items():
        _log(f"{ds:11s} coins {d['coins_with_files']:4d}  files {d['files']:8d}  {d['bytes'] / 1e9:8.2f} GB  "
             f"first {d['first_date']}  on disk {d['on_disk_files']}")
    return out


# ---------------------------------------------------------------------------------------------- plan
def plan(batch: str) -> list:
    """[[dataset, key, size, local name], ...] for every zip of the batch, from the listing. Writes the plan file."""
    from .movers.data import local_symbol

    spec = BATCHES[batch]
    if "month_files" in spec:
        return _plan_month_files(batch, spec["month_files"])
    rank = json.loads((DP / "rank.json").read_text(encoding="utf-8"))
    pos = {s: i for i, s in enumerate(rank)}
    found = {}  # (dataset, local name) -> (liquidity position, item); two perps can map to one spot pair
    for r in read_listing():
        part = spec["datasets"].get(r["ds"])
        if part is None or pos.get(r["sym"], 10 ** 6) >= (part.get("top") or 10 ** 6):
            continue
        keep = None
        if part.get("day_of_month"):  # per month, the file of that day or else the earliest later one
            first: dict[str, str] = {}
            for n in r["names"]:
                dt = DATE_RE.search(n).group(1)
                if len(dt) == 10 and int(dt[8:]) >= part["day_of_month"] and dt < first.get(dt[:7], "9999"):
                    first[dt[:7]] = dt
            keep = set(first.values())
        for n, sz in zip(r["names"], r["sizes"]):
            dt = DATE_RE.search(n).group(1)
            if part.get("from") and dt < part["from"]:
                continue
            if keep is not None and dt not in keep:
                continue
            if not n.startswith(r["vsym"] + "-"):
                continue
            local = local_symbol(r["vsym"]) + n[len(r["vsym"]):]
            k = (r["ds"], local)
            p = pos.get(r["sym"], 10 ** 6)
            if k not in found or p < found[k][0]:
                found[k] = (p, [r["ds"], r["prefix"] + n, sz, local])
    # liquid coins first, so a batch stopped early still holds the coins that matter most
    items = [it for _, it in sorted(found.values(), key=lambda x: (x[0], x[1][0], x[1][3]))]
    (DP / f"plan_{batch}.json").write_text(json.dumps(items), encoding="utf-8")
    _log(f"plan {batch}: {len(items)} zips, {sum(i[2] for i in items) / 1e9:.2f} GB")
    return items


def _month_symbols(rule: str) -> list[str]:
    """"bookDepth:2026-11" -> the symbols whose bookDepth folder in the listing has a file dated in that month, by
    liquidity (rank.json) like plan()."""
    ds, month = rule.split(":")
    rank = json.loads((DP / "rank.json").read_text(encoding="utf-8"))
    pos = {s: i for i, s in enumerate(rank)}
    syms = {r["sym"] for r in read_listing() if r["ds"] == ds
            and any(DATE_RE.search(n).group(1).startswith(month) for n in r["names"])}
    return sorted(syms, key=lambda s: (pos.get(s, 10 ** 6), s))


def _plan_month_files(batch: str, part: dict, workers: int = 8) -> list:
    """One monthly file per symbol, looked up by its exact key (the listing predates the month's files). Symbols
    with no file are logged and left out; with none at all the month isn't published yet and the plan is empty."""
    from .download import list_prefix
    from .movers.data import local_symbol

    ds, month = part["dataset"], part["month"]
    url = load_config()["data"]["listing_url"]
    syms = _month_symbols(part["symbols"])

    def one(s: str):
        name = f"{s}-{MONTH_DATASETS[ds]}-{month}.zip"
        key = DATASETS[ds][0].format(s=s) + name
        hit = [sz for k, sz in list_prefix(url, key) if k == key]
        return [ds, key, hit[0], local_symbol(s) + name[len(s):]] if hit else None

    with ThreadPoolExecutor(max_workers=workers) as ex:
        found = list(ex.map(one, syms))
    items = [it for it in found if it]
    none = [s for s, it in zip(syms, found) if not it]
    (DP / f"plan_{batch}.json").write_text(json.dumps(items), encoding="utf-8")
    _log(f"plan {batch}: {len(items)} of {len(syms)} symbols, {sum(i[2] for i in items) / 1e9:.2f} GB; no {month} "
         f"file for {len(none)}: {', '.join(none[:30]) or 'none'}{' ...' if len(none) > 30 else ''}")
    return items


# ---------------------------------------------------------------------------------------------- download
CHUNK = 1 << 16  # bytes per read; small, so the byte cap paces each download evenly, not in 1 MB bursts


class Limiter:
    """Caps requests a second and bytes a second across all worker threads. The byte cap also paces a download
    already running (took() waits), so many connections on big files stay under it; burst_s is the slack allowed."""

    def __init__(self, req_per_s: float, bytes_per_s: float, burst_s: float = 1.0):
        self.req_gap, self.bps, self.burst = 1.0 / req_per_s, bytes_per_s, burst_s
        self.next_req = self.next_byte = time.monotonic()
        self.lock = threading.Lock()
        self.moved = 0  # bytes read off the network, finished files or not (the progress line's rate)

    def request(self) -> None:
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next_req, self.next_byte)
            self.next_req = t + self.req_gap
        if t > now:
            time.sleep(t - now)

    def took(self, n: int) -> None:
        """Charge n bytes just read and wait until the cap allows them, so streams already running stay under it."""
        with self.lock:
            self.moved += n
            now = time.monotonic()
            self.next_byte = max(self.next_byte, now) + n / self.bps
            pause = self.next_byte - now - self.burst
        if pause > 0:
            time.sleep(pause)


# One kept-alive connection per worker thread. Why: every Vision file is a CloudFront miss served from Tokyo, and a
# new TLS connection per request adds 0.1 to 1.5 s; the rate caps (Limiter) hold, so Vision sees no more requests a
# second.
_TLS = threading.local()


def _drop() -> None:
    c, _TLS.conn = getattr(_TLS, "conn", None), None
    if c is not None:
        try:
            c.close()
        except OSError:
            pass


def _response(url: str, start: int = 0):
    """GET url on this thread's kept-alive connection (opened when missing or for another host); from byte `start`
    with a Range header when start is above 0. Status 200, or 206 or 416 for a range; anything else raises OSError.
    The caller reads the body to the end before the next request."""
    import http.client

    from .download import UA

    u = urllib.parse.urlsplit(url)
    if getattr(_TLS, "conn", None) is None or getattr(_TLS, "host", None) != (u.scheme, u.netloc):
        _drop()
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        _TLS.conn, _TLS.host = cls(u.netloc, timeout=60), (u.scheme, u.netloc)
    headers = {**UA, "Range": f"bytes={start}-"} if start else UA
    _TLS.conn.request("GET", u.path + (f"?{u.query}" if u.query else ""), headers=headers)
    r = _TLS.conn.getresponse()
    if r.status != 200 and not (start and r.status in (206, 416)):
        r.read()
        raise OSError(f"HTTP {r.status} for {url}")
    return r


def _body_span(r, start: int) -> tuple[int, int | None]:
    """(first byte, whole file size or None) of a response to a request from byte `start`: 0 and Content-Length for
    a 200 (also when a server ignores the Range), the Content-Range start and size for a 206."""
    if r.status == 206:
        m = re.fullmatch(r"bytes (\d+)-\d+/(\d+)", (r.getheader("Content-Range") or "").strip())
        if not m:
            raise OSError(f"bad Content-Range {r.getheader('Content-Range')!r}")
        return int(m[1]), int(m[2])
    cl = r.getheader("Content-Length")
    return 0, int(cl) if cl and cl.isdigit() else None


class ShortBody(OSError):
    """The connection ended before the whole file came. http.client's read(n) then returns b"" without an error, so
    until 3 Dec 2026 such a file was hashed as it was and logged as a sha-mismatch."""


def _retry_wait(attempt: int) -> None:
    """The first retry goes at once (usually a kept-alive connection the server had closed); later ones back off,
    up to a minute, so a connection drop of a minute or two doesn't use up the tries."""
    if attempt:
        time.sleep(min(2 ** attempt, 60))


def _get_small(url: str, tries: int = 8) -> bytes:
    """A small file (a .CHECKSUM) in memory, on the kept-alive connection, with retries."""
    for attempt in range(tries):
        try:
            return _response(url).read()
        except Exception:
            _drop()
            if attempt == tries - 1:
                raise
            _retry_wait(attempt)
    raise RuntimeError("unreachable")


def _stream(url: str, tmp, lim: Limiter, tries: int = 8, resume: bool = True) -> tuple[str, int]:
    """GET url into tmp in CHUNK pieces, hashing on the way (a multi-GB aggTrades zip never sits in memory).

    A transfer that breaks (a network error or a body shorter than the file) goes on
    from the bytes already in tmp, with a Range request on a fresh connection; with resume, a tmp left by an earlier
    run is hashed and continued the same way. A server that answers a Range with the whole file starts it over.
    Only tries in a row that bring no new bytes count toward `tries` (back-off up to a minute between them)."""
    import hashlib

    h, n = hashlib.sha256(), 0
    if resume and tmp.exists():
        with open(tmp, "rb") as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
                n += len(chunk)
    fails = 0
    while True:
        fresh = 0
        try:
            lim.request()
            r = _response(url, n)
            if r.status == 416:  # nothing after byte n: tmp holds the whole file (or more); the checksum decides,
                r.read()         # and _fetch fetches it again from byte 0 when it fails. Vision's 416 has no size.
                return h.hexdigest(), n
            first, size = _body_span(r, n)
            if first != n:  # the whole file (a server that ignores Range) or a range that isn't ours: start over
                if first:
                    raise OSError(f"range from byte {first}, asked {n}")
                h, n = hashlib.sha256(), 0
            with open(tmp, "ab" if n else "wb") as f:
                while chunk := r.read(CHUNK):
                    f.write(chunk)
                    h.update(chunk)
                    n += len(chunk)
                    fresh += len(chunk)
                    lim.took(len(chunk))
            if size is not None and n != size:
                raise ShortBody(f"{n} of {size} bytes")
            return h.hexdigest(), n
        except Exception:
            _drop()
            fails = 0 if fresh else fails + 1
            if fails >= tries:
                raise
            _retry_wait(max(fails - 1, 0))


_ACTIVE, _ACTIVE_LOCK = set(), threading.Lock()  # .part files being written now (the progress line sums them)


def _size_or_0(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:  # renamed to the .zip, or not started yet
        return 0


def _fetch(base: str, ds: str, key: str, local: str, have: dict, lim: Limiter) -> tuple[str, str, int]:
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.zip", local):
        return key, "bad-name", 0
    dest = RAW / f"dp_{ds}" / local
    ok = dest.with_suffix(".zip.ok")
    if dest.exists() and ok.exists():
        return key, "skip", 0
    src = have.get(local)
    if src:  # verified copy in an older folder: hard link it (same volume), no download
        old_ok = src[:-4] + ".zip.ok"
        try:
            if dest.exists():
                dest.unlink()
            os.link(src, dest)
            ok.write_text(open(old_ok, encoding="ascii").read().strip())
            return key, "linked", 0
        except OSError:
            pass  # fall through to a fresh download
    url = f"{base}/{urllib.parse.quote(key)}"
    tmp = dest.with_suffix(".part")
    lim.request()
    expected = _get_small(url + ".CHECKSUM").decode("ascii", "replace").split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return key, "bad-checksum-file", 0
    with _ACTIVE_LOCK:
        _ACTIVE.add(tmp)
    try:
        got, n = _stream(url, tmp, lim)
        if got != expected:  # a continued file can be wrong (a .part from a killed run, a changed file)
            got, n2 = _stream(url, tmp, lim, resume=False)  # once more from byte 0: a mismatch left is real
            n += n2
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE.discard(tmp)
    if got != expected:
        tmp.unlink()
        return key, "sha-mismatch", n
    tmp.replace(dest)
    ok.write_text(expected)
    return key, "ok", n


def download(batch: str, workers: int = 24, req_per_s: float = 16.0, mbps: float = 10.0) -> dict:
    """Fetch every zip of plan_<batch>.json. Verified files are skipped, so a rerun resumes. Workers fill the time
    each spends waiting on Tokyo: each connection moves only about 60 to 290 KB/s (measured 30 Nov 2026), so for
    files above about 100 KB the worker count, not the request cap, sets the rate, up to the byte cap."""
    from .live_common import lower_priority

    lower_priority()
    return _download(batch, workers, req_per_s, mbps, Limiter(req_per_s, mbps * 1e6))


def _download(batch: str, workers: int, req_per_s: float, mbps: float, lim: Limiter) -> dict:
    base = load_config()["data"]["download_url"]
    items = json.loads((DP / f"plan_{batch}.json").read_text(encoding="utf-8"))
    dss = sorted({i[0] for i in items})
    for ds in dss:
        (RAW / f"dp_{ds}").mkdir(parents=True, exist_ok=True)
    have = {}
    for ds in dss:
        have[ds] = {n: p for n, p in on_disk(ds).items() if f"dp_{ds}" not in p}
    total = sum(i[2] for i in items)
    _log(f"batch {batch}: {len(items)} zips, {total / 1e9:.2f} GB in the plan; {workers} worker threads, "
         f"<= {req_per_s} requests/s, <= {mbps} MB/s")
    counts, failures, got, done_bytes = {}, [], 0, 0
    sizes = {key: size for _, key, size, _ in items}
    t0 = last = time.time()
    moved0 = lim.moved
    i, mark = 0, 5000

    def progress() -> None:
        """Files done, bytes off the network (finished or not), and an eta from the rate over the last interval.
        Why: until 3 Dec 2026 the line counted finished files only, and with 64 streams sharing 4 MB/s a 1 GB
        aggTrades file takes hours, so b7 read as 0.2 MB/s while the line ran at its 4 MB/s cap."""
        nonlocal last, moved0
        now, moved = time.time(), lim.moved
        rate = (moved - moved0) / max(now - last, 1)
        with _ACTIVE_LOCK:
            active = list(_ACTIVE)
        part = sum(_size_or_0(p) for p in active)
        left = max(total - done_bytes - part, 0)
        eta = f"{left / rate / 3600:.1f} h" if rate > 0 else "unknown"
        _log(f"  {i}/{len(items)} {counts} {got / 1e9:.2f} GB fetched in finished files, {now - t0:.0f} s; "
             f"{(moved - moved0) / 1e9:.2f} GB moved since the last line, {rate / 1e6:.1f} MB/s; "
             f"{part / 1e9:.2f} GB in partial files; {left / 1e9:.2f} GB left, eta {eta}")
        last, moved0 = now, moved

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for c in range(0, len(items), 4000):  # submit in slices: 570k futures at once would hold too much memory
            futs = {ex.submit(_fetch, base, ds, key, local, have[ds], lim): key
                    for ds, key, _, local in items[c:c + 4000]}
            pending = set(futs)
            while pending:
                finished, pending = wait(pending, timeout=60, return_when=FIRST_COMPLETED)
                for f in finished:
                    i += 1
                    try:
                        key, status, n = f.result()
                    except Exception as e:  # network error after the retries; a rerun continues the .part
                        key, status, n = futs[f], f"error:{type(e).__name__}: {e}", 0
                    got += n
                    counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
                    if status in ("ok", "skip", "linked"):
                        done_bytes += sizes[key]
                    else:
                        failures.append((key, status))
                        _log(f"  failed {key}: {status}; {n} bytes read, {sizes[key]} in the listing")
                if i >= mark or i == len(items) or time.time() - last > 600:
                    mark = (i // 5000 + 1) * 5000
                    progress()
    man = {"batch": batch, "items": len(items), "bytes": total, "counts": counts, "failures": failures,
           "fetched_bytes": got, "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (RAW / f"dp_{batch}_manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    _log(f"done {counts} failures={len(failures)}")
    return man


def verify(batch: str) -> dict:
    """Every plan file present with its .ok marker, and the SHA-256 of a sample re-hashed against the marker."""
    import random

    from .download import _sha256

    items = json.loads((DP / f"plan_{batch}.json").read_text(encoding="utf-8"))
    missing = [i[3] for i in items if not ((RAW / f"dp_{i[0]}" / i[3]).exists()
                                           and (RAW / f"dp_{i[0]}" / i[3]).with_suffix(".zip.ok").exists())]
    sample = random.Random(0).sample(items, min(200, len(items)))
    bad = [i[3] for i in sample if (RAW / f"dp_{i[0]}" / i[3]).exists() and _sha256(RAW / f"dp_{i[0]}" / i[3])
           != (RAW / f"dp_{i[0]}" / i[3]).with_suffix(".zip.ok").read_text().strip()]
    res = {"batch": batch, "files": len(items), "missing": len(missing), "missing_first": missing[:20],
           "rehashed": len(sample), "rehash_mismatch": bad}
    _log(json.dumps(res))
    return res


def queue(batches: list[str], workers: int = 24, req_per_s: float = 16.0, mbps: float = 10.0) -> None:
    """Batches one after another, each with the same workers and caps. Each batch logs to out/<batch>_download.log; one line per batch start and end goes to
    out/dataplan_queue.log. A batch with failures is run once more (verified files are skipped). Create
    data/dataplan/queue-pause to stop before the next batch."""
    import contextlib

    from .config import OUT

    OUT.mkdir(exist_ok=True)
    qlog = OUT / "dataplan_queue.log"

    def note(msg: str) -> None:
        with open(qlog, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}\n")

    for b in batches:
        if (DP / "queue-pause").exists():
            note(f"paused before {b} (data/dataplan/queue-pause)")
            return
        note(f"start {b}")
        with open(OUT / f"{b}_download.log", "a", encoding="utf-8") as fh, contextlib.redirect_stdout(fh):
            man = download(b, workers, req_per_s, mbps)
            if man["failures"]:
                man = download(b, workers, req_per_s, mbps)
            res = verify(b)
        note(f"end {b}: {man['counts']} failures={len(man['failures'])} fetched={man['fetched_bytes'] / 1e9:.2f} GB; "
             f"verify missing={res['missing']} rehash_mismatch={len(res['rehash_mismatch'])}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="lmap.dataplan")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("size")
    s.add_argument("--workers", type=int, default=8)
    s.add_argument("--only", nargs="*")
    sub.add_parser("summary")
    p = sub.add_parser("plan")
    p.add_argument("batch")
    d = sub.add_parser("download")
    d.add_argument("batch")
    d.add_argument("--workers", type=int, default=24)
    d.add_argument("--req-per-s", type=float, default=16.0)
    d.add_argument("--mbps", type=float, default=10.0)
    v = sub.add_parser("verify")
    v.add_argument("batch")
    q = sub.add_parser("queue")
    q.add_argument("batches", nargs="+")
    q.add_argument("--workers", type=int, default=24)
    q.add_argument("--req-per-s", type=float, default=16.0)
    q.add_argument("--mbps", type=float, default=10.0)
    a = ap.parse_args(argv)
    if a.cmd == "size":
        size(a.workers, a.only)
    elif a.cmd == "summary":
        summarize()
    elif a.cmd == "plan":
        plan(a.batch)
    elif a.cmd == "download":
        download(a.batch, a.workers, a.req_per_s, a.mbps)
    elif a.cmd == "verify":
        verify(a.batch)
    elif a.cmd == "queue":
        queue(a.batches, a.workers, a.req_per_s, a.mbps)


if __name__ == "__main__":
    main(sys.argv[1:])
