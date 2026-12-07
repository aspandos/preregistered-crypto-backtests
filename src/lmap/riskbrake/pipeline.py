"""From loaded files to the three versions' level series: day aggregates -> readings -> ranks -> levels, and the
earning refits of [riskbrake.earning]. Paper only, not advice."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import book as B
from . import readings as R
from .data import DAY_MS, HOUR_MS, SYMBOLS, Data, ms

MIN_WINDOW = 730


@dataclass
class Prep:
    data: Data
    offset_h: int
    D: np.ndarray                 # (m,) decision times
    agg: R.DayAgg
    rd: dict
    rk: R.Ranks
    lv: dict                      # version -> Levels
    earned: dict                  # year -> {"families": [...], "candidates": {...}}
    costs: B.Costs
    pair: dict                    # family -> Levels of {candles, family}


def years_of(D: np.ndarray) -> np.ndarray:
    return pd.to_datetime(D, unit="ms", utc=True).year.to_numpy()


def spot_hours(d: Data) -> tuple[int, np.ndarray, np.ndarray]:
    g = d.spot
    return g.t0, g.cols["open"], g.cols["close"]


def all_cost_parts(d: Data, D: np.ndarray) -> dict:
    """cost() parts at every fill bar a decision of D could use (the 01:00 bar and the next 23), both coins."""
    h_t0, op, _ = spot_hours(d)
    times = {}
    for i in range(len(SYMBOLS)):
        rows = ((D + HOUR_MS - h_t0) // HOUR_MS).astype(np.int64)
        ts = set()
        for r in rows:
            if r < 0 or r >= op.shape[0]:
                continue
            fin = np.flatnonzero(np.isfinite(op[r: r + B.FILL_WINDOW_H, i]))
            if fin.size:
                ts.add(h_t0 + (r + int(fin[0])) * HOUR_MS)
        times[i] = ts
    return B.cost_parts(list(SYMBOLS), times)


def half_result(d: Data, D_half: np.ndarray, L: np.ndarray, costs: B.Costs, before: int) -> dict:
    """A half of the earning test: starts in cash, trades on D_half[:-1], sells at D_half[-1]'s fill. Hour bars
    opened at or after `before` are cut off, so nothing at or after the refit enters."""
    h_t0, op, cl = spot_hours(d)
    cut = int((before - h_t0) // HOUR_MS)
    m = B.market(D_half, h_t0, op[:cut], cl[:cut])
    b = B.simulate(m, L, costs)
    t, v = B.marks(m, b)
    if t.max() >= before:
        raise AssertionError("an earning half reached the refit instant")
    return {"total_return": float(b.V[-1] / b.V[0] - 1), "max_drawdown": B.max_drawdown(t, v)["max_drawdown"],
            "first": pd.Timestamp(int(D_half[0]), unit="ms", tz="UTC").strftime("%Y-%m-%d"),
            "sale": pd.Timestamp(int(D_half[-1]) + HOUR_MS, unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")}


def refit(d: Data, D: np.ndarray, rk: R.Ranks, vol: R.Levels, pair: dict, costs: B.Costs, year: int) -> dict:
    """The 1 Jan refit of [riskbrake.earning] for `year`, from decisions before 1 Jan 00:00 of that year only."""
    Rt = ms(f"{year}-01-01")
    jR = int(np.searchsorted(D, Rt))              # first decision at or after the refit
    out = {"refit_utc": f"{year}-01-01T00:00Z", "candidates": {}, "families": []}
    for f in R.CANDIDATES:
        ins = rk.in_score[f][:jR]
        if not ins.any():
            out["candidates"][f] = {"candidate": False, "in_score_days": 0}
            continue
        j0 = int(np.argmax(ins))
        n_in = int(ins[j0:].sum())
        c = {"candidate": n_in >= MIN_WINDOW, "in_score_days": n_in,
             "window": [pd.Timestamp(int(D[j0]), unit="ms", tz="UTC").strftime("%Y-%m-%d"),
                        pd.Timestamp(int(D[jR - 1]), unit="ms", tz="UTC").strftime("%Y-%m-%d")]}
        if c["candidate"]:
            n = jR - j0
            h = n // 2
            halves = []
            for a, e in ((j0, j0 + h), (j0 + h, jR - 1)):
                Dh = D[a: e + 1]
                rp = half_result(d, Dh, pair[f].L[a:e], costs, Rt)
                rv = half_result(d, Dh, vol.L[a:e], costs, Rt)
                halves.append({"pair": rp, "VOL": rv,
                               "better": bool(rp["max_drawdown"] < rv["max_drawdown"]
                                              and rp["total_return"] >= rv["total_return"])})
            c["halves"] = halves
            c["earned"] = all(x["better"] for x in halves)
            if c["earned"]:
                out["families"].append(f)
        out["candidates"][f] = c
    return out


def prepare(d: Data, offset_h: int = 0, refit_years=None, log=print, costs: B.Costs | None = None) -> Prep:
    agg = R.day_aggregates(d, offset_h)
    rd = R.readings(agg)
    rk = R.ranks(rd)
    D = agg.T0 + np.arange(agg.n + 1, dtype=np.int64) * DAY_MS
    lv = {v: R.levels(rk, R.FIXED[v]) for v in ("VOL", "ALL")}
    pair = {f: R.levels(rk, ("candles", f)) for f in R.CANDIDATES}
    if costs is None:
        costs = B.Costs(all_cost_parts(d, D))
    yrs = years_of(D)
    if refit_years is None:
        refit_years = range(2021, int(yrs[-1]) + 1)
    earned = {}
    for y in refit_years:
        earned[int(y)] = refit(d, D, rk, lv["VOL"], pair, costs, int(y))
        log(f"  refit {y}: earned {earned[int(y)]['families'] or 'none'}")
    fam_by_year = {y: ("candles", *e["families"]) for y, e in earned.items()}
    lv["EARNED"] = R.levels(rk, lambda j: fam_by_year.get(int(yrs[j]), ("candles",)))
    return Prep(d, offset_h, D, agg, rd, rk, lv, earned, costs, pair)
