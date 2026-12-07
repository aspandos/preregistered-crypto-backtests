"""volbot/report.md from volbot/results_train.json (rebuild: -m lmap.volbot report)."""
from __future__ import annotations

import json
import tomllib

import numpy as np

from ..config import ROOT
from .. import ledger as lg

REPORT = ROOT / "volbot" / "report.md"
CHECKS = ROOT / "volbot" / "checks_train.json"
SEEN = ROOT / "volbot" / "results_seen.json"
B_SENS = ("slip_x0", "slip_x0.5", "slip_x2", "fee_0.0004")
FORWARD_DAYS = 57          # 1 Dec 2026 .. 26 Jan 2027, the earliest forward window
NAMES = {"D_hold": "D_hold (4 h hold)", "E_bracket": "E_bracket (85/15 bracket)"}


def _f(x, nd=1, sign=True):
    if x is None or x != x:
        return "–"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _ci(c):
    return f"[{_f(c[0])}, {_f(c[1])}]" if c and c[0] == c[0] else "–"


def _pct(x):
    return "–" if x is None or x != x else f"{100 * x:.1f}%"


def _row(label: str, s: dict) -> str:
    if not s.get("trades"):
        return f"| {label} | 0 | – | – | – | – | – | – | – |"
    cost = s["mean_fee_bp"] + s["mean_slip_bp"]
    return (f"| {label} | {s['trades']:,} | {_f(s['mean_gross_bp'])} | {_f(cost, sign=False)} | {_f(s['mean_fund_bp'])} | "
            f"**{_f(s['mean_net_bp'])}** {_ci(s['ci_net_bp'])} | {_f(s['mean_net_minus_twin_bp'])} {_ci(s['ci_net_minus_twin_bp'])} | "
            f"{_pct(s['win_rate'])} / {_pct(s['break_even_win_rate'])} | {_f(s['mde80_bp'], 0, False)} |")


