"""Independent recomputation of the risk-brake paper book (riskbrake/preregistration.toml, amendment 2 included).

    .venv\\Scripts\\python.exe -I -X utf8 riskbrake\\recheck\\recompute.py [--draws 1000]

Written from the rules text, not from the build's book: it imports nothing from lmap.riskbrake.book, .pipeline,
.run or .readings. It uses lmap.riskbrake.data.load_klines for the spot 1h prices (a price loader, itself checked
against the raw zips here) and lmap.costs.book.cost for the measured half-spread and walk of each fill. Inputs from
the committed results: the daily applied levels of VOL, ALL and EARNED (levels_daily) and the period's first decision
and last exit. ALWAYS_IN is level 1 every day; HOLD buys once. riskbrake/recheck/levels.py recomputes the levels
themselves and imports this file's book.

Besides the book (NAV, fills, stops, costs) it recomputes what the results report around it: HOLD's weekly returns,
the TWIN, the bootstrap intervals, the verdict and extra-data reads, the cost and cash sensitivities, the per-coin
halves and the brake episodes. Outputs riskbrake/recheck/recompute.json; recompute.md is written by hand from it.
Paper only; not advice. Raw zips are read in memory, never extracted.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "riskbrake" / "recheck" / "recompute.json"
SYMS = ("BTCUSDT", "ETHUSDT")
H, DAY = 3_600_000, 86_400_000
CAP = 10_000.0          # [riskbrake] capital_usdt
HALF = 0.5              # [riskbrake] split: half the book per coin
BAND = 0.10             # [riskbrake.trading] band
STOP = 0.75             # [riskbrake.loss_limits] stop: last close at or under 0.75 x the average fill price
DAYS_OUT = 7            # the 7-day rule keeps a stopped coin out on the day and the 6 after (amendment 2)
FEE = 0.0010            # [riskbrake.costs] taker_fee, spot
FLAT = 0.0012           # every fill before 1 Jan 2023
FLOOR = 0.0002          # where cost() returns nothing
WINDOW = 24             # the 01:00 bar and the next 23
LEVEL = 1 - 0.05 / 3    # [riskbrake.scoring] interval
BLOCK = 13              # bootstrap_history: moving blocks of 13 weeks
REPS = 10_000
WEEKS_A_YEAR = 365.25 / 7


def ms(s: str) -> int:
    return int(pd.Timestamp(s, tz="UTC").value // 1_000_000)


BOOK_FROM = ms("2023-01-01")


def day_str(t: int) -> str:
    return pd.Timestamp(int(t), unit="ms", tz="UTC").strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------------------------- prices and costs
@dataclass
class Prices:
    t0: int
    open: np.ndarray            # (n, 2), NaN where the bar is missing or has no trades
    close: np.ndarray
    close_ff: np.ndarray        # closes carried forward: "holdings at the last existing close"

    def row(self, t: int) -> int:
        return int((t - self.t0) // H)

    def fill(self, D: int, i: int, before: int | None = None) -> tuple[float, int]:
        """(price, bar open time) of coin i's fill for decision D: the open of the bar starting D + 1 h, else of the
        first existing bar in the next 23 hours; (nan, -1) if none. Bars opened at or after `before` don't count."""
        r = self.row(D + H)
        hi = min(r + WINDOW, self.open.shape[0])
        if before is not None:
            hi = min(hi, self.row(before))
        for k in range(r, hi):
            if np.isfinite(self.open[k, i]):
                return float(self.open[k, i]), self.t0 + k * H
        return math.nan, -1

    def close_before(self, t: int, i: int) -> float:
        """The last existing close at or before t (the bar opened at t - 1 h, or earlier)."""
        return float(self.close_ff[self.row(t) - 1, i])


def load_prices(last_day: str) -> Prices:
    from lmap.riskbrake.data import load_klines
    g = load_klines("spot", last_day)
    o, c = g.cols["open"], g.cols["close"]
    return Prices(g.t0, o, c, pd.DataFrame(c).ffill().to_numpy())


class CostModel:
    """Cost rate of one fill, per side: the spot fee plus lmap.costs.book.cost's half-spread and walk at the fill
    bar's open time and the traded notional; fee + 2 bp where cost() returns nothing; 0.12% before 2023.
    Sensitivities: mult (costs x 2, x 0), flat_all (0.12% on every fill), hs_mult (the half-spread of fills where
    cost() returned a value, amendment 2)."""

    def __init__(self, mult: float = 1.0, hs_mult: float = 1.0, flat_all: float | None = None, memo: dict | None = None):
        self.mult, self.hs_mult, self.flat_all = mult, hs_mult, flat_all
        self.memo: dict = {} if memo is None else memo

    def rate(self, sym: str, T: int, side: int, Q: float) -> tuple[float, str]:
        if self.flat_all is not None:
            return self.mult * self.flat_all, "flat"
        if T < BOOK_FROM:
            return self.mult * FLAT, "flat"
        key = (sym, T, side, Q)
        if key not in self.memo:
            from lmap.costs.book import cost
            c = cost(sym, T, "buy" if side > 0 else "sell", Q)
            self.memo[key] = None if c is None else (c.half_spread, c.walk, c.spread_source)
        p = self.memo[key]
        if p is None:
            return self.mult * (FEE + FLOOR), "floor"
        hs, w, src = p
        return self.mult * (FEE + self.hs_mult * hs + w), src

    def variant(self, **kw) -> "CostModel":
        a = {"mult": self.mult, "hs_mult": self.hs_mult, "flat_all": self.flat_all, **kw}
        return CostModel(memo=self.memo, **a)


