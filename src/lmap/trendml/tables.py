"""Markdown tables for trendml/report.md from the result files: `python -I -X utf8 -m lmap.trendml.tables`.
Prints the train and validation tables, and the test tables once trendml/results_test.json exists."""
from __future__ import annotations

import json
import sys

from ..config import ROOT

R = {k: ROOT / "trendml" / f"results_{k}.json" for k in ("train", "validation", "test")}
NAMES = ["TREND_LS", "TREND_LF", "ML_LS", "ML_LF"]


def _f(x, nd=1, pct=False):
    if x is None:
        return "–"
    return f"{x:.0%}" if pct else f"{x:,.{nd}f}"


def _ci(c):
    return f"({_f(c[0])}, {_f(c[1])})" if c and c[0] is not None else ""


def book_row(name: str, x: dict, extra: str = "") -> str:
    if not x.get("weeks"):
        return f"| {name} | 0 | | | | | | | | | |{extra}"
    return (f"| {name} | {x['weeks']} | {_f(x['mean_net_bp'])} {_ci(x['ci_net_bp'])} | {_f(x['ann_net_pct'])} | "
            f"{_f(x['sharpe_ann'], 2)} | {_f(x.get('mean_gross_bp'))} | {_f(x.get('mean_fund_bp'))} | {_f(x.get('mean_cost_bp'))} | "
            f"{_f(x.get('mean_rule_minus_time_twin_bp'))} {_ci(x.get('ci_rule_minus_time_twin_bp'))} | "
            f"{x['max_drawdown_usdt']:,.0f} ({_f(x['max_drawdown_frac'], pct=True)}) | {_f(x.get('mde80_net_bp'))} |{extra}")


HEAD = ("| Book | Weeks | Net bp/week (98.75% interval) | % a year | Sharpe | Gross bp | Funding bp | Costs bp | "
        "Rule − time twin bp (interval) | Max drawdown USDT (% of 10k) | MDE80 bp |")
SEP = "|---|---|---|---|---|---|---|---|---|---|---|"


def books(res: dict, order=None) -> str:
    out = [HEAD, SEP]
    for k in (order or res):
        if k in res:
            out.append(book_row(k, res[k]))
    return "\n".join(out)


def ml_grid(tr: dict, va: dict) -> str:
    out = ["| Setting | Train walk-forward corr (2022-23) | ML_LS train bp/week | ML_LF train bp/week | 2024 corr | "
           "ML_LS 2024 bp/week | ML_LF 2024 bp/week | Chosen |", "|---|---|---|---|---|---|---|---|"]
    for k, x in va["ml"].items():
        t = tr["ml"][k]
        out.append(f"| {k} | {_f(t['correlation']['corr'], 4)} | {_f(t['books']['ML_LS']['mean_net_bp'])} | "
                   f"{_f(t['books']['ML_LF']['mean_net_bp'])} | {_f(x['correlation']['corr'], 4)} | "
                   f"{_f(x['books']['ML_LS']['mean_net_bp'])} | {_f(x['books']['ML_LF']['mean_net_bp'])} | "
                   f"{'yes' if k == va['chosen'] else ''} |")
    return "\n".join(out)


def per_year(res: dict, order=None) -> str:
    years = sorted({y for x in res.values() if x.get("per_year") for y in x["per_year"]})
    out = ["| Book | " + " | ".join(f"{y} USDT (bp/week, weeks)" for y in years) + " | Worst month USDT | Months positive |",
           "|---|" + "---|" * len(years) + "---|---|"]
    for k in (order or res):
        x = res.get(k, {})
        if not x.get("per_year"):
            continue
        cells = [f"{_f(x['per_year'][y]['net_usdt'], 0)} ({_f(x['per_year'][y]['mean_net_bp'])}, {x['per_year'][y]['weeks']})"
                 if y in x["per_year"] else "–" for y in years]
        out.append(f"| {k} | " + " | ".join(cells) + f" | {x['worst_month'][0]}: {_f(x['worst_month'][1], 0)} | {x['months_positive']} |")
    return "\n".join(out)


