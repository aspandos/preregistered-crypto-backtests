"""Markdown tables for pumps/report.md from pumps/results_train.json and results_seen.json
(`python -I -X utf8 -m lmap.pumps.report`)."""
from __future__ import annotations

import json
import sys

from ..config import ROOT

NICE = {"M50_K10_H24": "M50 top 10, 24 h hold (primary)", "M50_K10_TP": "M50 top 10, take profit +30% or 24 h",
        "M30_K10_H24": "M30 top 10, 24 h hold", "M30_K10_TP": "M30 top 10, take profit +30% or 24 h",
        "RV_K10_H24": "Volatility screen top 10, 24 h (contrast)", "RV_K10_TP": "Volatility screen top 10, TP (contrast)"}


def f(x, nd=1, sign=True):
    if x is None:
        return "n/a"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def pct(x, nd=2):
    return "n/a" if x is None else f"{x * 100:.{nd}f}%"


def precision(res: dict) -> str:
    pr = res["precision"]
    out = ["| Picks a day | Scorer | +30% within 24 h: hit rate (base) | +50%: hit rate (base) | Lift at +50% (95%) | "
           "+100%: hit rate (base) |", "|---|---|---|---|---|---|"]
    for K in (10, 20, 50):
        for m in ("M50", "M30", "RV"):
            a, b, c = pr[f"{m}/K{K}/0.3"], pr[f"{m}/K{K}/0.5"], pr[f"{m}/K{K}/1.0"]
            lo, hi = b["lift_ci"]
            name = {"M50": "M50 model", "M30": "M30 model", "RV": "24 h volatility alone"}[m]
            out.append(f"| {K} | {name} | {pct(a['rate'])} ({pct(a['base'])}) | {pct(b['rate'])} ({pct(b['base'])}) | "
                       f"{b['lift']:.1f}× ({lo:.1f}, {hi:.1f}) | {pct(c['rate'], 3)} ({pct(c['base'], 3)}) |")
    return "\n".join(out)


def books(res: dict, names=None, interval="98.75%") -> str:
    names = names or list(NICE)
    out = [f"| Version | Trades | Gross | Fees | Slippage | Funding | Net ({interval}) | Random-coin twin | "
           f"Net − twin ({interval}) | Win / break-even | MDE80 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for v in names:
        r = res["versions"].get(v)
        if not r or not r["basic"].get("trades"):
            continue
        b, n, d = r["basic"], r["net"], r["net_minus_twin_coin"]
        out.append(f"| {NICE.get(v, v)} | {b['trades']:,} | {f(b['gross_bp'])} | {f(-b['fee_bp'])} | "
                   f"{f(-b['slip_bp'])} | {f(b['fund_bp'])} | **{f(n['mean_bp'])}** ({f(n['lo_bp'])}, {f(n['hi_bp'])}) | "
                   f"{f(b['twin_coin_bp'])} | {f(d['mean_bp'])} ({f(d['lo_bp'])}, {f(d['hi_bp'])}) | "
                   f"{b['win_rate'] * 100:.0f}% / {b['breakeven_win_rate'] * 100:.0f}% | {f(n['mde80_bp'], 0, False)} |")
    return "\n".join(out)


def years(res: dict, names=None) -> str:
    names = names or [v for v, r in res["versions"].items() if r.get("counted")]
    ys = sorted({y for v in names for y in res["versions"][v]["per_year"]})
    out = ["| Version | " + " | ".join(f"{y}: net (net − twin)" for y in ys) + " | Slippage × 2 | Max drawdown |",
           "|---|" + "---|" * (len(ys) + 2)]
    for v in names:
        r = res["versions"][v]
        cells = [f"{f(r['per_year'][y]['net_bp'])} ({f(r['per_year'][y]['net_minus_twin_coin_bp'])})" for y in ys]
        dd = r.get("max_drawdown_usdt")
        ddc = f"{dd:,.0f} USDT ({r['max_drawdown_pct_capital'] * 100:.0f}%)" if dd is not None else "n/a"
        out.append(f"| {NICE.get(v, v)} | " + " | ".join(cells) + f" | {f(r.get('slip_x2_net_bp'))} | {ddc} |")
    return "\n".join(out)


def gates(res: dict) -> str:
    out = ["| Version | G1 precision above base | G2 net > 0 each year | G3 net − random coins > 0 | G4 30+ trades a year | "
           "Gate |", "|---|---|---|---|---|---|"]
    for v, r in res["versions"].items():
        g = r.get("gate")
        if not g:
            continue
        yn = lambda x: "yes" if x else "no"  # noqa: E731
        out.append(f"| {NICE.get(v, v)} | {yn(g['G1_precision_lift'])} | {yn(g['G2_net_each_year'])} | "
                   f"{yn(g['G3_net_minus_coin_twin'])} | {yn(g['G4_trades'])} | **{'passed' if g['passed'] else 'missed'}** |")
    return "\n".join(out)


def others(res: dict) -> str:
    out = ["| Reported, not counted | Trades | Gross | Net | Net − twin |", "|---|---|---|---|---|"]
    for v, r in res["versions"].items():
        if r.get("counted") or not r["basic"].get("trades"):
            continue
        b = r["basic"]
        out.append(f"| {NICE.get(v, v)} | {b['trades']:,} | {f(b['gross_bp'])} | {f(b['net_bp'])} | "
                   f"{f(r['net_minus_twin_coin']['mean_bp'])} |")
    c = res.get("chase20")
    if c and c["basic"].get("trades"):
        b = c["basic"]
        out.append(f"| CHASE20: buy the first +20% close, hold 24 h | {b['trades']:,} | {f(b['gross_bp'])} | "
                   f"{f(b['net_bp'])} ({f(c['net']['lo_bp'])}, {f(c['net']['hi_bp'])}) | direction twin "
                   f"{f(c['net_minus_twin_dir']['mean_bp'])} |")
    return "\n".join(out)


def main() -> int:
    for name in ("results_train.json", "results_seen.json"):
        path = ROOT / "pumps" / name
        if not path.exists():
            continue
        res = json.loads(path.read_text(encoding="utf-8"))
        print(f"## {name}\n")
        print(precision(res), "\n")
        print(books(res), "\n")
        print(years(res), "\n")
        print(gates(res), "\n")
        print(others(res), "\n")
        print("hit timing", json.dumps(res["hit_timing"]))
        for m, fits in res["fits"].items():
            for fi in fits:
                imp = sorted(fi["importances"].items(), key=lambda kv: -kv[1])[:6]
                print(m, fi["year"], fi["rows"], fi["positives"], ", ".join(f"{k} {v:.2f}" for k, v in imp))
        for v, r in res["versions"].items():
            if r.get("counted"):
                print(v, json.dumps(r["basic"]["exit_reasons"]), json.dumps(r.get("concentration", {}))[:400])
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