# ---------------------------------------------------------------------------------------------- the book
@dataclass
class Result:
    V: np.ndarray               # NAV at each fill before its trades; [N] is the cash after the final sale
    t: np.ndarray               # marks: times (fills and hourly closes), sorted, a fill before an hourly close
    v: np.ndarray               # marks: values
    fills: list
    stops: list
    coin_level: np.ndarray      # (N, 2) levels used per coin (NaN: not traded / no decision)
    pnl_path: np.ndarray        # (N + 1, 2) each coin's profit after its costs, at each fill before its trades
    cost_by_kind: dict = field(default_factory=dict)   # sum of cost / NAV at the fill
    turnover: float = 0.0
    V_pre_end: float = 0.0


def book(px: Prices, D, L, costs: CostModel, coins=(0, 1), weight: float = HALF, band: float | None = BAND,
         use_stop: bool = True, hold: bool = False, cash_rate: float = 0.0, before: int | None = None) -> Result:
    """D: N + 1 decision times (D[N] is the last exit, whose fill is the final sale); L: the book's applied level of
    each of the N decision days (NaN: no decision, holdings kept). hold: buy `weight` x NAV of each coin at the first
    fill, then never trade. before: no fill bar opened at or after it (the earning halves)."""
    D = [int(x) for x in D]
    N = len(D) - 1
    q, A = [0.0, 0.0], [math.nan, math.nan]
    last_x, out_until = [0.0, 0.0], [-1, -1]
    cash = CAP
    V = np.empty(N + 1)
    lev_used = np.full((N, 2), np.nan)
    cash_after, q_after = np.empty(N), np.zeros((N, 2))
    pnl, prev_val = [0.0, 0.0], [0.0, 0.0]
    pnl_path = np.zeros((N + 1, 2))
    fills_out, stops = [], []
    kinds: dict = {}
    turnover = 0.0
    for j in range(N):
        if cash_rate and j:
            cash *= 1 + cash_rate * (D[j] - D[j - 1]) / (365 * DAY)
        fl = [px.fill(D[j], i, before) for i in range(2)]
        vpx = [f[0] if np.isfinite(f[0]) else px.close_before(D[j] + H, i) for i, f in enumerate(fl)]
        val = [q[i] * vpx[i] for i in range(2)]
        for i in range(2):
            pnl[i] += val[i] - prev_val[i]
        pnl_path[j] = pnl
        Vj = cash + (val[0] + val[1])
        V[j] = Vj
        tgt = [math.nan, math.nan]
        for i in coins:
            if use_stop and not hold and q[i] > 0 and np.isfinite(A[i]) and px.close_before(D[j], i) <= STOP * A[i]:
                out_until[i] = j + DAYS_OUT - 1
                stops.append({"j": j, "date": day_str(D[j]), "coin": SYMS[i], "avg_price": A[i],
                              "last_close": px.close_before(D[j], i)})
            if hold:
                lv = 1.0 if j == 0 else math.nan
            else:
                lv = 0.0 if j <= out_until[i] else (float(L[j]) if np.isfinite(L[j]) else math.nan)
            lev_used[j, i] = lv
            tgt[i] = weight * lv
        orders = []
        for i in coins:
            x, (p, T) = tgt[i], fl[i]
            if not np.isfinite(x) or not np.isfinite(p):
                continue
            held = q[i] * p
            share = held / Vj if Vj > 0 else 0.0
            drift = band is not None and abs(share - x) >= band
            if x != last_x[i] or drift or (x == 0 and q[i] > 0):
                orders.append((i, x, p, T, -held if x == 0 else x * Vj - held,
                               "target" if x != last_x[i] else ("exit" if x == 0 else "band")))
        for i, x, p, T, want, why in [o for o in orders if o[4] < 0] + [o for o in orders if o[4] >= 0]:
            last_x[i] = x
            if want < 0:                                         # sells first
                notional = -want
                r, kind = costs.rate(SYMS[i], T, -1, notional)
                c = r * notional
                cash += notional - c
                q[i] = 0.0 if x == 0 else q[i] - notional / p
                if q[i] == 0.0:
                    A[i] = math.nan
                side = -1
            elif want > 0:                                       # a buy never borrows
                r, kind = costs.rate(SYMS[i], T, 1, want)
                notional = want
                if want * (1 + r) > cash:
                    notional = cash / (1 + r)
                    r, kind = costs.rate(SYMS[i], T, 1, notional)
                    notional = min(notional, cash / (1 + r))
                if notional <= 0:
                    continue
                c = r * notional
                cash -= notional + c
                qb = notional / p
                A[i] = p if not q[i] > 0 else (q[i] * A[i] + qb * p) / (q[i] + qb)
                q[i] += qb
                side = 1
            else:
                continue
            pnl[i] -= c
            turnover += notional / Vj
            kinds[kind] = kinds.get(kind, 0.0) + c / Vj
            fills_out.append({"j": j, "date": day_str(D[j]), "coin": SYMS[i], "side": side, "notional": notional,
                              "price": p, "rate": r, "kind": kind, "why": why, "nav": Vj})
        cash_after[j], q_after[j] = cash, q
        prev_val = [q[i] * vpx[i] for i in range(2)]
    # the last exit: everything held is sold at its fill, with the cost
    if cash_rate:
        cash *= 1 + cash_rate * (D[N] - D[N - 1]) / (365 * DAY)
    fl = [px.fill(D[N], i, before) for i in range(2)]
    pN = [f[0] if np.isfinite(f[0]) else px.close_before(D[N] + H, i) for i, f in enumerate(fl)]
    val = [q[i] * pN[i] for i in range(2)]
    for i in range(2):
        pnl[i] += val[i] - prev_val[i]
    V_pre = cash + (val[0] + val[1])
    for i in range(2):
        if q[i] > 0:
            T = fl[i][1] if fl[i][1] > 0 else D[N] + H
            r, kind = costs.rate(SYMS[i], T, -1, val[i])
            c = r * val[i]
            cash += val[i] - c
            pnl[i] -= c
            turnover += val[i] / V_pre
            kinds[kind] = kinds.get(kind, 0.0) + c / V_pre
            q[i] = 0.0
    V[N] = cash
    pnl_path[N] = pnl
    # marks: each fill (before its trades) and every hourly close in between, holdings after the latest fill
    rows = [px.row(d + H) for d in D]
    hr = np.arange(rows[0], rows[N])
    seg = np.searchsorted(np.array(rows[:N]), hr, side="right") - 1
    cff = np.nan_to_num(px.close_ff[hr])
    hv = cash_after[seg] + (q_after[seg, 0] * cff[:, 0] + q_after[seg, 1] * cff[:, 1])
    ht = px.t0 + (hr + 1) * H
    ft = np.array(D, np.int64) + H
    fv = np.append(V[:N], V_pre)
    t = np.concatenate([ft, ht])
    v = np.concatenate([fv, hv])
    o = np.argsort(t, kind="stable")
    return Result(V, t[o], v[o], fills_out, stops, lev_used, pnl_path, kinds, turnover, V_pre)


