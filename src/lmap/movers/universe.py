"""The symbol list, frozen at registration from metadata only (Vision folder names and file sizes, and Binance's
exchangeInfo contract types). No price, volume or funding number is read here.

`build(listing)` classifies every Vision USD-M monthly-kline folder and returns the frozen universe (written to
movers/universe.json) and the download plan (data/movers/plan.json): one 1h kline zip and one fundingRate zip per
symbol-month from 2020-11 to 2026-10.
"""
from __future__ import annotations

import collections

MONTHS = ("2020-11", "2026-10")
STABLE_BASES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "USDE", "USD1", "PYUSD", "RLUSD", "USDS", "FRAX"}
GOLD_TOKENS = {"PAXGUSDT", "XAUTUSDT"}
# Index contracts that are no longer in exchangeInfo (Binance announcements: Polkadot ecosystem, Twitter-themed and
# football fan-token composite indexes). Listed index contracts are caught by underlyingType.
DELISTED_INDEX = {"DOTECOUSDT", "BLUEBIRDUSDT", "FOOTBALLUSDT"}
KLINE_PREFIX = "data/futures/um/monthly/klines/{s}/1h/{s}-1h-{m}.zip"
FUNDING_PREFIX = "data/futures/um/monthly/fundingRate/{s}/{s}-fundingRate-{m}.zip"


def classify(symbol: str, meta: dict | None) -> str | None:
    """Exclusion reason, or None if the symbol is in the universe."""
    if not symbol.endswith("USDT") or "_" in symbol:
        return "not a USDT perpetual name"
    if meta is not None and meta.get("contractType") != "PERPETUAL":
        return f"TradFi ({meta.get('contractType')}, {meta.get('underlyingType')})"
    if meta is not None and meta.get("underlyingType") != "COIN":
        return f"not a coin ({meta.get('underlyingType')})"
    if symbol in DELISTED_INDEX:
        return "index contract (delisted)"
    if symbol in GOLD_TOKENS:
        return "tokenized gold"
    base = meta["baseAsset"] if meta else symbol[:-4]
    if base in STABLE_BASES:
        return "stablecoin"
    return None


def build(listing: dict) -> tuple[dict, list]:
    meta = listing["exchangeinfo"]
    lo, hi = MONTHS
    symbols, excluded, plan = {}, {}, []
    for s in sorted(listing["usdt"]):
        why = classify(s, meta.get(s))
        if why:
            excluded[s] = why
            continue
        v = listing["usdt"][s]
        km = {m: z for m, z in v["k1h"].items() if lo <= m <= hi}
        fm = {m: z for m, z in v["funding"].items() if lo <= m <= hi}
        if not km:
            excluded[s] = "no 1h kline file in range"
            continue
        m = meta.get(s)
        symbols[s] = {"status": m["status"] if m else "absent from exchangeInfo",
                      "kline_months": [min(km), max(km), len(km)],
                      "funding_months": [min(fm), max(fm), len(fm)] if fm else None}
        plan += [("movers_k1h", KLINE_PREFIX.format(s=s, m=mo), z) for mo, z in sorted(km.items())]
        plan += [("movers_funding", FUNDING_PREFIX.format(s=s, m=mo), z) for mo, z in sorted(fm.items())]
    other = [s for s in listing["vision_kline_symbols"] if s not in listing["usdt"]]
    status = collections.Counter(v["status"] for v in symbols.values())
    kb = sum(z for d, _, z in plan if d == "movers_k1h")
    fb = sum(z for d, _, z in plan if d == "movers_funding")
    uni = {
        "listed_utc": listing["fetched_utc"], "months": list(MONTHS),
        "vision_kline_folders": len(listing["vision_kline_symbols"]),
        "usdt_perpetual_names": len(listing["usdt"]), "other_folders_not_usdt_perpetual": len(other),
        "universe_size": len(symbols), "universe_status": dict(status),
        "delisted": sum(n for k, n in status.items() if k != "TRADING"),
        "excluded_counts": dict(collections.Counter(r.split(" (")[0] for r in excluded.values())),
        "download": {"kline_files": sum(1 for d, _, _ in plan if d == "movers_k1h"), "kline_mb": round(kb / 1e6, 1),
                     "funding_files": sum(1 for d, _, _ in plan if d == "movers_funding"), "funding_mb": round(fb / 1e6, 1),
                     "total_files": len(plan), "total_mb": round((kb + fb) / 1e6, 1)},
        "excluded": excluded, "symbols": symbols,
    }
    return uni, plan
