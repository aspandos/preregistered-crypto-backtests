"""Scoring, the pass bar and the base-rate table (fundchg/preregistration.toml [scoring], [pass_bar], [base_rate])."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS, Panel
from ..movers.engine import NOTIONAL, Costs
from ..movers.score import block_bootstrap, equity_drawdown
from .engine import Universe, Version, period_bars, run_version

BP = 1e4
REPS = 10_000
BLOCK = 7
INTERVAL = 0.9875
MDE_FACTOR = 3.34
SENS_COSTS = {"slippage x 2": Costs(slip_mult=2.0), "slippage x 0": Costs(slip_mult=0.0)}
SENS_BLOCKS = (1, 3, 30)


def frame(trades: list[dict], p: Panel) -> pd.DataFrame:
    cols = ["symbol", "j", "T", "xb", "hold", "reason", "exit_rule", "gross", "fee", "slip", "fund", "net", "twin_dir",
            "twin_time", "n_fund", "v7", "sigma", "rank", "z", "drop", "rate8", "settle_T", "s"]
    t = pd.DataFrame([{k: x.get(k) for k in cols} for x in trades], columns=cols)
    t["date"] = pd.to_datetime(p.t0 + t["T"].astype("int64") * HOUR_MS, unit="ms", utc=True)
    return t


def day_arrays(t: pd.DataFrame, first: int, n_days: int, col: str | None = None, minus: str | None = None):
    net, n = np.zeros(n_days), np.zeros(n_days)
    if len(t):
        x = t["net"].to_numpy(float) if col is None else t[col].to_numpy(float)
        if minus is not None:
            x = x - t[minus].to_numpy(float)
        ok = np.isfinite(x)
        k = ((t["T"].to_numpy() - first) // 24).astype(int)[ok]
        np.add.at(net, k, x[ok])
        np.add.at(n, k, 1)
    return net, n


def boot(t: pd.DataFrame, first: int, n_days: int, minus: str | None = None, block: int = BLOCK) -> dict:
    a, n = day_arrays(t, first, n_days, minus=minus)
    b = block_bootstrap(a, n, reps=REPS, block=block, seed=0, interval=INTERVAL)
    mean = float(a.sum() / n.sum()) if n.sum() else np.nan
    return {"mean_bp": mean * BP, "lo_bp": b["lo"] * BP, "hi_bp": b["hi"] * BP, "se_bp": b["se"] * BP,
            "mde80_bp": MDE_FACTOR * b["se"] * BP, "n": int(n.sum())}


def basic(t: pd.DataFrame) -> dict:
    n = len(t)
    if not n:
        return {"trades": 0}
    win, loss = t.loc[t["net"] > 0, "net"], t.loc[t["net"] <= 0, "net"]
    mw, ml = (float(win.mean()) if len(win) else 0.0), (float(-loss.mean()) if len(loss) else 0.0)
    return {"trades": n, "mean_net_bp": float(t["net"].mean() * BP), "mean_gross_bp": float(t["gross"].mean() * BP),
            "mean_fee_bp": float(t["fee"].mean() * BP), "mean_slip_bp": float(t["slip"].mean() * BP),
            "mean_fund_bp": float(t["fund"].mean() * BP), "win_rate": float((t["net"] > 0).mean()),
            "break_even_win_rate": float(ml / (mw + ml)) if (mw + ml) > 0 else np.nan}


def interval_h(p: Panel, j: int, settle_T: int) -> int:
    ft = np.asarray(p.f_t[j], np.int64)
    i = int(np.searchsorted(ft, settle_T))
    if i == 0:
        return 8
    gap = (ft[i] - ft[i - 1]) / HOUR_MS
    return 1 if gap <= 1.5 else (4 if gap <= 5 else 8)


def score_version(p: Panel, u: Universe, sigs: list[dict], v: Version, period: tuple[str, str],
                  sensitivity: bool = True) -> tuple[dict, pd.DataFrame]:
    trades, cnt = run_version(p, u, sigs, v, period)
    t = frame(trades, p)
    first, last = period_bars(p, period)
    n_days = (last - first + 1) // 24
    res = {"version": v.name, "universe": v.universe, "exit": v.exit, "hold_h": v.hold, "slots": v.slots,
           "capital_usdt": v.capital, "period": list(period), **cnt, **basic(t)}
    if not len(t):
        return res, t
    res["net"] = boot(t, first, n_days)
    res["minus_twin_dir"] = boot(t, first, n_days, minus="twin_dir")
    res["minus_twin_time"] = boot(t, first, n_days, minus="twin_time")
    res["mean_twin_dir_bp"] = float(t["twin_dir"].mean() * BP)
    res["mean_twin_time_bp"] = float(np.nanmean(t["twin_time"]) * BP)
    res["twin_time_missing"] = int(t["twin_time"].isna().sum())
    res["sd_net_bp"] = float(t["net"].std(ddof=1) * BP) if len(t) > 1 else np.nan
    res["total_net_usdt"] = float(t["net"].sum() * NOTIONAL)
    res["max_drawdown_usdt"] = equity_drawdown(p, trades, period, v.capital)
    res["max_drawdown_frac"] = res["max_drawdown_usdt"] / v.capital
    res["exit_share"] = {"flip": float((t["exit_rule"] == "flip").mean()),
                         "max_hold": float((t["exit_rule"] == "max_hold").mean()),
                         "gap": float((t["reason"] == "gap").mean())}
    res["gap_exits"] = int((t["reason"] == "gap").sum())
    res["hold_h"] = {"median": float(t["hold"].median()), "mean": float(t["hold"].mean()), "max": int(t["hold"].max())}
    res["coins"] = int(t["symbol"].nunique())
    yr = t.groupby(t["date"].dt.year)
    res["per_year"] = {str(y): basic(g) for y, g in yr}
    mon = t.groupby(t["date"].dt.strftime("%Y-%m"))["net"].sum() * NOTIONAL
    res["per_month_usdt"] = {m: float(x) for m, x in mon.items()}
    res["worst_month"] = [str(mon.idxmin()), float(mon.min())]
    res["months_positive"] = f"{int((mon > 0).sum())} of {len(mon)}"
    if len(t) >= 3:
        tert = np.nanquantile(t["v7"], [1 / 3, 2 / 3])
        lq = np.digitize(t["v7"], tert)
        res["by_v7_tercile"] = {"cutoffs_usdt_per_day": [float(x) for x in tert],
                                **{nm: basic(t[lq == i]) for i, nm in enumerate(("low", "mid", "high"))}}
        zt = np.nanquantile(t["z"], [1 / 3, 2 / 3])
        zq = np.digitize(t["z"], zt)
        res["by_drop_size"] = {"z_cutoffs": [float(x) for x in zt],
                               **{nm: basic(t[zq == i]) for i, nm in enumerate(("largest", "middle", "smallest"))}}
    iv = np.array([interval_h(p, int(j), int(s)) for j, s in zip(t["j"], t["settle_T"])])
    res["by_funding_interval_h"] = {str(h): basic(t[iv == h]) for h in (1, 4, 8) if (iv == h).any()}
    by_coin = t.groupby("symbol")["net"].sum().sort_values(ascending=False) * NOTIONAL
    tot = float(t["net"].sum() * NOTIONAL)
    res["top5_coins"] = {k: float(x) for k, x in by_coin.head(5).items()}
    res["bottom5_coins"] = {k: float(x) for k, x in by_coin.tail(5).items()}
    res["top5_coins_share_of_net"] = float(by_coin.head(5).sum() / tot) if tot else np.nan
    top10 = t["net"].sort_values(ascending=False).head(10).sum() * NOTIONAL
    res["top10_trades_share_of_net"] = float(top10 / tot) if tot else np.nan
    res["slippage_bp_per_side"] = {"median": float(t["s"].median() * BP), "p90": float(t["s"].quantile(0.9) * BP)}
    if sensitivity:
        sens = {}
        for name, c in SENS_COSTS.items():
            tr, _ = run_version(p, u, sigs, v, period, c, twins=False, path=False)
            sens[name] = basic(frame(tr, p)).get("mean_net_bp")
        tr, _ = run_version(p, u, sigs, v, period, twins=False, path=False, early=True)
        sens["entry at the bar starting at T"] = basic(frame(tr, p)).get("mean_net_bp")
        if v.universe == "S":
            for f in (1e6, 5e6):
                tr, c2 = run_version(p, u, sigs, v, period, twins=False, path=False, floor=f)
                sens[f"V7 floor {f / 1e6:.0f}M"] = {**basic(frame(tr, p)), "coins": len({x["symbol"] for x in tr})}
        tr, _ = run_version(p, u, sigs, replace(v, slots=10**6), period, twins=False, path=False)
        sens["no slot cap"] = basic(frame(tr, p))
        for b in SENS_BLOCKS:
            x = boot(t, first, n_days, block=b)
            sens[f"bootstrap blocks {b} d"] = {"lo_bp": x["lo_bp"], "hi_bp": x["hi_bp"]}
        res["sensitivity"] = sens
    return res, t


def verdict(test: dict, train: dict) -> dict:
    """[pass_bar] per counted version."""
    n = test.get("trades", 0)
    yrs = test.get("per_year", {})
    checks = {
        "1_net_interval_above_0": bool(n and test["net"]["mean_bp"] > 0 and test["net"]["lo_bp"] > 0),
        "2_minus_dir_twin_above_0": bool(n and test["minus_twin_dir"]["lo_bp"] > 0),
        "3_minus_time_twin_above_0": bool(n and test["minus_twin_time"]["lo_bp"] > 0),
        "4_2025_and_2026_positive": bool(yrs.get("2025", {}).get("mean_net_bp", -1) > 0
                                         and yrs.get("2026", {}).get("mean_net_bp", -1) > 0),
        "5_train_net_above_0": bool(train.get("trades", 0) and train["mean_net_bp"] > 0),
        "6_drawdown_under_20pct": bool(n and test["max_drawdown_frac"] < 0.20),
        "7_at_least_30_trades": bool(n >= 30),
    }
    if all(checks.values()):
        v = "pass"
    elif n >= 30 and test["mean_net_bp"] <= 0:
        v = "fail"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": checks}


def base_rate(p: Panel, u: Universe, sigs: list[dict], period: tuple[str, str], hold: int = 24) -> dict:
    """[base_rate]: signals in S (before slots) against every settlement of coins while in S, by bar highs and lows."""
    first, last = period_bars(p, period)
    mask = u.mask("S")
    H = pd.DataFrame(p.H[::-1]).rolling(hold, min_periods=1).max().to_numpy()[::-1]    # max of H[E .. E + hold - 1]
    L = pd.DataFrame(p.L[::-1]).rolling(hold, min_periods=1).min().to_numpy()[::-1]

    def rows(pairs: np.ndarray) -> dict:
        e, j = pairs[:, 0], pairs[:, 1]
        o, o2 = p.O[e, j], p.O[e + hold, j]
        ok = np.isfinite(o)
        e, j, o, o2 = e[ok], j[ok], o[ok], o2[ok]
        hi, lo = H[e, j] / o - 1, L[e, j] / o - 1
        r = o2 / o - 1
        out = {"n": int(e.size)}
        for x in (0.10, 0.20, 0.50):
            out[f"high_+{x:.0%}"] = float(np.nanmean(hi >= x)) if e.size else np.nan
        for x in (0.10, 0.20):
            out[f"low_-{x:.0%}"] = float(np.nanmean(lo <= -x)) if e.size else np.nan
        fr = np.isfinite(r)
        out["open_24h_above_entry"] = float(np.mean(r[fr] > 0)) if fr.any() else np.nan
        out["median_open_24h_return"] = float(np.median(r[fr])) if fr.any() else np.nan
        out["_jump20"] = set(zip(e[hi >= 0.20].tolist(), j[hi >= 0.20].tolist()))
        return out

    sig = np.array([(s["E"], s["j"]) for s in sigs if first <= s["E"] and s["E"] + hold <= last
                    and mask[s["E"], s["j"]]], dtype=np.int64).reshape(-1, 2)
    base = []
    for j in range(len(p.symbols)):
        e = ((np.asarray(p.f_t[j], np.int64) - p.t0) // HOUR_MS).astype(np.int64) + 1
        e = e[(e >= first) & (e + hold <= last)]
        e = e[mask[e, j]] if e.size else e
        base.append(np.column_stack([e, np.full(e.size, j)]))
    base = np.vstack(base) if base else np.zeros((0, 2), np.int64)
    rs, rb = rows(sig), rows(base)
    j_sig, j_base = rs.pop("_jump20"), rb.pop("_jump20")
    rb["recall_jumps20_that_were_signals"] = float(len(j_sig & j_base) / len(j_base)) if j_base else np.nan
    rb["jumps20"] = len(j_base)
    return {"signals": rs, "all_settlements": rb, "hold_h": hold}