# ---------------------------------------------------------------------------------------------- statistics
def max_dd(v: np.ndarray) -> float:
    return float((1 - v / np.maximum.accumulate(v)).max())


def weekly(res: Result) -> np.ndarray:
    W = res.V[::7]
    return W[1:] / W[:-1] - 1


def stats(D, res: Result) -> dict:
    days = (int(D[-1]) - int(D[0])) / DAY
    years = days / 365.25
    tot = res.V[-1] / res.V[0]
    cagr = tot ** (1 / years) - 1 if tot > 0 else -1.0
    dd = max_dd(res.v)
    by_coin = [sum(1 for f in res.fills if f["coin"] == s) for s in SYMS]
    return {"nav_end": float(res.V[-1]), "total_return": float(tot - 1), "cagr": float(cagr), "max_drawdown": dd,
            "calmar": float(cagr / dd) if dd > 0 else None, "fills": len(res.fills), "fills_by_coin": by_coin,
            "fills_per_year": len(res.fills) / years, "stops": len(res.stops),
            "turnover_per_year": res.turnover / years,
            "cost_pct_per_year": 100 * sum(res.cost_by_kind.values()) / years,
            "cost_pct_per_year_by_kind": {k: 100 * c / years for k, c in res.cost_by_kind.items()}}


def daily_nav(res: Result) -> dict:
    """The last mark of each UTC day (hourly closes stamped at their close time; at an equal time the hourly mark
    comes after the fill mark)."""
    out = {}
    for t, v in zip(res.t.tolist(), res.v.tolist()):
        out[day_str(t)] = v
    return out


def boot(x, level: float = LEVEL, block: int = BLOCK, reps: int = REPS, seed: int = 0) -> dict:
    """Moving-block bootstrap of the mean: blocks of `block` consecutive weeks drawn with replacement (start uniform
    over the n - block + 1 starts), joined and cut to n; the interval is the central `level` of the means."""
    from statistics import NormalDist
    x = np.asarray(x, float)
    n = x.size
    b = max(1, min(block, n))
    nb = math.ceil(n / b)
    starts = np.random.default_rng(seed).integers(0, n - b + 1, size=(reps, nb))
    idx = (starts[:, :, None] + np.arange(b)[None, None, :]).reshape(reps, -1)[:, :n]
    means = x[idx].mean(axis=1)
    a = (1 - level) / 2
    se = float(means.std(ddof=1))
    z = NormalDist().inv_cdf(1 - a) + NormalDist().inv_cdf(0.80)
    return {"mean": float(x.mean()), "lo": float(np.quantile(means, a)), "hi": float(np.quantile(means, 1 - a)),
            "se": se, "mde80": z * se}