def exposure(res: dict, order=None) -> str:
    out = ["| Book | Gross exposure % | Long % | Short % | Turnover % a week | Win rate (weeks) | Universe (min / median / max) | "
           "Gap exits | Skipped entries | Funding-missing position-weeks | Symbols traded |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k in (order or res):
        x = res.get(k, {})
        if not x.get("weeks") or "universe_per_week" not in x:
            continue
        u = x["universe_per_week"]
        out.append(f"| {k} | {_f(x['mean_gross_exposure_pct'])} | {_f(x['mean_long_exposure_pct'])} | "
                   f"{_f(x['mean_short_exposure_pct'])} | {_f(x['mean_turnover_pct'])} | {_f(x['win_rate_weeks'], pct=True)} | "
                   f"{u['min']} / {u['median']:.0f} / {u['max']} | {x['gap_exits']} | {x['skipped_entries']} | "
                   f"{x['funding_missing_position_weeks']} | {x['symbols_traded']} |")
    return "\n".join(out)


def sensitivity(rep: dict) -> str:
    out = ["| Book | Costs x0 (gross) | Costs x2 | No funding | " + " | ".join(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]) + " |",
           "|---|---|---|---|" + "---|" * 7]
    for k, c in rep["costs"].items():
        wd = rep["weekday"].get(k, {})
        cells = [_f(wd[d].get("mean_net_bp")) if wd.get(d, {}).get("weeks") else "–" for d in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]]
        out.append(f"| {k} | {_f(c['x0_gross'])} | {_f(c['x2'])} | {_f(c['no_funding'])} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def variants_lite(rep: dict) -> str:
    out = ["| Book | Weeks | Net bp/week (interval) | % a year | Sharpe | Max drawdown (% of 10k) |", "|---|---|---|---|---|---|"]
    rows = {**rep.get("lookback", {}), **rep.get("top_n", {})}
    bh = rep.get("buy_and_hold")
    if bh:
        rows["BUY_AND_HOLD"] = bh
    for k, x in rows.items():
        if not x.get("weeks"):
            continue
        out.append(f"| {k} | {x['weeks']} | {_f(x['mean_net_bp'])} {_ci(x['ci_net_bp'])} | {_f(x['ann_net_pct'])} | "
                   f"{_f(x['sharpe_ann'], 2)} | {_f(x['max_drawdown_frac'], pct=True)} |")
    return "\n".join(out)


def checks(te: dict) -> str:
    keys = list(dict.fromkeys(k for v in te["verdicts"].values() for k in v["checks"]))
    out = ["| Variant | " + " | ".join(k.split("_")[0] for k in keys) + " | Drawdown < 20% (not scored) | Verdict |",
           "|---|" + "---|" * len(keys) + "---|---|"]
    for name, v in te["verdicts"].items():
        cells = ["yes" if v["checks"].get(k) else ("no" if k in v["checks"] else "–") for k in keys]
        dd = v.get("reported", {}).get("drawdown_below_20pct_not_scored")
        out.append(f"| {name} | " + " | ".join(cells) + f" | {'yes' if dd else 'no'} | **{v['verdict']}** |")
    return "\n".join(out)


def main() -> int:
    tr = json.loads(R["train"].read_text(encoding="utf-8")) if R["train"].exists() else None
    va = json.loads(R["validation"].read_text(encoding="utf-8")) if R["validation"].exists() else None
    te = json.loads(R["test"].read_text(encoding="utf-8")) if R["test"].exists() else None
    if tr:
        print("## Train baseline (2021-02 .. 2023-12)\n" + books(tr["baseline"]))
        print("\n## Train, ML window (2022-01 .. 2023-12): baseline\n" + books(tr["baseline_ml_window"]))
        print("\n## Train per year\n" + per_year(tr["baseline"]))
        print("\n## Train exposure\n" + exposure(tr["baseline"]))
        print("\n## Train sensitivities (reported)\n" + sensitivity(tr["reported"]) + "\n\n" + variants_lite(tr["reported"]))
    if tr and va:
        ch = va["chosen"]
        print(f"\n## ML grid (chosen on 2024: {ch})\n" + ml_grid(tr, va))
        print("\n## Validation 2024\n" + books({**va["baseline"], **va["ml"][ch]["books"]}, NAMES))
        print("\n## Validation gate\n" + json.dumps(va["gate"], indent=1))
        print("\n## Validation sensitivities (reported)\n" + sensitivity(va["reported"]) + "\n\n" + variants_lite(va["reported"]))
        print("\n## Chosen fit importances (2024 model)\n" + json.dumps(va["ml"][ch]["fits"][0]["importances"], indent=1))
    if te:
        print("\n## Test verdicts\n" + checks(te))
        print("\n## Test books\n" + books(te["test"], NAMES))
        print("\n## Test per year\n" + per_year(te["test"], NAMES))
        print("\n## Test exposure\n" + exposure(te["test"], NAMES))
        print("\n## Test sensitivities (reported)\n" + sensitivity(te["reported"]) + "\n\n" + variants_lite(te["reported"]))
        print("\n## Baseline over the whole span (reported)\n" + books(te["baseline_whole_span"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
