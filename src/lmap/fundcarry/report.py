"""Tables for fundcarry/report.md from the committed result files (numbers are never typed by hand).

`python -I -X utf8 -m lmap.fundcarry.report` prints the markdown tables; the prose around them is in report.md.
"""
from __future__ import annotations

import json

from . import RESULTS

BOOKS = [("A1_2x", "A1, weighted by funding"), ("EQ_2x", "Twin: equal weight"), ("BTC_2x", "Twin: BTC only (carry a)")]


def pct(x, d: int = 1) -> str:
    return "–" if x is None else f"{x * 100:+.{d}f}%"


def load(name: str) -> dict | None:
    p = RESULTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def years_table(train: dict, seen: dict | None) -> str:
    yrs = sorted(set(train["books"]["A1_2x"]["years"]) | (set(seen["books"]["A1_2x"]["years"]) if seen else set()))
    head = "| Book (2x) | " + " | ".join(("Jan–Oct 2026" if y == "2026" else y) + (" (seen)" if y >= "2025" else "")
                                         for y in yrs) + " | Train CAGR 2020–24 | Seen CAGR 2025–26 | 5% bar met (train / seen) |"
    out = [head, "|" + "---|" * (len(yrs) + 4)]
    for key, label in BOOKS:
        tr = train["books"][key]
        se = seen["books"][key] if seen else None
        cells = []
        for y in yrs:
            v = (se["years"].get(y) if se and y >= "2025" else tr["years"].get(y))
            cells.append(pct(v))
        met = lambda b: "–" if b is None else ("yes" if b["cagr"] is not None and b["cagr"] >= 0.05 else "no")
        out.append(f"| {label} | " + " | ".join(cells) + f" | {pct(tr['cagr'], 2)} | {pct(se['cagr'], 2) if se else '–'} | "
                   f"{met(tr)} / {met(se)} |")
    out.append("| The gate (train) | " + " | ".join("not scored" if y >= "2025" else "> 0 in 4 of 5" for y in yrs)
               + " | ≥ +5.00% (the carry bar) | not scored | |")
    return "\n".join(out)


def weekly_table(res: dict) -> str:
    w = res["weekly"]
    out = ["| Weekly series | Weeks | Mean a week | 97.5% interval | Annualized (simple) | MDE80 a week |",
           "|---|---|---|---|---|---|"]
    for k, label in (("A1", "A1"), ("EQ", "EQ twin"), ("BTC", "BTC twin"), ("A1_minus_BTC", "A1 − BTC"),
                     ("A1_minus_EQ", "A1 − EQ")):
        b = w[k]
        out.append(f"| {label} | {b['n']} | {b['mean'] * 1e4:+.2f} bp | ({b['lo'] * 1e4:+.2f}, {b['hi'] * 1e4:+.2f}) bp | "
                   f"{pct(b['mean_annualized_simple'], 2)} | {b['mde80'] * 1e4:.2f} bp |")
    return "\n".join(out)