def write_report(res: dict) -> None:
    V = res["versions"]
    led = lg.summary(lg.load())
    passed = [v for v in V if V[v]["gate"]["passed"]]
    L = ["# Volatile-coin learning bot (volbot): train run", "",
         f"Pre-registered in `volbot/preregistration.toml` (commit {res['registered_in']}) before any number below. "
         f"Run {res['run']['utc']} at commit {res['run']['git_head']}{' (uncommitted code)' if res['run'].get('dirty') else ''}, "
         f"{res['run'].get('seconds', 0) // 60} min. Paper only, not advice to trade anything. Data: Binance Vision, CC BY-NC-SA 4.0.", "",
         "## The answer in one screen", "",
         "Per trade, in bp of 1,000 USDT. Costs = fee + slippage. Funding is received (+) or paid (−). "
         "Intervals are 97.5% (5% over the 2 versions), from a 7-day block bootstrap over calendar days. "
         "Win rate / break-even: the share of trades that made money, against the share needed to break even with "
         "these average wins and losses. MDE80 is the smallest edge the period detects 80% of the time.", "",
         "| Version, period | Trades | Gross | Costs | Funding | Net [97.5%] | Net − twin [97.5%] | Win / break-even | MDE80 |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for v in V:
        L.append(_row(f"{NAMES[v]}, 2022–23 walk-forward", V[v]["walk_forward_2022_23"]))
        L.append(_row(f"{NAMES[v]}, 2024 validation", V[v]["validation_2024"]))
    L.append("")
    for v in V:
        g = V[v]["gate"]
        L.append(f"- **{NAMES[v]}: gate {'passed' if g['passed'] else 'missed'}.** 30+ trades in 2024: "
                 f"{'yes' if g['trades_2024_at_least_30'] else 'no'}; 2024 net above 0: {'yes' if g['net_2024_above_0'] else 'no'}; "
                 f"2022–24 net − twin above 0: {'yes' if g['net_minus_twin_2022_24_above_0'] else 'no'}.")
    for v in V:
        wf_, va = V[v]["walk_forward_2022_23"], V[v]["validation_2024"]
        if not (wf_.get("trades") and va.get("trades")):
            continue
        skill = wf_["ci_net_minus_twin_bp"][0] > 0 and va["ci_net_minus_twin_bp"][0] > 0
        fwd_mde = va["mde80_bp"] * (va["days"] / FORWARD_DAYS) ** 0.5
        L.append(f"- **{NAMES[v]} in plain words:** "
                 + ("it beat a coin flip before costs in both periods (net − twin interval above zero both times), "
                    if skill else "its edge over a coin flip isn't clear in both periods, ")
                 + f"but costs of about {wf_['mean_fee_bp'] + wf_['mean_slip_bp']:.0f} bp a trade left a net of "
                 f"{_f(wf_['mean_net_bp'])} bp in 2022–23 and {_f(va['mean_net_bp'])} bp in 2024. "
                 f"A forward run of about {FORWARD_DAYS} days would detect only about {fwd_mde:.0f} bp a trade.")
    seen = json.loads(SEEN.read_text(encoding="utf-8")) if SEEN.exists() else None
    if passed and seen:
        for v in passed:
            sp = seen["versions"][v]["pooled_2025_26"]
            if sp.get("trades"):
                below = sp["mean_net_minus_twin_bp"] <= 0
                L.append(f"- **Seen-period read, {NAMES[v]} (2025–Oct 2026, seen, not evidence): net {_f(sp['mean_net_bp'])} bp "
                         f"{_ci(sp['ci_net_bp'])}, net − twin {_f(sp['mean_net_minus_twin_bp'])} {_ci(sp['ci_net_minus_twin_bp'])}"
                         + (" — at or below zero, so the skill before costs didn't hold there.**" if below else ".**"))
    demo = tomllib.loads((ROOT / "volbot" / "preregistration.toml").read_text(encoding="utf-8")).get(
        "amendments", {}).get("forward_status") == "demo, not scored"
    if passed and demo:
        L.append(f"- **Forward: an unscored demo on the live chart, by the owner's choice** (amendment 1, after the "
                 "stop rule was reached on 29 Nov 2026). It has no pass, fail or inconclusive verdict and counts "
                 "neither as a test nor toward the stop rule.")
    elif passed:
        L.append(f"- **Forward run proposed for {', '.join(NAMES[v] for v in passed)}**, after the seen-period read "
                 "(2025–Oct 2026, not evidence) and only with the owner's explicit yes (the 5th test toward the stop rule). "
                 "The gate uses point estimates; 2024 also picked the setting, so its numbers carry a small selection "
                 "bonus (all four settings did better in 2024 than in 2022–23).")
    else:
        L.append("- **No forward run is proposed.** Neither version cleared the gate, so spending the 5th stop-rule test "
                 "on it would very likely end in a fail. The owner can still ask for one; it would be an amendment with their words.")
    L.append(f"- **Versions tried in the project, with this one:** {led['versions_scored']} scored, 0 passed; "
             f"{led['tries_total']} tries in all (`research/ledger.toml`).")
    if seen:
        L += ["", "## Seen-period read (2025 – Oct 2026): seen, not evidence", "",
              f"Run once at {seen['run']['utc']}, commit {seen['run']['git_head']}"
              f"{' (uncommitted code)' if seen['run'].get('dirty') else ''}, as `[volbot.seen]` fixes it: the same "
              f"setting ({seen['chosen']}) refit on 1 Jan 2025 and 1 Jan 2026 on everything before. The all-trades "
              "analysis made this period seen, so nothing here can pass; it only tells whether the train-period "
              f"pattern held. Correlation: 2025 {_f(seen['corr']['2025']['corr'], 4)}, Jan–Oct 2026 "
              f"{_f(seen['corr']['2026_jan_oct']['corr'], 4)}.", "",
              "| Version, period | Trades | Gross | Costs | Funding | Net [97.5%] | Net − twin [97.5%] | Win / break-even | MDE80 |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for v, sv in seen["versions"].items():
            L.append(_row(f"{NAMES[v]}, 2025", sv["seen_2025"]))
            L.append(_row(f"{NAMES[v]}, Jan–Oct 2026", sv["seen_2026_jan_oct"]))
            L.append(_row(f"{NAMES[v]}, pooled", sv["pooled_2025_26"]))
        L += ["", "| Cost sensitivity, pooled 2025–26 | " + " | ".join(NAMES[v] for v in seen["versions"]) + " |",
              "|---|" + "---:|" * len(seen["versions"])]
        for k in B_SENS:
            L.append(f"| {k} | " + " | ".join(_f(seen["versions"][v]["sensitivity"][k]["pooled_2025_26"].get("mean_net_bp"))
                                             for v in seen["versions"]) + " |")
        for v, sv in seen["versions"].items():
            s = sv["pooled_2025_26"]
            if s.get("trades"):
                L.append("")
                L.append(f"- {NAMES[v]}: top-20 rows net {_f(s['top20_rows'].get('mean_net_bp'))} bp, moment-only "
                         f"{_f(s['moment_rows'].get('mean_net_bp'))} bp; the top 5 coins made {s['top5_coins_net_usdt']:,.0f} "
                         f"USDT of {s['net_usdt']:,.0f}; timing twin {_f(s['mean_timing_twin_bp'])} bp.")
    L += ["", "## What was built", "",
          "- **Rows.** Every hour, the liquid USDT perps (20M USDT a day, about 30 days listed) that were among the "
          "day's 20 most volatile or in a moment (the last 4 h at least twice the coin's 7-day volatility, or the last "
          "hour's volume at least 4 times its 7-day hourly mean).",
          f"- **Model.** The house numpy GBT, refit each 1 Jan on everything before (purged). The 2024 correlation chose "
          f"**{res['chosen']}**.",
          "- **Trades.** Long or short when the predicted 4 h move after funding beats the round-trip cost; one "
          "position per coin per version.", "",
          "| Setting | 2024 correlation (selection) | 2022–23 correlation |", "|---|---:|---:|"]
    for k in res["corr_2024"]:
        L.append(f"| {k}{' (chosen)' if k == res['chosen'] else ''} | {_f(res['corr_2024'][k], 4)} | {_f(res['corr_2022_23'][k], 4)} |")
    q = res["qa"]
    L += ["", f"Rows: {q['rows']:,} ({q['top20_rows']:,} top-20, {q['moment_rows']:,} in a moment, {q['both']:,} both); "
          f"{q['rows_with_target']:,} with a target, {q['target_clipped']:,} clipped at ±5. Distinct coins: "
          f"{q['distinct_top20_coins']} in a top 20, {q['distinct_moment_coins']} in a moment. "
          f"Signals 2022–24: {res['signals']['long']:,} long, {res['signals']['short']:,} short of {res['signals']['rows_2022_24']:,} rows.", ""]
    for v in V:
        s = V[v]["pooled_2022_24"]
        c = V[v]["counts"]
        L += [f"## {NAMES[v]}, 2022–24 in detail", ""]
        if not s.get("trades"):
            L += ["No trades.", ""]
            continue
        L += [f"- Trades {s['trades']:,} ({s['trades_per_day']:.1f} a day, {_pct(s['long_share'])} long), peak open "
              f"positions {s['peak_open_positions']}; signals skipped because the coin was held: {c['skipped_held']:,}; "
              f"entry bar missing: {c['skipped_entry_missing']}.",
              f"- Net {s['net_usdt']:,.0f} USDT in all; max drawdown of cumulative net {s['max_drawdown_usdt']:,.0f} USDT "
              f"(reported only). Timing twin (same coin and direction at a random row hour of the day): "
              f"{_f(s['mean_timing_twin_bp'])} bp against the version's {_f(s['mean_net_bp'])}.",
              f"- Exits: " + ", ".join(f"{k} {_pct(x)}" for k, x in s["exit_share"].items()) +
              f"; two-sided bars {s['two_sided_bars']}; worst losing streak {s['worst_losing_streak']} trades; "
              f"gap stops' share of the loss {_pct(s['gap_stop_share_of_loss'])}.",
              f"- Coins: {s['coins']}; the top 5 made {s['top5_coins_net_usdt']:,.0f} USDT "
              f"({', '.join(f'{k} {x:,.0f}' for k, x in s['top5_coins'].items())}); the worst 5: "
              f"{', '.join(f'{k} {x:,.0f}' for k, x in s['worst5_coins'].items())}. The top 5 trades made "
              f"{s['top5_trades_net_usdt']:,.0f} USDT.", "",
              "| Slice | Trades | Gross | Net | Net − twin | Net USDT | Win rate |", "|---|---:|---:|---:|---:|---:|---:|"]
        for label, x in [("top-20 rows", s["top20_rows"]), ("moment-only rows", s["moment_rows"])] + \
                        [(f"year {y}", x) for y, x in s["by_year"].items()]:
            if x.get("trades"):
                L.append(f"| {label} | {x['trades']:,} | {_f(x['mean_gross_bp'])} | {_f(x['mean_net_bp'])} | "
                         f"{_f(x['mean_net_minus_twin_bp'])} | {x['net_usdt']:,.0f} | {_pct(x['win_rate'])} |")
        L += ["", "| Cost sensitivity (same entries) | 2022–24 net | 2024 net |", "|---|---:|---:|"]
        L.append(f"| registered (fee 5 bp, slippage model) | {_f(s['mean_net_bp'])} | {_f(V[v]['validation_2024'].get('mean_net_bp'))} |")
        for k, x in V[v]["sensitivity"].items():
            L.append(f"| {k} | {_f(x['pooled_2022_24'].get('mean_net_bp'))} | {_f(x['validation_2024'].get('mean_net_bp'))} |")
        L.append("")
    imp = res["fits"][res["chosen"]][-1]["importances"]
    top = sorted(imp.items(), key=lambda kv: -kv[1])[:8]
    L += ["## What the model leaned on (chosen setting, fit for 2024)", "",
          ", ".join(f"{k} {100 * x:.0f}%" for k, x in top) + ".", ""]
    if CHECKS.exists():
        c = json.loads(CHECKS.read_text(encoding="utf-8"))
        tr = c["truncation"]
        ok = tr["same_rows"] and tr["same_inputs"] and tr["same_targets_inside"]
        uni = c["univariate_corr_by_year"]
        strong = sorted(uni, key=lambda f: -abs(np.nanmean([x for x in uni[f].values() if x is not None])))[:6]
        L += ["## Checks after the run (train data only, `-m lmap.volbot checks`)", "",
              f"- **Lookahead on the real panel: {'none found' if ok else 'MISMATCH'}.** A panel cut at {tr['cut']} "
              f"gives {'the same' if tr['same_rows'] else 'different'} {tr['rows_before_cut']:,} rows, "
              f"{'the same' if tr['same_inputs'] else 'different'} inputs and "
              f"{'the same' if tr['same_targets_inside'] else 'different'} targets as the full panel.",
              f"- **The 2024 correlation is mostly timing of the whole market.** Hour means of prediction and target "
              f"correlate {c['corr_2024_hour_means']:+.3f}; within the hour, across coins, only "
              f"{c['corr_2024_within_hour']:+.3f}. So trades in the same hour are largely one bet, which the day-block "
              "intervals allow for.",
              "- **It came in bursts:** 2024 correlation by quarter " +
              ", ".join(f"{k[-2:]} {x['corr']:+.3f}" for k, x in c["corr_2024_by_quarter"].items()) +
              f"; top-20 rows {c['corr_2024_top20']['corr']:+.3f}, moment-only rows {c['corr_2024_moment_only']['corr']:+.3f}.",
              "- **The single inputs that carry it** (correlation with the target by year, 2021 / 2022 / 2023 / 2024): " +
              "; ".join(f"{f} " + " / ".join(_f(uni[f][y], 3) for y in ("2021", "2022", "2023", "2024")) for f in strong) +
              ". A negative sign on a recent move means short-term reversal: the model fades the last hours' move, "
              "the coin's own and BTC's.", ""]
    L += [
          "## Not tested here", "",
          ("- Any forward day: not run. The forward run needs the owner's yes." if seen else
           "- 2025–Oct 2026 (the seen-period read) and any forward day: not run. The forward run needs the owner's yes."),
          "- Slippage is the movers model, not measured; a volatile coin in a moment may cost more.",
          "- 1h bars: the bracket can't see the order of high and low inside a bar, so the stop counts first.",
          "- Fills at the open of the decision hour assume an order within a second of the bar close.",
          "- No margin, liquidation, position limits or price bands; 1x notional.",
          "- One model for all coins; no order book or liquidation feed.", ""]
    REPORT.write_text("\n".join(L), encoding="utf-8")
