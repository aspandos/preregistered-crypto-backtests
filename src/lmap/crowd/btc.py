"""Single-symbol event fades B1..B6 on the 5m grid (crowd/preregistration.toml [crowd.variants], [crowd.trades]).

Data: lmap.daytrade.data.load (perp 5m, mark 5m, settled funding), flattened with lmap.patterns.engine.Flat, whose
fills, fees, slippage and funding (at every settlement strictly inside the hold, at the mark-price open of the 5m
bar starting at the settlement) are reused unchanged. A signal at settlement T enters at the open of the 5m bar
starting at T + 5 min and exits at the close of the 5m bar ending hold hours later.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..patterns.engine import Costs, Flat, direction_twin, equity, price
from ..patterns.score import period_bars
from .metrics import Metrics
from .score import COLUMNS, summarize
from .signals import extremes, stats

BARS_PER_HOUR = 12
BARS_PER_DAY = 288
CAPITAL = 10_000.0
NOTIONAL = 10_000.0
SENSITIVITY = {"slip_0bp": Costs(slip_bps=0.0), "slip_2bp": Costs(slip_bps=2.0), "fee_0.04%": Costs(fee=0.0004)}

# name: (statistic, hold in hours, confirmation)
B_VARIANTS = {
    "B1_rate_24h": ("rate8", 24, None),
    "B2_sum1d_24h": ("sum1d", 24, None),
    "B3_sum1d_72h": ("sum1d", 72, None),
    "B4_sum7d_72h": ("sum7d", 72, None),
    "B5_sum1d_oi_24h": ("sum1d", 24, "oi"),
    "B6_sum1d_ls_24h": ("sum1d", 24, "ls"),
}


def events(f: Flat, met: Metrics | None, stat: str, confirm: str | None) -> tuple[list, dict]:
    """(T, side, value) for every settlement whose statistic is extreme and, if asked, confirmed."""
    st = stats(f.f_t, f.f_rate)
    x = st[stat]
    side, _, _ = extremes(f.f_t, x)
    idx = np.flatnonzero(side)
    T = f.f_t[idx]
    cnt = {"extreme_settlements": int(idx.size), "extreme_high": int((side[idx] < 0).sum()),
           "extreme_low": int((side[idx] > 0).sum())}
    keep = np.ones(idx.size, bool)
    if confirm is not None:
        if met is None:
            raise ValueError("confirmation needs metrics")
        v = met.oi_change(T) if confirm == "oi" else met.ls_lean(T)
        miss = ~np.isfinite(v)
        if confirm == "oi":
            ok = v > 0
        else:
            ok = ((side[idx] < 0) & (v > 0)) | ((side[idx] > 0) & (v < 0))
        keep = ~miss & ok
        cnt["skipped_metrics_missing"] = int(miss.sum())
        cnt["not_confirmed"] = int((~miss & ~ok).sum())
    ev = [(int(T[k]), int(side[idx[k]]), float(x[idx[k]])) for k in np.flatnonzero(keep)]
    return ev, cnt


def make_trades(f: Flat, ev: list, hold_h: int, pb: tuple[int, int]) -> tuple[list, dict]:
    """One position per variant. Entry bar e = the bar starting at T + 5 min; exit bar x = e + hold - 1 bars.
    Entries before the period are ignored; entries while a position is open, whose exit is after the period's last
    bar, or with a missing entry or exit bar are skipped (counted)."""
    lo, hi = pb
    n = hold_h * BARS_PER_HOUR
    trades, last_x = [], -1
    sk = {"skipped_position_open": 0, "skipped_exit_after_period": 0, "skipped_missing_bar": 0}
    for T, s, v in ev:
        e = f.bar_index(T) + 1
        x = e + n - 1
        if e < lo:
            continue
        if e > hi:
            break
        if x > hi:
            sk["skipped_exit_after_period"] += 1
            continue
        if e <= last_x:
            sk["skipped_position_open"] += 1
            continue
        if not (np.isfinite(f.O[e]) and np.isfinite(f.C[x])):
            sk["skipped_missing_bar"] += 1
            continue
        trades.append((s, e, x, T, v))
        last_x = x
    return trades, sk


def timing_twin(f: Flat, hold_h: int, pb: tuple[int, int], c: Costs = Costs()) -> dict[int, float]:
    """Same direction and hold, entered right after a random settlement of the same period: the mean net over
    every settlement T whose entry (bar starting at T + 5 min) and exit lie inside the period. {+1: long, -1: short}."""
    lo, hi = pb
    n = hold_h * BARS_PER_HOUR
    e = ((f.f_t - f.t0) // 300_000).astype(np.int64) + 1
    ok = (e >= lo) & (e + n - 1 <= hi)
    e = e[ok]
    e = e[np.isfinite(f.O[e]) & np.isfinite(f.C[e + n - 1])]
    out = {}
    for s in (1, -1):
        v = [price(f, s, int(b), int(b + n - 1), c)["net"] for b in e]
        out[s] = float(np.mean(v)) if v else np.nan
    return out


def score_variant(f: Flat, met: Metrics | None, name: str, pb: tuple[int, int], c: Costs = Costs(),
                  twins: dict | None = None, reps: int | None = None, ev_cache: dict | None = None) -> dict:
    stat, hold_h, confirm = B_VARIANTS[name]
    key = (stat, confirm)
    if ev_cache is not None and key in ev_cache:
        ev, cnt = ev_cache[key]
    else:
        ev, cnt = events(f, met, stat, confirm)
        if ev_cache is not None:
            ev_cache[key] = (ev, cnt)
    trades, sk = make_trades(f, ev, hold_h, pb)
    tw = timing_twin(f, hold_h, pb, c) if twins is None or hold_h not in twins else twins[hold_h]
    lo, hi = pb
    stats_: dict = {}
    rows = []
    for s, e, x, T, v in trades:
        p = price(f, s, e, x, c, stats_)
        rows.append({"day": (e - lo) // BARS_PER_DAY, "dir": s, "net": p["net"], "gross": p["gross"],
                     "cost": p["cost"], "fund": p["fund"], "twin_dir": direction_twin(f, e, x, c),
                     "twin_time": tw[s], "entry_ms": f.t0 + e * 300_000, "hold_h": hold_h})
    t = pd.DataFrame(rows, columns=COLUMNS)
    n_days = (hi - lo + 1) // BARS_PER_DAY
    eq = equity(f, [(s, e, x) for s, e, x, *_ in trades], c, pb, CAPITAL)
    kw = {} if reps is None else {"reps": reps}
    res = {"variant": name, "statistic": stat, "hold_h": hold_h, "confirmation": confirm, **cnt, **sk, **stats_,
           **summarize(t, n_days, eq, CAPITAL, NOTIONAL, **kw),
           "twin_time_bp": {"long": tw[1] * 1e4, "short": tw[-1] * 1e4}}
    res["sensitivity_mean_net_bp"] = {
        k: float(np.mean([price(f, s, e, x, cc)["net"] for s, e, x, *_ in trades]) * 1e4) if trades else np.nan
        for k, cc in SENSITIVITY.items()}
    res["trade_list"] = [[str(pd.Timestamp(T, unit="ms", tz="UTC")), s, round(v, 8)] for s, e, x, T, v in trades]
    return res


def score_all(f: Flat, met: Metrics | None, period: tuple[str, str], names=None, reps: int | None = None,
              log=print) -> dict:
    pb = period_bars(f, period)
    names = list(B_VARIANTS) if names is None else names
    twins = {h: timing_twin(f, h, pb) for h in sorted({B_VARIANTS[n][1] for n in names})}
    cache: dict = {}
    out = {}
    for n in names:
        if B_VARIANTS[n][2] is not None and met is None:
            continue
        out[n] = score_variant(f, met, n, pb, twins=twins, reps=reps, ev_cache=cache)
        r = out[n]
        log(f"  {n}: {r['trades']} trades ({r['extreme_settlements']} extreme settlements)")
    return out


def shuffled(f: Flat, seed: int = 0) -> Flat:
    """The same grid with its 5m log returns randomly permuted (funding, mark and metrics kept as they are), as in
    the pattern study's shuffled-train check. Breaks any link between funding and later price moves."""
    c = f.C.copy()
    r = np.diff(np.log(c), prepend=np.log(f.O[0]))
    r = np.where(np.isfinite(r), r, 0.0)
    np.random.default_rng(seed).shuffle(r)
    c2 = f.O[0] * np.exp(np.cumsum(r))
    o2 = np.concatenate([[f.O[0]], c2[:-1]])
    return Flat(f.t0, o2, c2, o2.copy(), f.f_t, f.f_rate, {"shuffled": True, "seed": seed})
