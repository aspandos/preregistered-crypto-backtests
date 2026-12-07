"""riskbrake/tables.md and riskbrake/charts/*.png from the committed result files (no new numbers are computed).
Derived charts and statistics: CC BY-NC-SA 4.0, credit Binance Vision."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import ROOT

DIR = ROOT / "riskbrake"
VERS = ("VOL", "ALL", "EARNED")
COL = {"VOL": "#2a78d6", "ALL": "#eb6834", "EARNED": "#1baa7a", "HOLD": "#6b6a64", "SLOW_TREND_V1": "#a05bd6"}
INK, MUTED, GRID, SURFACE = "#1f1f1e", "#6b6a64", "#e4e3dd", "#fcfcfb"
STEPS = {"train": "train, not evidence", "seen": "seen, not evidence"}


def pct(x, nd=1, sign=False):
    if x is None:
        return "–"
    return f"{100 * x:+.{nd}f}%" if sign else f"{100 * x:.{nd}f}%"


def num(x, nd=2):
    return "–" if x is None else f"{x:.{nd}f}"


def load(step: str) -> dict | None:
    p = DIR / f"results_{step}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def headline(r: dict) -> list[str]:
    h = r["benchmarks"]
    rows = ["| Book | Return a year | 98.33% interval | Worst drop | Return per drop | Profit (USDT on 10,000) | Read |",
            "|---|---|---|---|---|---|---|"]
    for v in VERS:
        x = r["versions"][v]
        s, b = x["stats"], x["check1_boot_weekly_log"]
        rows.append(f"| {v} | {pct(s['cagr'], sign=True)} | {pct(b['cagr_lo'], sign=True)} .. {pct(b['cagr_hi'], sign=True)} "
                    f"| {pct(s['max_drawdown'])} | {num(s['calmar'])} | {s['profit_usdt']:+,.0f} | {x['verdict']['verdict']} (not evidence) |")
    for k, lab in (("HOLD", "Hold 50/50 BTC/ETH"), ("HOLD_BTC", "Hold BTC"), ("HOLD_ETH", "Hold ETH")):
        s = h[k]
        rows.append(f"| {lab} | {pct(s['cagr'], sign=True)} | – | {pct(s['max_drawdown'])} | {num(s['calmar'])} | {s['profit_usdt']:+,.0f} | benchmark |")
    a = r["always_in"]
    rows.append(f"| ALWAYS_IN (level fixed at full) | {pct(a['cagr'], sign=True)} | – | {pct(a['max_drawdown'])} | {num(a['calmar'])} | {a['profit_usdt']:+,.0f} | reported |")
    st = r["slow_trend_v1"]["stats"]
    rows.append(f"| Slow trend V1 (same weeks) | {pct(st['cagr'], sign=True)} | – | {pct(st['max_drawdown'])} | {num(st['calmar'])} | {10000 * st['total_return']:+,.0f} | reported |")
    rows.append("| Cash (USDT, 0%) | 0.0% | – | 0.0% | – | 0 | benchmark |")
    return rows


def checks(r: dict) -> list[str]:
    h = r["benchmarks"]["HOLD"]
    rows = [f"| Version | 1. beats cash (interval low end) | 2. worst drop ≤ ¾ of HOLD's ({pct(0.75 * h['max_drawdown'])}) "
            f"| 3. return per drop ≥ HOLD's ({num(h['calmar'])}) | 4. rule − TWIN, % a year (98.33%) | Read |",
            "|---|---|---|---|---|---|"]
    for v in VERS:
        x = r["versions"][v]
        c, s, b, d = x["verdict"]["checks"], x["stats"], x["check1_boot_weekly_log"], x["minus_twin_boot"]
        mk = lambda ok: "yes" if ok else "**no**"
        k = list(c.values())
        rows.append(f"| {v} | {mk(k[0])} ({pct(b['cagr_lo'], sign=True)}) | {mk(k[1])} ({pct(s['max_drawdown'])}) "
                    f"| {mk(k[2])} ({num(s['calmar'])}) | {mk(k[3])} ({pct(d['mean'] * 365.25 / 7, sign=True)}; "
                    f"{pct(d['lo'] * 365.25 / 7, sign=True)} .. {pct(d['hi'] * 365.25 / 7, sign=True)}) | {x['verdict']['verdict']} |")
    return rows


def section(r: dict, step: str) -> list[str]:
    out = [f"## {step}: {r['period'][0]} .. {r['period'][1]} ({STEPS[step]})", "",
           f"First decision {r['first_decision']}, last exit fill {r['last_exit_fill']} UTC, {r['weeks']} weeks. "
           f"Run {r['run_utc']} on code {r['git_head'][:7]}.", "", *headline(r), "", "### The four checks, as a read", "",
           *checks(r), ""]
    h = r["benchmarks"]["HOLD"]
    out += ["### Twin, levels, episodes, costs", "",
            "| | " + " | ".join(VERS) + " |", "|---|" + "---|" * len(VERS)]
    def row(lab, f):
        out.append(f"| {lab} | " + " | ".join(f(r["versions"][v]) for v in VERS) + " |")
    row("TWIN return a year (mean path)", lambda x: pct(x["twin"]["mean_path_cagr"], sign=True))
    row("TWIN worst drop, 5th / 50th / 95th pct", lambda x: " / ".join(pct(x["twin"]["max_drawdown"][k]) for k in ("p05", "p50", "p95")))
    row("share of TWIN draws with a drop at or below the rule's", lambda x: pct(x["twin"]["rule_dd_share_of_twins_at_or_below"], 0))
    row("days at full / half / cash", lambda x: " / ".join(pct(x["levels"][k], 0) for k in ("full", "half", "cash")))
    row("brake episodes (a year)", lambda x: f"{x['episodes']['count']} ({x['episodes']['per_year']:.1f})")
    row("episode value, sum of log NAV vs ALWAYS_IN", lambda x: f"{x['episodes']['sum_log']:+.3f}")
    row("5 best / 5 worst episodes as share of that sum", lambda x: f"{num(x['episodes']['best5_share'])} / {num(x['episodes']['worst5_share'])}")
    row("5 best / 5 worst weeks as share of the log return", lambda x: f"{num(x['stats']['best5_week_share'])} / {num(x['stats']['worst5_week_share'])}")
    row("fills a year; top coin's share of fills", lambda x: f"{x['stats']['fills_per_year']:.0f}; {pct(x['stats']['top_coin_fill_share'], 0)}")
    row("turnover a year", lambda x: f"{x['stats']['turnover_per_year']:.1f}×")
    row("costs, % a year (by kind)", lambda x: f"{x['stats']['cost_pct_per_year']:.2f} (" + ", ".join(
        f"{k} {v:.2f}" for k, v in sorted(x["stats"]["cost_pct_per_year_by_kind"].items())) + ")")
    row("mean exposure", lambda x: pct(x["stats"]["mean_exposure"], 0))
    row("bigger coin's share of profit / of episode value", lambda x: f"{pct(x['bigger_coin_profit_share'], 0)} / {pct(x['episodes']['bigger_coin_share'], 0)}")
    row("stops", lambda x: str(len(x["stops"])))
    row("days with the level carried", lambda x: str(x["carried_days"]))
    row("Sharpe (weekly); worst week; worst month", lambda x: f"{num(x['stats']['sharpe'])}; {pct(x['stats']['worst_week'])}; "
        f"{x['stats']['worst_month']['month']} {pct(x['stats']['worst_month']['return'])}")
    row("worst drop: peak → trough → recovered", lambda x: f"{x['stats']['peak']} → {x['stats']['trough']} → {x['stats']['recovered'] or 'not yet'}")
    row("MDE80 check 1, as annual Sharpe", lambda x: num(x["mde80"]["check1_sharpe_equiv"], 1))
    row("MDE80 check 4, % a year", lambda x: pct(x["mde80"]["check4_weekly"] * 365.25 / 7, 1))
    out += ["", f"HOLD: worst drop {h['peak']} → {h['trough']}; Sharpe {num(h['sharpe'])}; fills include the first buy and the final sale.", ""]
    out += ["### Does the extra data add anything beyond volatility? (read, not evidence)", ""]
    for v in ("ALL", "EARNED"):
        e = r["versions"][v]["extra_data"]
        if "minus_vol_boot_97_5" in e:
            b = e["minus_vol_boot_97_5"]
            out.append(f"- {v} against VOL: **{e['judgement']}** (drop smaller: {e['drawdown_smaller']}; return per drop at least VOL's: "
                       f"{e['calmar_at_least']}; mean weekly difference {pct(b['mean'] * 365.25 / 7, sign=True)} a year, 97.5% interval "
                       f"{pct(b['lo'] * 365.25 / 7, sign=True)} .. {pct(b['hi'] * 365.25 / 7, sign=True)})")
        else:
            out.append(f"- {v}: {e['judgement']}")
    out += ["", "### Per calendar year (return / worst drop)", "",
            "| Year | " + " | ".join(VERS) + " | HOLD |", "|---|" + "---|" * (len(VERS) + 1)]
    for y in r["benchmarks"]["HOLD"]["per_year"]:
        cells = [f"{pct(r['versions'][v]['stats']['per_year'][y]['return'], 0, True)} / {pct(r['versions'][v]['stats']['per_year'][y]['max_drawdown'], 0)}"
                 for v in VERS]
        hy = r["benchmarks"]["HOLD"]["per_year"][y]
        out.append(f"| {y} | " + " | ".join(cells) + f" | {pct(hy['return'], 0, True)} / {pct(hy['max_drawdown'], 0)} |")
    out += ["", "### Each coin on its own (one-coin book, level × NAV, band 0.20)", "",
            "| Coin | " + " | ".join(f"{v} CAGR / drop" for v in VERS) + " | Hold the coin |", "|---|" + "---|" * (len(VERS) + 1)]
    for sym in ("BTCUSDT", "ETHUSDT"):
        cells = [f"{pct(r['versions'][v]['per_coin'][sym]['rule']['cagr'], 1, True)} / {pct(r['versions'][v]['per_coin'][sym]['rule']['max_drawdown'])}" for v in VERS]
        hh = r["versions"]["VOL"]["per_coin"][sym]["hold"]
        out.append(f"| {sym} | " + " | ".join(cells) + f" | {pct(hh['cagr'], 1, True)} / {pct(hh['max_drawdown'])} |")
    out += ["", "### Sensitivities (return a year / worst drop)", "",
            "| Case | " + " | ".join(VERS) + " |", "|---|" + "---|" * len(VERS)]
    for k in r["versions"]["VOL"]["sensitivity"]:
        out.append(f"| {k} | " + " | ".join(f"{pct(r['versions'][v]['sensitivity'][k]['cagr'], 1, True)} / "
                                             f"{pct(r['versions'][v]['sensitivity'][k]['max_drawdown'])}" for v in VERS) + " |")
    for hh, x in r["decision_hours"].items():
        out.append(f"| decision at {hh} UTC | " + " | ".join(f"{pct(x[v]['cagr'], 1, True)} / {pct(x[v]['max_drawdown'])}" for v in VERS)
                   + f" |  (HOLD {pct(x['HOLD']['cagr'], 1, True)} / {pct(x['HOLD']['max_drawdown'])})")
    out += ["", "### Stops (25% under the average fill price)", ""]
    any_stop = False
    for v in VERS:
        for s in r["versions"][v]["stops"]:
            any_stop = True
            out.append(f"- {v} {s['date']} {s['coin']}: last close {pct(s['close_vs_avg'], 1, True)} from the average cost, "
                       f"exit {pct(s['exit_vs_avg_after_cost'], 1, True) if s['exit_vs_avg_after_cost'] is not None else '–'} after cost, "
                       f"{s['days_out']} days out")
    if not any_stop:
        out.append("- none fired")
    rs = r["reading_stats"]
    out += ["", "### Readings and families over the period", "",
            "| Reading | valid days BTC / ETH | book rank days | share of days ranked above 0.80 |", "|---|---|---|---|"]
    for k, x in rs["readings"].items():
        out.append(f"| {k} | {x['valid_days']['BTCUSDT']} / {x['valid_days']['ETHUSDT']} | {x['book_rank_days']} | {pct(x['share_rank_above_0.80'], 0)} |")
    out += ["", "| Family | days with a rank | days in the score | share above 0.80 |", "|---|---|---|---|"]
    for k, x in rs["families"].items():
        out.append(f"| {k} | {x['days']} | {x['in_score_days']} | {pct(x['share_above_0.80'], 0)} |")
    out += ["", "Rank correlation between families (Spearman): " + ", ".join(
        f"{k} {num(v)}" for k, v in rs["rank_correlation"].items()), ""]
    out += ["### EARNED: the 1 Jan refits (from data before each 1 Jan only)", "",
            "| Refit | Family | in-score days | window | half 1: pair vs VOL (return, drop) | half 2 | earned |", "|---|---|---|---|---|---|---|"]
    for y, e in r["earning"].items():
        for f, c in e["candidates"].items():
            if not c.get("candidate"):
                out.append(f"| {y} | {f} | {c['in_score_days']} | {' .. '.join(c.get('window', [])) or '–'} | not a candidate (under 730) | | no |")
                continue
            hs = [f"{pct(x['pair']['total_return'], 0, True)}, {pct(x['pair']['max_drawdown'], 0)} vs {pct(x['VOL']['total_return'], 0, True)}, "
                  f"{pct(x['VOL']['max_drawdown'], 0)}" for x in c["halves"]]
            out.append(f"| {y} | {f} | {c['in_score_days']} | {' .. '.join(c['window'])} | {hs[0]} | {hs[1]} | {'**yes**' if c['earned'] else 'no'} |")
    out += ["", f"Cost lookups in the period's fill window: " + ", ".join(f"{k} {v}" for k, v in sorted(r["cost_lookups_in_period"].items()))
            + f". Fill fallbacks {r['qa']['fill_fallbacks']}, no fill bar {r['qa']['no_fill_bar']}.", ""]
    return out


def chart(r: dict, step: str) -> str:
    if "daily_nav" not in r:                       # left out of the published result files: keep the committed chart
        return f"{DIR.relative_to(ROOT).as_posix()}/charts/{step}_brakes_vs_hold.png"
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    nav = r["daily_nav"]
    idx = pd.to_datetime(nav["dates"])
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
    fig.patch.set_facecolor(SURFACE)
    for name in ("HOLD", "SLOW_TREND_V1", *VERS):
        if name not in nav:
            continue
        v = np.asarray(nav[name], float)
        lw = 2.2 if name == "VOL" else 1.4
        ls = "--" if name == "SLOW_TREND_V1" else "-"
        a1.plot(idx, v, color=COL[name], lw=lw, ls=ls, label=name.replace("_", " ").title() if name in ("HOLD", "SLOW_TREND_V1") else name)
        dd = 1 - v / np.maximum.accumulate(v)
        if name != "SLOW_TREND_V1":
            a2.plot(idx, -100 * dd, color=COL[name], lw=lw, ls=ls)
    a1.set_yscale("log")
    a1.set_ylabel("NAV, USDT (log)")
    a2.set_ylabel("drop from peak, %")
    for a in (a1, a2):
        a.set_facecolor(SURFACE)
        a.grid(color=GRID, lw=0.8)
        for s in a.spines.values():
            s.set_visible(False)
        a.tick_params(colors=MUTED)
    a1.legend(frameon=False, ncol=5, loc="upper left")
    a1.set_title(f"Risk brake on BTC and ETH spot, {r['period'][0]} .. {r['period'][1]}: {STEPS[step]}, after costs",
                 color=INK, loc="left")
    fig.text(0.01, 0.005, "Paper backtest, not advice. Derived from Binance Vision data, CC BY-NC-SA 4.0.", color=MUTED, fontsize=8)
    fig.tight_layout()
    (DIR / "charts").mkdir(exist_ok=True)
    p = DIR / "charts" / f"{step}_brakes_vs_hold.png"
    fig.savefig(p, dpi=130, facecolor=SURFACE)
    plt.close(fig)
    return str(p.relative_to(ROOT)).replace("\\", "/")


def write() -> str:
    lines = ["# Risk brake: tables", "", "Generated by `-m lmap.riskbrake report` from the committed result files. "
             "Paper backtest on Binance Vision data; derived numbers CC BY-NC-SA 4.0. Not advice.", ""]
    charts = []
    for step in ("train", "seen"):
        r = load(step)
        if r is None:
            continue
        lines += section(r, step)
        charts.append(chart(r, step))
    (DIR / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "riskbrake/tables.md; " + ", ".join(charts)
