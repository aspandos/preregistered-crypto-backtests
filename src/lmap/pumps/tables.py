"""Markdown tables for pumps/anatomy.md from pumps/anatomy.json (`python -I -X utf8 -m lmap.pumps.tables`)."""
from __future__ import annotations

import json
import sys

from ..config import ROOT

NAMES = {
    "log_v7": "Volume, 7-day daily mean (log10 USDT)", "v7_rank": "Volume rank (1 = biggest)",
    "vol_1_7": "Last 24 h volume / 7-day daily mean", "vol_7_30": "7-day / 30-day volume",
    "rv24": "Volatility, last 24 h (daily)", "rv7": "Volatility, 7 days (daily)", "rv30": "Volatility, 30 days (daily)",
    "cmp_24_7": "Volatility 24 h / 7 d", "cmp_7_30": "Volatility 7 d / 30 d", "range7": "7-day high/low range",
    "r24": "Return, last 24 h", "r7d": "Return, last 7 days", "dist_lo30": "Above 30-day low",
    "dist_hi30": "Below 30-day high", "dist_ath": "Below the highest price since listing", "age_days": "Days since listing",
    "f_last8": "Funding, last (8 h rate)", "f_mean7": "Funding, 7-day mean (8 h rate)",
    "f_chg24": "Funding change over 24 h", "f_int": "Funding interval (h)", "btc_r24": "BTC return, last 24 h",
    "btc_r7d": "BTC return, last 7 days", "breadth": "Share of coins up over 24 h", "hour": "Hour (UTC)",
    "weekday": "Weekday (0 = Monday)",
}
PCT = {"vol_1_7": False, "vol_7_30": False, "cmp_24_7": False, "cmp_7_30": False, "log_v7": False,
       "v7_rank": False, "age_days": False, "f_int": False}
BP = {"f_last8", "f_mean7", "f_chg24"}


def fmt(name: str, v) -> str:
    if v is None:
        return "n/a"
    if name in BP:
        return f"{v * 1e4:+.1f} bp"
    if PCT.get(name, True):
        return f"{v * 100:+.0f}%" if abs(v) >= 0.095 else f"{v * 100:+.1f}%"
    if name in ("v7_rank", "age_days"):
        return f"{v:.0f}"
    return f"{v:.2f}"


def pct(x, nd=2) -> str:
    return "n/a" if x is None else f"{x * 100:.{nd}f}%"


def before(res: dict) -> str:
    b = res["before"]
    rows = sorted(b.items(), key=lambda kv: -abs((kv[1]["auc"] or 0.5) - 0.5))
    out = ["| Before the pump (decision hour h_e) | Pump coins, median (IQR) | Same coins, random times, median (IQR) | "
           "AUC (95%) |", "|---|---|---|---|"]
    for name, r in rows:
        e, c = r["events_q"], r["controls_q"]
        lo, hi = r["auc_ci"]
        out.append(f"| {NAMES.get(name, name)} | {fmt(name, e[1])} ({fmt(name, e[0])} to {fmt(name, e[2])}) | "
                   f"{fmt(name, c[1])} ({fmt(name, c[0])} to {fmt(name, c[2])}) | {r['auc']:.2f} ({lo:.2f}, {hi:.2f}) |")
    return "\n".join(out)


def hazard(res: dict, names=None, X="0.5") -> str:
    h = res["hazard"]
    base = h["base"][X]
    names = names or [k for k in h if isinstance(h[k], dict) and h[k].get("kind") == "decile"]
    out = [f"| Feature | Lowest 10% | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Highest 10% | Top / base |",
           "|---|" + "---|" * 11]
    for name in names:
        r = h.get(name)
        if not r or r.get("kind") != "decile":
            continue
        vals = [row[X] for row in r["rows"]]
        cells = [pct(v) for v in vals] + [""] * (10 - len(vals))
        out.append(f"| {NAMES.get(name, name)} | " + " | ".join(cells) + f" | {max(vals) / base:.1f}x |")
    return "\n".join(out)


def decile_edges(res: dict, name: str) -> str:
    r = res["hazard"][name]
    return ", ".join(f"{fmt(name, row['lo'])}..{fmt(name, row['hi'])}" for row in r["rows"])


def categorical(res: dict, name: str, X="0.5") -> str:
    r = res["hazard"][name]
    return " | ".join(f"{int(row['bin'])}: {pct(row[X])}" for row in r["rows"])


def setups(res: dict) -> str:
    s = res["setups"]
    out = ["| Setup at the decision hour | Share of coin-hours | +30% within 24 h | +50% | +100% | "
           "Lift at +50% (95%) | Share of +50% pumps that had it |", "|---|---|---|---|---|---|---|"]
    a = s["all_eligible"]
    out.append(f"| Any eligible coin-hour ({a['coin_hours']:,}) | 100% | {pct(a['0.3']['rate'])} | "
               f"{pct(a['0.5']['rate'])} | {pct(a['1.0']['rate'], 3)} | 1.0x | 100% |")
    labels = {"quiet": "Quiet: 7-day volatility <= 75% of 30-day, 7-day move within ±10%",
              "quiet_lowvol": "Quiet + low volume (7-day volume <= 80% of 30-day)",
              "quiet_lowvol_negfund": "Quiet + low volume + negative funding (7-day mean)",
              "negfund": "Negative funding alone (7-day mean)"}
    for k, lab in labels.items():
        r = s[k]
        lo, hi = r["0.5"]["lift_ci"]
        out.append(f"| {lab} | {pct(r['share_of_coin_hours'], 1)} | {pct(r['0.3']['rate'])} | {pct(r['0.5']['rate'])} | "
                   f"{pct(r['1.0']['rate'], 3)} | {r['0.5']['lift']:.2f}x ({lo:.2f}, {hi:.2f}) | "
                   f"{pct(r['0.5']['recall'], 0)} |")
    return "\n".join(out)


