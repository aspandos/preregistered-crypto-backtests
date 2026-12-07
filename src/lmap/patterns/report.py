"""`python -I -X utf8 -m lmap.patterns.report`: number tables for patterns/report.md from the results JSON files.

Writes patterns/tables.md. The prose in patterns/report.md is written by hand around these tables.
"""
from __future__ import annotations

import json
import sys

from ..config import ROOT

DIR = ROOT / "patterns"
NAMES = {"HS": "Head-and-shoulders", "DT": "Double top/bottom", "TRI": "Triangle breakout", "RECT": "Rectangle breakout"}


def _f(v, nd=0, sign=False):
    if v is None:
        return "n/a"
    s = f"{v:+,.{nd}f}" if sign else f"{v:,.{nd}f}"
    return s.replace("-", "−")


def _ci(c, nd=0):
    return "n/a" if not c or c[0] is None else f"({_f(c[0], nd, True)}, {_f(c[1], nd, True)})"


def _name(k: str) -> str:
    fam, tf = k.split("_")
    return f"{NAMES[fam]} {tf}"


def headline(test: dict, verdicts: dict) -> str:
    rows = ["| Test | Verdict | Trades | Net per trade, bp (99.375% interval) | Gross, bp | Rule − timing twin, bp (interval) | Rule − direction twin, bp (interval) |",
            "|---|---|---|---|---|---|---|"]
    for k, x in test.items():
        rows.append(f"| {_name(k)} | **{verdicts[k]['verdict']}** | {x['trades']} | {_f(x['mean_net_bp'], 1, True)} {_ci(x['ci_net_bp'])} | "
                    f"{_f(x['mean_gross_bp'], 1, True)} | {_f(x['mean_rule_minus_twin_time_bp'], 1, True)} {_ci(x['ci_rule_minus_twin_time_bp'])} | "
                    f"{_f(x['mean_rule_minus_twin_dir_bp'], 1, True)} {_ci(x['ci_rule_minus_twin_dir_bp'])} |")
    return "\n".join(rows)


def detail(res: dict, years: list[str]) -> str:
    # "detections" in the JSON counts the whole series loaded; the in-period count is the LMW one-bar n
    # (detections whose next bar is inside the period).
    head = ("| Test | Trades (detections in period; skipped: open / edge) | Types | Gross / cost / funding, bp | Twins: direction; timing long / short, bp | "
            "SD, bp | Hit rate | Long share | Total net, USDT | " + " | ".join(f"{y}, USDT" for y in years) +
            " | Worst month, USDT | Max drawdown, USDT | MDE, bp |")
    rows = [head, "|" + "---|" * (12 + len(years))]
    for k, x in res.items():
        types = ", ".join(f"{t} {n}" for t, n in sorted(x.get("types", {}).items())) or "none"
        wm = x.get("worst_month")
        py = x.get("per_year_usdt") or {}
        tt = x["twin_time_bp"]
        rows.append(
            f"| {_name(k)} | {x['trades']} ({x['lmw_one_bar']['n']}; {x['skipped_position_open']} / {x['skipped_exit_after_period']}) | {types} | "
            f"{_f(x['mean_gross_bp'], 1, True)} / {_f(x['mean_cost_bp'], 1)} / {_f(x['mean_funding_bp'], 1, True)} | "
            f"{_f(x['mean_twin_dir_bp'], 1, True)}; {_f(tt['long'], 1, True)} / {_f(tt['short'], 1, True)} | {_f(x['sd_net_bp'])} | "
            f"{'n/a' if x['hit_rate'] is None else format(x['hit_rate'], '.0%')} | "
            f"{'n/a' if x['long_share'] is None else format(x['long_share'], '.0%')} | {_f(x['total_net_usdt'], 0, True)} | "
            + " | ".join(_f(py.get(y), 0, True) if y in py else "no trade" for y in years) +
            f" | {'n/a' if not wm else f'{wm[0]}: {_f(wm[1], 0, True)}'} | {_f(x['max_drawdown_usdt'])} ({x['max_drawdown_frac']:.1%}) | "
            f"{_f(x['min_detectable_net_bp'])} |")
    return "\n".join(rows)


