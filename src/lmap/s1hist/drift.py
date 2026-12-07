"""`python -I -X utf8 -m lmap.s1hist.drift`: average price drift after S1 signals, train period only (exploration).

Asked by the owner on 28 Nov 2026: does holding S1 longer help on average? No verdict, no
pre-registration change. Loads 1m data through 2024-12-31 only (lmap.s1hist.data.load), so no test-period bar
is read.

Signals: V0 (|z| >= 3) and V1 (|z| >= 4) of s1hist, book-free 1m taker flow, every signal bar counted (no position
or cooldown blocking). A signal at the close of bar t enters at the open of bar e = t + 1 (time T). The drift at
horizon h is s x (C[e + h - 1] / O[e] - 1): the close h minutes after T, in the signal's direction, before any cost.
No target or stop. Only signals whose 240-minute window ends inside the train period are used, the same set at
every horizon; a horizon whose close bar is missing is left out for that signal.

Twin: one random direction per signal (numpy default_rng(0)), same entry and path. Intervals: 95% bootstrap over
whole UTC days of entry (2000 reps, seed 0), and as a check moving blocks of 7 days. Writes
out/s1hist_drift_train.json, s1hist/drift_train.png and s1hist/drift_train_splits.png; the text is
s1hist/drift_train.md.

Splits (the owner's follow-up question), fixed before any split result:
  volatility: realised volatility of the 1m log close returns over the 24 h up to the signal bar's close (bars
              t - 1439 .. t), in terciles; the two cut points are the 1/3 and 2/3 quantiles over every train minute.
  trend:      "with" if the signal's direction has the sign of the 24 h return C[t] / C[t - 1440] - 1, else "against".
  session:    the UTC hour of the entry time T (the signal bar's close): 00-08, 08-16, 16-24.
Each cell keeps its signals' own twin draws. 3 + 2 + 3 = 8 cells per signal set, 16 in all: a cell above costs is a
hypothesis for a pre-registered forward test, never a result.
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

from ..config import OUT, ROOT
from ..live_common import lower_priority
from .data import MIN_MS, load
from .engine import Variant, signals, zscore
from .score import block_bootstrap, period_bounds

TRAIN = ("2020-12-01", "2024-12-31")
HORIZONS = (1, 5, 10, 30, 60, 120, 240)
VARIANTS = (Variant("V0", 3.0, 0, 0, 1), Variant("V1", 4.0, 0, 0, 1))
COST_BP = 12.0
DAY_MS = 86_400_000
JSON_OUT = OUT / "s1hist_drift_train.json"
PNG_OUT = ROOT / "s1hist" / "drift_train.png"
PNG_SPLITS = ROOT / "s1hist" / "drift_train_splits.png"
DAY_MIN = 1440
SPLITS = {"volatility": ("low", "mid", "high"), "trend": ("with", "against"), "session": ("00-08", "08-16", "16-24")}


def regimes(m, lo: int, hi: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Known at the close of bar t: 24 h realised vol (sd of 1m log close returns, bars t-1439..t), the 24 h return
    C[t] / C[t-1440] - 1, and the vol tercile cut points over every train minute lo..hi."""
    import pandas as pd

    c = pd.Series(m.C)
    rv = np.log(c).diff().rolling(DAY_MIN, min_periods=DAY_MIN).std(ddof=1).to_numpy()
    ret24 = (c / c.shift(DAY_MIN) - 1).to_numpy()
    q = np.nanquantile(rv[lo:hi + 1], [1 / 3, 2 / 3])
    return rv, ret24, q


