"""B1's download plan: which perps were ever in the top-50 universe on a Monday, which have a Binance spot USDT
pair (fundcarry/preregistration.toml [b] spot_pair), and the exact size of their spot 1h klines on Binance Vision.

Reads only the movers panel's volumes (no return is computed), the Vision bucket listing and the public spot
exchangeInfo. Writes data/fundcarry/plan.json. Downloads nothing.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..config import load_config
from ..download import _get, list_prefix
from . import PLAN_DIR

SPOT_PREFIX = "data/spot/monthly/klines/"
MULTIPLIERS = [("1000000", 1e6), ("100000", 1e5), ("10000", 1e4), ("1000", 1e3), ("1M", 1e6)]
FIRST_MONTH, LAST_MONTH = "2020-11", "2026-10"
EXCHANGE_INFO = "https://api.binance.com/api/v3/exchangeInfo"


def spot_candidates(perp: str) -> list[tuple[str, float]]:
    """The pre-registered order: the identical symbol (k = 1), then the multiplier-stripped one."""
    out = [(perp, 1.0)]
    for pre, k in MULTIPLIERS:
        if perp.startswith(pre) and len(perp) > len(pre) + 4:
            out.append((perp[len(pre):], k))
            break
    return out


def map_spot(perp: str, spot_symbols: set) -> tuple[str, float] | None:
    for s, k in spot_candidates(perp):
        if s in spot_symbols:
            return s, k
    return None


def vision_spot_symbols(listing: str) -> set:
    """Every spot symbol with a monthly klines folder on Vision (delisted ones included)."""
    syms, marker = set(), ""
    while True:
        q = {"prefix": SPOT_PREFIX, "delimiter": "/"}
        if marker:
            q["marker"] = marker
        xml = _get(listing + "?" + urllib.parse.urlencode(q)).decode("utf-8")
        found = re.findall(r"<Prefix>" + re.escape(SPOT_PREFIX) + r"([^/<]+)/</Prefix>", xml)
        syms.update(found)
        if "<IsTruncated>true</IsTruncated>" not in xml:
            return syms
        nm = re.search(r"<NextMarker>([^<]+)</NextMarker>", xml)
        marker = nm.group(1) if nm else SPOT_PREFIX + found[-1] + "/"


def exchange_info_usdt() -> dict:
    """Current spot symbols quoted in USDT, by status (public endpoint, no key)."""
    info = json.loads(_get(EXCHANGE_INFO, timeout=120))
    out = {}
    for s in info["symbols"]:
        if s.get("quoteAsset") == "USDT":
            out[s["symbol"]] = s.get("status")
    return out


def monday_universe(last_day: str = "2026-10-31") -> dict:
    """Perps in the top 50 of lmap.trendml.data.build's order on any Monday decision of B's periods."""
    from ..movers.data import load
    from ..trendml.data import build
    t = time.time()
    p = load(last_day)
    st = build(p)
    lo, hi = st.day("2021-01-01"), st.day(last_day)
    ever, per_monday, first, last = {}, {}, {}, {}
    for m in range(lo, min(hi, st.D) + 1):
        if st.weekday[m] != 0:
            continue
        U = [p.symbols[j] for j in st.universe(m, 50)]
        per_monday[st.date(m)] = len(U)
        for s in U:
            ever[s] = ever.get(s, 0) + 1
            first.setdefault(s, st.date(m))
            last[s] = st.date(m)
    return {"load_seconds": round(time.time() - t, 1), "mondays": len(per_monday), "panel_symbols": len(p.symbols),
            "ever": ever, "first": first, "last": last, "min_universe": min(per_monday.values()),
            "max_universe": max(per_monday.values())}


def months_sizes(listing: str, spot: str) -> list[tuple[str, int]]:
    keys = list_prefix(listing, f"{SPOT_PREFIX}{spot}/1h/")
    out = []
    for key, size in keys:
        m = re.search(r"-(\d{4}-\d\d)\.zip$", key)
        if m and FIRST_MONTH <= m.group(1) <= LAST_MONTH:
            out.append((key, size))
    return out


def _mshift(m: str, d: int) -> str:
    y, mo = int(m[:4]), int(m[5:7]) + d
    y, mo = y + (mo - 1) // 12, (mo - 1) % 12 + 1
    return f"{y:04d}-{mo:02d}"


def needed_files(res: dict) -> list[tuple[str, str, int]]:
    """The spot zips B needs: for each spot pair, the months from one before its first Monday in the top 50 to one
    after its last (the 24 h eligibility window, the 7-day slippage inputs and the week held all fall inside);
    BTCUSDT (the BTC twin) for the whole grid."""
    rng = {"BTCUSDT": (FIRST_MONTH, LAST_MONTH)}
    for v in res["mapped"].values():
        lo, hi = _mshift(v["first_monday"][:7], -1), _mshift(v["last_monday"][:7], 1)
        a, b = rng.get(v["spot"], (lo, hi))
        rng[v["spot"]] = (min(a, lo), max(b, hi))
    out = []
    for s, key, z in res["files"]:
        m = re.search(r"-(\d{4}-\d\d)\.zip$", key).group(1)
        if rng[s][0] <= m <= rng[s][1]:
            out.append((s, key, z))
    return out


def plan() -> dict:
    cfg = load_config()["data"]
    listing = cfg["listing_url"]
    uni = monday_universe()
    print(f"universe: {len(uni['ever'])} perps ever in the Monday top 50 ({uni['mondays']} Mondays), "
          f"panel load {uni['load_seconds']} s", flush=True)
    vis = vision_spot_symbols(listing)
    xinfo = exchange_info_usdt()
    print(f"Vision spot symbols: {len(vis)}; exchangeInfo USDT spot symbols: {len(xinfo)}", flush=True)
    mapped, unmapped = {}, []
    for perp in sorted(uni["ever"]):
        mp = map_spot(perp, vis)
        if mp is None:
            unmapped.append(perp)
        else:
            mapped[perp] = {"spot": mp[0], "k": mp[1], "mondays_in_top50": uni["ever"][perp],
                            "first_monday": uni["first"][perp], "last_monday": uni["last"][perp],
                            "exchange_info_status": xinfo.get(mp[0], "not listed now")}
    by_ei = {}
    for perp in uni["ever"]:
        mp = map_spot(perp, set(xinfo))
        by_ei[perp] = mp is not None
    spots = sorted({v["spot"] for v in mapped.values()} | {"BTCUSDT"})
    with ThreadPoolExecutor(max_workers=cfg["max_parallel"]) as ex:
        sizes = dict(zip(spots, ex.map(lambda s: months_sizes(listing, s), spots)))
    files = [(s, k, z) for s, lst in sizes.items() for k, z in lst]
    total = sum(z for _, _, z in files)
    res = {
        "made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "universe": {k: v for k, v in uni.items() if k not in ("ever", "first", "last")},
        "perps_ever_in_top50": len(uni["ever"]),
        "with_spot_pair_on_vision": len(mapped),
        "with_spot_pair_in_exchange_info_now": sum(by_ei.values()),
        "exchange_info_status_of_mapped": {st: sum(1 for v in mapped.values() if v["exchange_info_status"] == st)
                                           for st in sorted({v["exchange_info_status"] for v in mapped.values()})},
        "multiplier_mapped": sorted(p for p, v in mapped.items() if v["k"] != 1.0),
        "no_spot_pair": unmapped,
        "spot_symbols_to_download": len(spots),
        "zip_files": len(files),
        "bytes": total,
        "mb": round(total / 1e6, 1),
        "mapped": mapped,
        "files": files,
    }
    need = needed_files(res)
    res["needed"] = {"zip_files": len(need), "bytes": sum(z for _, _, z in need),
                     "mb": round(sum(z for _, _, z in need) / 1e6, 1),
                     "rule": "months from one before the first top-50 Monday to one after the last, per spot pair; BTCUSDT whole grid"}
    PLAN_DIR.mkdir(parents=True, exist_ok=True)
    (PLAN_DIR / "plan.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print({k: v for k, v in res.items() if k not in ("mapped", "files")}, flush=True)
    return res


SPOT_DIR = "fundcarry_spot_1h"          # under data/raw


def _fetch_spot(base: str, key: str) -> tuple[str, str]:
    """lmap.download.fetch_one for ASCII symbols. A non-ASCII spot symbol (币安人生USDT) is fetched the way
    lmap.movers.data._fetch does it (percent-encoded URL, CHECKSUM, SHA-256, .ok marker) and stored under
    lmap.movers.data.local_symbol's name. movers' _fetch itself reads the symbol at the futures key's position, which
    is "1h" in a spot key, so it can't be reused here."""
    from ..config import RAW
    from ..download import _sha256, fetch_one
    from ..movers.data import SAFE_SYMBOL, local_symbol

    sym = key.split("/")[4]                  # data/spot/monthly/klines/<SYM>/1h/<SYM>-1h-YYYY-MM.zip
    if SAFE_SYMBOL.fullmatch(sym):
        return fetch_one(base, SPOT_DIR, key)
    fname = key.rsplit("/", 1)[1]
    if not fname.startswith(sym + "-"):
        return key, "bad-name"
    local = local_symbol(sym) + fname[len(sym):]
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.zip", local):
        return key, "bad-name"
    dest = RAW / SPOT_DIR / local
    ok_marker = dest.with_suffix(".zip.ok")
    if dest.exists() and ok_marker.exists():
        return key, "skip"
    url = f"{base}/{urllib.parse.quote(key)}"
    expected = _get(url + ".CHECKSUM").decode("ascii", "replace").split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return key, "bad-checksum-file"
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(_get(url))
    if _sha256(tmp) != expected:
        tmp.unlink()
        return key, "sha-mismatch"
    tmp.replace(dest)
    ok_marker.write_text(expected)
    return key, "ok"


