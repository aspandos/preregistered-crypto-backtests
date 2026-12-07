"""volbot3/report.md from volbot3/results_train.json (and results_seen.json once the seen read ran), covering
[volbot3.scoring].also_reported and [volbot3.book].reported_only."""
from __future__ import annotations

import json

from .. import ledger as lg
from .inputs import INPUTS
from .run import REPORT, RESULTS, SEEN, VERSIONS, _git

LABELS = {"base": "base (D_hold on the v3 coverage)", "metrics": "metrics (+10 inputs)",
          "book": "book (base, thin-book skip)", "all": "all (metrics, thin-book skip)"}
HEAD = ("| Version, period | Trades | Gross | Costs | Funding | Net [98.75%] | Net − twin [98.75%] | MDE80 |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|")


def _f(x, nd=1, sign=True) -> str:
    if x is None or x != x:
        return "–"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _ci(c) -> str:
    if not c or c[0] is None or c[0] != c[0]:
        return ""
    return f" [{c[0]:+.1f}, {c[1]:+.1f}]"


def _pct(x) -> str:
    return "–" if x is None or x != x else f"{x:.1%}"


def _row(name: str, label: str, s: dict) -> str:
    if not s or not s.get("trades"):
        return f"| {name}, {label} | 0 | – | – | – | – | – | – |"
    return (f"| {name}, {label} | {s['trades']:,} | {_f(s['mean_gross_bp'])} | {_f(s.get('mean_cost_bp'), sign=False)} | "
            f"{_f(s['mean_fund_bp'])} | **{_f(s['mean_net_bp'])}**{_ci(s['ci_net_bp'])} | "
            f"{_f(s['mean_net_minus_twin_bp'])}{_ci(s['ci_net_minus_twin_bp'])} | {_f(s.get('mde80_bp'), 0, sign=False)} |")


def _gate_line(v: str, g: dict) -> str:
    yes = lambda b: "yes" if b else "no"
    return (f"- **{LABELS[v]}: gate {'passed' if g['passed'] else 'missed'}.** 30+ trades in 2023 and 2024: "
            f"{yes(g['trades_at_least_30_each_year'])}; net above 0 in each: {yes(g['net_above_0_each_year'])}; "
            f"2023–24 net − twin above 0: {yes(g['minus_twin_2023_24_above_0'])}; pooled net interval above 0: "
            f"{yes(g['pooled_net_interval_above_0'])}.")


def _minus_base_line(V: dict, pk: str) -> str:
    parts = []
    for v in ("metrics", "book", "all"):
        mb = V.get(v, {}).get("minus_base", {}).get(pk)
        if not mb or "net_bp" not in mb:
            continue
        lo, hi = mb["ci_net_bp"]
        word = ("above zero" if lo > 0 else "below zero" if hi < 0 else "spans zero") if lo == lo else "no interval"
        parts.append(f"{v} − base net {_f(mb['net_bp'])} bp{_ci(mb['ci_net_bp'])} ({word}), gross {_f(mb['gross_bp'])}")
    if not parts:
        return ""
    changed = any((V[v].get("minus_base", {}).get(pk, {}).get("ci_net_bp") or [float("nan")])[0] > 0
                  for v in ("metrics", "book", "all") if v in V)
    return ("- **Did the new data change anything against base?** " + ("Yes, " if changed else "No clear change: ") +
            "; ".join(parts) + ". Each difference uses the same resampled days for both books.")


def _ledger_line() -> str:
    """Totals from the ledger as it is now; the tries before volbot3 are the other studies' entries."""
    E = lg.load()
    L = lg.summary(E)
    before = lg.summary([e for e in E if e.get("study") != "volbot3"])["tries_total"]
    return (f"Ledger total: {L['versions_scored']} versions scored, {L['verdicts'].get('pass', 0)} passed; "
            f"{L['tries_total']} tries in all (`research/ledger.toml`; {before} by other studies, "
            f"{L['tries_total'] - before} by volbot3).")