def parts_table(res: dict) -> str:
    out = ["| Book (2x) | Funding received | Fees | Slippage | Price and basis (rest) | Net P&L | Turnover a year | Liquidations | Top-ups | Resizes | Max drawdown | Worst month |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for key, label in BOOKS:
        b = res["books"][key]
        if key.startswith("BTC"):
            out.append(f"| {label} | {b['funding_usdt']:+,.0f} | {b['fees_usdt_trades']:,.0f} (trades) | – | – | "
                       f"{b['nav_end'] - 10_000:+,.0f} | – | {b['liquidations']} | {b['topups']} | {b['resizes']} | "
                       f"{b['max_drawdown'] * 100:.2f}% | {b['worst_month']['month']} {pct(b['worst_month']['return'], 2)} |")
            continue
        out.append(f"| {label} | {b['funding_usdt']:+,.0f} | {b['fees_usdt']:,.0f} | {b['slippage_usdt']:,.0f} | "
                   f"{b['price_basis_rest_usdt']:+,.0f} | {b['nav_end'] - 10_000:+,.0f} | {b['turnover_per_year']:.1f}x | "
                   f"{b['liquidations']} | {b['topups']} | {b['resizes']} | {b['max_drawdown'] * 100:.2f}% | "
                   f"{b['worst_month']['month']} {pct(b['worst_month']['return'], 2)} |")
    return "\n".join(out)


def coin_table(res: dict) -> str:
    b = res["books"]["A1_2x"]
    out = ["| Coin | Mean weight | Weeks held (of " + str(b["mondays"]) + ") | Funding received | Fees and slippage | Liquidations |",
           "|---|---|---|---|---|---|"]
    for n, v in b["by_coin"].items():
        out.append(f"| {n} | {b['mean_weight'][n] * 100:.0f}% | {b['weeks_held'][n]} | {v['funding']:+,.0f} | "
                   f"{v['fees_trades'] + v['exit_fee'] + v['slippage_trades'] + v['exit_slippage']:,.0f} | {v['liquidations']} |")
    out.append(f"| All in USDT | | {b['weeks_all_usdt']} | | | |")
    return "\n".join(out)


def lev_table(res: dict) -> str:
    out = ["| A1 leverage | CAGR | Liquidations | Top-ups | Resizes | Max drawdown |", "|---|---|---|---|---|---|"]
    for L in ("1", "2", "3"):
        b = res["books"][f"A1_{L}x"]
        out.append(f"| {L}x | {pct(b['cagr'], 2)} | {b['liquidations']} | {b['topups']} | {b['resizes']} | {b['max_drawdown'] * 100:.2f}% |")
    return "\n".join(out)


def sens_table(res: dict) -> str:
    out = ["| Costs (reported, never scored) | A1 CAGR | EQ CAGR | BTC CAGR | A1 − BTC a week (97.5% interval) |",
           "|---|---|---|---|---|"]
    w = res["weekly"]["A1_minus_BTC"]
    out.append(f"| Registered (spot 0.10%, perp 0.05%, 1 bp) | {pct(res['books']['A1_2x']['cagr'], 2)} | "
               f"{pct(res['books']['EQ_2x']['cagr'], 2)} | {pct(res['books']['BTC_2x']['cagr'], 2)} | "
               f"{w['mean'] * 1e4:+.2f} ({w['lo'] * 1e4:+.2f}, {w['hi'] * 1e4:+.2f}) bp |")
    for k, v in res["sensitivity"].items():
        d = v["A1_minus_BTC"]
        out.append(f"| {k} | {pct(v['A1_2x']['cagr'], 2)} | {pct(v['EQ_2x']['cagr'], 2)} | {pct(v['BTC_2x']['cagr'], 2)} | "
                   f"{d['mean'] * 1e4:+.2f} ({d['lo'] * 1e4:+.2f}, {d['hi'] * 1e4:+.2f}) bp |")
    for k, v in res["weekly_blocks_sensitivity"].items():
        d = v["A1_minus_BTC"]
        out.append(f"| bootstrap blocks {k} | | | | {d['mean'] * 1e4:+.2f} ({d['lo'] * 1e4:+.2f}, {d['hi'] * 1e4:+.2f}) bp |")
    return "\n".join(out)


# ---- B1 ---------------------------------------------------------------------------------------
B_BOOKS = [("B1_2x", "B1, top 5 by funding"), ("RANDOM", "Twin: 5 random eligible coins (mean of 100 seeds)"),
           ("BTC_2x", "Twin: BTC only, same engine")]


def _b_year(res: dict, key: str, y: str):
    if res is None:
        return None
    if key == "RANDOM":
        return res["random"]["years_mean"].get(y)
    return res["books"][key]["years"].get(y)


def _b_cagr(res: dict, key: str):
    if res is None:
        return None
    return res["random"]["cagr_mean"] if key == "RANDOM" else res["books"][key]["cagr"]


def b_years_table(train: dict, seen: dict | None) -> str:
    yrs = sorted(set(train["books"]["B1_2x"]["years"]) | (set(seen["books"]["B1_2x"]["years"]) if seen else set()))
    head = "| Book (2x) | " + " | ".join(("Jan–Oct 2026" if y == "2026" else y) + (" (seen)" if y >= "2025" else "")
                                         for y in yrs) + " | Train CAGR 2021–24 | Seen CAGR 2025–26 | 5% bar met (train / seen) |"
    out = [head, "|" + "---|" * (len(yrs) + 4)]
    for key, label in B_BOOKS:
        cells = [pct(_b_year(seen if y >= "2025" else train, key, y)) for y in yrs]
        ct, cs = _b_cagr(train, key), _b_cagr(seen, key)
        met = lambda c, r: "–" if r is None else ("yes" if c is not None and c >= 0.05 else "no")
        out.append(f"| {label} | " + " | ".join(cells) + f" | {pct(ct, 2)} | {pct(cs, 2)} | {met(ct, train)} / {met(cs, seen)} |")
    out.append("| The gate (train) | " + " | ".join("not scored" if y >= "2025" else "> 0" for y in yrs)
               + " | ≥ +5.00% | not scored | |")
    return "\n".join(out)


def b_weekly_table(res: dict) -> str:
    w = res["weekly"]
    out = ["| Weekly series | Weeks | Mean a week | 97.5% interval | Annualized (simple) | MDE80 a week |",
           "|---|---|---|---|---|---|"]
    for k, label in (("B1", "B1"), ("RANDOM", "RANDOM twin (mean of seeds)"), ("BTC", "BTC twin"),
                     ("B1_minus_RANDOM", "B1 − RANDOM"), ("B1_minus_BTC", "B1 − BTC (not scored)")):
        b = w[k]
        out.append(f"| {label} | {b['n']} | {b['mean'] * 1e4:+.2f} bp | ({b['lo'] * 1e4:+.2f}, {b['hi'] * 1e4:+.2f}) bp | "
                   f"{pct(b['mean_annualized_simple'], 2)} | {b['mde80'] * 1e4:.2f} bp |")
    return "\n".join(out)


def b_parts_table(res: dict) -> str:
    out = ["| Book (2x) | Funding received | Fees | Slippage | Price and basis (rest) | Net P&L | Turnover a year | "
           "Liquidations | Top-ups | Resizes | Max fall from peak (of capital) | Worst month |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for key, label in (("B1_2x", "B1, top 5 by funding"), ("BTC_2x", "Twin: BTC only")):
        b = res["books"][key]
        dd = b["drawdown_of_capital"]
        out.append(f"| {label} | {b['funding_usdt']:+,.0f} | {b['fees_usdt']:,.0f} | {b['slippage_usdt']:,.0f} | "
                   f"{b['price_basis_rest_usdt']:+,.0f} | {b['net_usdt']:+,.0f} | {b['turnover_per_year']:.1f}x | "
                   f"{b['liquidations']} | {b['topups']} | {b['resizes']} | {dd['of_capital'] * 100:.2f}% ({dd['at'][:10]}) | "
                   f"{b['worst_month']['month']} {pct(b['worst_month']['return'], 2)} |")
    r = res["random"]
    out.append(f"| Twin: RANDOM (100 seeds) | | | | | | | mean {r['liquidations_mean']:.1f} ({r['seeds_with_liquidation']} seeds) | | | "
               f"mean {r['max_drawdown_of_capital_mean'] * 100:.2f}% | |")
    return "\n".join(out)


def b_coin_table(res: dict, n_top: int = 8, n_bottom: int = 5) -> str:
    b = res["books"]["B1_2x"]
    by = b["by_coin"]
    names = list(by)
    rows = names[:n_top] + (["…"] if len(names) > n_top + n_bottom else []) + names[max(n_top, len(names) - n_bottom):]
    out = [f"| Coin (of {len(names)} held) | Net | Funding | Fees + slippage | Price and basis | Weeks held | Liquidations |",
           "|---|---|---|---|---|---|---|"]
    for n in rows:
        if n == "…":
            out.append("| … | | | | | | |")
            continue
        v = by[n]
        out.append(f"| {n} | {v['net']:+,.0f} | {v['funding']:+,.0f} | {v['fees'] + v['slippage']:,.0f} | "
                   f"{v['price_basis_rest']:+,.0f} | {v['weeks_held']} | {v['liquidations']} |")
    share = b["top5_share_of_net"]
    out.append(f"| Top 5 by net ({', '.join(b['top5_coins'])}) | {b['top5_net_usdt']:+,.0f} | | | | | "
               f"{'–' if share is None else f'{share * 100:.0f}% of the net'} |")
    return "\n".join(out)


def b_counts(res: dict) -> str:
    c = res["b_counts"]
    b = res["books"]["B1_2x"]
    dl = c["delistings_during_a_hold"]
    excl = c["ratio_guard_excluded"]
    lines = [
        f"- Decisions: {c['decisions']} ({c['whole_weeks_scored']} whole weeks scored). Top-50 universe on average "
        f"{c['universe_mean']:.1f} coins, of which {c['no_spot_pair_mean']:.1f} had no spot pair and "
        f"{c['eligible_mean']:.1f} passed the spot checks; {c['positive_funding_mean']:.1f} of those had positive 7-day funding.",
        f"- Picks: {c['picks_total']} in all; coins held per week {b['picks_per_week']}; {b['weeks_all_usdt']} decisions "
        f"left the book all in USDT ({c['never_held_weeks_with_universe_empty']} of them with an empty universe). "
        f"{len(c['coins_ever_picked'])} coins were ever picked.",
        f"- Skipped picks (01:00 bar missing): {len(c['skipped_picks'])}"
        + (f" ({', '.join(f'{n} {d[:10]}' for d, n in c['skipped_picks'][:8])}{', …' if len(c['skipped_picks']) > 8 else ''})" if c["skipped_picks"] else "") + ".",
        f"- Spot checks: {c['few_spot_bars_total']} coin-weeks had fewer than 20 of 24 spot bars, {c['no_ratio_total']} had no "
        f"ratio, and the ratio guard excluded {c['ratio_guard_exclusions_total']} coin-weeks of {len(excl)} coins"
        + (f" ({', '.join(f'{n} ×{len(v)}, median {sorted(x[1] for x in v)[len(v) // 2]:.3g}' for n, v in list(excl.items())[:8])})" if excl else "") + ".",
        f"- Delistings during a hold: {len(dl)}"
        + (" (" + "; ".join(f"{e['coin']} {e['utc'][:16]} {e['why']}" for e in dl[:10]) + ")" if dl else "") + ".",
    ]
    return "\n".join(lines)


def b_lev_table(res: dict) -> str:
    out = ["| B1 leverage | CAGR | Liquidations | Top-ups | Resizes | Max fall from peak (of capital) |", "|---|---|---|---|---|---|"]
    for L in ("1", "2", "3"):
        b = res["books"][f"B1_{L}x"]
        out.append(f"| {L}x | {pct(b['cagr'], 2)} | {b['liquidations']} | {b['topups']} | {b['resizes']} | "
                   f"{b['drawdown_of_capital']['of_capital'] * 100:.2f}% |")
    return "\n".join(out)


def b_sens_table(res: dict) -> str:
    out = ["| Costs (reported, never scored) | B1 CAGR | RANDOM CAGR (mean) | BTC CAGR | B1 − RANDOM a week (97.5% interval) |",
           "|---|---|---|---|---|"]
    w = res["weekly"]["B1_minus_RANDOM"]
    out.append(f"| Registered (spot 0.10%, perp 0.05%, movers slippage) | {pct(res['books']['B1_2x']['cagr'], 2)} | "
               f"{pct(res['random']['cagr_mean'], 2)} | {pct(res['books']['BTC_2x']['cagr'], 2)} | "
               f"{w['mean'] * 1e4:+.2f} ({w['lo'] * 1e4:+.2f}, {w['hi'] * 1e4:+.2f}) bp |")
    for k, v in res["sensitivity"].items():
        d = v["B1_minus_RANDOM"]
        out.append(f"| {k} | {pct(v['B1_2x']['cagr'], 2)} | {pct(v['RANDOM_cagr_mean'], 2)} | {pct(v['BTC_2x']['cagr'], 2)} | "
                   f"{d['mean'] * 1e4:+.2f} ({d['lo'] * 1e4:+.2f}, {d['hi'] * 1e4:+.2f}) bp |")
    for k, v in res["weekly_blocks_sensitivity"].items():
        d = v["B1_minus_RANDOM"]
        out.append(f"| bootstrap blocks {k} | | | | {d['mean'] * 1e4:+.2f} ({d['lo'] * 1e4:+.2f}, {d['hi'] * 1e4:+.2f}) bp |")
    return "\n".join(out)


def main_b() -> None:
    tr, se = load("results_b_train.json"), load("results_b_seen.json")
    print("## B1 years\n\n" + b_years_table(tr, se) + "\n")
    print("## B1 gate\n\n" + json.dumps(tr["gate"]) + "\n")
    r = tr["random"]
    print(f"RANDOM seeds: CAGR median {pct(r['cagr_median'], 2)}, p5–p95 {pct(r['cagr_p5_p95'][0], 2)} to "
          f"{pct(r['cagr_p5_p95'][1], 2)}, {r['seeds_cagr_at_least_5pct']} of {r['seeds']} at ≥ 5%; B1 above "
          f"{r['b1_cagr_rank_share'] * 100:.0f}% of seeds\n")
    for name, res in (("train", tr), ("seen", se)):
        if res is None:
            continue
        print(f"## B1 weekly, {name}\n\n" + b_weekly_table(res) + "\n")
        print(f"## B1 parts, {name}\n\n" + b_parts_table(res) + "\n")
        print(f"## B1 coins, {name}\n\n" + b_coin_table(res) + "\n")
        print(f"## B1 counts, {name}\n\n" + b_counts(res) + "\n")
        print(f"## B1 leverage, {name}\n\n" + b_lev_table(res) + "\n")
        print(f"## B1 sensitivity, {name}\n\n" + b_sens_table(res) + "\n")
        print(f"ledger at run: {res['ledger_at_run']['versions_scored']} scored, "
              f"{res['ledger_at_run']['train_screen_candidates']} train-screen, {res['ledger_at_run']['tries_total']} tries\n")


def main() -> None:
    tr, se = load("results_a_train.json"), load("results_a_seen.json")
    print("## Years\n\n" + years_table(tr, se) + "\n")
    print("## Gate\n\n" + json.dumps(tr["gate"]) + "\n")
    for name, res in (("train", tr), ("seen", se)):
        if res is None:
            continue
        print(f"## Weekly, {name}\n\n" + weekly_table(res) + "\n")
        print(f"## Parts, {name}\n\n" + parts_table(res) + "\n")
        print(f"## Coins, {name}\n\n" + coin_table(res) + "\n")
        print(f"## Leverage, {name}\n\n" + lev_table(res) + "\n")
        print(f"## Sensitivity, {name}\n\n" + sens_table(res) + "\n")


if __name__ == "__main__":
    import sys
    main_b() if sys.argv[1:] == ["b"] else main()