def cell_masks(m, t: np.ndarray, e: np.ndarray, s: np.ndarray, rv, ret24, q) -> dict:
    v, w = rv[t], s * ret24[t]
    hour = ((m.t0 + e * MIN_MS) // 3_600_000) % 24
    return {"volatility": {"low": v < q[0], "mid": (v >= q[0]) & (v < q[1]), "high": v >= q[1]},
            "trend": {"with": w > 0, "against": w <= 0},
            "session": {"00-08": hour < 8, "08-16": (hour >= 8) & (hour < 16), "16-24": hour >= 16}}


def drift_matrix(m, e: np.ndarray) -> np.ndarray:
    """raw (long) return O[e] -> C[e + h - 1] for each horizon, NaN where the close bar is missing."""
    o = m.O[e]
    return np.stack([m.C[e + h - 1] / o - 1 for h in HORIZONS], axis=1)


def summarize(x: np.ndarray, day: np.ndarray, n_days: int) -> dict:
    """Mean in bp per horizon with day-cluster and 7-day-block 95% intervals. x: (signals, horizons)."""
    out = {"n": [], "mean": [], "lo": [], "hi": [], "lo7": [], "hi7": [], "sd": [], "p_up12": [], "p_dn12": []}
    for j in range(x.shape[1]):
        ok = np.isfinite(x[:, j])
        v, d = x[ok, j] * 1e4, day[ok]
        s, n = np.zeros(n_days), np.zeros(n_days)
        np.add.at(s, d, v)
        np.add.at(n, d, 1)
        b1 = block_bootstrap(s, n, block=1, interval=0.95)
        b7 = block_bootstrap(s, n, block=7, interval=0.95)
        out["n"].append(int(v.size))
        out["mean"].append(float(v.mean()) if v.size else np.nan)
        out["lo"].append(b1["lo"])
        out["hi"].append(b1["hi"])
        out["lo7"].append(b7["lo"])
        out["hi7"].append(b7["hi"])
        out["sd"].append(float(v.std(ddof=1)) if v.size > 1 else np.nan)
        out["p_up12"].append(float((v > COST_BP).mean()) if v.size else np.nan)
        out["p_dn12"].append(float((v < -COST_BP).mean()) if v.size else np.nan)
    return out


def compute() -> dict:
    m = load(TRAIN[1], ("perp",))
    lo, hi = period_bounds(m, TRAIN)
    z = {"perp": zscore(m.net["perp"])}
    day0 = (m.t0 + lo * MIN_MS) // DAY_MS
    n_days = (m.t0 + hi * MIN_MS) // DAY_MS - day0 + 1
    hmax = max(HORIZONS)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "period": TRAIN, "horizons_min": HORIZONS,
           "data_qa": m.qa, "variants": {}}
    # unconditional drift: every minute of the train period as a long entry
    e_all = np.arange(lo, hi - hmax + 2)
    e_all = e_all[np.isfinite(m.O[e_all])]
    res["all_minutes_long"] = summarize(drift_matrix(m, e_all), ((m.t0 + e_all * MIN_MS) // DAY_MS - day0).astype(int),
                                        n_days)
    rv, ret24, q = regimes(m, lo, hi)
    res["vol_cut_points_daily_pct"] = [float(x * np.sqrt(DAY_MIN) * 100) for x in q]
    for v in VARIANTS:
        t = signals(m, v, z)
        e = t + 1
        keep = (e >= lo) & (e + hmax - 1 <= hi)
        t, e = t[keep], e[keep]
        s = np.where(z["perp"][t] > 0, 1, -1)
        raw = drift_matrix(m, e)
        day = ((m.t0 + e * MIN_MS) // DAY_MS - day0).astype(int)
        twin_dir = np.random.default_rng(0).choice([-1, 1], size=e.size)
        runs = 1 + int(np.sum(np.diff(t) > 1)) if t.size else 0
        res["variants"][v.name] = {
            "z_min": v.z_min, "signals": int(e.size), "signal_runs_of_consecutive_minutes": runs,
            "signals_per_day": e.size / n_days, "long_share": float((s > 0).mean()),
            "rule": summarize(raw * s[:, None], day, n_days),
            "twin": summarize(raw * twin_dir[:, None], day, n_days),
            "long": summarize(raw[s > 0], day[s > 0], n_days),
            "short": summarize(-raw[s < 0], day[s < 0], n_days),
        }
        cells = {}
        for split, masks in cell_masks(m, t, e, s, rv, ret24, q).items():
            cells[split] = {}
            for name, k in masks.items():
                cells[split][name] = {"signals": int(k.sum()),
                                      "rule": summarize(raw[k] * s[k, None], day[k], n_days),
                                      "twin": summarize(raw[k] * twin_dir[k, None], day[k], n_days)}
            cells[split]["unassigned"] = int(e.size - sum(c["signals"] for c in cells[split].values()))
        res["variants"][v.name]["splits"] = cells
        print(f"{v.name}: {e.size} signals", flush=True)
    return res


def _clean(o):
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: _clean(x) for k, x in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(x) for x in o]
    if isinstance(o, (np.floating, np.integer)):
        return _clean(o.item())
    return o


def table(res: dict) -> str:
    v0, v1 = res["variants"]["V0"], res["variants"]["V1"]
    f = lambda r, j: f"{r['mean'][j]:+.1f} ({r['lo'][j]:+.1f}, {r['hi'][j]:+.1f})"
    rows = ["| Hold | V0 rule | V0 twin | V1 rule | V1 twin | All minutes, long |", "|---|---|---|---|---|---|"]
    for j, h in enumerate(HORIZONS):
        rows.append(f"| {h} min | {f(v0['rule'], j)} | {f(v0['twin'], j)} | {f(v1['rule'], j)} | {f(v1['twin'], j)} | "
                    f"{res['all_minutes_long']['mean'][j]:+.2f} |")
    rows += ["", "| Hold | V0 long | V0 short | V1 long | V1 short |", "|---|---|---|---|---|"]
    for j, h in enumerate(HORIZONS):
        rows.append(f"| {h} min | {f(v0['long'], j)} | {f(v0['short'], j)} | {f(v1['long'], j)} | {f(v1['short'], j)} |")
    rows += ["", "| Hold | V0 sd bp | V0 share > +12 bp | V0 share < -12 bp | V0 7-day-block interval | V1 7-day-block interval |",
             "|---|---|---|---|---|---|"]
    for j, h in enumerate(HORIZONS):
        r0, r1 = v0["rule"], v1["rule"]
        rows.append(f"| {h} min | {r0['sd'][j]:.0f} | {r0['p_up12'][j]:.1%} | {r0['p_dn12'][j]:.1%} | "
                    f"({r0['lo7'][j]:+.1f}, {r0['hi7'][j]:+.1f}) | ({r1['lo7'][j]:+.1f}, {r1['hi7'][j]:+.1f}) |")
    return "\n".join(rows)


def split_tables(res: dict) -> str:
    f = lambda r, j: f"{r['mean'][j]:+.1f} ({r['lo'][j]:+.1f}, {r['hi'][j]:+.1f})"
    key = [HORIZONS.index(h) for h in (10, 60, 240)]
    rows = ["| Split | Cell | V0 signals | V0 10 min | V0 60 min | V0 240 min | V1 signals | V1 10 min | V1 60 min | V1 240 min |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for split, names in SPLITS.items():
        for name in names:
            c0, c1 = res["variants"]["V0"]["splits"][split][name], res["variants"]["V1"]["splits"][split][name]
            rows.append(f"| {split} | {name} | {c0['signals']:,} | " + " | ".join(f(c0["rule"], j) for j in key) +
                        f" | {c1['signals']:,} | " + " | ".join(f(c1["rule"], j) for j in key) + " |")
    for vn in ("V0", "V1"):
        for part in ("rule", "twin"):
            rows += ["", f"{vn} {part}, every hold:", "",
                     "| Split | Cell | " + " | ".join(f"{h} min" for h in HORIZONS) + " |",
                     "|---|---|" + "---|" * len(HORIZONS)]
            for split, names in SPLITS.items():
                for name in names:
                    r = res["variants"][vn]["splits"][split][name][part]
                    rows.append(f"| {split} | {name} | " + " | ".join(f(r, j) for j in range(len(HORIZONS))) + " |")
    return "\n".join(rows)


def plot_splits(res: dict) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    col = {"V0": "#2a78d6", "V1": "#eb6834"}
    x = np.array(HORIZONS, float)
    cut = res["vol_cut_points_daily_pct"]
    sub = {("volatility", "low"): f"24 h vol < {cut[0]:.1f}% a day", ("volatility", "mid"): f"{cut[0]:.1f}–{cut[1]:.1f}% a day",
           ("volatility", "high"): f"≥ {cut[1]:.1f}% a day", ("trend", "with"): "with the 24 h return",
           ("trend", "against"): "against the 24 h return", ("session", "00-08"): "00:00–07:59 UTC",
           ("session", "08-16"): "08:00–15:59 UTC", ("session", "16-24"): "16:00–23:59 UTC"}
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": grid})
    fig, axes = plt.subplots(3, 3, figsize=(12.5, 11), dpi=150, sharey=True, sharex=True, facecolor=surface,
                             gridspec_kw={"wspace": 0.07, "hspace": 0.42})
    for i, (split, names) in enumerate(SPLITS.items()):
        for j in range(3):
            ax = axes[i, j]
            ax.set_facecolor(surface)
            if j >= len(names):
                ax.axis("off")
                continue
            name = names[j]
            ax.set_xscale("log")
            ax.grid(axis="y", color=grid, lw=0.8)
            ax.set_axisbelow(True)
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
            c0, c1 = res["variants"]["V0"]["splits"][split][name], res["variants"]["V1"]["splits"][split][name]
            ax.fill_between(x, c0["twin"]["lo"], c0["twin"]["hi"], color="#c9c8c2", alpha=0.6, lw=0)
            for b in ("lo", "hi"):
                ax.plot(x, c1["twin"][b], color=ink2, lw=0.9, ls=(0, (1, 2)))
            ax.axhline(0, color=ink2, lw=0.9)
            ax.axhline(COST_BP, color=ink, lw=1.3, ls=(0, (5, 3)))
            for vn, c in (("V0", c0), ("V1", c1)):
                r = c["rule"]
                ax.fill_between(x, r["lo"], r["hi"], color=col[vn], alpha=0.15, lw=0, zorder=2)
                ax.plot(x, r["mean"], color=col[vn], lw=1.8, marker="o", ms=5, mec=surface, mew=1.2, zorder=3)
            ax.set_title(f"{split.capitalize()}: {name}  ({sub[(split, name)]})", loc="left", fontsize=10, color=ink,
                         pad=16)
            ax.text(0, 1.015, f"V0 {c0['signals']:,} · V1 {c1['signals']:,} signals", transform=ax.transAxes,
                    color=ink2, fontsize=8.5, va="bottom")
            ax.set_xticks(x)
            ax.set_xticklabels([str(h) for h in HORIZONS])
            ax.minorticks_off()
            ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(3))
            ax.tick_params(labelbottom=True)
            if i == 2 or (i == 1 and j == 2):
                ax.set_xlabel("Minutes held after entry")
        axes[i, 0].set_ylabel("Mean move with the signal, bp")
    leg = axes[1, 2]
    handles = [Line2D([], [], color=col["V0"], lw=1.8, marker="o", ms=5, mec=surface, label="V0  |z| ≥ 3, mean and 95%"),
               Line2D([], [], color=col["V1"], lw=1.8, marker="o", ms=5, mec=surface, label="V1  |z| ≥ 4, mean and 95%"),
               Patch(color="#c9c8c2", label="V0 twin (random direction), 95%"),
               Line2D([], [], color=ink2, lw=0.9, ls=(0, (1, 2)), label="V1 twin, 95% (edges)"),
               Line2D([], [], color=ink, lw=1.3, ls=(0, (5, 3)), label="12 bp round-trip cost")]
    leg.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.0, 1.0), frameon=False, fontsize=9.5, labelcolor=ink)
    leg.text(0.03, 0.02, "16 cells (8 per signal set) × 7 holds:\nsome will look good by chance.\n"
             "Any cell above costs is only a hypothesis\nfor a pre-registered forward test.",
             transform=leg.transAxes, color=ink2, fontsize=9, va="bottom")
    fig.subplots_adjust(top=0.91)
    fig.suptitle("S1 drift by market situation, BTCUSDT perp, train Dec 2020 – Dec 2024, before costs",
                 x=0.06, ha="left", fontsize=12.5, color=ink, y=0.975)
    fig.text(0.06, 0.035, "Shaded: 95% intervals, bootstrap over UTC days. Vol terciles cut over every train minute. "
             "Data: Binance Vision 1m klines, CC BY-NC-SA 4.0.", color=ink2, fontsize=8.5)
    fig.savefig(PNG_SPLITS, facecolor=surface, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)


