"""slowtrend/tables.md and slowtrend/charts/*.png from the committed result files (no new numbers are computed).
Derived charts and statistics: CC BY-NC-SA 4.0, credit Binance Vision."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import ROOT

DIR = ROOT / "slowtrend"
NAMES = ("V1", "V2", "V3", "V4")
WEEKS_A_YEAR = 365.25 / 7
BLUE, ORANGE, INK, MUTED, GRID, SURFACE = "#2a78d6", "#eb6834", "#1f1f1e", "#6b6a64", "#e4e3dd", "#fcfcfb"


def pct(x, nd=1, sign=False):
    if x is None:
        return "–"
    s = f"{100 * x:+.{nd}f}%" if sign else f"{100 * x:.{nd}f}%"
    return "0%" if s.lstrip("+-") == f"{0:.{nd}f}%" and nd == 0 else s


def num(x, nd=2):
    return "–" if x is None else f"{x:.{nd}f}"


def load(step: str) -> dict | None:
    p = DIR / f"results_{step}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def headline(r: dict, step: str) -> str:
    h = r["benchmarks"]["HOLD"]
    rows = ["| Book | Return a year (CAGR) | 98.75% interval | Max drawdown | Return per drawdown | Verdict |",
            "|---|---|---|---|---|---|"]
    for v in NAMES:
        x = r["variants"][v]
        s, b = x["stats"], x["check1_boot_weekly_log"]
        verdict = x["verdict"]["verdict"] if step == "train" else "seen, not evidence"
        rows.append(f"| {v} | {pct(s['cagr'], sign=True)} | {pct(b['cagr_lo'], sign=True)} .. {pct(b['cagr_hi'], sign=True)} "
                    f"| {pct(s['max_drawdown'])} | {num(s['calmar'])} | {verdict} |")
    rows.append(f"| HOLD 50/50 BTC/ETH | {pct(h['cagr'], sign=True)} | – | {pct(h['max_drawdown'])} | {num(h['calmar'])} | benchmark |")
    for k, lab in (("HOLD_BTC", "Hold BTC only"), ("HOLD_ETH", "Hold ETH only")):
        b = r["benchmarks"][k]
        rows.append(f"| {lab} | {pct(b['cagr'], sign=True)} | – | {pct(b['max_drawdown'])} | {num(b['calmar'])} | reported |")
    rows.append("| Cash (USDT, 0%) | 0.0% | – | 0.0% | – | benchmark |")
    return "\n".join(rows)


def checks(r: dict, last: str = "Verdict") -> str:
    h = r["benchmarks"]["HOLD"]
    rows = ["| Variant | 1. beats cash (CAGR interval low end) | 2. max DD ≤ half of HOLD's "
            f"({pct(0.5 * h['max_drawdown'], 2)}) | 3. return per DD ≥ HOLD's ({num(h['calmar'])}) | 4. rule − TWIN_TIME, % a year "
            f"(98.75%) | {last} |", "|---|---|---|---|---|---|"]
    for v in NAMES:
        x = r["variants"][v]
        c, s, b, d = x["verdict"]["checks"], x["stats"], x["check1_boot_weekly_log"], x["minus_time_twin_boot"]
        mark = lambda ok: "yes" if ok else "**no**"
        rows.append(f"| {v} | {mark(c['1_cagr_and_interval_above_0'])} ({pct(b['cagr_lo'], sign=True)}) "
                    f"| {mark(c['2_drawdown_at_most_half_of_hold'])} ({pct(s['max_drawdown'], 2)}) "
                    f"| {mark(c['3_calmar_at_least_hold'])} ({num(s['calmar'])}) "
                    f"| {mark(c['4_minus_time_twin_interval_above_0'])} ({pct(d['mean'] * WEEKS_A_YEAR, sign=True)}; "
                    f"{pct(d['lo'] * WEEKS_A_YEAR, sign=True)} .. {pct(d['hi'] * WEEKS_A_YEAR, sign=True)}) "
                    f"| {x['verdict']['verdict']} |")
    return "\n".join(rows)


def per_year(r: dict) -> str:
    years = list(r["benchmarks"]["HOLD"]["per_year"])
    head = "| Year | " + " | ".join(years) + " |"
    rows = [head, "|---|" + "---|" * len(years)]
    for name, src in [(v, r["variants"][v]["stats"]) for v in NAMES] + [("HOLD", r["benchmarks"]["HOLD"])]:
        rows.append(f"| {name} return | " + " | ".join(pct(src["per_year"][y]["return"], 0, True) for y in years) + " |")
    for name, src in [("V1", r["variants"]["V1"]["stats"]), ("HOLD", r["benchmarks"]["HOLD"])]:
        rows.append(f"| {name} max DD in the year | " + " | ".join(pct(src["per_year"][y]["max_drawdown"], 0) for y in years) + " |")
    return "\n".join(rows)


def trading(r: dict) -> str:
    rows = ["| Variant | Trades a year | Signal changes a year | Turnover a year (× NAV) | Costs, % a year | Mean exposure "
            "| Weeks with a coin held | Sharpe | Volatility | Worst week | Worst month | Max DD from → to (recovered) |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for v in NAMES:
        s = r["variants"][v]["stats"]
        rows.append(f"| {v} | {s['trades_per_year']:.1f} | {s['signal_changes_per_year']:.1f} | {s['turnover_per_year']:.1f} "
                    f"| {s['cost_pct_per_year']:.2f} | {pct(s['mean_exposure'], 0)} | {pct(s['weeks_with_a_coin_share'], 0)} "
                    f"| {num(s['sharpe'])} | {pct(s['vol_ann'], 0)} | {pct(s['worst_week'], 1, True)} "
                    f"| {pct(s['worst_month']['return'], 1, True)} ({s['worst_month']['month']}) "
                    f"| {s['peak']} → {s['trough']} ({s['recovered'] or 'not by the end'}) |")
    h = r["benchmarks"]["HOLD"]
    rows.append(f"| HOLD | 0 | – | – | – | 100% | 100% | {num(h['sharpe'])} | {pct(h['vol_ann'], 0)} | {pct(h['worst_week'], 1, True)} "
                f"| {pct(h['worst_month']['return'], 1, True)} ({h['worst_month']['month']}) "
                f"| {h['peak']} → {h['trough']} ({h['recovered'] or 'not by the end'}) |")
    return "\n".join(rows)


def twins(r: dict) -> str:
    rows = ["| Variant | Rule CAGR | TWIN_TIME CAGR (mean path) | TWIN_TIME max DD (5th / mean / 95th pct) | TWIN_TIME return per DD "
            "(mean) | TWIN_SIGNAL CAGR (5th / mean / 95th) | TWIN_SIGNAL max DD (mean) | ALWAYS_IN CAGR / max DD |",
            "|---|---|---|---|---|---|---|---|"]
    for v in NAMES:
        x = r["variants"][v]
        tt, ts, ai = x["twin_time"], x["twin_signal"], x["always_in"]
        rows.append(f"| {v} | {pct(x['stats']['cagr'], sign=True)} | {pct(tt['mean_path_cagr'], sign=True)} "
                    f"| {pct(tt['max_drawdown']['p05'], 0)} / {pct(tt['max_drawdown']['mean'], 0)} / {pct(tt['max_drawdown']['p95'], 0)} "
                    f"| {num(tt['calmar']['mean'])} | {pct(ts['cagr']['p05'], 0, True)} / {pct(ts['cagr']['mean'], 0, True)} / "
                    f"{pct(ts['cagr']['p95'], 0, True)} | {pct(ts['max_drawdown']['mean'], 0)} "
                    f"| {pct(ai['cagr'], 1, True)} / {pct(ai['max_drawdown'], 0)} |")
    return "\n".join(rows)


def sens(r: dict) -> str:
    rows = ["| Variant | Base CAGR / max DD | Costs × 2 | Costs × 0 | Cash at 4% a year |", "|---|---|---|---|---|"]
    for v in NAMES:
        x = r["variants"][v]
        s, se = x["stats"], x["sensitivity"]
        f = lambda d: f"{pct(d['cagr'], 1, True)} / {pct(d['max_drawdown'], 1)}"
        rows.append(f"| {v} | {f(s)} | {f(se['costs_x2'])} | {f(se['costs_x0'])} | {f(se['cash_4pct'])} |")
    h, h2 = r["benchmarks"]["HOLD"], r["hold_costs_x2"]
    rows.append(f"| HOLD | {pct(h['cagr'], 1, True)} / {pct(h['max_drawdown'], 1)} | {pct(h2['cagr'], 1, True)} / "
                f"{pct(h2['max_drawdown'], 1)} | – | – |")
    return "\n".join(rows)


def coins(r: dict) -> str:
    rows = ["| Variant | BTC alone: rule CAGR / max DD | Hold BTC | ETH alone: rule CAGR / max DD | Hold ETH |",
            "|---|---|---|---|---|"]
    for v in NAMES:
        c = r["variants"][v]["per_coin"]
        f = lambda d: f"{pct(d['cagr'], 1, True)} / {pct(d['max_drawdown'], 0)}"
        rows.append(f"| {v} | {f(c['BTC']['rule'])} | {f(c['BTC']['hold'])} | {f(c['ETH']['rule'])} | {f(c['ETH']['hold'])} |")
    return "\n".join(rows)


def weekdays(r: dict) -> str:
    rows = ["| Decision day | Weeks | " + " | ".join(f"{v} CAGR / max DD" for v in NAMES) + " | HOLD CAGR / max DD |",
            "|---|---|" + "---|" * (len(NAMES) + 1)]
    f = lambda d: f"{pct(d['cagr'], 1, True)} / {pct(d['max_drawdown'], 0)}"
    rows.append("| Mon (scored) | " + str(r["weeks"]) + " | " + " | ".join(f(r["variants"][v]["stats"]) for v in NAMES)
                + " | " + f(r["benchmarks"]["HOLD"]) + " |")
    for d, w in r["weekdays"].items():
        rows.append(f"| {d} | {w['weeks']} | " + " | ".join(f(w[v]) for v in NAMES) + " | " + f(w["HOLD"]) + " |")
    return "\n".join(rows)


def power(r: dict) -> str:
    rows = ["| Variant | Weekly log return: mean, SE (13-week blocks) | MDE80, % a year | Rule − TWIN_TIME: SE | MDE80, % a year "
            "| Best 5 weeks' share of the log return |", "|---|---|---|---|---|---|"]
    for v in NAMES:
        x = r["variants"][v]
        b, d, s = x["check1_boot_weekly_log"], x["minus_time_twin_boot"], x["stats"]
        rows.append(f"| {v} | {100 * b['mean']:.2f}%, {100 * b['se']:.2f}% | {pct(np.expm1(b['mde80'] * WEEKS_A_YEAR), 0)} "
                    f"| {100 * d['se']:.2f}% | {pct(d['mde80'] * WEEKS_A_YEAR, 0)} "
                    f"| {pct(s['best5_share_of_log_return'], 0) if s['best5_share_of_log_return'] is not None and abs(s['total_return']) > 0.1 else '– (total near zero or negative)'} |")
    return "\n".join(rows)


def chart(r: dict, step: str) -> str:
    if "daily_nav" not in r:                       # left out of the published result files: keep the committed chart
        return f"charts/{step}_v1_vs_hold.png"
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator

    dn = r["daily_nav"]
    idx = pd.to_datetime(dn["dates"])
    v1, hold = pd.Series(dn["V1"], idx), pd.Series(dn["HOLD"], idx)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK})
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]},
                                 facecolor=SURFACE)
    for a in (a1, a2):
        a.set_facecolor(SURFACE)
        a.grid(axis="y", color=GRID, lw=0.8)
        a.spines[["top", "right"]].set_visible(False)
    a1.axhline(10_000, color=MUTED, lw=1, ls=(0, (4, 3)))
    a1.plot(idx, hold, color=ORANGE, lw=2, label="Hold 50/50 BTC/ETH")
    a1.plot(idx, v1, color=BLUE, lw=2, label="V1 slow trend")
    a1.set_yscale("log")
    a1.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 1.5, 2, 3, 5, 7)))
    a1.yaxis.set_minor_locator(NullLocator())
    a1.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y / 1000:,.4g}k" if y >= 1000 else f"{y:,.0f}"))
    a1.set_ylabel("Paper NAV, USDT (log scale)")
    for s, col, lab in ((v1, BLUE, "V1"), (hold, ORANGE, "Hold")):
        a1.annotate(f"{lab} {s.iloc[-1] / 1000:,.1f}k", (idx[-1], s.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", color=INK, fontsize=9)
    a1.annotate("cash 10k", (idx[0], 10_000), xytext=(2, 4), textcoords="offset points", color=MUTED, fontsize=9)
    a1.legend(loc="upper left", frameon=False)
    for s, col in ((hold, ORANGE), (v1, BLUE)):
        dd = s / s.cummax() - 1
        if col == ORANGE:                          # one fill only: overlapping fills turn muddy
            a2.fill_between(idx, dd, 0, color=col, alpha=0.15, lw=0)
        a2.plot(idx, dd, color=col, lw=1.5)
    a2.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{100 * y:.0f}%"))
    a2.set_ylabel("Fall from peak")
    title = {"train": "Train 2018-03 .. 2024-12 (scored once)", "seen": "Seen 2025-01 .. 2026-10 (seen, not evidence)"}[step]
    a1.set_title(f"Slow trend V1 vs holding BTC/ETH, after costs. {title}", loc="left", fontsize=11, color=INK)
    fig.text(0.01, 0.005, "Paper only, not advice. Daily marks of hourly NAV. Data: Binance Vision spot klines. "
             "Chart CC BY-NC-SA 4.0.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    out = DIR / "charts" / f"{step}_v1_vs_hold.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=130, facecolor=SURFACE)
    plt.close(fig)
    return f"charts/{out.name}"


def main() -> None:
    parts = ["# Slow trend: tables (generated by `python -I -X utf8 -m lmap.slowtrend report` from the committed result files)",
             "", "Paper only, not advice. Derived statistics: CC BY-NC-SA 4.0, credit Binance Vision. The plain-language "
             "report is `report.md`.", ""]
    for step in ("train", "seen"):
        r = load(step)
        if r is None:
            continue
        label = {"train": "Train (scored once)", "seen": "Seen read (seen, not evidence)"}[step]
        parts += [f"## {label}: decisions {r['first_decision'][:10]} .. {r['last_decision'][:10]}, {r['weeks']} weeks "
                  f"(run {r['run_utc']} at {r['git_head'][:7]})", "", f"![V1 vs hold]({chart(r, step)})", "",
                  "### Books", "", headline(r, step), ""]
        if step == "train":
            parts += ["### The four checks", "", checks(r), ""]
        else:
            parts += ["### The four checks, applied for information only (not a verdict)", "",
                      checks(r, "Outcome of the bar (information only)"), ""]
        parts += ["### Per calendar year (the first and last years are partial)", "", per_year(r), "",
                  "### Trading, exposure and risk", "", trading(r), "",
                  "### Twins and the always-in book", "", twins(r), "",
                  "### Sensitivities (reported, not scored)", "", sens(r), "",
                  "### Each coin alone (its half run as a book of its own, band 20% of it)", "", coins(r), "",
                  "### Other decision weekdays (reported, not scored)", "", weekdays(r), "",
                  "### Power, measured", "", power(r), "",
                  "### Data quality", "", "```", json.dumps(r["qa"], indent=1), "```", ""]
    (DIR / "tables.md").write_text("\n".join(parts), encoding="utf-8")
    print("wrote slowtrend/tables.md and slowtrend/charts/", flush=True)