def _prereg_line(r: dict) -> str:
    """The registration commit and each amendment's commit, from git, up to the file the run read (registered_in)."""
    head = r.get("registered_in") or ""
    path = "volbot3/preregistration.toml"
    first = (_git("log", "--reverse", "--format=%h", head, "--", path).splitlines() or [""])[0] if head else ""
    amends = []
    for k in ("a1", "a2", "a3", "a4", "a5", "a6"):
        c = _git("log", "-1", "--format=%h", "-S", f"[amendments.{k}]", head, "--", path) if head else ""
        if c:
            amends.append(f"{k} {c}")
    if not first:
        return (f"Pre-registered in `{path}` (file as read: {head or '–'}; amendment a1 in "
                f"{r.get('amendments_in') or '–'}) before any volbot3 file was opened.")
    return (f"Pre-registered in `{path}` (commit {first}) before any volbot3 file was opened; amendments "
            f"{', '.join(amends) or 'none'}, each committed before the data it affects (dates and reasons in the "
            f"file). The run read the file as of {head}.")


def _counts_table(V: dict, periods: list) -> list[str]:
    out = ["| Version | Signals | Held | No book (of which a2 frozen / a3 stuck sides) | Thin | Period end | Entry missing | Trades |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for v in VERSIONS:
        x = V[v]
        if "not_read" in x:
            out.append(f"| {v} | not read | | | | | | |")
            continue
        c = x["counts"]
        nb = f"{c['skipped_no_book']:,}" + (f" ({c['skipped_no_book_frozen']:,} / {c['skipped_no_book_stuck']:,})"
                                            if x.get("filter") else "")
        out.append(f"| {v} | {c['signals']:,} | {c['skipped_held']:,} | {nb} | {c['skipped_thin']:,} | "
                   f"{c['skipped_period_end']:,} | {c['skipped_entry_missing']:,} | {x[periods[-1]].get('trades', 0):,} |")
    return out


def _detail(V: dict, pk: str) -> list[str]:
    out = ["| Version | Fee | Slippage | Long share | Trades/day | Timing twin | Win / break-even | "
           "Top 5 coins / all (USDT) | Top 5 trades (USDT) | Max DD (USDT) |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for v in VERSIONS:
        s = V[v].get(pk, {})
        if not s.get("trades"):
            out.append(f"| {v} | – | – | – | – | – | – | – | – | – |")
            continue
        out.append(f"| {v} | {_f(s['mean_fee_bp'], sign=False)} | {_f(s['mean_slip_bp'], sign=False)} | "
                   f"{s['long_share']:.0%} | {s['trades_per_day']:.1f} | {_f(s.get('mean_timing_twin_bp'))} | "
                   f"{s['win_rate']:.1%} / {_pct(s.get('break_even_win_rate'))} | "
                   f"{s['top5_coins_net_usdt']:,.0f} / {s['net_usdt']:,.0f} | {s['top5_trades_net_usdt']:,.0f} | "
                   f"{s['max_drawdown_usdt']:,.0f} |")
    return out


def _slices(V: dict, pk: str, years: list[str]) -> list[str]:
    out = [f"| Net (net − twin), bp | " + " | ".join(years) + " | top-20 rows | moment-only rows |",
           "|---|" + "---:|" * (len(years) + 2)]
    for v in VERSIONS:
        s = V[v].get(pk, {})
        if not s.get("trades"):
            continue
        by = s.get("by_year", {})
        cells = [f"{_f(by.get(y, {}).get('mean_net_bp'))} ({_f(by.get(y, {}).get('mean_net_minus_twin_bp'))})" for y in years]
        for k in ("top20_rows", "moment_rows"):
            x = s.get(k, {})
            cells.append(f"{_f(x.get('mean_net_bp'))} ({_f(x.get('mean_net_minus_twin_bp'))}), {x.get('trades', 0):,}")
        out.append(f"| {v} | " + " | ".join(cells) + " |")
    return out


def _sens(V: dict, pk: str) -> list[str]:
    names = ["slip_x0", "slip_x0.5", "slip_x2", "fee_0.0004", "book_cost"]
    read = [v for v in VERSIONS if "sensitivity" in V[v]]
    out = [f"| Cost sensitivity, {pk} net (same entries) | " + " | ".join(read) + " |", "|---|" + "---:|" * len(read)]
    out.append("| registered | " + " | ".join(_f(V[v][pk].get("mean_net_bp")) for v in read) + " |")
    for sn in names:
        if all(sn in V[v]["sensitivity"] for v in read):
            out.append(f"| {sn} | " + " | ".join(_f(V[v]["sensitivity"][sn][pk].get("mean_net_bp")) for v in read) + " |")
    kept = {v: V[v]["sensitivity"].get("book_cost", {}).get("movers_slip_kept_signals") for v in read}
    if any(k is not None for k in kept.values()):
        out.append("")
        out.append("book_cost: slippage 0.0002 + 0.5 × (1000 / D1) × 0.01 a side with the trade side's D1; bookDepth has "
                   "no spread, so this is a sensitivity, never the bar. Signals without a valid D1 keep the movers "
                   "slippage: " + ", ".join(f"{v} {k:,}" for v, k in kept.items() if k is not None) + ".")
    return out


def _book(V: dict, periods: list, years: list[str]) -> list[str]:
    out = []
    pk = periods[-1]
    for v in ("book", "all"):
        x = V.get(v, {})
        if "skips" not in x:
            continue
        sk = x["skips"]
        out.append(f"**{v}.** Of {sk['all']['signals']:,} signals that reached the book check, thin "
                   f"{_pct(sk['all']['thin_share'])}, no book {_pct(sk['all']['no_book_share'])}. By year: " +
                   ", ".join(f"{y} thin {_pct(s['thin_share'])} / no book {_pct(s['no_book_share'])}"
                             for y, s in sk.get("by_year", {}).items()) +
                   f". Top-20 rows: thin {_pct(sk.get('top20_rows', {}).get('thin_share'))}; moment-only rows: thin "
                   f"{_pct(sk.get('moment_only_rows', {}).get('thin_share'))}.")
        wb = x["would_be"][pk]
        out.append("")
        out.append(f"| Skipped signals had they been taken, {pk} | Trades | Gross | Costs | Funding | Net |")
        out.append("|---|---:|---:|---:|---:|---:|")
        for k in ("thin", "no_book"):
            w = wb[k]
            out.append(f"| {k} | {w['trades']:,} | {_f(w.get('gross_bp'))} | {_f(w.get('cost_bp'), sign=False)} | "
                       f"{_f(w.get('fund_bp'))} | {_f(w.get('net_bp'))} |")
        out.append("")
        out.append(f"| Factor (reported only) | Trades {pk} | Net {pk} | Net − twin | " + " | ".join(f"Net {y}" for y in years) + " |")
        out.append("|---|---:|---:|---:|" + "---:|" * len(years))
        main = x[pk]
        out.append(f"| 0.5 (registered) | {main.get('trades', 0):,} | {_f(main.get('mean_net_bp'))} | "
                   f"{_f(main.get('mean_net_minus_twin_bp'))} | " +
                   " | ".join(_f(x[p].get("mean_net_bp")) for p in periods[:-1]) + " |")
        for fname, fr in x["factors"].items():
            s = fr[pk]
            out.append(f"| {fname.split('_')[1]} | {s.get('trades', 0):,} | {_f(s.get('mean_net_bp'))} | "
                       f"{_f(s.get('mean_net_minus_twin_bp'))} | " +
                       " | ".join(_f(fr[p].get("mean_net_bp")) for p in periods[:-1]) + " |")
        out.append("")
    return out


def _model(r: dict, years: list[str]) -> list[str]:
    out = ["| Correlation of prediction and 4 h target | " + " | ".join(f"{y} all rows | {y} covered" for y in years) + " |",
           "|---|" + "---:|" * (2 * len(years))]
    for m in ("base", "metrics"):
        c = r["corr"][m]
        out.append(f"| {m} | " + " | ".join(f"{_f(c['all_rows'].get(y), 4)} | {_f(c['covered_rows'].get(y), 4)}"
                                           for y in years) + " |")
    out += ["", "Feature importances (share of split gain), per fit:", ""]
    for m in ("base", "metrics"):
        for f in r["fits"][m]:
            imp = sorted(f["importances"].items(), key=lambda kv: -kv[1])
            new = sum(v for k, v in imp if k in INPUTS)
            line = ", ".join(f"{k} {v:.2f}" for k, v in imp[:8])
            out.append(f"- {m}, fit with cutoff row {f['cutoff_T']} ({f['fit_rows']:,} rows): {line}"
                       + (f"; the 10 new inputs together {new:.2f}" if m == "metrics" else ""))
    out += ["", "| Input | Missing, span rows | Missing, covered rows |", "|---|---:|---:|"]
    for k in INPUTS:
        out.append(f"| {k} | {_pct(r['inputs_missing_share'].get(k))} | {_pct(r['inputs_missing_share_covered'].get(k))} |")
    return out


def _coverage(r: dict) -> list[str]:
    c = r["coverage"]
    out = [f"Rows in the read span: {c['span_rows']:,}; inside the coverage: {c['covered_rows']:,} (key hash "
           f"{c['key_sha']}, the same for all four versions). Rows outside, by year: " +
           ", ".join(f"{y} {n:,}" for y, n in c["rows_outside_by_year"].items()) + ". Signals outside the coverage "
           "(not traded by any version): " + "; ".join(f"{m} " + ", ".join(f"{y} {n:,}" for y, n in s.items())
                                                       for m, s in c["signals_outside_by_year"].items()) + "."]
    if c.get("book_valid_share_covered") is not None:
        out[0] += f" Covered rows with all 8 book values valid: {_pct(c['book_valid_share_covered'])}."
    if c.get("book_valid_share_covered_without_a3") is not None:
        out[0] += (f" Counting only: without amendment a3 {_pct(c['book_valid_share_covered_without_a3'])}, without a2 "
                   f"and a3 {_pct(c['book_valid_share_covered_without_a2_a3'])}.")
    if r.get("book_faults"):
        f = r["book_faults"]
        out += ["", "Faults in Vision's bookDepth, in the half-hour windows of the run's coins. Frozen sides (amendment "
                "a2: the 1% and 2% notional agree within 1 USDT; left out), side-snapshots: " +
                "; ".join(f"{k} asks {x['ask_frozen']:,} of {x['ask_snapshots']:,} ({_pct(x['ask_frozen_share'])}), "
                          f"bids {x['bid_frozen']:,} of {x['bid_snapshots']:,} ({_pct(x['bid_frozen_share'])})"
                          for k, x in f.items()) + ". Stuck sides (amendment a3: at least half of a window's clean "
                "snapshots repeat the previous 1% value; unmeasured), side-windows: " +
                "; ".join(f"{k} asks {x['ask_stuck_windows']:,} of {x['ask_windows']:,} ({_pct(x['ask_stuck_share'])}), "
                          f"bids {x['bid_stuck_windows']:,} of {x['bid_windows']:,} ({_pct(x['bid_stuck_share'])})"
                          for k, x in f.items()) + ". The no-book skips each causes are in the counts table."]
    return out


def _reference(r: dict, periods: list) -> str:
    ref = r["reference_dhold_all_rows"]
    return ("- **Reference, volbot's D_hold on all its rows (not counted):** " + "; ".join(
        f"{k} {ref[k].get('trades', 0):,} trades, net {_f(ref[k].get('mean_net_bp'))} bp, − twin "
        f"{_f(ref[k].get('mean_net_minus_twin_bp'))}" for k in periods) + ".")


def write_report() -> None:
    r = json.loads(RESULTS.read_text(encoding="utf-8"))
    seen = json.loads(SEEN.read_text(encoding="utf-8")) if SEEN.exists() else None
    V = r["versions"]
    P = ["y2023", "y2024", "pooled_2023_24"]
    passed = [v for v in VERSIONS if V[v]["gate"]["passed"]]
    run = r["run"]
    out = ["# volbot3: D_hold with Vision metrics, premium and bookDepth (train run)", "",
           _prereg_line(r) + f" Train run {run['utc']} at commit "
           f"{run['git_head']}{' (dirty)' if run['dirty'] else ''}, {run['seconds'] // 60} min. Paper only, not advice "
           "to trade anything. Data: Binance Vision, CC BY-NC-SA 4.0. Every number here is development, not evidence: "
           "volbot chose its setting on 2024, and "
           "all of 2023–24 had been read before these versions were designed. bookDepth notional read as "
           f"{r['book_format']['mode']} (load check). " + _ledger_line(), "",
           "## The answer in one screen", "",
           "Per trade, in bp of 1,000 USDT. Costs = fees + slippage; funding received (+) or paid (−). Intervals are "
           "98.75% (5% over the 4 versions) from a 7-day block bootstrap over calendar days. MDE80 is the smallest "
           "edge the period detects 80% of the time.", "", HEAD]
    for v in VERSIONS:
        out.append(_row(v, "2023", V[v]["y2023"]))
        out.append(_row(v, "2024", V[v]["y2024"]))
    out += ["", ("**Does any version clear the gate on train? " +
                 ("Yes, on the point estimates: " + ", ".join(passed) + ".**" if passed else
                  "No.** No version has a mean net above zero in both 2023 and 2024 with the other gate checks.")), ""]
    out += [_gate_line(v, V[v]["gate"]) for v in VERSIONS]
    mbl = _minus_base_line(V, "pooled_2023_24")
    if mbl:
        out.append(mbl)
    out.append(_reference(r, P))
    if seen:
        sv = seen["versions"]
        out.append("- **Seen read (2025 – Oct 2026, seen, not evidence):** " + "; ".join(
            f"{v} net {_f(sv[v]['pooled_2025_26'].get('mean_net_bp'))}, − twin "
            f"{_f(sv[v]['pooled_2025_26'].get('mean_net_minus_twin_bp'))}" if "not_read" not in sv[v] else f"{v} not read (a1)"
            for v in VERSIONS) + ".")
    out.append("- **Forward:** " + (
        "the stop rule is reached, so a forward run of " + ", ".join(passed) + " would be a chart demo unless the owner "
        "changes the stop rule to score it; the owner is asked, and the answer goes in an amendment." +
        (" Seen read at or below zero for: " + ", ".join(v for v in passed if seen and "not_read" not in seen["versions"][v]
         and ((seen["versions"][v]["pooled_2025_26"].get("mean_net_bp") or 0) <= 0
              or (seen["versions"][v]["pooled_2025_26"].get("mean_net_minus_twin_bp") or 0) <= 0)) + "." if seen else "")
        if passed else "none proposed: no version cleared the gate (the pre-registration's rule). The owner may still "
        "ask for one, recorded as an amendment with their words."))
    out += ["", "## Counts and coverage", ""] + _coverage(r) + [""] + _counts_table(V, P) + [""]
    out += ["## Per version, 2023–24 pooled", ""] + _detail(V, "pooled_2023_24") + [""]
    out += _slices(V, "pooled_2023_24", ["2023", "2024"]) + [""]
    out += _sens(V, "pooled_2023_24") + [""]
    out += ["## The book filter (book and all)", ""] + _book(V, P, ["2023", "2024"])
    out += ["## Model", ""] + _model(r, ["2023", "2024"]) + [""]
    if seen:
        SP = ["y2025", "y2026_jan_oct", "pooled_2025_26"]
        sv = seen["versions"]
        out += ["## Seen-period read (2025 – Oct 2026): seen, not evidence", "",
                f"Run at {seen['run']['utc']}, commit {seen['run']['git_head']}, as `[volbot3.seen]` fixes it: the same "
                "setting refit on 1 Jan 2025 and 1 Jan 2026 on all rows before, all 4 versions. Nothing here can pass. "
                + ("Amendment a1 applied: the seen bookDepth doesn't cover every coin, so base and metrics use the "
                   "coverage without its bookDepth part and book and all aren't read." if seen["amendment_a1"]["partial"]
                   else "Amendment a1 not triggered: bookDepth covers every listed coin.") + " " + _ledger_line(), "", HEAD]
        for v in VERSIONS:
            if "not_read" in sv[v]:
                out.append(f"| {v} | not read (amendment a1) | | | | | | |")
                continue
            out.append(_row(v, "2025", sv[v]["y2025"]))
            out.append(_row(v, "Jan–Oct 2026", sv[v]["y2026_jan_oct"]))
        mbl = _minus_base_line(sv, "pooled_2025_26")
        out += [""] + ([mbl] if mbl else []) + [_reference(seen, SP), ""]
        out += _coverage(seen) + [""] + _counts_table(sv, SP) + [""] + _detail(sv, "pooled_2025_26") + [""]
        out += _sens(sv, "pooled_2025_26") + [""] + _book(sv, SP, ["2025", "2026"]) + _model(seen, ["2025", "2026"]) + [""]
    out += ["## Not tested here", "",
            "- Any forward day.",
            "- Slippage is the movers model, not measured; the book-cost read is a sensitivity (bookDepth has no spread).",
            "- The book's side convention (positive percentages are asks) and the snapshot stamps are taken as Vision "
            "publishes them; metrics stamps' meaning is undocumented, so the last 5 minutes before T are left out.",
            "- Fills at the open of the decision hour assume an order within a second of the bar close.",
            "- No margin, liquidation, position limits or price bands; 1x notional. Funding uses the last-trade price at "
            "the settlement hour; Vision funding gaps count as zero."]
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
