"""volbot2/report.md from volbot2/results_train.json (and results_seen.json once the seen read ran)."""
from __future__ import annotations

import json

from .. import ledger as lg
from . import score as Sc
from .__main__ import LABELS, REFERENCE, REPORT, RESULTS, SEEN, VERSIONS


def _f(x, nd=1, sign=True) -> str:
    if x is None or x != x:
        return "–"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _ci(c) -> str:
    if not c or c[0] is None or c[0] != c[0]:
        return ""
    return f" [{c[0]:+.1f}, {c[1]:+.1f}]"


def _row(name: str, label: str, s: dict) -> str:
    if not s.get("trades"):
        return f"| {LABELS[name]}, {label} | 0 of {s.get('attempts', 0)} | – | – | – | – | – | – |"
    tr = f"{s['trades']:,}" if s["trades"] == s["attempts"] else f"{s['trades']:,} of {s['attempts']:,}"
    return (f"| {LABELS[name]}, {label} | {tr} | {_f(s['mean_gross_bp'])} | {_f(s['mean_cost_bp'], sign=False)} | "
            f"{_f(s['mean_fund_bp'])} | **{_f(s['mean_net_bp'])}**{_ci(s['ci_net_bp'])} | "
            f"{_f(s['mean_minus_twin_bp'])}{_ci(s['ci_minus_twin_bp'])} | {_f(s.get('mde80_bp'), 0, sign=False)} |")


HEAD = ("| Version, period | Trades | Gross | Costs | Funding | Net [99.17%] | Net − twin [99.17%] | MDE80 |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|")


def _gate_line(name: str, g: dict) -> str:
    yes = lambda b: "yes" if b else "no"
    return (f"- **{LABELS[name]}: gate {'passed' if g['passed'] else 'missed'}.** 30+ trades in each period: "
            f"{yes(g['trades_at_least_30_each'])}; net above 0 in 2022–23 and in 2024: {yes(g['net_above_0_each'])}; "
            f"2022–24 net − twin above 0: {yes(g['minus_twin_2022_24_above_0'])}; pooled net interval above 0: "
            f"{yes(g['pooled_net_interval_above_0'])}.")


def _plain(V: dict, seen: dict | None) -> list[str]:
    """A few lines in plain words, computed from the results."""
    P = lambda v, k="pooled_2022_24": V[v][k]
    out = ["In plain words:", ""]
    mk, dh = P("xs_maker"), V.get("D_hold_taker", {}).get("pooled_2022_24")
    if dh and mk.get("trades"):
        out.append(f"- **Maker entries** fill {mk['filled_share']:.0%} of D_hold's signals under the strict rule. They cut "
                   f"costs from {dh['mean_cost_bp']:.1f} to {mk['mean_cost_bp']:.1f} bp a trade, but the fills pick the "
                   f"trades that go wrong, so gross falls from {_f(dh['mean_gross_bp'])} to {_f(mk['mean_gross_bp'])} bp: "
                   f"net {_f(dh['mean_net_bp'])} becomes {_f(mk['mean_net_bp'])} bp (2022–24).")
    xs = [v for v in VERSIONS if v.startswith("xs")]
    out.append("- **Every volatile-coin version loses in 2022–23 and wins in 2024** (" + ", ".join(
        f"{v} {_f(V[v]['y2022_23'].get('mean_net_bp'))} / {_f(V[v]['y2024'].get('mean_net_bp'))}" for v in xs) +
        " bp), and no 2024 net interval is above zero. 2024 is the year volbot chose its setting on, and the models' "
        "2022–23 correlations are about +0.02, against about +0.09 in 2024.")
    mt = P("mkt_taker")
    out.append(f"- **Market timing through BTC and ETH doesn't carry over:** net − twin {_f(mt['mean_minus_twin_bp'])} bp "
               f"a trade (2022–24), so the hour signal that the alt rows share isn't a BTC/ETH signal at these costs.")
    h = [v for v in ("xs_hold12", "xs_hold24") if P(v).get("trades")]
    if h:
        def share(v):
            s = P(v)
            edge = s["mean_minus_twin_bp"]
            return (s["mean_timing_twin_bp"] - s["mean_twin_bp"]) / edge if edge else float("nan")
        out.append("- **Longer holds raise gross most, but in bursts:** " + "; ".join(
            f"{v} by year {', '.join(_f(P(v)['by_year'].get(y, {}).get('mean_net_bp')) for y in ('2022', '2023', '2024'))} bp, "
            f"timing twin {_f(P(v)['mean_timing_twin_bp'])} bp" for v in h) +
            ". The same coin and direction at a random hour of the day keeps " +
            " and ".join(f"{share(v):.0%}" for v in h) + " of the edge over the random-direction twin, so most of it "
            "is the coin-day's direction, not the hour.")
    if seen:
        S_ = seen["versions"]
        neg26 = sum(1 for v in VERSIONS if (S_[v]["y2026_jan_oct"].get("mean_net_bp") or 0) <= 0)
        pos25 = sum(1 for v in VERSIONS if (S_[v]["y2025"].get("mean_net_bp") or 0) > 0)
        out.append("- **Seen read (2025 – Oct 2026, not evidence):** " + ", ".join(
            f"{v} {_f(S_[v]['y2025'].get('mean_net_bp'))} / {_f(S_[v]['y2026_jan_oct'].get('mean_net_bp'))}"
            for v in VERSIONS) + f" bp (2025 / Jan–Oct 2026): {pos25} of 6 above zero in 2025, {neg26} of 6 at or below "
            "zero in Jan–Oct 2026.")
    out.append("")
    return out


