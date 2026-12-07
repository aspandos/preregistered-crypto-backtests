"""Tables for fundchg/report.md from the committed result files (numbers are never typed by hand).

`python -I -X utf8 -m lmap.fundchg.report` prints the markdown tables; the prose around them is in report.md.
"""
from __future__ import annotations

import json

from . import RESULTS

NAMES = {"S_flip": "S_flip (primary): small coins, flip exit", "S_24h": "S_24h: small coins, 24 h",
         "T50_flip": "T50_flip: top 50, flip exit", "BTC_flip": "BTC_flip", "ETH_flip": "ETH_flip (replication)",
         "SOL_flip": "SOL_flip (replication)"}


def f(x, d=1, sign=True) -> str:
    if x is None:
        return "–"
    return f"{x:+.{d}f}" if sign else f"{x:.{d}f}"


def ci(b: dict | None) -> str:
    if not b or b.get("lo_bp") is None:
        return "–"
    return f"{f(b['mean_bp'])} ({f(b['lo_bp'])}, {f(b['hi_bp'])})"


def load(name: str) -> dict | None:
    p = RESULTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def main_table(res: dict) -> str:
    out = ["| Version | Trades | Coins | Net a trade, bp (98.75% interval) | Before costs | Fees | Slippage | Funding | "
           "Net − coin flip (interval) | Net − random time (interval) | MDE80 | Win rate (break-even) | Max drawdown |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for group in ("versions", "replications"):
        for n, r in res[group].items():
            if not r.get("trades"):
                out.append(f"| {NAMES[n]} | 0 | | | | | | | | | | | |")
                continue
            out.append(f"| {NAMES[n]} | {r['trades']:,} | {r['coins']} | {ci(r['net'])} | {f(r['mean_gross_bp'])} | "
                       f"{f(-r['mean_fee_bp'])} | {f(-r['mean_slip_bp'])} | {f(r['mean_fund_bp'])} | "
                       f"{ci(r['minus_twin_dir'])} | {ci(r['minus_twin_time'])} | {f(r['net']['mde80_bp'], sign=False)} | "
                       f"{r['win_rate'] * 100:.1f}% ({r['break_even_win_rate'] * 100:.1f}%) | "
                       f"{r['max_drawdown_frac'] * 100:.0f}% of {r['capital_usdt']:,.0f} |")
    return "\n".join(out)


def counts_table(res: dict) -> str:
    out = ["| Version | Signals in its coins | Skipped: coin already held | Skipped: no free slot | Trades | Median hold | "
           "Exit: flip / max hold / gap |", "|---|---|---|---|---|---|---|"]
    for group in ("versions", "replications"):
        for n, r in res[group].items():
            if not r.get("trades"):
                continue
            e = r["exit_share"]
            out.append(f"| {n} | {r['signals_in_universe']:,} | {r['skipped_same_coin']:,} | {r['skipped_slots']:,} | "
                       f"{r['trades']:,} | {r['hold_h']['median']:.0f} h | {e['flip'] * 100:.0f}% / "
                       f"{e['max_hold'] * 100:.0f}% / {e['gap'] * 100:.1f}% |")
    return "\n".join(out)


def years_table(res: dict) -> str:
    yrs = sorted({y for r in res["versions"].values() for y in r.get("per_year", {})})
    out = ["| Version | " + " | ".join(yrs) + " |", "|---|" + "---|" * len(yrs)]
    for n, r in list(res["versions"].items()) + list(res["replications"].items()):
        py = r.get("per_year", {})
        out.append(f"| {n} | " + " | ".join(f"{f(py[y]['mean_net_bp'])} ({py[y]['trades']:,})" if y in py else "–"
                                            for y in yrs) + " |")
    return "\n".join(out)


def split_table(res: dict, key: str, labels: list[str]) -> str:
    out = ["| Version | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels)]
    for n in ("S_flip", "S_24h", "T50_flip"):
        r = res["versions"][n].get(key, {})
        cells = []
        for lab in labels:
            b = r.get(lab)
            cells.append(f"{f(b['mean_net_bp'])} / {f(b['mean_gross_bp'])} ({b['trades']:,})" if b and b.get("trades") else "–")
        out.append(f"| {n} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def sens_table(res: dict) -> str:
    keys = []
    for r in res["versions"].values():
        for k in r.get("sensitivity", {}):
            if k not in keys and not k.startswith("bootstrap"):
                keys.append(k)
    out = ["| Version | Registered | " + " | ".join(keys) + " |", "|---|---|" + "---|" * len(keys)]
    for n, r in res["versions"].items():
        s = r.get("sensitivity", {})
        cells = []
        for k in keys:
            v = s.get(k)
            cells.append(f(v.get("mean_net_bp")) if isinstance(v, dict) else f(v))
        out.append(f"| {n} | {f(r.get('mean_net_bp'))} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def base_table(res: dict) -> str:
    b = res["base_rate"]
    s, a = b["signals"], b["all_settlements"]
    rows = [("high_+10%", "High at least +10% within 24 h"), ("high_+20%", "High at least +20%"),
            ("high_+50%", "High at least +50%"), ("low_-10%", "Low at least −10% within 24 h"),
            ("low_-20%", "Low at least −20%"), ("open_24h_above_entry", "Price higher 24 h later")]
    out = [f"| Small coins (S), {res['period'][0]} to {res['period'][1]} | After a sharp funding drop ({s['n']:,}) | "
           f"After any settlement ({a['n']:,}) |", "|---|---|---|"]
    for k, lab in rows:
        out.append(f"| {lab} | {s[k] * 100:.1f}% | {a[k] * 100:.1f}% |")
    out.append(f"| Median 24 h change | {s['median_open_24h_return'] * 100:+.2f}% | {a['median_open_24h_return'] * 100:+.2f}% |")
    out.append(f"| Settlements followed by a +20% high that were signals | | "
               f"{a['recall_jumps20_that_were_signals'] * 100:.1f}% of {a['jumps20']:,} |")
    return "\n".join(out)


def main() -> None:
    for step in ("train", "test"):
        res = load(f"results_{step}.json")
        if res is None:
            continue
        print(f"## {step}: main\n\n{main_table(res)}\n")
        print(f"## {step}: counts\n\n{counts_table(res)}\n")
        print(f"## {step}: years\n\n{years_table(res)}\n")
        print(f"## {step}: by V7 tercile (net / gross, trades)\n\n{split_table(res, 'by_v7_tercile', ['low', 'mid', 'high'])}\n")
        print(f"## {step}: by funding interval\n\n{split_table(res, 'by_funding_interval_h', ['1', '4', '8'])}\n")
        print(f"## {step}: by drop size\n\n{split_table(res, 'by_drop_size', ['largest', 'middle', 'smallest'])}\n")
        print(f"## {step}: sensitivity (mean net bp)\n\n{sens_table(res)}\n")
        print(f"## {step}: base rate\n\n{base_table(res)}\n")
        if "verdicts" in res:
            print(f"## {step}: verdicts\n\n" + json.dumps(res["verdicts"], indent=1) + "\n")


if __name__ == "__main__":
    main()