def plot(res: dict) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # opaque light card (dataviz reference palette), so it reads the same in light and dark viewers
    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    col = {"V0": "#2a78d6", "V1": "#eb6834"}
    x = np.array(HORIZONS, float)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5, "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": grid})
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.2), dpi=170, sharey=True, facecolor=surface,
                             gridspec_kw={"wspace": 0.08})
    panels = [("All signals", [("V0", "rule", "V0  |z| ≥ 3"), ("V1", "rule", "V1  |z| ≥ 4")]),
              ("V0 split by direction", [("V0", "long", "V0 long"), ("V0", "short", "V0 short")])]
    short_lab = {"V0  |z| ≥ 3": "V0", "V1  |z| ≥ 4": "V1"}
    for k, (ax, (title, series)) in enumerate(zip(axes, panels)):
        ax.set_facecolor(surface)
        ax.set_xscale("log")
        ax.grid(axis="y", color=grid, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        tw = res["variants"]["V0"]["twin"]
        ax.fill_between(x, tw["lo"], tw["hi"], color="#c9c8c2", alpha=0.55, lw=0, label="Random direction, 95% (V0 entries)")
        ax.axhline(0, color=ink2, lw=0.9)
        ax.axhline(COST_BP, color=ink, lw=1.4, ls=(0, (5, 3)))
        ax.text(x[0], COST_BP + 0.5, "12 bp round-trip cost (fees + slippage)", color=ink, fontsize=9.5, va="bottom")
        if k == 1:                            # BTC's own drift over the same windows, every train minute
            base = np.array(res["all_minutes_long"]["mean"])
            for sgn in (1, -1):
                ax.plot(x, sgn * base, color=ink2, lw=1.1, ls=(0, (1, 2)), zorder=2.5,
                        label="BTC's drift over every train minute, long / short" if sgn > 0 else None)
        ends = [res["variants"][vn][key]["mean"][-1] for vn, key, _ in series]
        for i, (vn, key, lab) in enumerate(series):
            r = res["variants"][vn][key]
            c = col[vn]                       # colour follows the variant; dash and marker give the direction
            ls, mk = ("-", "o") if key in ("rule", "long") else ((0, (4, 2)), "s")
            ax.plot(x, r["mean"], color=c, lw=2, ls=ls, marker=mk, ms=6.5, mec=surface, mew=1.5, label=lab, zorder=3)
            ax.fill_between(x, r["lo"], r["hi"], color=c, alpha=0.13 if key == "short" else 0.16, lw=0, zorder=2)
            dy = 0 if k == 1 else (7 if ends[i] >= max(ends) else -7)
            ax.annotate(short_lab.get(lab, lab), (x[-1], r["mean"][-1]), xytext=(7, dy), textcoords="offset points",
                        va="center", color=ink, fontsize=9.5)
        ax.set_xticks(x)
        ax.set_xticklabels([str(h) for h in HORIZONS])
        ax.minorticks_off()
        ax.set_xlim(0.8, 560)
        ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(3))
        ax.set_xlabel("Minutes held after entry (no target, no stop)", labelpad=6)
        ax.set_title(title, loc="left", fontsize=11.5, color=ink, pad=8)
        ax.legend(loc="lower left", frameon=False, fontsize=9, labelcolor=ink, handlelength=3.2)
    axes[0].set_ylabel("Mean move in the signal's direction, bp")
    fig.suptitle("S1 signals, BTCUSDT perp, train period Dec 2020 – Dec 2024: average drift before costs",
                 x=0.06, ha="left", fontsize=12.5, color=ink, y=0.995)
    fig.text(0.06, -0.03, "Shaded: 95% intervals, bootstrap over UTC days. Every signal minute counted. "
             "Data: Binance Vision 1m klines, CC BY-NC-SA 4.0.", color=ink2, fontsize=8.5)
    fig.savefig(PNG_OUT, facecolor=surface, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    lower_priority()
    argv = sys.argv[1:] if argv is None else argv
    if "--plot-only" in argv:
        res = json.loads(JSON_OUT.read_text(encoding="utf-8"))
    else:
        res = _clean(compute())
        OUT.mkdir(exist_ok=True)
        JSON_OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(table(res))
    plot(res)
    print("wrote", PNG_OUT, flush=True)
    if "splits" in res["variants"]["V0"]:
        print("vol cut points, % a day:", res["vol_cut_points_daily_pct"])
        print({vn: {s: res["variants"][vn]["splits"][s]["unassigned"] for s in SPLITS} for vn in res["variants"]})
        print(split_tables(res))
        plot_splits(res)
        print("wrote", PNG_SPLITS, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