def write_report() -> None:
    r = json.loads(RESULTS.read_text(encoding="utf-8"))
    seen = json.loads(SEEN.read_text(encoding="utf-8")) if SEEN.exists() else None
    V = r["versions"]
    passed = [v for v in VERSIONS if V[v]["gate"]["passed"]]
    L = lg.summary(lg.load())
    out = ["# volbot2: cheaper ways to trade the volbot D_hold signal (train run)", "",
           f"Pre-registered in `volbot2/preregistration.toml` (commit {r['registered_in']}) before any number below. "
           f"Train run {r['run']['utc']} at commit {r['run']['git_head']}{' (dirty)' if r['run']['dirty'] else ''}, "
           f"{r['run']['seconds'] // 60} min. Paper only, not advice to trade anything. Data: Binance Vision, CC BY-NC-SA 4.0. Every train number is "
           "development, not evidence: volbot chose its setting on 2024, and its train results shaped these versions.", "",
           "## The answer in one screen", "",
           "Per trade, in bp of 1,000 USDT. Costs = fees + slippage. Funding is received (+) or paid (−). Net − twin is "
           "per attempt (for the maker versions an unfilled attempt counts 0 for the version and its twin). Intervals "
           "are 99.17% (5% over the 6 versions), from a 7-day block bootstrap over calendar days. MDE80 is the smallest "
           "edge the period detects 80% of the time. For the maker versions, Trades shows filled of attempted.", "",
           HEAD]
    for v in VERSIONS:
        out.append(_row(v, "2022–23", V[v]["y2022_23"]))
        out.append(_row(v, "2024", V[v]["y2024"]))
    out.append("")
    answer = ("**Does any version clear costs on train? " +
              ("Yes, on the gate's point estimates: " + ", ".join(passed) + ".**" if passed else
               "No.** No version has a mean net above zero in both 2022–23 and 2024 with the other gate checks."))
    out += [answer, ""]
    out += _plain(V, seen)
    out += [_gate_line(v, V[v]["gate"]) for v in VERSIONS]
    ref = r["versions"].get("D_hold_taker")
    if ref:
        p = ref["pooled_2022_24"]
        out.append(f"- **Reference, volbot D_hold recomputed here:** {p['trades']:,} trades, net {_f(p['mean_net_bp'])} bp, "
                   f"net − twin {_f(p['mean_minus_twin_bp'])} bp (2022–24); volbot's own report: 127,169 trades, −5.3 and +13.7.")
    if seen:
        out.append("- **Seen-period read (2025 – Oct 2026, seen, not evidence):** " + "; ".join(
            f"{v} {_f(seen['versions'][v]['pooled_2025_26'].get('mean_net_bp'))} bp net, "
            f"{_f(seen['versions'][v]['pooled_2025_26'].get('mean_minus_twin_bp'))} − twin" for v in VERSIONS) + ".")
    out.append("- **Forward:** " + (
        "the stop rule is reached, so a forward run of " + ", ".join(passed) + " would be a chart demo unless the owner "
        "changes the stop rule to score it; the owner is asked." if passed else
        "none proposed: no version cleared the gate (the pre-registration's rule). The owner may still ask for one."))
    out.append(f"- **Versions tried in the project, with these:** {L['versions_scored']} scored, "
               f"{L['verdicts'].get('pass', 0)} passed; {L['tries_total']} tries in all (`research/ledger.toml`).")
    out.append("")

    if seen:
        out += ["## Seen-period read (2025 – Oct 2026): seen, not evidence", "",
                f"Run once at {seen['run']['utc']}, commit {seen['run']['git_head']}, as `[volbot2.seen]` fixes it: the "
                "same setting refit on 1 Jan 2025 and 1 Jan 2026 on everything before, for all 6 versions. Nothing "
                "here can pass; it only tells whether the train pattern held.", "", HEAD]
        for v in VERSIONS:
            out.append(_row(v, "2025", seen["versions"][v]["y2025"]))
            out.append(_row(v, "Jan–Oct 2026", seen["versions"][v]["y2026_jan_oct"]))
        sref = seen["versions"].get("D_hold_taker")
        if sref:
            p = sref["pooled_2025_26"]
            out += ["", f"Reference D_hold recomputed: {p.get('trades', 0):,} trades, net {_f(p.get('mean_net_bp'))} bp, "
                        f"net − twin {_f(p.get('mean_minus_twin_bp'))} (volbot's seen read: −14.5 and +9.2)."]
        out += ["", "| Cost sensitivity, pooled 2025–26 net | " + " | ".join(VERSIONS) + " |",
                "|---|" + "---:|" * len(VERSIONS)]
        for sn in ("slip_x0", "slip_x0.5", "slip_x2", "fee_0.0004"):
            out.append(f"| {sn} | " + " | ".join(_f(seen["versions"][v]["sensitivity"][sn]["pooled_2025_26"].get("mean_net_bp"))
                                                for v in VERSIONS) + " |")
        out.append("")

    out += ["## What was run", "",
            f"- **Model.** volbot's rows (liquid volatile coins and moments), 21 inputs and chosen setting {r['model']}, "
            "refit each 1 Jan on everything before (purged 24 h), on three targets: the 4 h one (volbot's own), 12 h and "
            "24 h. Nothing was chosen again here.",
            "- **Market timing.** The hour's mean prediction over its rows (at least 10), times 2 × BTC's or ETH's own "
            "hourly volatility, traded when it beats their round-trip cost.",
            "- **Maker entries.** A post-only limit at the decision hour's open, filled only if that hour traded through "
            "it by at least one tick (estimated from the previous 30 days of prices). Maker fee 0.02%; exits taker.", ""]
    out += ["| Correlation of prediction and target | 2022 | 2023 | 2024 |", "|---|---:|---:|---:|"]
    for H in ("4", "12", "24"):
        c = r["corr"][H]
        out.append(f"| {H} h model | {_f(c['2022'], 4)} | {_f(c['2023'], 4)} | {_f(c['2024'], 4)} |")
    m = r["market"]
    out += ["", f"Rows 2022–24: {r['rows']:,}. Market signal: {m['hours_with_zbar']:,} of {m['hours']:,} hours have a mean "
                f"(median {m['rows_per_hour_median']:.0f} rows an hour), sd of the hour mean {_f(m['zbar_sd'], 3, sign=False)}; "
                f"{m['signals']:,} BTC/ETH signals of {m['candidates']:,} coin-hours ({m['long']:,} long, {m['short']:,} short).", ""]

    out += ["## Per version, 2022–24 pooled", "",
            "| Version | Attempts | Filled (long / short) | Skipped, held | Net/attempt | Timing twin | Win / break-even | Top 5 coins / all (USDT) | Max DD (USDT) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for v in list(VERSIONS) + list(REFERENCE):
        s, c = V[v]["pooled_2022_24"], V[v]["counts"]
        if not s.get("trades"):
            out.append(f"| {v} | {s.get('attempts', 0):,} | 0 | {c['skipped_held']:,} | – | – | – | – | – |")
            continue
        fl = f"{s['filled_share']:.0%} ({_f(100 * (s['filled_share_long'] or 0), 0, sign=False)}% / {_f(100 * (s['filled_share_short'] or 0), 0, sign=False)}%)"
        out.append(f"| {v} | {s['attempts']:,} | {fl} | {c['skipped_held']:,} | {_f(s['mean_outcome_per_attempt_bp'])} | "
                   f"{_f(s['mean_timing_twin_bp'])} | {s['win_rate']:.1%} / {(s['break_even_win_rate'] or 0):.1%} | "
                   f"{s['top5_coins_net_usdt']:,.0f} / {s['net_usdt']:,.0f} | {s['max_drawdown_usdt']:,.0f} |")
    out += ["", "| Cost sensitivity, 2022–24 net (same entries) | " + " | ".join(VERSIONS) + " |", "|---|" + "---:|" * len(VERSIONS)]
    out.append("| registered | " + " | ".join(_f(V[v]["pooled_2022_24"].get("mean_net_bp")) for v in VERSIONS) + " |")
    for sn in ("slip_x0", "slip_x0.5", "slip_x2", "fee_0.0004"):
        out.append(f"| {sn} | " + " | ".join(_f(V[v]["sensitivity"][sn]["pooled_2022_24"].get("mean_net_bp")) for v in VERSIONS) + " |")
    out += ["", "| By year: net (net − twin) | 2022 | 2023 | 2024 |", "|---|---:|---:|---:|"]
    for v in VERSIONS:
        by = V[v]["pooled_2022_24"].get("by_year", {})
        out.append(f"| {v} | " + " | ".join(f"{_f(by.get(y, {}).get('mean_net_bp'))} ({_f(by.get(y, {}).get('mean_minus_twin_bp'))})"
                                            for y in ("2022", "2023", "2024")) + " |")
    bc = [(v, V[v]["pooled_2022_24"].get("by_coin")) for v in VERSIONS if V[v]["pooled_2022_24"].get("by_coin")]
    if bc:
        out += ["", "| By coin, 2022–24: trades, net (net − twin) | BTCUSDT | ETHUSDT |", "|---|---:|---:|"]
        for v, b in bc:
            out.append(f"| {v} | " + " | ".join(f"{b.get(c, {}).get('trades', 0):,}, {_f(b.get(c, {}).get('mean_net_bp'))} "
                                                f"({_f(b.get(c, {}).get('mean_minus_twin_bp'))})" for c in ("BTCUSDT", "ETHUSDT")) + " |")
    out += ["", "## Not tested here", "",
            "- Any forward day.",
            "- Real maker queues: the fill rule needs a trade one tick through the limit, but cancels, latency and "
            "post-only rejections aren't modelled; ticks are estimated from past prices, not read from the exchange.",
            "- Slippage is the movers model, not measured; BTC and ETH pay its 2 bp floor a side.",
            "- Fills at the open of the decision hour assume an order within a second of the bar close.",
            "- No margin, liquidation, position limits or price bands; 1x notional.",
            "- The 1m BTC/ETH files weren't read (a one-hour window needs only the hour's high and low)."]
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