def rel(a: float, b: float) -> float:
    return abs(a - b) / abs(b) if b else abs(a - b)


def worst_rel(mine: dict, ref: dict, keys) -> float:
    out = 0.0
    for k in keys:
        if mine.get(k) is None or ref.get(k) is None:
            if mine.get(k) != ref.get(k):
                return math.inf
            continue
        out = max(out, rel(mine[k], ref[k]))
    return out


# ---------------------------------------------------------------------------------------------- comparison
def compare(name: str, D, res: Result, ref_stats: dict, ref_daily: dict, ref_R=None, ref_stops=None) -> dict:
    st = stats(D, res)
    out = {"book": name}
    if ref_R is not None:
        V_ref = CAP * np.concatenate([[1.0], np.cumprod(1 + np.asarray(ref_R, float))])
        W = res.V[::7]
        out["weekly_nav_points"] = int(W.size)
        out["max_rel_weekly_nav_diff"] = float(np.max(np.abs(W - V_ref) / V_ref)) if W.size == V_ref.size else None
    mine = daily_nav(res)
    dates = ref_daily["dates"]
    col = ref_daily[name]
    diffs = [rel(mine[d], c) for d, c in zip(dates, col) if d in mine and c is not None]
    out["daily_nav_days"] = len(diffs)
    out["daily_nav_dates_equal"] = sorted(mine) == list(dates)
    out["max_rel_daily_nav_diff"] = max(diffs) if diffs else None
    out["nav_end"] = {"recomputed": st["nav_end"], "committed": ref_stats["nav_end"],
                      "rel_diff": rel(st["nav_end"], ref_stats["nav_end"])}
    out["max_drawdown_abs_diff"] = abs(st["max_drawdown"] - ref_stats["max_drawdown"])
    out["cagr_abs_diff"] = abs(st["cagr"] - ref_stats["cagr"])
    for k in ("fills", "fills_by_coin", "stops"):
        if k in ref_stats:
            out[f"{k}_equal"] = st[k] == ref_stats[k]
            if st[k] != ref_stats[k]:
                out[f"{k}_values"] = {"recomputed": st[k], "committed": ref_stats[k]}
    if "turnover_per_year" in ref_stats:
        out["turnover_rel_diff"] = rel(st["turnover_per_year"], ref_stats["turnover_per_year"])
    if "cost_pct_per_year_by_kind" in ref_stats:
        rk, mk = ref_stats["cost_pct_per_year_by_kind"], st["cost_pct_per_year_by_kind"]
        out["cost_kinds_equal"] = sorted(rk) == sorted(mk)
        out["cost_by_kind_max_rel_diff"] = max(rel(mk.get(k, 0.0), rk[k]) for k in rk) if rk else 0.0
    if ref_stops is not None:
        rows = []
        for a, b in zip(res.stops, ref_stops):
            rows.append(a["date"] == b["date"] and a["coin"] == b["coin"]
                        and rel(a["avg_price"], b["avg_price"]) < 1e-12 and a["last_close"] == b["last_close"])
        out["stop_list_equal"] = len(res.stops) == len(ref_stops) and all(rows)
        out["stop_days_out_equal"] = [days_out(res, s) for s in res.stops] == [s["days_out"] for s in ref_stops]
    out["stats"] = st
    return out


def days_out(res: Result, s: dict) -> int:
    i = SYMS.index(s["coin"])
    k = 0
    while s["j"] + k < len(res.coin_level) and res.coin_level[s["j"] + k][i] == 0:
        k += 1
    return k


def stop_isolation(L, res: Result) -> list:
    """For each stop: the stopped coin's level is 0 on the stop day and the 6 after, then back to the book's level;
    the other coin's level is the book's level on all those days, except on days of its own stop."""
    rows = []
    own_out = {(SYMS.index(s["coin"]), k) for s in res.stops for k in range(s["j"], s["j"] + DAYS_OUT)}
    for s in res.stops:
        i = SYMS.index(s["coin"])
        o = 1 - i
        j = s["j"]
        span = range(j, min(j + DAYS_OUT, len(L)))
        stopped_zero = all(res.coin_level[k][i] == 0 for k in span)
        back = (j + DAYS_OUT >= len(L)) or res.coin_level[j + DAYS_OUT][i] == L[j + DAYS_OUT] or any(
            st["j"] == j + DAYS_OUT and st["coin"] == s["coin"] for st in res.stops)
        other_book = all(res.coin_level[k][o] == (0.0 if (o, k) in own_out else L[k]) for k in span)
        other_own = sorted({st["date"] for st in res.stops if st["coin"] == SYMS[o] and abs(st["j"] - j) < DAYS_OUT})
        other_fills = [f for f in res.fills if f["coin"] == SYMS[o] and f["j"] in span]
        rows.append({"date": s["date"], "coin": s["coin"], "stopped_coin_out_7_days": stopped_zero,
                     "back_at_book_level_on_day_8": bool(back), "other_coin_at_book_level_or_own_stop": other_book,
                     "other_coin_own_stop_dates_nearby": other_own,
                     "other_coin_fills_in_the_7_days": [(f["date"], f["why"]) for f in other_fills]})
    return rows