def download() -> dict:
    """Fetch every needed zip of data/fundcarry/plan.json into data/raw/fundcarry_spot_1h (29 Nov
 2026, 228 MB). Each zip is checked against its .CHECKSUM and never extracted; verified files are skipped,
    so a rerun resumes. Writes data/fundcarry/download.json."""
    from concurrent.futures import as_completed

    from ..config import RAW

    cfg = load_config()["data"]
    res = json.loads((PLAN_DIR / "plan.json").read_text(encoding="utf-8"))
    items = needed_files(res)
    (RAW / SPOT_DIR).mkdir(parents=True, exist_ok=True)
    total = sum(z for _, _, z in items)
    print(f"{len(items)} zips, {total / 1e6:.1f} MB", flush=True)
    counts, failures = {}, []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=cfg["max_parallel"]) as ex:
        futs = [ex.submit(_fetch_spot, cfg["download_url"], k) for _, k, _ in items]
        for i, fu in enumerate(as_completed(futs), 1):
            try:
                key, status = fu.result()
            except Exception as e:
                key, status = "?", f"error:{type(e).__name__}"
            counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
            if status not in ("ok", "skip"):
                failures.append((key, status))
            if i % 500 == 0:
                print(f"  {i}/{len(items)} {counts} {time.time() - t0:.0f} s", flush=True)
    man = {"items": len(items), "bytes": total, "counts": counts, "failures": failures,
           "seconds": round(time.time() - t0), "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (PLAN_DIR / "download.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print("done", counts, f"failures={len(failures)}", flush=True)
    return man


if __name__ == "__main__":
    import sys
    download() if sys.argv[1:] == ["download"] else plan()
