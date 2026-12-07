"""Write carry/report.md, carry/results.json and carry/nav.png from the scoring run (backtest --period all)."""
from __future__ import annotations

import json

import numpy as np

from ..config import ROOT
from .backtest import OUT_DIR, jdefault

DEST = ROOT / "carry"


def pct(x, d=1) -> str:
    return "–" if x is None else f"{x * 100:+.{d}f}%"


def write_report(res: dict, pre: dict) -> None:
    DEST.mkdir(exist_ok=True)
    (DEST / "results.json").write_text(json.dumps(res, indent=1, default=jdefault))
    try:
        tun = json.loads((OUT_DIR / "tuning.json").read_text())
    except OSError:
        tun = None
    L = f"{float(pre['scored_leverage']):g}x"
    va = res["variants"]
    years = sorted({y for v in va.values() for y in v[L]["continuous"]["years"]})
    lines = [
        "# Funding carry, historical backtest: BTCUSDT on Binance",
        "",
        "Simulated, paper only, and not advice to buy or trade anything. Definitions: `carry/preregistration.toml`. "
        "Pass bar: `CRITERIA.md` section 3. Method: `docs/carry.md`.",
        f"Data: Binance Vision (spot and USDⓈ-M perp 5m klines, mark-price klines, funding history)"
        f"{', plus Binance public REST for Sep-Dec 2019 (no checksum, flagged)' if res['qa'].get('funding_rest_rows') else ''}. "
        "Derived figures are CC BY-NC-SA 4.0, credit Binance Vision.",
        "",
        f"Period {res['period'][0]} to {res['period'][1]} UTC. Held-out {res['held_out'][0]} to {res['held_out'][1]}. "
        f"Scored run {res['run_utc']} at commit {res['git_head']}. Every scoring run is listed in `out/carry_test_runs.jsonl`.",
        "",
        f"Data checks: {res['qa']['bars']:,} 5m bars; {res['qa']['spot_missing']} spot bars missing (last close carried "
        f"forward); {res['qa']['mark_missing']:,} bars without a mark-price kline (Vision's mark data starts "
        "late Dec 2019 and REST has little before that), where the perp's last-price high stands in for the mark "
        "high in the liquidation test (it spikes at least as far, so this is conservative); "
        f"{res['qa']['funding_rest_rows']} of {res['qa']['funding_rows']:,} funding rows from REST.",
        "",
        "## Verdicts (CRITERIA section 3, thresholds accepted by the owner on 27 Nov 2026, 2x book)",
        "",
        "| Variant | Years positive (2020-2026) | Held-out return positive | Held-out CAGR | No liquidation at 2x | Top-ups / resizes | Verdict |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, c in res["criteria_3"].items():
        lines.append(f"| {name} | {c['years_positive']} | {'yes' if c['held_out_positive'] else 'no'} | "
                     f"{pct(c['held_out_cagr'], 2)} | {'yes' if c['no_liquidation_2x'] else 'no'} | "
                     f"{c['topups']} / {c['resizes']} | **{c['verdict']}** |")
    lines += ["", "A pass means the historical test cleared its pre-set bar. It says nothing about exchange failure, "
              "future crowding, tax, or simply holding BTC.", "",
              f"## Returns on total capital, {L} book (after fees, slippage, funding, basis in and out)", "",
              "| Variant | " + " | ".join(years) + " | Held-out CAGR | Worst month | Max drawdown |",
              "|---|" + "---|" * (len(years) + 3)]
    for name, v in va.items():
        c, h = v[L]["continuous"], v[L]["held_out"]
        lines.append(f"| {name} | " + " | ".join(pct(c["years"].get(y)) for y in years)
                     + f" | {pct(h['cagr'], 2)} | {c['worst_month']['month']} {pct(c['worst_month']['return'], 2)} | "
                     f"{pct(-c['max_drawdown'], 2)} ({c['max_drawdown_at']}) |")
    first = years[0] if years else ""
    lines += ["", f"{first} is a part year and isn't scored. 2026 runs to 31 Oct. Years are from one continuous book "
              "opened at the start; the held-out column is a fresh book opened 1 Jan 2023 (entry and exit costs included).",
              "", "## Margin risk by short leverage", "",
              "| Variant | Leverage | Rule: top-ups (USDT) | Rule: resizes | Rule: liquidations | No top-ups: liquidations | First liquidation without top-ups | Largest extra margin that would have prevented one |",
              "|---|---|---|---|---|---|---|---|"]
    for name, v in va.items():
        for lev, x in v.items():
            c, n = x["continuous"], x["no_topups"]
            ev = c["liq_events"] + n["liq_events"]
            extra = max((e["extra_margin_needed"] or 0) for e in ev) if ev else None
            lines.append(f"| {name} | {lev} | {c['topups']} ({c['topup_usdt']:,.0f}) | {c['resizes']} | {c['liquidations']} | "
                         f"{n['liquidations']} | {n['liq_events'][0]['utc'] if n['liq_events'] else '–'} | "
                         f"{'–' if extra is None else f'{extra:,.0f} USDT'} |")
    ms_ = res.get("margin_to_survive_no_topups", {})
    for span, x in ms_.items():
        lines.append("")
        lines.append(f"Without any top-ups ({span}): a short opened at {x['entry_px']:,.0f} needed initial margin of "
                     f"**{x['multiple_of_notional']:.2f}x its notional** to stay alive to the end (funding received "
                     f"counted), worst at {x['worst_at']} (mark high {x['mark_high_there']:,.0f}). "
                     "At 1x, 2x and 3x it has 1, 0.5 and 0.33x.")
    lines += ["", "Rule = the pre-registered check at every funding time (top up from the reserve at lev >= L+1, "
              "resize when the reserve runs out). No top-ups = the short is never touched after entry, re-opened at "
              "the next check after each liquidation. Liquidation is tested on every 5m mark-price high. "
              "Extra margin = how much more margin the short needed at the worst mark high before the next check.", "",
              "## Funding", "", "| Span | Payments | Negative share | Mean, annualized on notional | Longest negative run |",
              "|---|---|---|---|---|"]
    for span, f in res["funding"].items():
        run = (f"{f['longest_negative_payments']} payments ({f.get('longest_negative_days', 0)} days, "
               f"{f.get('longest_negative_from', '')} to {f.get('longest_negative_to', '')})")
        lines.append(f"| {span} | {f['payments']} | {pct(f['negative_share'])} | {pct(f['mean_annualized_on_notional'], 2)} | {run} |")
    lines += ["", "## Two-month windows (feeds the live agreement check, CRITERIA section 4)", "",
              "2x, a fresh book opened every day in the held-out period and held 61 days, simple-annualized "
              "(entry and exit costs included).", "",
              "| Variant | Windows | 10th pct | Median | 90th pct | Below 5% a year | Negative |", "|---|---|---|---|---|---|---|"]
    for v in ("a", "b"):
        w = res.get(f"two_month_windows_{v}_2x")
        if w:
            lines.append(f"| {v} | {w['n']} | {pct(w['p10'], 2)} | {pct(w['p50'], 2)} | {pct(w['p90'], 2)} | "
                         f"{pct(w['share_below_5pct'], 0)} | {pct(w['share_negative'], 0)} |")
    lines.append("")
    if tun:
        lines += [f"## Variant (b): threshold and N, picked on the tuning period only ({tun['period'][0]} to {tun['period'][1]})",
                  "", f"Picked: {tun['pick']['theta_name']} (theta {tun['pick']['theta']:.6f} per 8 h), N = {tun['pick']['N']}. "
                  "All 15 combinations, 2x book, tuning period:", "",
                  "| theta | N | CAGR | Trades | Max drawdown |", "|---|---|---|---|---|"]
        for g in tun["grid"]:
            lines.append(f"| {g['theta_name']} ({g['theta']:.6f}) | {g['N']} | {pct(g['cagr'], 2)} | {g['trades']} | {pct(-g['max_drawdown'], 2)} |")
        lines.append("")
    lines += ["## What this backtest can't capture", "",
              "- **Exchange failure or frozen withdrawals.** This is the biggest risk. In Nov 2022, FTX froze withdrawals, "
              "and carry traders there lost both legs at once, whatever the funding paid. A backtest on the exchange's own data "
              "can't price that.",
              "- **Auto-deleveraging (ADL).** In a crash, Binance can close profitable positions against bankrupt ones. "
              "A hedged short is in profit in a crash, so it can be closed and the spot leg left unhedged. That's not modelled.",
              "- **Crowding.** When more capital runs this trade, funding falls. Past rates are no promise of future ones.",
              "- **Tax.** Not included. Funding and the closing of each leg may be taxed differently.",
              "- **Fills.** There are no historical order books, so each fill is the 5m close plus 1 bp. That's fine for "
              "10,000 USDT on BTCUSDT; it is not fine for size.",
              "- **Fees.** Today's VIP0 fees are used for every year. The futures rate is from Binance's FAQ, because the "
              "live table didn't render on 27 Nov 2026.",
              "- **Margin mode.** The short is isolated margin with a separate USDT reserve. Portfolio margin would use the spot "
              "BTC as collateral and tie up less capital, but that's a different account type.", "",
              "![NAV](nav.png)", ""]
    (DEST / "report.md").write_text("\n".join(lines), encoding="utf-8")
    _chart(pre)


def _chart(pre: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=110)
    cap = float(pre["capital_usdt"])
    for name, color in (("a_always_on", "#2f5fa8"), ("b_on_off", "#c26a00")):
        p = OUT_DIR / f"nav_{name}_2x.npz"
        if not p.exists():
            continue
        z = np.load(p)
        t = z["t"][::288].astype("datetime64[ms]")
        ax.plot(t, z["nav"][::288] / cap, label=name.replace("_", " "), color=color, lw=1.6)
    ax.axhline(1, color="#888", lw=0.8)
    ax.set_ylabel("NAV / starting capital (if closed that day)")
    ax.set_title("Funding carry, BTCUSDT, 2x short, after all costs (simulated)")
    ax.legend(frameon=False)
    ax.grid(alpha=0.25)
    fig.text(0.01, 0.01, "Data: Binance Vision, CC BY-NC-SA 4.0. Paper backtest, not advice.", fontsize=7, color="#666")
    fig.tight_layout()
    fig.savefig(DEST / "nav.png")
    plt.close(fig)
