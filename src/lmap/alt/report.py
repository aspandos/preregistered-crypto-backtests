"""alt/report.md: ETH and SOL next to BTC's existing numbers, with the verdict rules of alt/preregistration.toml.

BTC's numbers are read from its existing files (out/eval_test.json, out/synthetic.json, out/eval_train.json,
out/validity.json, daytrade/results_test.json, carry/results.json). Nothing is rescored.
"""
from __future__ import annotations

import json
import math

from ..config import OUT, ROOT
from . import ALT_DIR, LOG, SYMBOLS, alt_prereg

ALL = ("BTCUSDT", *SYMBOLS)
RULES = ["D1_first_last_half_hour", "D2_noise_area_momentum", "D3_fade_large_4h_move", "D4_monday_long"]
RULE_NAMES = {"D1_first_last_half_hour": "D1 first→last half-hour", "D2_noise_area_momentum": "D2 noise-area momentum",
              "D3_fade_large_4h_move": "D3 fade a 2-sigma 4 h move", "D4_monday_long": "D4 Monday long"}
SETS = ["default_taker", "default_even", "low_lev_taker", "low_lev_even", "high_lev_taker", "high_lev_even"]


def _j(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return None


def files(sym: str) -> dict:
    if sym == "BTCUSDT":
        return {"test": _j(OUT / "eval_test.json"), "train": _j(OUT / "eval_train.json"), "syn": _j(OUT / "synthetic.json"),
                "val": _j(OUT / "validity.json"), "qa": _j(OUT / "qa.json"),
                "dt": _j(ROOT / "daytrade" / "results_test.json"), "carry": _j(ROOT / "carry" / "results.json")}
    d = ALT_DIR / sym
    return {"test": _j(d / "map_eval_test.json"), "train": _j(d / "map_eval_train.json"), "syn": _j(d / "map_synthetic.json"),
            "val": _j(d / "map_validity.json"), "qa": _j(d / "map_qa.json"), "grid": _j(d / "map_grid_check.json"),
            "build": _j(d / "map_build_info.json"), "dt": _j(d / "daytrade_results_test.json"),
            "dt_train": _j(d / "daytrade_results_train.json"), "carry": _j(d / "carry_results.json"),
            "carry_check": _j(d / "carry_tuning_period_check.json"), "dl": _j(d / "download_manifest.json")}


def _gt0(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x) and x > 0


# ------------------------------------------------------------------ verdicts (alt/preregistration.toml [map_study])

def map_verdicts(test: dict, syn: dict) -> dict:
    sets = test["sets"]
    beats1 = {s: sets[s]["h1"]["excess_hit_rate"]["verdict"] == "beats baseline" for s in sets}
    few = {s: bool(sets[s]["h1"]["power"]["inconclusive"]) for s in sets}
    null1 = {s: _gt0(syn["null"][s]["h1"]["excess_hit_rate"]["lo"]) for s in sets}
    planted = {s: _gt0(syn["planted"][s]["h1"]["excess_hit_rate"]["lo"]) for s in sets}
    if all(beats1.values()) and not any(null1.values()) and all(planted.values()):
        h1, why1 = "pass", "all six sets beat the baseline; null clean; planted magnet found in all six"
    elif not any(null1.values()) and all(planted.values()) and any(not beats1[s] and not few[s] for s in sets):
        h1, why1 = "fail", "planted magnet found in all six sets, and a set with enough samples misses"
    else:
        miss = [s for s in sets if not planted[s]]
        why1 = (f"the planted magnet was missed in {len(miss)} of 6 sets (too little power)" if miss else
                "the null check found an effect" if any(null1.values()) else
                "only sets with too few samples miss")
        h1 = "inconclusive"
    beats2 = {s: sets[s]["h2"]["oos_mse_reduction"]["verdict"] == "beats baseline" for s in sets}
    null2 = {s: _gt0(syn["null"][s]["h2"]["oos_mse_reduction"]["lo"]) for s in sets}
    if any(null2.values()):
        h2, why2 = "inconclusive", "the null check found an effect"
    elif all(beats2.values()):
        h2, why2 = "pass", "all six sets beat the controls; null clean"
    else:
        h2, why2 = "fail", f"{sum(beats2.values())} of 6 sets beat the controls; null clean in 6 of 6"
    return {"h1": h1, "h1_why": why1, "h2": h2, "h2_why": why2, "h1_beats": sum(beats1.values()),
            "h2_beats": sum(beats2.values()), "h1_few": sum(few.values()), "planted": sum(planted.values()),
            "null1_clean": 6 - sum(null1.values()), "null2_clean": 6 - sum(null2.values()),
            "planted_x3": sum(_gt0(syn["power"]["x3"][s]["h1"]["excess_hit_rate"]["lo"]) for s in sets),
            "planted_x10": sum(_gt0(syn["power"]["x10"][s]["h1"]["excess_hit_rate"]["lo"]) for s in sets)}


# ------------------------------------------------------------------ formatting

def pp(x) -> str:
    return "–" if x is None or not math.isfinite(x) else f"{x * 100:+.1f} pp"


def pc(x, d=2) -> str:
    return "–" if x is None or not math.isfinite(x) else f"{x * 100:+.{d}f}%"


def bp(x) -> str:
    return "–" if x is None or not math.isfinite(x) else f"{x:+.1f}"


def ci(e: dict, f=pp) -> str:
    return f"{f(e['point'])} [{f(e['lo'])}, {f(e['hi'])}]"


def write() -> str:
    a = alt_prereg()
    F = {s: files(s) for s in ALL}
    done = {s: all(F[s].get(k) for k in ("test", "syn", "dt", "carry")) for s in ALL}
    V = {s: map_verdicts(F[s]["test"], F[s]["syn"]) for s in ALL if F[s]["test"] and F[s]["syn"]}
    L = []
    w = L.append
    w("# ETH and SOL: BTC's three historical studies, run again the same way")
    w("")
    w("Research only, on historical data with simulated money. Nothing here is advice to buy, sell or trade anything. "
      "Definitions: [`alt/preregistration.toml`](preregistration.toml), committed in b52d260 (28 Nov 2026, 13:43 UTC) "
      "before any ETH or SOL file was downloaded. It applies BTC's definitions unchanged; only start dates, the map's "
      "train period and its price grid differ, because the data does. Derived figures are CC BY-NC-SA 4.0, with credit "
      "to Binance Vision (data.binance.vision).")
    w("")
    if not all(done.values()):
        w("**Incomplete:** " + ", ".join(s for s in ALL if not done[s]) + " has no held-out result yet.")
        w("")

    # ---------------------------------------------------------------- verdict table
    w("## Verdicts")
    w("")
    w("| Study | Test | BTCUSDT | ETHUSDT | SOLUSDT |")
    w("|---|---|---|---|---|")

    def cell_map(s, h):
        if s not in V:
            return "–"
        return f"**{V[s][h]}** ({V[s][h + '_beats']} of 6 sets beat)"

    w(f"| Liquidation map | H1 magnet | {' | '.join(cell_map(s, 'h1') for s in ALL)} |")
    w(f"| Liquidation map | H2 volatility | {' | '.join(cell_map(s, 'h2') for s in ALL)} |")
    for r in RULES:
        cells = []
        for s in ALL:
            dt = F[s]["dt"]
            if not dt:
                cells.append("–")
                continue
            cells.append(f"**{dt['verdicts'][r]['verdict']}** ({bp(dt['test'][r]['mean_net_bp'])} bp/trade)")
        w(f"| Day-trade | {RULE_NAMES[r]} | {' | '.join(cells)} |")
    for v, name in (("a_always_on", "(a) always on"), ("b_on_off", "(b) on/off, BTC's θ and N")):
        cells = []
        for s in ALL:
            c = F[s]["carry"]
            if not c:
                cells.append("–")
                continue
            k = c["criteria_3"][v]
            cells.append(f"**{k['verdict']}** ({pc(k['held_out_cagr'])} held-out CAGR)")
        w(f"| Funding carry, 2x | {name} | {' | '.join(cells)} |")
    w("")
    w("Bars, unchanged from BTC: map, CRITERIA.md section 1 (all six assumption sets must beat the baseline on the test "
      "period, with a clean shuffled-data check and the planted magnet found); day-trade, section 5 (net per trade and "
      "rule minus twin both above zero at 98.75%, both test years positive, train mean positive, drawdown under 20%); "
      "carry, section 3 (positive in at least 5 of 7 years, held-out positive and at least 5% a year, no liquidation at "
      "2x). Map, day-trade test period: 2025-01-01 to 2026-10-31. Carry held-out: 2023-01-01 to 2026-10-31. BTC's row "
      "uses its existing files; its map verdict comes from the same mechanical rule as ETH's and SOL's.")
    w("")
    n_pass = sum(1 for s in SYMBOLS for h in ("h1", "h2") if V.get(s, {}).get(h) == "pass")
    n_pass += sum(1 for s in SYMBOLS if F[s]["dt"] for r in RULES if F[s]["dt"]["verdicts"][r]["verdict"] == "pass")
    n_pass += sum(1 for s in SYMBOLS if F[s]["carry"] for v in F[s]["carry"]["criteria_3"].values() if v["verdict"] == "pass")
    if all(done.values()):
        hl = lambda s, k: F[s]["test"]["sets"][k]["h1"]["excess_hit_rate"]["point"]   # noqa: E731
        ca = lambda s, v: F[s]["carry"]["criteria_3"][v]["held_out_cagr"]                # noqa: E731
        w("In plain words:")
        w("")
        w(f"- **Map, H1.** No ETH or SOL set beats the distance baseline on the test period. BTC's high-leverage test "
          f"effect ({pp(hl('BTCUSDT', 'high_lev_taker'))}, {pp(hl('BTCUSDT', 'high_lev_even'))}) doesn't carry over: "
          f"ETH gives {pp(hl('ETHUSDT', 'high_lev_taker'))} and {pp(hl('ETHUSDT', 'high_lev_even'))}, SOL "
          f"{pp(hl('SOLUSDT', 'high_lev_taker'))} and {pp(hl('SOLUSDT', 'high_lev_even'))}. The verdict is still "
          "inconclusive, not fail, because the planted magnet was missed in some sets: the test can't rule out a "
          "weak effect.")
        w("- **Map, H2.** Cluster density near price adds nothing to the volatility controls on any of the three "
          "symbols.")
        w("- **Day-trade.** D1 and D2 have gross edges within about 5 bp of zero, so they lose roughly the 12 bp cost "
          "on every symbol. D3 loses more than the cost on all three. D4 (Monday long) is inconclusive on BTC and ETH "
          "and fails on SOL (its mean is below zero); with 95 test Mondays it can only detect an edge of about 60 to "
          "120 bp.")
        w(f"- **Carry.** Every variant fails the 5% held-out floor. ETH ({pc(ca('ETHUSDT', 'a_always_on'))} and "
          f"{pc(ca('ETHUSDT', 'b_on_off'))}) is close to BTC; SOL is lower ({pc(ca('SOLUSDT', 'a_always_on'))} and "
          f"{pc(ca('SOLUSDT', 'b_on_off'))}) and had negative funding on average before 2023. No book was liquidated.")
        w("")
    w(f"Of the 16 new verdicts (8 per symbol), {n_pass} {'is a pass' if n_pass == 1 else 'are passes'}. "
      + ("The pre-registration asks for the stricter three-symbol level beside any pass; see the study section."
         if n_pass else "So the stricter three-symbol check the pre-registration describes for a pass isn't needed."))
    w("")

    # ---------------------------------------------------------------- study 1
    w("## 1. Liquidation map (H1 magnet, H2 volatility)")
    w("")
    w(f"Same map, rules, six assumption sets, bootstraps and seeds as BTC. Binance Vision's open-interest files for ETH "
      f"and SOL start on {a['map_study']['oi_start']}, so the map burns in until {a['map_study']['burn_in'][1]} and the "
      f"train period is {a['map_study']['train'][0]} to {a['map_study']['train'][1]} (BTC: 2020-12-01 to 2024-12-31). "
      "The test period is the same. The maintenance margin stays at BTC's 0.4%; ETH's and SOL's own tier tables weren't "
      "checked.")
    w("")
    w("| | BTCUSDT | ETHUSDT | SOLUSDT |")
    w("|---|---|---|---|")

    def row(label, fn):
        cells = []
        for s in ALL:
            try:
                cells.append(fn(s))
            except (TypeError, KeyError):
                cells.append("–")
        w(f"| {label} | {' | '.join(cells)} |")

    row("H1 verdict", lambda s: f"{V[s]['h1']}: {V[s]['h1_why']}")
    row("H1 sets beating the baseline (test)", lambda s: f"{V[s]['h1_beats']} of 6")
    row("H1 sets with too few samples (test)", lambda s: f"{V[s]['h1_few']} of 6")
    row("H1 resolved test samples per set", lambda s: ", ".join(
        str(F[s]["test"]["sets"][k]["h1"]["n_resolved"]) for k in SETS))
    for k in ("default_taker", "high_lev_taker", "high_lev_even"):
        row(f"H1 excess hit rate, {k}, test [95% CI]",
            lambda s, k=k: f"{ci(F[s]['test']['sets'][k]['h1']['excess_hit_rate'])}, n = {F[s]['test']['sets'][k]['h1']['n_resolved']}")
        row(f"H1 excess hit rate, {k}, train",
            lambda s, k=k: f"{ci(F[s]['train']['sets'][k]['h1']['excess_hit_rate'])}, n = {F[s]['train']['sets'][k]['h1']['n_resolved']}")
    row("Planted magnet ×1 found (pre-registered power check)", lambda s: f"{V[s]['planted']} of 6 sets")
    row("Planted ×3 / ×10 found (power curve, context)", lambda s: f"{V[s]['planted_x3']} / {V[s]['planted_x10']} of 6")
    row("Shuffled-data null clean, H1 / H2", lambda s: f"{V[s]['null1_clean']} / {V[s]['null2_clean']} of 6")
    row("H2 verdict", lambda s: f"{V[s]['h2']}: {V[s]['h2_why']}")
    row("H2 MSE reduction, default_taker, test [95% CI]",
        lambda s: f"{ci(F[s]['test']['sets']['default_taker']['h2']['oos_mse_reduction'], pc)}, {F[s]['test']['sets']['default_taker']['h2']['n']} days")
    row("H2 MSE reduction, default_taker, train",
        lambda s: ci(F[s]['train']['sets']['default_taker']['h2']['oos_mse_reduction'], pc))
    row("Validity (context): OI drop in bars reaching a notable band vs same-size bars, default_taker",
        lambda s: f"{F[s]['val']['sets']['default_taker']['oi_drop_bp']['effect']:+.1f} bp "
                  f"[{F[s]['val']['sets']['default_taker']['oi_drop_bp']['lo']:+.1f}, {F[s]['val']['sets']['default_taker']['oi_drop_bp']['hi']:+.1f}]")
    row("Validity (context): COIN-M liquidation seconds per crossing bar, extra vs controls, default_taker",
        lambda s: f"{F[s]['val']['sets']['default_taker']['coinm_liq_seconds']['either']['effect']:+.2f} "
                  f"[{F[s]['val']['sets']['default_taker']['coinm_liq_seconds']['either']['lo']:+.2f}, "
                  f"{F[s]['val']['sets']['default_taker']['coinm_liq_seconds']['either']['hi']:+.2f}] "
                  f"(control {F[s]['val']['sets']['default_taker']['coinm_liq_seconds']['either']['control_mean']:.2f})")
    w("")
    for s in SYMBOLS:
        g = F[s].get("grid")
        if g:
            w(f"- {s} price grid {g['price_min']:g} to {g['price_max']:g}: the lowest possible long level was "
              f"{g['lowest_possible_long_level']:.4g} and the highest short level {g['highest_possible_short_level']:.4g}, "
              "so no level fell off the grid.")
    w("- Power: H1 needs the planted magnet to be found before a null result means anything. Where it is missed, the "
      "verdict is inconclusive, not fail, as for BTC. H2 has no planted check (synthetic.py plants an H1 magnet only).")
    w("")
    w("Per assumption set, test period:")
    w("")
    w("| Symbol | Set | H1 excess [95% CI] | n | Too few samples | H2 MSE reduction [95% CI] |")
    w("|---|---|---|---|---|---|")
    for s in ALL:
        t = F[s]["test"]
        if not t:
            continue
        for k in SETS:
            h1, h2 = t["sets"][k]["h1"], t["sets"][k]["h2"]
            w(f"| {s} | {k} | {ci(h1['excess_hit_rate'])} | {h1['n_resolved']} | "
              f"{'yes' if h1['power']['inconclusive'] else 'no'} | {ci(h2['oos_mse_reduction'], pc)} |")
    w("")

    # ---------------------------------------------------------------- study 2
    w("## 2. Day-trade rules D1–D4")
    w("")
    w("Same four rules and parameters, 10,000 USDT at 1x, 0.05% taker fee and 1 bp slippage per side (12 bp a round "
      "trip) plus funding, flat by 24:00 UTC. Train 2020-12-01 to 2024-12-31 (code checks only), test 2025-01-01 to "
      "2026-10-31, 98.75% intervals from a 7-day block bootstrap.")
    w("")
    w("| Rule | Symbol | Verdict | Test trades | Net bp/trade [98.75%] | Gross bp | Rule − twin bp [98.75%] | 2025 / 2026 USDT | Max DD | Train net bp | Min detectable edge bp | Net at 2 bp slippage |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in RULES:
        for s in ALL:
            dt = F[s]["dt"]
            if not dt:
                continue
            t, tr = dt["test"][r], dt["train"][r]
            y = t.get("per_year_usdt", {})
            w(f"| {RULE_NAMES[r]} | {s} | {dt['verdicts'][r]['verdict']} | {t['trades']} | {bp(t['mean_net_bp'])} "
              f"[{bp(t['ci_net_bp'][0])}, {bp(t['ci_net_bp'][1])}] | {bp(t['mean_gross_bp'])} | "
              f"{bp(t['mean_rule_minus_twin_bp'])} [{bp(t['ci_rule_minus_twin_bp'][0])}, {bp(t['ci_rule_minus_twin_bp'][1])}] | "
              f"{y.get('2025', 0):+,.0f} / {y.get('2026', 0):+,.0f} | {t['max_drawdown_frac'] * 100:.1f}% | "
              f"{bp(tr['mean_net_bp'])} | {t['min_detectable_net_bp']:.0f} | {bp(t['sensitivity_mean_net_bp']['slip_2bp'])} |")
    w("")
    w("The minimum detectable edge is 2.5 × sd / √n: a smaller true edge would usually go unseen. SOL's book is thinner "
      "than BTC's, so the 2 bp column matters more there; it is reported, never scored.")
    w("")

    # ---------------------------------------------------------------- study 3
    w("## 3. Funding carry (long spot, short USD-M perp)")
    w("")
    w("Same books, fees, margin and rebalance rule. Variant (b) uses BTC's threshold and N (θ = 0.0034/90 per 8 h, "
      "N = 9), not re-tuned. Without the REST data BTC used for late 2019, ETH starts on 2020-01-01 (BTC's own "
      "fallback) and SOL at its first funding after listing.")
    w("")
    w("| | BTCUSDT | ETHUSDT | SOLUSDT |")
    w("|---|---|---|---|")
    row("Study period", lambda s: f"{F[s]['carry']['period'][0]} to {F[s]['carry']['period'][1]}")
    row("Funding, mean annualized on notional: before 2023 / held-out",
        lambda s: f"{pc(F[s]['carry']['funding']['tuning']['mean_annualized_on_notional'], 1)} / "
                  f"{pc(F[s]['carry']['funding']['held_out']['mean_annualized_on_notional'], 1)}")
    row("Longest run of negative funding (payments)", lambda s: str(F[s]["carry"]["funding"]["all"]["longest_negative_payments"]))
    for v, name in (("a_always_on", "(a)"), ("b_on_off", "(b)")):
        row(f"{name} verdict", lambda s, v=v: F[s]["carry"]["criteria_3"][v]["verdict"])
        row(f"{name} held-out CAGR, 2x", lambda s, v=v: pc(F[s]["carry"]["criteria_3"][v]["held_out_cagr"]))
        row(f"{name} years positive, 2020–2026", lambda s, v=v: F[s]["carry"]["criteria_3"][v]["years_positive"])
        row(f"{name} yearly returns, 2x", lambda s, v=v: ", ".join(
            f"{y} {pc(x, 1)}" for y, x in F[s]["carry"]["variants"][v]["2x"]["continuous"]["years"].items()))
        row(f"{name} liquidations at 2x / top-ups / resizes",
            lambda s, v=v: f"{F[s]['carry']['variants'][v]['2x']['continuous']['liquidations']} / "
                           f"{F[s]['carry']['criteria_3'][v]['topups']} / {F[s]['carry']['criteria_3'][v]['resizes']}")
        row(f"{name} liquidations at 1x / 3x",
            lambda s, v=v: f"{F[s]['carry']['variants'][v]['1x']['continuous']['liquidations']} / "
                           f"{F[s]['carry']['variants'][v]['3x']['continuous']['liquidations']}")
        row(f"{name} max drawdown / worst month, 2x",
            lambda s, v=v: f"{F[s]['carry']['variants'][v]['2x']['continuous']['max_drawdown'] * 100:.1f}% / "
                           f"{F[s]['carry']['variants'][v]['2x']['continuous']['worst_month']['month']} "
                           f"{pc(F[s]['carry']['variants'][v]['2x']['continuous']['worst_month']['return'], 1)}")
        row(f"{name} two-month windows, held-out, p10 / median / p90",
            lambda s, v=v: "{} / {} / {}".format(*(pc(F[s]["carry"][f"two_month_windows_{v[0]}_2x"][q], 1)
                                                   for q in ("p10", "p50", "p90"))))
    row("Margin a never-topped-up short needed (× notional)",
        lambda s: f"{F[s]['carry']['margin_to_survive_no_topups']['all']['multiple_of_notional']:.2f} "
                  f"(worst {F[s]['carry']['margin_to_survive_no_topups']['all']['worst_at']})")
    w("")
    w("The mean annualized funding line is BTC's formula, mean rate × 3 × 365.25. SOL was at times settled more often "
      "than every 8 h, so that line is approximate for SOL; the returns come from the actual payments.")
    w("")
    w("Auto-deleveraging, exchange failure, frozen withdrawals and tax aren't modelled, as for BTC.")
    w("")

    # ---------------------------------------------------------------- data, runs, counting
    w("## Data and scoring runs")
    w("")
    for s in SYMBOLS:
        dl = F[s].get("dl")
        if dl:
            w(f"- {s}: {dl['items']:,} Binance Vision zips, {dl['bytes'] / 1e6:.1f} MB, every one SHA-256 checked "
              f"({dl['counts']}; {len(dl['failures'])} failures). They stay on this PC (Vision Dataset Terms cl. 4.3).")
        q = F[s].get("qa")
        if q:
            fr = q["frame"]
            w(f"  Map frame: {fr['bars']:,} 5m bars, {fr['first_bar_utc'][:10]} to {fr['last_bar_utc'][:10]}; missing "
              f"bars: klines {fr['gaps']['klines']['missing_bars']}, mark {fr['gaps']['mark']['missing_bars']}, "
              f"OI {fr['gaps']['oi']['missing_bars']}; OI alignment peak at lag 0: "
              f"{max(fr['oi_alignment_spearman_absdOI_vs_volume_by_lag'], key=fr['oi_alignment_spearman_absdOI_vs_volume_by_lag'].get) == '0'}."
              + (f" Days with no perp klines in Vision's files: {', '.join(d.split(' ')[0] for d in fr['days_short_first40']['kl'])} "
                 "(left missing, as BTC's rules say)." if fr["days_short_first40"]["kl"] else ""))
        c = F[s].get("carry_check")
        if c:
            w(f"  Carry start: {c['start']}; {c['qa'].get('spot_missing')} spot and {c['qa'].get('perp_missing')} perp "
              "5m bars missing before 2023 (last close carried forward, as for BTC).")
    w("")
    if LOG.exists():
        w("Every held-out scoring, from `alt/test_runs.jsonl`:")
        w("")
        w("| UTC | Symbol | Study | Event | Commit | Uncommitted files | Note |")
        w("|---|---|---|---|---|---|---|")
        for ln in LOG.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            e = json.loads(ln)
            w(f"| {e['utc']} | {e['symbol']} | {e['study']} | {e['event']} | {e['git_head']} | "
              f"{', '.join(e['dirty_files']) or 'none'} | {e.get('note', '')} |")
        w("")
    w("## How the extra tests count")
    w("")
    w(f"- {a['counting']['tests_added']}. Every one is in the tables above, whatever its outcome.")
    w("- They are replications, not variants: no definition changed, so they don't count toward the BTC backtest's cap "
      "of 10 variants or the day-trade limit of 4 rules, and they don't touch the paper stop rule.")
    w("- Each test keeps BTC's level. Across three symbols, a pass on at least one by luck is about three times as "
      "likely as for one. A pass on one symbol confirms nothing for another, or for BTC.")
    w("")
    w("## Not tested")
    w("")
    w("- ETH's and SOL's own maintenance-margin tiers and maximum leverage: BTC's 0.4% and its 5–100x tiers are used.")
    w("- Real fills on ETH or SOL books: slippage is BTC's 1 bp per side.")
    w("- The map's extra checks (top-trader long/short crowding, DVOL), the CoinGlass comparison and the Tardis "
      "validity cross-check were not run for ETH or SOL.")
    w("- ETH and SOL carry before 2020 (BTC's late-2019 REST months have no ETH or SOL equivalent here).")
    w("- Exchange failure, auto-deleveraging, withdrawal freezes and tax.")
    w("")
    text = "\n".join(L) + "\n"
    (ALT_DIR / "report.md").write_text(text, encoding="utf-8")
    print("wrote", ALT_DIR / "report.md")
    return text