def _raw_rows(sym: str, month: str) -> tuple[np.ndarray, pd.DataFrame]:
    from lmap.load import KLINE_COLS, read_zip_csv
    df = read_zip_csv(ROOT / "data" / "raw" / "dp_spot_1h" / f"{sym}-1h-{month}.zip", KLINE_COLS)
    t = pd.to_numeric(df["open_time"], errors="coerce").to_numpy(float)
    return np.where(t >= 1e14, t // 1000, t).astype(np.int64), df     # stamps in ms or (from 2025) us


def raw_bar_check(px: Prices, first_month: str, last_month: str) -> dict:
    """Every spot 1h bar of the loader against the raw monthly zips, read with lmap.load.read_zip_csv (not the
    riskbrake loader): open and close equal where the bar has trades, missing where it has none."""
    out = {}
    for j, sym in enumerate(SYMS):
        n = bad = zero = extra = 0
        for mo in pd.period_range(first_month, last_month, freq="M"):
            t, df = _raw_rows(sym, str(mo))
            o = pd.to_numeric(df["open"], errors="coerce").to_numpy(float)
            c = pd.to_numeric(df["close"], errors="coerce").to_numpy(float)
            cnt = pd.to_numeric(df["count"], errors="coerce").to_numpy(float)
            idx = (t - px.t0) // H
            trades = cnt > 0
            n += int(trades.sum())
            zero += int((~trades).sum())
            bad += int(((px.close[idx[trades], j] != c[trades]) | (px.open[idx[trades], j] != o[trades])).sum())
            bad += int(np.isfinite(px.close[idx[~trades], j]).sum())
            r0 = px.row(ms(str(mo) + "-01"))
            r1 = px.row(ms(str((mo + 1).start_time.date())))
            rows = np.arange(r0, r1)
            extra += int((np.isfinite(px.close[rows, j]) & ~np.isin(rows, idx)).sum())
        out[sym] = {"bars_with_trades": n, "mismatched": bad, "zero_trade_rows": zero, "grid_bar_without_raw_row": extra}
    return out


def raw_price_check(fills: list) -> dict:
    """Each fill price against the raw monthly spot zip: the open of the row whose open time is the fill bar's."""
    cache, bad, n = {}, [], 0
    for f in fills:
        T = ms(f["date"]) + H                    # no fallbacks in either period (counted), so the 01:00 bar
        key = (f["coin"], f["date"][:7])
        if key not in cache:
            t, df = _raw_rows(*key)
            cache[key] = dict(zip(t.tolist(), pd.to_numeric(df["open"], errors="coerce").tolist()))
        n += 1
        raw = cache[key].get(T)
        if raw is None or raw != f["price"]:
            bad.append({"date": f["date"], "coin": f["coin"], "book": f["price"], "raw": raw})
    return {"fills_checked": n, "mismatches": bad}


def raw_stop_check(stops: list) -> dict:
    """Each stop's trigger close against the raw monthly spot zip: the close of the bar opened at D - 1 h (the last
    close before the decision D), and that it is at or under 0.75 x the average fill price."""
    bad, n = [], 0
    for s in stops:
        T = ms(s["date"]) - H
        t, df = _raw_rows(s["coin"], day_str(T)[:7])
        hit = np.flatnonzero(t == T)
        raw = float(pd.to_numeric(df["close"].iloc[hit[0]])) if hit.size else None
        n += 1
        if raw is None or raw != s["last_close"] or not raw <= STOP * s["avg_price"]:
            bad.append({"date": s["date"], "coin": s["coin"], "book": s["last_close"], "raw": raw})
    return {"stops_checked": n, "mismatches": bad}


def stop_trips(res: Result) -> list:
    """Each stop exit with its re-entry: the exit fill and the next buy of that coin."""
    out = []
    for s in res.stops:
        ex = next(f for f in res.fills if f["j"] == s["j"] and f["coin"] == s["coin"] and f["side"] < 0)
        re = next((f for f in res.fills if f["j"] > s["j"] and f["coin"] == s["coin"] and f["side"] > 0), None)
        out.append({"coin": s["coin"], "stop_decision": s["date"], "avg_price": s["avg_price"],
                    "last_close": s["last_close"], "exit_fill_price": ex["price"], "exit_usdt": ex["notional"],
                    "reentry_date": re["date"] if re else None, "reentry_price": re["price"] if re else None,
                    "reentry_vs_exit": (re["price"] / ex["price"] - 1) if re else None,
                    "usdt_saved_about": (ex["notional"] * (1 - re["price"] / ex["price"])) if re else None})
    return out


def gap_path(D, a: Result, b: Result, dates: list) -> list:
    """NAV of book a over book b at the given decision dates (fill marks) and at the end."""
    idx = {day_str(t): j for j, t in enumerate(D[:-1])}
    out = [{"date": d, "ratio": float(a.V[idx[d]] / b.V[idx[d]])} for d in dates if d in idx]
    out.append({"date": "end", "ratio": float(a.V[-1] / b.V[-1])})
    return out


# ---------------------------------------------------------------------------------------------- the reads around the book
def episodes(L, res: Result, ra: Result) -> list:
    """Runs of days with L < 1, from the cutting fill to the restoring fill (or the final sale): ln(NAV end / NAV
    start) of the version minus the same of ALWAYS_IN, NAV before that fill's trades; per coin the USDT difference."""
    N, out, j = len(L), [], 0
    while j < N:
        if np.isfinite(L[j]) and L[j] < 1:
            a = j
            while j < N and not (np.isfinite(L[j]) and L[j] >= 1):
                j += 1
            e = j
            out.append({"start": a, "end": e, "days": e - a, "min_level": float(np.nanmin(np.asarray(L[a:e], float))),
                        "value": math.log(res.V[e] / res.V[a]) - math.log(ra.V[e] / ra.V[a]),
                        "usdt_by_coin": ((res.pnl_path[e] - res.pnl_path[a]) - (ra.pnl_path[e] - ra.pnl_path[a])).tolist()})
        else:
            j += 1
    return out


def verdict(st: dict, hold: dict, b1: dict, b4: dict) -> str:
    """[riskbrake.pass_bar]: fail if CAGR <= 0 or check 2 or 3 missed; pass if all four; else inconclusive."""
    c2 = st["max_drawdown"] <= 0.75 * hold["max_drawdown"]
    c3 = st["calmar"] is not None and hold["calmar"] is not None and st["calmar"] >= hold["calmar"]
    c1 = st["cagr"] > 0 and b1["lo"] > 0
    c4 = b4["lo"] > 0
    if st["cagr"] <= 0 or not c2 or not c3:
        return "fail"
    return "pass" if c1 and c4 else "inconclusive"


def extra_read(st: dict, vst: dict, d: np.ndarray, identical: bool) -> str:
    """[riskbrake.extra_data] against VOL: helped, no sign, can't tell; 97.5% interval."""
    if identical:
        return "no dataset earned a place"
    smaller = st["max_drawdown"] < vst["max_drawdown"]
    cal = st["calmar"] is not None and vst["calmar"] is not None and st["calmar"] >= vst["calmar"]
    if smaller and cal and boot(d, level=1 - 0.05 / 2)["lo"] > 0:
        return "helped"
    if not smaller or not cal:
        return "no sign"
    return "can't tell"


def reads_around(px: Prices, D, levels: dict, res: dict, r: dict, costs: CostModel, draws: int, log=print) -> dict:
    """TWIN, bootstraps, verdicts, extra-data reads, sensitivities, per-coin halves and episodes of each version,
    each against the committed numbers."""
    out = {}
    N = len(D) - 1
    years = (int(D[-1]) - int(D[0])) / (365.25 * DAY)
    hold_st = stats(D, res["HOLD"])
    shifts = np.random.default_rng(0).integers(1, N, size=draws)
    Rw = {v: weekly(res[v]) for v in levels}
    for v, L in levels.items():
        ref = r["versions"][v]
        t0 = time.time()
        tw = [book(px, D, np.roll(np.asarray(L, float), int(s)), costs) for s in shifts]
        Rtw = np.mean([weekly(x) for x in tw], axis=0)
        dd = np.array([max_dd(x.v) for x in tw])
        cg = np.array([(x.V[-1] / x.V[0]) ** (1 / years) - 1 for x in tw])
        st = stats(D, res[v])
        q = lambda a: {"mean": float(a.mean()), "p05": float(np.percentile(a, 5)), "p50": float(np.percentile(a, 50)),
                       "p95": float(np.percentile(a, 95))}
        twin = {"mean_weekly": float(Rtw.mean()), "mean_path_cagr": float(np.prod(1 + Rtw) ** (1 / years) - 1),
                "max_drawdown": q(dd), "cagr": q(cg), "rule_dd_share_of_twins_at_or_below": float((dd <= st["max_drawdown"]).mean())}
        rt = ref["twin"]
        b1 = boot(np.log1p(Rw[v]))
        b1["cagr_lo"], b1["cagr_hi"] = (math.exp(b1[k] * WEEKS_A_YEAR) - 1 for k in ("lo", "hi"))
        b4 = boot(Rw[v] - Rtw)
        o = {"twin_weekly_max_abs_diff": float(np.max(np.abs(Rtw - np.asarray(ref["weekly"]["R_twin"], float)))),
             "twin_summary_max_rel_diff": max(
                 worst_rel(twin, rt, ("mean_weekly", "mean_path_cagr", "rule_dd_share_of_twins_at_or_below")),
                 worst_rel(twin["max_drawdown"], rt["max_drawdown"], ("mean", "p05", "p50", "p95")),
                 worst_rel(twin["cagr"], rt["cagr"], ("mean", "p05", "p50", "p95"))),
             "check1_boot_max_rel_diff": worst_rel(b1, ref["check1_boot_weekly_log"],
                                                   ("mean", "lo", "hi", "se", "mde80", "cagr_lo", "cagr_hi")),
             "check4_boot_max_rel_diff": worst_rel(b4, ref["minus_twin_boot"], ("mean", "lo", "hi", "se", "mde80")),
             "verdict": {"recomputed": verdict(st, hold_st, b1, b4), "committed": ref["verdict"]["verdict"]}}
        if v != "VOL":
            ident = v == "EARNED" and r["earned_families_by_year"] is not None and all(
                not r["earned_families_by_year"].get(day_str(d)[:4]) for d in D[:-1])
            o["extra_data"] = {"recomputed": extra_read(st, stats(D, res["VOL"]), Rw[v] - Rw["VOL"], ident),
                               "committed": ref["extra_data"]["judgement"]}
            if "minus_vol_boot_97_5" in ref["extra_data"]:       # absent where no dataset earned a place
                o["extra_data"]["boot_97_5_max_rel_diff"] = worst_rel(
                    boot(Rw[v] - Rw["VOL"], level=1 - 0.05 / 2), ref["extra_data"]["minus_vol_boot_97_5"],
                    ("mean", "lo", "hi", "se", "mde80"))
        sens = {}
        for name, kw, cr in (("costs_x2", {"mult": 2.0}, 0.0), ("costs_x0", {"mult": 0.0}, 0.0),
                             ("flat_0.12pct", {"flat_all": 0.0012}, 0.0), ("half_spread_x1.7", {"hs_mult": 1.7}, 0.0),
                             ("half_spread_x2.5", {"hs_mult": 2.5}, 0.0), ("cash_4pct", {}, 0.04)):
            s = stats(D, book(px, D, L, costs.variant(**kw), cash_rate=cr))
            sens[name] = worst_rel(s, ref["sensitivity"][name], ("cagr", "max_drawdown", "calmar", "cost_pct_per_year"))
        o["sensitivity_max_rel_diff"] = sens
        coins = {}
        for i, sym in enumerate(SYMS):
            s = stats(D, book(px, D, L, costs, coins=(i,), weight=1.0, band=2 * BAND))
            h = stats(D, book(px, D, L, costs, coins=(i,), weight=1.0, hold=True))
            rc = ref["per_coin"][sym]
            coins[sym] = {"rule": worst_rel(s, rc["rule"], ("cagr", "max_drawdown", "calmar", "fills_per_year")),
                          "rule_stops_equal": s["stops"] == rc["rule"]["stops"],
                          "hold": worst_rel(h, rc["hold"], ("cagr", "max_drawdown", "calmar"))}
        o["per_coin_max_rel_diff"] = coins
        eps = episodes(L, res[v], res["ALWAYS_IN"])
        re = ref["episode_list"]
        o["episodes"] = {"count": [len(eps), len(re)],
                         "bounds_equal": [(e["start"], e["end"], e["days"], e["min_level"]) for e in eps]
                         == [(e["start"], e["end"], e["days"], e["min_level"]) for e in re],
                         "value_max_abs_diff": max((abs(a["value"] - b["value"]) for a, b in zip(eps, re)), default=0.0),
                         "usdt_by_coin_max_abs_diff": max((float(np.max(np.abs(np.subtract(a["usdt_by_coin"], b["usdt_by_coin"]))))
                                                           for a, b in zip(eps, re)), default=0.0),
                         "sum_log": [float(sum(e["value"] for e in eps)), ref["episodes"]["sum_log"]]}
        out[v] = o
        log(f"  {v}: twin and reads ({time.time() - t0:.0f} s)")
    return out


# ---------------------------------------------------------------------------------------------- main
def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=1000, help="TWIN draws (the registered 1,000)")
    a = ap.parse_args(argv)
    try:
        from lmap.movers.__main__ import below_normal
        print("priority BelowNormal:", below_normal(), flush=True)
    except Exception as e:                       # the check still runs, just at normal priority
        print("priority unchanged:", type(e).__name__, flush=True)
    t_start = time.time()
    px = load_prices("2026-10-31")
    print(f"spot 1h prices loaded ({time.time() - t_start:.0f} s)", flush=True)
    costs = CostModel()
    report = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "draws": a.draws,
              "raw_bars": raw_bar_check(px, "2021-08", "2026-10"), "periods": {}}
    print(f"raw bars checked ({time.time() - t_start:.0f} s): {report['raw_bars']}", flush=True)
    for step in ("train", "seen"):
        r = json.loads((ROOT / "riskbrake" / f"results_{step}.json").read_text(encoding="utf-8"))
        dates = r["levels_daily"]["dates"]
        D = [ms(d) for d in dates] + [ms(dates[-1]) + DAY]
        assert day_str(D[-1]) + " 01:00" == r["last_exit_fill"], (step, day_str(D[-1]), r["last_exit_fill"])
        P = {"first_decision": dates[0], "last_exit_fill": r["last_exit_fill"], "weeks": len(dates) // 7,
             "results_git_head": r["git_head"][:7], "books": {}}
        res, levels = {}, {}
        for v in ("VOL", "ALL", "EARNED"):
            L = np.array([math.nan if x is None else float(x) for x in r["levels_daily"][v]])
            levels[v] = L
            res[v] = book(px, D, L, costs)
            P["books"][v] = compare(v, D, res[v], r["versions"][v]["stats"], r["daily_nav"],
                                    ref_R=r["versions"][v]["weekly"]["R"], ref_stops=r["versions"][v]["stops"])
            P["books"][v]["stop_isolation"] = stop_isolation(L, res[v])
        ones = np.ones(len(D) - 1)
        res["ALWAYS_IN"] = book(px, D, ones, costs)
        P["books"]["ALWAYS_IN"] = compare("ALWAYS_IN", D, res["ALWAYS_IN"], r["always_in"], r["daily_nav"])
        P["books"]["ALWAYS_IN"]["stop_isolation"] = stop_isolation(ones, res["ALWAYS_IN"])
        res["HOLD"] = book(px, D, ones, costs, hold=True)
        P["books"]["HOLD"] = compare("HOLD", D, res["HOLD"], r["benchmarks"]["HOLD"], r["daily_nav"], ref_R=r["hold_R"])
        for i, name in ((0, "HOLD_BTC"), (1, "HOLD_ETH")):
            res[name] = book(px, D, ones, costs, coins=(i,), weight=1.0, hold=True)
            P["books"][name] = compare(name, D, res[name], r["benchmarks"][name], r["daily_nav"])
        # ALWAYS_IN against HOLD: the stop and the band apart, with and without costs
        gross = costs.variant(mult=0.0)
        variants = {}
        for label, kw in (("HOLD (buy once, never trade)", {"hold": True}),
                          ("level 1, no stop, no band (should equal HOLD)", {"use_stop": False, "band": None}),
                          ("level 1, band only", {"use_stop": False}),
                          ("level 1, stop only", {"band": None}),
                          ("ALWAYS_IN (stop and band)", {})):
            row = {}
            for cl, cm in (("net", costs), ("gross", gross)):
                b = book(px, D, ones, cm, **kw)
                s = stats(D, b)
                row[cl] = {"cagr": s["cagr"], "nav_end": s["nav_end"], "max_drawdown": s["max_drawdown"],
                           "fills": s["fills"], "stops": s["stops"]}
                if label.startswith("level 1, no stop, no band") and cl == "net":
                    row["max_rel_daily_nav_diff_vs_HOLD"] = max(
                        rel(x, y) for x, y in zip(daily_nav(b).values(), daily_nav(res["HOLD"]).values()))
            variants[label] = row
        stop_only = book(px, D, ones, costs, band=None)
        band_only = book(px, D, ones, costs, use_stop=False)
        marks_at = sorted({f["date"] for f in res["ALWAYS_IN"].fills})
        P["fill_fallbacks"] = sum(1 for b in res.values() for f in b.fills
                                  if px.fill(ms(f["date"]), SYMS.index(f["coin"]))[1] != ms(f["date"]) + H)
        P["raw_price_check"] = raw_price_check([f for k in ("VOL", "ALL", "ALWAYS_IN") for f in res[k].fills])
        P["raw_stop_check"] = raw_stop_check([s for k in ("VOL", "ALL", "ALWAYS_IN") for s in res[k].stops])
        P["gap_path"] = {"stop_only_over_HOLD": gap_path(D, stop_only, res["HOLD"], marks_at),
                         "band_only_over_HOLD": gap_path(D, band_only, res["HOLD"], marks_at),
                         "ALWAYS_IN_over_HOLD": gap_path(D, res["ALWAYS_IN"], res["HOLD"], marks_at)}
        P["always_in_vs_hold"] = {"variants": variants, "stop_trips": stop_trips(res["ALWAYS_IN"]),
                                  "band_fills": [{k: f[k] for k in ("date", "coin", "side", "notional", "price")}
                                                 for f in res["ALWAYS_IN"].fills if f["why"] == "band"],
                                  "fills": [{k: f[k] for k in ("date", "coin", "side", "notional", "price", "why",
                                                               "kind", "rate")} for f in res["ALWAYS_IN"].fills]}
        P["vol_stop_trips"] = stop_trips(res["VOL"])
        print(f"{step}: " + ", ".join(
            f"{k} weekly {b['max_rel_weekly_nav_diff']:.1e} daily {b['max_rel_daily_nav_diff']:.1e}"
            if b.get("max_rel_weekly_nav_diff") is not None else f"{k} daily {b['max_rel_daily_nav_diff']:.1e}"
            for k, b in P["books"].items()), flush=True)
        P["reads"] = reads_around(px, D, levels, res, r, costs, a.draws, log=lambda s: print(s, flush=True))
        report["periods"][step] = P
    report["seconds"] = round(time.time() - t_start)
    report["cost_lookups"] = len(costs.memo)
    OUT.write_text(json.dumps(clean(report), indent=1), encoding="utf-8")
    print(f"written {OUT.relative_to(ROOT)} ({report['seconds']} s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
