"""Markdown tables for movers/report.md from movers/results_test.json (and results_train.json)."""
from __future__ import annotations

import json
import sys

from ..config import ROOT


def _f(x, nd=1, pct=False):
    if x is None:
        return "–"
    return f"{x:.0%}" if pct else f"{x:.{nd}f}"


def verdicts(res: dict) -> str:
    out = ["| Variant | Verdict | Test trades | Net bp/trade (99.375% interval) | Gross bp | Funding bp | Fees + slippage bp | "
           "Twin bp | Variant − twin bp (interval) | Win rate / break-even | Max drawdown USDT (% of capital) | Train net bp |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, x in res["test"].items():
        v, tr = res["verdicts"][name]["verdict"], res["train"][name]
        if not x.get("trades"):
            out.append(f"| {name} | {v} | 0 | | | | | | | | | |")
            continue
        ci, cd = x["ci_net_bp"], x["ci_rule_minus_twin_bp"]
        out.append(f"| {name} | **{v}** | {x['trades']} | {_f(x['mean_net_bp'])} ({_f(ci[0])}, {_f(ci[1])}) | "
                   f"{_f(x['mean_gross_bp'])} | {_f(x['mean_fund_bp'])} | {_f(x['mean_fee_bp'] + x['mean_slip_bp'])} | "
                   f"{_f(x['mean_twin_bp'])} | {_f(x['mean_rule_minus_twin_bp'])} ({_f(cd[0])}, {_f(cd[1])}) | "
                   f"{_f(x['win_rate'], pct=True)} / {_f(x['break_even_win_rate'], pct=True)} | "
                   f"{x['max_drawdown_usdt']:,.0f} ({_f(x['max_drawdown_frac'], pct=True)}) | {_f(tr.get('mean_net_bp'))} |")
    return "\n".join(out)


NO_TRADES = "No variant had test trades."


def checks(res: dict) -> str:
    """Scored checks (numbered as in [movers.pass_bar]) and the reported-only ones, marked "not scored". A variant
    with no test trades has no checks and shows "–"."""
    keys = list(dict.fromkeys(k for v in res["verdicts"].values() for k in v["checks"]))
    rep = list(dict.fromkeys(k for v in res["verdicts"].values() for k in v.get("reported", {})))
    if not keys:
        return NO_TRADES
    cell = lambda d, k: "–" if k not in d else ("yes" if d[k] else "no")
    out = ["| Variant | " + " | ".join(k.split("_", 1)[0] for k in keys) + "".join(
               f" | {k.split('_', 1)[0]} (not scored)" for k in rep) + " | Verdict |",
           "|---" * (len(keys) + len(rep) + 2) + "|"]
    for name, v in res["verdicts"].items():
        out.append(f"| {name} | " + " | ".join(cell(v["checks"], k) for k in keys)
                   + "".join(f" | {cell(v.get('reported', {}), k)}" for k in rep) + f" | {v['verdict']} |")
    return "\n".join(out)


def per_year(res: dict) -> str:
    years = sorted({y for x in res["test"].values() for y in x.get("per_year", {})})
    out = ["| Variant | " + " | ".join(f"{y} USDT (bp/trade, trades)" for y in years) + " | Worst month | Months positive | MDE80 bp |",
           "|---" * (len(years) + 4) + "|"]
    for name, x in res["test"].items():
        cells = []
        for y in years:
            py = x.get("per_year", {}).get(y)
            cells.append(f"{py['net_usdt']:,.0f} ({py['mean_net_bp']:.1f}, {py['trades']})" if py else "–")
        wm = x.get("worst_month", ["–", 0])
        out.append(f"| {name} | " + " | ".join(cells) + f" | {wm[0]}: {wm[1]:,.0f} | {x.get('months_positive', '–')} | "
                   f"{_f(x.get('mde80_net_bp'))} |")
    return "\n".join(out)


def per_month(res: dict) -> str:
    names = list(res["test"])
    months = sorted({m for x in res["test"].values() for m in x.get("per_month", {})})
    out = ["Net USDT per calendar month (test period).", "",
           "| Month | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for m in months:
        out.append(f"| {m} | " + " | ".join(f"{res['test'][n]['per_month'][m]['net_usdt']:,.0f}"
                                            if m in res["test"][n].get("per_month", {}) else "–" for n in names) + " |")
    return "\n".join(out)


def breakdown(res: dict) -> str:
    out = ["| Variant | Gainers leg: n, net bp, gross bp, funding bp | Losers leg: n, net bp, gross bp, funding bp | "
           "Liquidity low / mid / high: net bp | Rolled share; net with rolls merged | Exits time / stop / gap | Funding missing |",
           "|---|---|---|---|---|---|---|"]
    for name, x in res["test"].items():
        if not x.get("trades"):
            continue
        lg = x["legs"]
        leg = lambda s: f"{s['trades']}, {s['mean_net_bp']:.1f}, {s['mean_gross_bp']:.1f}, {s['mean_fund_bp']:.1f}" if s.get("trades") else "0"
        liq = " / ".join(_f(x["by_liquidity_tercile"][k].get("mean_net_bp")) for k in ("low", "mid", "high"))
        ex = x["exit_share"]
        out.append(f"| {name} | {leg(lg['gainer'])} | {leg(lg['loser'])} | {liq} | "
                   f"{_f(x['rolls']['share'], pct=True)}; {_f(x['rolls']['mean_net_bp_rolls_merged'])} | "
                   f"{_f(ex['time'], pct=True)} / {_f(ex['stop'], pct=True)} / {_f(ex['gap'], pct=True)} | {x['funding_missing_trades']} |")
    return "\n".join(out)


def _first_traded(res: dict) -> dict | None:
    return next((x for x in res["test"].values() if x.get("trades")), None)


def by_move(res: dict) -> str:
    if (first := _first_traded(res)) is None:
        return NO_TRADES
    buckets = list(first["by_abs_r24"])
    out = ["| Variant | " + " | ".join(f"\\|r24\\| {b}: n, net bp" for b in buckets) + " |", "|---" * (len(buckets) + 1) + "|"]
    for name, x in res["test"].items():
        if x.get("trades"):
            out.append(f"| {name} | " + " | ".join(
                f"{s['trades']}, {s['mean_net_bp']:.1f}" if s.get("trades") else "0" for s in x["by_abs_r24"].values()) + " |")
    return "\n".join(out)


def sensitivity(res: dict) -> str:
    if (first := _first_traded(res)) is None:
        return NO_TRADES
    keys = list(first["sensitivity_mean_net_bp"])
    out = ["| Variant | Scored | " + " | ".join(keys) + " | Slippage bp/side median, p90, max |", "|---" * (len(keys) + 3) + "|"]
    for name, x in res["test"].items():
        if x.get("trades"):
            sl = x["slippage_bp_per_side"]
            out.append(f"| {name} | {_f(x['mean_net_bp'])} | " + " | ".join(_f(x["sensitivity_mean_net_bp"][k]) for k in keys)
                       + f" | {sl['median']:.1f}, {sl['p90']:.1f}, {sl['max']:.1f} |")
    return "\n".join(out)


def main() -> int:
    res = json.loads((ROOT / "movers" / "results_test.json").read_text(encoding="utf-8"))
    for title, fn in (("Verdicts", verdicts), ("Pass-bar checks", checks), ("Per year", per_year),
                      ("Legs, liquidity, rolls, exits", breakdown), ("By size of the 24 h move", by_move),
                      ("Cost sensitivity (test, net bp per trade)", sensitivity), ("Per month", per_month)):
        print(f"### {title}\n\n{fn(res)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