def checks(verdicts: dict) -> str:
    keys = list(next(iter(verdicts.values()))["checks"])
    rows = ["| Check | " + " | ".join(_name(k) for k in verdicts) + " |", "|---|" + "---|" * len(verdicts)]
    for c in keys:
        rows.append(f"| {c.replace('_', ' ')} | " + " | ".join("yes" if v["checks"][c] else "no" for v in verdicts.values()) + " |")
    rows.append("| **Verdict** | " + " | ".join(f"**{v['verdict']}**" for v in verdicts.values()) + " |")
    return "\n".join(rows)


def short(res: dict) -> str:
    rows = ["| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | LMW one-bar return after detection, bp (n) |",
            "|---|---|---|---|---|---|"]
    for k, x in res.items():
        l1 = x["lmw_one_bar"]
        rows.append(f"| {_name(k)} | {x['trades']} | {_f(x['mean_net_bp'], 1, True)} {_ci(x['ci_net_bp'])} | "
                    f"{_f(x['mean_rule_minus_twin_time_bp'], 1, True)} {_ci(x['ci_rule_minus_twin_time_bp'])} | {_f(x['mean_gross_bp'], 1, True)} | "
                    f"{_f(l1['mean_bp'], 1, True)} ({l1['n']}) |")
    return "\n".join(rows)


def sensitivity(res: dict) -> str:
    rows = ["| Test | As scored | 0 bp slippage | 2 bp slippage | 0.04% fee | No fee or slippage (funding still paid) |", "|---|---|---|---|---|---|"]
    for k, x in res.items():
        s = x["sensitivity_mean_net_bp"]
        g = None if x["mean_gross_bp"] is None else x["mean_gross_bp"] - x["mean_funding_bp"]
        rows.append(f"| {_name(k)} | {_f(x['mean_net_bp'], 1, True)} | {_f(s['slip_0bp'], 1, True)} | {_f(s['slip_2bp'], 1, True)} | "
                    f"{_f(s['fee_0.04%'], 1, True)} | {_f(g, 1, True)} |")
    return "\n".join(rows)


def main() -> int:
    out = []
    tr = json.loads((DIR / "results_train.json").read_text(encoding="utf-8"))
    tp = DIR / "results_test.json"
    if tp.exists():
        te = json.loads(tp.read_text(encoding="utf-8"))
        out += ["## Verdicts", headline(te["test"], te["verdicts"]), "",
                "## Test period detail", detail(te["test"], ["2025", "2026"]), "",
                "## Pass-bar checks", checks(te["verdicts"]), "",
                "## Train part of the test run", short(te["train"]), "",
                "## Cost sensitivity, test (mean net per trade, bp)", sensitivity(te["test"]), ""]
    out += ["## Train-only run (code checks)", detail(tr["tests"], ["2020", "2021", "2022", "2023", "2024"]), "",
            "## Train-only run, short", short(tr["tests"]), "",
            "## Shuffled-train check (5m returns permuted, seed 0)", short(tr["shuffled_train"]), ""]
    for rp in sorted(DIR.glob("replication_*.json")):        # [patterns.replication]: context, not in the 8-way split
        r = json.loads(rp.read_text(encoding="utf-8"))
        sym = r["symbol"]
        out += [f"## Replication {sym}: verdicts (scored {r['utc']} at {r['git_head']})", headline(r["test"], r["verdicts"]), "",
                f"## Replication {sym}: test detail", detail(r["test"], ["2025", "2026"]), "",
                f"## Replication {sym}: pass-bar checks", checks(r["verdicts"]), "",
                f"## Replication {sym}: train part", short(r["train"]), ""]
    (DIR / "tables.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
