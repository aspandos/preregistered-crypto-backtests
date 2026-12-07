"""The weekly book, as fixed in trendml/preregistration.toml ([trendml.baseline], [trendml.sizing], [trendml.fills],
[trendml.costs], [trendml.controls]).

Each decision day m (a Monday for the scored books) sets target notionals n_i on U(m); the book trades from last
week's quantities, drifted with price, to the targets at the 01:00 fill, holds the quantities for 7 days and is
closed at the end of the period. A position's P&L over its week is n_i x g_i, with g_i = PR + GF the long unit
return of lmap.trendml.data (gap exits and funding included).
"""
from __future__ import annotations

from typing import Callable

import numpy as np

from .data import FILL_HOUR, HOLD_DAYS, LOOKBACKS, TOP_N, Study

CAPITAL = 10_000.0
SIGMA_TARGET = 0.50
FEE = 0.0005
SLIP = 0.0001
COST = FEE + SLIP


def baseline_signal(st: Study, m: int, cols: np.ndarray, mode: str, lookbacks=LOOKBACKS) -> np.ndarray:
    x = np.stack([st.X[L][m, cols] for L in lookbacks])
    return np.mean(np.sign(x), axis=0) if mode == "LS" else np.mean(x > 0, axis=0)


def ml_signal(pred: np.ndarray, sd_fit: float, mode: str) -> np.ndarray:
    z = pred / sd_fit if sd_fit > 0 else np.zeros_like(pred)
    return np.clip(z, -1.0, 1.0) if mode == "LS" else np.clip(z, 0.0, 1.0)


def run_book(st: Study, days: np.ndarray, signal: Callable[[int, np.ndarray], np.ndarray], lf: bool,
             top_n: int = TOP_N, cost: float = COST, funding: bool = True, marks: bool = False) -> dict:
    """Weekly series of the book on consecutive decision days. Money in USDT; `net` etc. are fractions of CAPITAL.

    signal(m, cols) -> s on cols = U(m) (top_n by liquidity); lf says which random-direction twin applies. The
    per-coin cap is CAPITAL / top_n, so gross exposure stays <= 1x in the top-20 and top-100 sensitivities too."""
    W, S = days.size, len(st.p.symbols)
    N = np.zeros((W, S))
    G = np.zeros((W, S))
    inU = np.zeros((W, S), bool)
    out = {k: np.zeros(W) for k in ("pnl", "price", "fund", "cost_trade", "cost_gap", "cost_close", "turnover",
                                    "gross_exposure", "long_exposure", "short_exposure")}
    cnt = {k: np.zeros(W, np.int64) for k in ("positions", "universe", "skipped", "gap_exits", "funding_missing")}
    carry = np.zeros(S)
    for k, m in enumerate(days):
        cols = st.universe(m, top_n)
        ok = st.OK[m]
        s = signal(m, cols) if cols.size else np.zeros(0)
        n = np.zeros(S)
        if cols.size:
            n[cols] = CAPITAL / top_n * s * np.minimum(1.0, SIGMA_TARGET / st.sig_ann[m, cols])
        cnt["universe"][k] = cols.size
        cnt["skipped"][k] = int((~ok[cols]).sum()) if cols.size else 0
        inU[k, cols] = True
        inU[k] &= ok
        n[~ok] = 0.0
        pr = np.where(ok, st.PR[m], 0.0)
        gf = np.where(ok, st.GF[m], 0.0) if funding else np.zeros(S)
        gap = st.GAP[m] & ok
        traded = np.abs(n - carry)
        out["cost_trade"][k] = cost * traded.sum()
        out["turnover"][k] = traded.sum()
        out["price"][k] = float(n @ pr)
        out["fund"][k] = float(n @ gf)
        out["pnl"][k] = out["price"][k] + out["fund"][k]
        held = n != 0
        out["cost_gap"][k] = cost * float(np.abs(n[gap]) @ (1.0 + pr[gap]))
        carry = np.where(gap, 0.0, n * (1.0 + pr))
        out["gross_exposure"][k] = np.abs(n).sum()
        out["long_exposure"][k] = n[n > 0].sum()
        out["short_exposure"][k] = -n[n < 0].sum()
        cnt["positions"][k] = int(held.sum())
        cnt["gap_exits"][k] = int((held & gap).sum())
        cnt["funding_missing"][k] = int((held & ~gap & (st.NF[m] == 0)).sum())
        N[k] = n
        G[k] = np.where(ok, st.PR[m] + (st.GF[m] if funding else 0.0), 0.0)
    if W:
        out["cost_close"][-1] = cost * np.abs(carry).sum()
    cost_all = out["cost_trade"] + out["cost_gap"] + out["cost_close"]
    net_usdt = out["pnl"] - cost_all
    # Twins ([trendml.controls]); both pay the rule's costs, so rule - twin removes them.
    pos = N > 0
    long_pnl = (np.where(pos, N, 0.0) * G).sum(axis=1)
    # random direction: LS -> E[gross] = 0; LF -> long or flat with probability 1/2
    diff_dir = 0.5 * long_pnl if lf else out["pnl"].copy()
    # random time: the coin's mean unit return over the period's weeks in which it was in U and enterable
    gbar = np.where(inU.sum(axis=0) > 0, (G * inU).sum(axis=0) / np.maximum(inU.sum(axis=0), 1), 0.0)
    diff_time = out["pnl"] - N @ gbar
    res = {"days": days, "N": N, "G": G, "inU": inU, "gbar": gbar,
           "net": net_usdt / CAPITAL, "gross": out["pnl"] / CAPITAL, "price": out["price"] / CAPITAL,
           "fund": out["fund"] / CAPITAL, "cost": cost_all / CAPITAL, "turnover": out["turnover"] / CAPITAL,
           "gross_exposure": out["gross_exposure"] / CAPITAL, "long_exposure": out["long_exposure"] / CAPITAL,
           "short_exposure": out["short_exposure"] / CAPITAL,
           "diff_dir": diff_dir / CAPITAL, "diff_time": diff_time / CAPITAL,
           "entry_cost": out["cost_trade"] / CAPITAL, **{k: v for k, v in cnt.items()}, "lf": lf}
    if marks:
        res["equity"] = equity_curve(st, res)
    return res


def _ffill(a: np.ndarray) -> np.ndarray:
    idx = np.where(np.isfinite(a), np.arange(a.shape[0])[:, None], 0)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return a[idx, np.arange(a.shape[1])]


def equity_curve(st: Study, res: dict) -> np.ndarray:
    """Equity in USDT: capital + realized weekly net + open positions marked at each 1h close of the week (exit
    cost not included). The rebalance cost is taken at the start of each week."""
    p = st.p
    eq = [CAPITAL]
    realized = 0.0
    for k, m in enumerate(res["days"]):
        h0 = int(m) * 24 + FILL_HOUR
        h1 = h0 + HOLD_DAYS * 24
        n = res["N"][k]
        cols = np.flatnonzero(n != 0)
        base = CAPITAL + realized - res["entry_cost"][k] * CAPITAL
        if cols.size:
            C = _ffill(p.C[h0:h1, cols])
            mark = (C / p.O[h0, cols] - 1.0) @ n[cols]
            eq.extend((base + mark).tolist())
        realized += res["net"][k] * CAPITAL
        eq.append(CAPITAL + realized)
    return np.asarray(eq)


def max_drawdown(eq: np.ndarray) -> float:
    return float(np.max(np.maximum.accumulate(eq) - eq)) if eq.size else 0.0