def counts(res: dict) -> str:
    c = res["counts"]
    years = sorted(c["eligible_coin_days"])
    out = ["| Year | Coins eligible a day (median) | +30% pumps | +50% | +100% | +50% per 1,000 coin-days |",
           "|---|---|---|---|---|---|"]
    for y in years:
        out.append(f"| {y} | {c['eligible_coins_per_day_median'][y]:.0f} | {c['0.3']['per_year'][y]} | "
                   f"{c['0.5']['per_year'][y]} | {c['1.0']['per_year'][y]} | {c['0.5']['per_1000_coin_days'][y]:.1f} |")
    out.append(f"| All | | {c['0.3']['studied']} | {c['0.5']['studied']} | {c['1.0']['studied']} | |")
    return "\n".join(out)


def after(res: dict) -> str:
    out = ["| From the close that first showed +X | +30% | +50% | +100% |", "|---|---|---|---|"]
    a = {k: res["after"][k] for k in ("0.3", "0.5", "1.0")}
    out.append("| Events | " + " | ".join(str(a[k]["events"]) for k in a) + " |")
    out.append("| Highest close in the next 24 h, median (90th pct) | " + " | ".join(
        f"{pct(a[k]['continuation_q'][1], 0)} ({pct(a[k]['continuation_q'][3], 0)})" for k in a) + " |")
    for h in ("1", "24", "72", "168"):
        out.append(f"| Return after {h} h, median (share down) | " + " | ".join(
            f"{pct(a[k]['ret_after_q'][h][1], 0)} ({pct(a[k]['share_down_after'][h], 0)})" for k in a) + " |")
    for h in ("24", "72", "168", "720"):
        out.append(f"| Gave back half the 24 h gain within {int(h) // 24} d | " + " | ".join(
            pct(a[k]["half_giveback_within"][h], 0) for k in a) + " |")
    for h in ("72", "720"):
        out.append(f"| Back to the pre-pump price within {int(h) // 24} d | " + " | ".join(
            pct(a[k]["full_roundtrip_within"][h], 0) for k in a) + " |")
    return "\n".join(out)


def chase(res: dict) -> str:
    out = ["| First close at +D over 24 h (pump or not) | Cases | Went on to +50% within 24 h | Further +20% within 24 h | "
           "24 h hold from the next open, before costs: mean (median) | Share up |", "|---|---|---|---|---|---|"]
    for D, r in res["chase"].items():
        out.append(f"| +{float(D) * 100:.0f}% | {r['events']:,} | {pct(r['share_reached_X'], 1)} | "
                   f"{pct(r['share_further_20pct'], 1)} | {pct(r['hold24_gross_mean'], 1)} "
                   f"({pct(r['hold24_gross_q'][1], 1)}) | {pct(r['hold24_share_up'], 0)} |")
    return "\n".join(out)


def signatures(res: dict) -> str:
    s = res["signatures"]
    lab = {"one_candle": "One candle: the biggest 1h bar made at least half of the 24 h move",
           "market_wide": "Market-wide: BTC +5% over the same 24 h, or 5+ other coins pumped within a day",
           "rebound": "Rebound: the coin had fallen at least 20% in the week before",
           "squeeze_possible": "Squeeze possible: funding was negative (shorts paying) at the start",
           "volume_led": "Volume-led: volume in the 24 h before was at least 2x the 7-day mean",
           "young": "Young: listed 30 days or less before",
           "round_trip_72h": "Round trip: back to the pre-pump price within 72 h"}
    out = ["| Signature (+50% pumps, train) | Share | Of those, back to pre-pump price within 72 h (others) |",
           "|---|---|---|"]
    for k, v in lab.items():
        rt = s["round_trip_by"].get(k)
        extra = f"{pct(rt['yes'], 0)} ({pct(rt['no'], 0)})" if rt else ""
        out.append(f"| {v} | {pct(s['share'][k], 0)} | {extra} |")
    none = [c["n"] for c in s["combos"] if not (c["one_candle"] or c["squeeze_possible"] or c["volume_led"])]
    out.append(f"| None of one candle, squeeze possible, volume-led | {pct(none[0] / s['events'], 0)} | |")
    return "\n".join(out)


def main() -> int:
    res = json.loads((ROOT / "pumps" / "anatomy.json").read_text(encoding="utf-8"))
    print(counts(res), "\n")
    print(before(res), "\n")
    print(hazard(res), "\n")
    for k in ("hour", "weekday", "f_int"):
        print(k, categorical(res, k))
    print()
    print(setups(res), "\n")
    print(after(res), "\n")
    print(chase(res), "\n")
    print(signatures(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
