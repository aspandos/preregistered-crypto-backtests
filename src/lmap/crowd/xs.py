"""Cross-sectional fades X1, X2 over the movers coin set (crowd/preregistration.toml [crowd.variants.X*]).

Data: lmap.movers.data.load (1h klines and settled funding of the 676 frozen USDT perpetuals), unchanged. The
universe, the liquidity ranking and the funding sums come from lmap.trendml.data.build, unchanged: at boundary m
(00:00 of day m) the top 50 eligible coins by 28-day median quote volume, and fund1 / fund7 = the rates settled in
(m - 1 d, m] / (m - 7 d, m]. A decision at 00:00 of day d fills at the open of the 01:00 bar and exits at the open
of the bar hold hours later; prices, gap exits and funding come from lmap.trendml.data.unit_returns, unchanged.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from ..movers.data import DAY_MS, HOUR_MS, Panel
from ..trendml.data import Study, unit_returns
from .score import COLUMNS, summarize

K = 5
TOP_N = 50
FILL_HOUR = 1
NOTIONAL = 1_000.0
X_VARIANTS = {               # name: (Study funding array, hold in hours, capital)
    "X1_xs1d_K5_24h": ("fund1", 24, 10_000.0),
    "X2_xs7d_K5_72h": ("fund7", 72, 30_000.0),
}


@dataclasses.dataclass(frozen=True)
class Costs:
    fee: float = 0.0005
    slip_bps: float = 1.0

    @property
    def slip(self) -> float:
        return self.slip_bps / 10_000


SENSITIVITY = {"slip_0bp": Costs(slip_bps=0.0), "slip_2bp": Costs(slip_bps=2.0), "fee_0.04%": Costs(fee=0.0004),
               "costs_x2": Costs(fee=0.001, slip_bps=2.0)}


def period_days(st: Study, period: tuple[str, str], hold_h: int) -> np.ndarray:
    """Decision days of the period whose exit fill (01:00 of the entry day + hold) is at or before 23:00 of its
    last day."""
    lo, hi = st.day(period[0]), st.day(period[1])
    last = (hi * 24 + 23 - FILL_HOUR - hold_h) // 24
    return np.arange(lo, min(last, st.D - 1) + 1)


def picks(st: Study, d: int, stat: np.ndarray) -> tuple[list, list]:
    """Shorts: the K universe coins with the highest statistic, if > 0. Longs: the K lowest, if < 0. Ties by column
    (symbol name) order."""
    U = np.asarray(st.universe(d, TOP_N))
    if U.size == 0:
        return [], []
    v = stat[d, U]
    pos = np.flatnonzero(v > 0)
    neg = np.flatnonzero(v < 0)
    shorts = U[pos[np.lexsort((U[pos], -v[pos]))][:K]].tolist()
    longs = U[neg[np.lexsort((U[neg], v[neg]))][:K]].tolist()
    return shorts, longs


def nets(PR: np.ndarray, GF: np.ndarray, s: int, c: Costs) -> dict:
    """Net, gross, cost and funding cost of direction s from the long unit returns (fractions of the notional)."""
    ratio = (1 + PR) * (1 - s * c.slip) / (1 + s * c.slip)
    fund = -s * GF / (1 + s * c.slip)
    net = s * (ratio - 1) - c.fee * (1 + ratio) - fund
    gross = s * PR
    return {"net": net, "gross": gross, "fund": fund, "cost": gross - net - fund}


def _path(p: Panel, j: int, s: int, h0: int, h1: int, net: float, c: Costs) -> tuple[int, np.ndarray]:
    """Marked-to-market value (fraction of notional) at the close of every 1h bar from h0 to the exit."""
    Cj = p.C[:, j]
    P0 = p.O[h0, j]
    pe = P0 * (1 + s * c.slip)
    end = min(h1, p.n)
    cl = Cj[h0:end].copy()
    fin = np.flatnonzero(np.isfinite(cl))
    cl = cl[:fin[-1] + 1] if fin.size else cl[:1]
    for k in range(cl.size):
        if not np.isfinite(cl[k]):
            cl[k] = cl[k - 1] if k else P0
    r = cl * (1 - s * c.slip) / pe
    val = s * (r - 1) - c.fee * (1 + r)
    ft, fr = p.f_t[j], p.f_rate[j]
    if ft.size:
        t_e = p.t0 + h0 * HOUR_MS
        t_x = p.t0 + (h0 + cl.size) * HOUR_MS
        a, b = np.searchsorted(ft, t_e, side="right"), np.searchsorted(ft, t_x, side="right")
        acc = np.zeros(cl.size)
        for i in range(a, b):
            k = int((ft[i] - p.t0) // HOUR_MS)
            mark = p.O[k, j] if k < p.n and np.isfinite(p.O[k, j]) else cl[min(max(k - h0 - 1, 0), cl.size - 1)]
            v = s * fr[i] * mark / pe
            if np.isfinite(v) and k - h0 < cl.size:
                acc[max(k - h0, 0):] += v
        val = val - acc
    val[-1] = net
    return h0, val


def equity(p: Panel, trades: list, c: Costs, h_lo: int, h_hi: int, capital: float) -> np.ndarray:
    inc = np.zeros(h_hi - h_lo + 1)
    for j, s, h0, h1, net in trades:
        g, v = _path(p, j, s, h0, h1, net, c)
        v = v * NOTIONAL
        g -= h_lo
        inc[g] += v[0]
        stop = min(g + v.size, inc.size)
        inc[g + 1:stop] += np.diff(v)[:stop - g - 1]
    return capital + np.cumsum(inc)


def score_variant(st: Study, name: str, period: tuple[str, str], c: Costs = Costs(), p_prices: Panel | None = None,
                  reps: int | None = None, cache: dict | None = None) -> dict:
    """p_prices: the panel whose prices are traded (the real one, or a shuffled copy for the shuffled-train check);
    the universe and the funding signal always come from st."""
    stat_name, hold_h, capital = X_VARIANTS[name]
    stat = getattr(st, stat_name)
    p = st.p if p_prices is None else p_prices
    days = period_days(st, period, hold_h)
    h0 = days * 24 + FILL_HOUR
    key = (id(p), hold_h)
    if cache is not None and key in cache:
        PR, GF, GAP, OK, NF = cache[key]
    else:
        PR, GF, GAP, OK, NF = unit_returns(p, h0, h0 + hold_h)
        if cache is not None:
            cache[key] = (PR, GF, GAP, OK, NF)
    N = {s: nets(PR, GF, s, c) for s in (1, -1)}
    inU = np.zeros(PR.shape, bool)
    for i, d in enumerate(days):
        inU[i, np.asarray(st.universe(int(d), TOP_N), dtype=np.int64)] = True
    tw = {}
    for s in (1, -1):
        m = inU & OK & np.isfinite(N[s]["net"])
        with np.errstate(invalid="ignore"):
            tw[s] = np.where(m.sum(axis=0) > 0, np.where(m, N[s]["net"], 0).sum(axis=0) / np.maximum(m.sum(axis=0), 1), np.nan)
    rows, eq_trades = [], []
    sk = {"skipped_missing_entry_bar": 0, "gap_exits": 0, "days_without_short": 0, "days_without_long": 0,
          "days_without_universe": 0}
    for i, d in enumerate(days):
        if not len(st.universe(int(d), TOP_N)):
            sk["days_without_universe"] += 1
        shorts, longs = picks(st, int(d), stat)
        sk["days_without_short"] += int(not shorts)
        sk["days_without_long"] += int(not longs)
        for s, cols in ((-1, shorts), (1, longs)):
            for j in cols:
                if not OK[i, j]:
                    sk["skipped_missing_entry_bar"] += 1
                    continue
                n_ = N[s]
                net = float(n_["net"][i, j])
                rows.append({"day": i, "dir": s, "net": net, "gross": float(n_["gross"][i, j]),
                             "cost": float(n_["cost"][i, j]), "fund": float(n_["fund"][i, j]),
                             "twin_dir": float(0.5 * (N[1]["net"][i, j] + N[-1]["net"][i, j])),
                             "twin_time": float(tw[s][j]), "entry_ms": st.p.t0 + int(h0[i]) * HOUR_MS,
                             "hold_h": hold_h, "symbol": st.p.symbols[j], "col": int(j),
                             "value": float(stat[int(d), j])})
                sk["gap_exits"] += int(GAP[i, j])
                eq_trades.append((j, s, int(h0[i]), int(h0[i]) + hold_h, net))
    t = pd.DataFrame(rows, columns=COLUMNS + ["symbol", "col", "value"])
    h_lo = int(days[0]) * 24 if days.size else 0
    h_hi = st.day(period[1]) * 24 + 23
    eq = equity(p, eq_trades, c, h_lo, min(h_hi, p.n - 1), capital) if days.size else np.array([capital])
    kw = {} if reps is None else {"reps": reps}
    res = {"variant": name, "statistic": stat_name, "hold_h": hold_h, "decision_days": int(days.size), **sk,
           **summarize(t, int(days.size), eq, capital, NOTIONAL, **kw)}
    sens = {}
    for k, cc in SENSITIVITY.items():
        v = [float(nets(PR[r["day"], r["col"]], GF[r["day"], r["col"]], r["dir"], cc)["net"]) for r in rows]
        sens[k] = float(np.mean(v) * 1e4) if v else np.nan
    res["sensitivity_mean_net_bp"] = sens
    if len(t):
        res["symbols_traded"] = int(t["symbol"].nunique())
        res["top_symbols"] = {k: int(v) for k, v in t["symbol"].value_counts().head(10).items()}
        res["trades_per_day"] = float(len(t) / days.size)
    return res


def shuffled_panel(p: Panel, seed: int = 0) -> Panel:
    """Each coin's 1h log returns between its existing bars, randomly permuted (seed 0); opens rebuilt as the previous
    close; volumes, funding and missing bars kept. Breaks any link between funding and later price moves."""
    rng = np.random.default_rng(seed)
    O2, C2 = np.full_like(p.O, np.nan), np.full_like(p.C, np.nan)
    for j in range(p.C.shape[1]):
        fin = np.flatnonzero(np.isfinite(p.C[:, j]) & np.isfinite(p.O[:, j]))
        if fin.size < 2:
            O2[fin, j], C2[fin, j] = p.O[fin, j], p.C[fin, j]
            continue
        c = p.C[fin, j]
        r = np.diff(np.log(c))
        rng.shuffle(r)
        c2 = c[0] * np.exp(np.concatenate([[0.0], np.cumsum(r)]))
        C2[fin, j] = c2
        O2[fin, j] = np.concatenate([[p.O[fin[0], j]], c2[:-1]])
    return dataclasses.replace(p, O=O2, C=C2, qa={"shuffled": True, "seed": seed})
