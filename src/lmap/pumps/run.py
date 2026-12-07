"""Phase 2 runs: the train walk-forward (2022-24) and the seen read (2025 - Oct 2026), as pumps/preregistration.toml
fixes them. Results go to pumps/results_train.json and pumps/results_seen.json."""
from __future__ import annotations

import numpy as np

from ..movers.data import Panel
from ..movers.engine import Costs
from ..movers.score import equity_drawdown
from . import book as B
from . import predict as P
from .anatomy import ratio_ci
from .features import Feat, label_ret


def precision_table(scorers: dict, Y: np.ndarray) -> dict:
    out = {}
    for name, S in scorers.items():
        for K in P.KS:
            for X in P.LABELS:
                d = P.precision(S, Y, K, X)
                r = ratio_ci(d["a_hit"], d["a_n"], d["b_hit"], d["b_n"])
                base = d["b_hit"].sum() / max(d["b_n"].sum(), 1)
                out[f"{name}/K{K}/{X}"] = {**r, "base": float(base), "alerts": int(d["a_n"].sum()),
                                           "hits": int(d["a_hit"].sum())}
    return out


def hit_timing(p: Panel, S: P.Scores, Y: np.ndarray, K: int = 10, X: float = 0.50) -> dict:
    """For picks that did pump: hours from the 00:00 entry to the first close at +X over C[h-1], and the share whose
    first hourly close (bar h) was already at least +30% (too late to enter at that close)."""
    hours, first30 = [], []
    for i, h in enumerate(S.hours):
        c = S.cols[i]
        if c.size == 0:
            continue
        for j in P.top_k(c, S.score[i], K):
            if not (np.isfinite(Y[h, j]) and Y[h, j] >= X):
                continue
            ref = p.C[h - 1, j]
            seg = p.C[h:h + 24, j] / ref - 1
            k = np.where(seg >= X)[0]
            hours.append(int(k[0]) + 1 if k.size else np.nan)
            first30.append(bool(np.isfinite(seg[0]) and seg[0] >= 0.30))
    h = np.asarray(hours, float)
    return {"hits": int(h.size), "hours_to_X_q": [float(v) for v in np.nanquantile(h, (0.25, 0.5, 0.75))] if h.size
            else None, "share_first_close_already_30pct": float(np.mean(first30)) if first30 else None}


def version_result(p: Panel, trades: list, period: tuple, K: int, counted: bool,
                   interval: float = B.INTERVAL) -> dict:
    t = B.frame(trades, p)
    first_T = p.index(period[0])
    n_days = (p.index(period[1]) - first_T) // 24 + 1
    res = {"basic": B.basic(t), "per_year": B.per_year(t) if len(t) else {}}
    if not len(t):
        return res
    reps = B.REPS if counted else 2000
    res["net"] = B.boot(t, first_T, n_days, reps=reps, interval=interval)
    res["net_minus_twin_coin"] = B.boot(t, first_T, n_days, minus="twin_coin", reps=reps, interval=interval)
    res["net_minus_twin_dir"] = B.boot(t, first_T, n_days, minus="twin_dir", reps=reps, interval=interval)
    res["concentration"] = B.concentration(t)
    if counted and "path" in trades[0]:
        dd = equity_drawdown(p, trades, period, 1000.0 * K)
        res["max_drawdown_usdt"] = dd
        res["max_drawdown_pct_capital"] = dd / (1000.0 * K)
    return res


def run(p: Panel, F: Feat, years: list[int], period: tuple[str, str], gate_years: tuple | None, log=print) -> dict:
    elig = F.elig()
    Y = label_ret(p.C, 24)
    scorers = {}
    fits = {}
    for m, X in P.MODELS.items():
        log(f"{m}: walk-forward")
        S = P.walk_forward(p, F, elig, Y, X, years, period[1], log=log)
        scorers[m] = S
        fits[m] = S.fits
    scorers["RV"] = P.feature_scores(F, elig, scorers["M50"].hours, "rv24")
    log("precision")
    prec = precision_table(scorers, Y)
    out = {"period": list(period), "years": years, "fits": fits, "precision": prec,
           "hit_timing": {m: hit_timing(p, scorers[m], Y, 10, 0.50) for m in ("M50", "M30", "RV")},
           "versions": {}}
    for v in B.COUNTED + B.REPORTED:
        log(f"book {v.name}")
        trades = B.run_book(p, F, elig, scorers[v.scores], v, path=v.counted)
        res = version_result(p, trades, period, v.K, v.counted)
        res["counted"] = v.counted
        if v.counted:
            stress = B.run_book(p, F, elig, scorers[v.scores], v, costs=Costs(slip_mult=2.0), twin=False, path=False)
            res["slip_x2_net_bp"] = float(np.mean([x["net"] for x in stress]) * B.BP) if stress else None
            if gate_years:
                own = prec[f"{v.scores}/K{v.K}/{P.MODELS[v.scores]}"]
                res["gate"] = B.gate(own["lift_ci"], res["per_year"], res["net_minus_twin_coin"], gate_years)
        out["versions"][v.name] = res
    log("chase")
    ch = B.chase_book(p, F, elig, period[0], period[1])
    ct = B.frame(ch, p)
    first_T = p.index(period[0])
    n_days = (p.index(period[1]) - first_T) // 24 + 1
    out["chase20"] = {"basic": B.basic(ct) if len(ct) else {"trades": 0},
                      "net": B.boot(ct, first_T, n_days, reps=2000) if len(ct) else None,
                      "net_minus_twin_dir": B.boot(ct, first_T, n_days, minus="twin_dir", reps=2000) if len(ct) else None,
                      "per_year": {int(y): {"trades": int(len(g)), "net_bp": float(g["net"].mean() * B.BP)}
                                   for y, g in ct.groupby("year")} if len(ct) else {}}
    return out
