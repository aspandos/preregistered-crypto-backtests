"""Phase 2 trades, twins and scoring (pumps/preregistration.toml [trades], [costs], [twins], [scoring], [gate]).

A long of 1,000 USDT on each pick at the open of the 00:00 bar h. Exits at bar opens: H24 at the open of h + 24; TP at
the open after the first hourly close >= 1.30 x the entry fill (else h + 24). A missing exit open sells at the last
existing close before it, flagged "gap" (the lmap.movers.engine.trade rule). Costs and funding: lmap.movers.engine.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..movers.data import Panel
from ..movers.engine import NOTIONAL, Costs, _funding, _path
from ..movers.score import block_bootstrap
from .features import Feat, find_events
from .predict import Scores, top_k

HOLD_H = 24
TP_MULT = 1.30
N_TWIN = 20
BP = 1e4
INTERVAL = 0.9875
REPS = 10_000
BLOCK = 7
MDE_FACTOR = 3.34


@dataclass(frozen=True)
class Version:
    name: str
    scores: str          # "M50", "M30" or "RV"
    K: int
    exit: str            # "H24" or "TP"
    counted: bool = False
    side: int = 1        # 1 long, -1 short (pumps/watchlist.toml [short_books]; H24 only)


COUNTED = [Version("M50_K10_H24", "M50", 10, "H24", True), Version("M50_K10_TP", "M50", 10, "TP", True),
           Version("M30_K10_H24", "M30", 10, "H24", True), Version("M30_K10_TP", "M30", 10, "TP", True)]
REPORTED = ([Version(f"{m}_K{k}_{e}", m, k, e) for m in ("M50", "M30") for k in (20, 50) for e in ("H24", "TP")]
            + [Version("RV_K10_H24", "RV", 10, "H24"), Version("RV_K10_TP", "RV", 10, "TP")])


def trade_at(p: Panel, j: int, T: int, d: int, x_open: int, slip: float, fee: float, path: bool = False) -> dict | None:
    """Entry at the open of bar T, exit at the open of bar x_open; if that open is missing, at the last existing close
    in [T, x_open), flagged gap. Funding at settlements in (entry, exit]. Same arithmetic as movers.engine.trade."""
    o = p.O[T, j]
    if not np.isfinite(o):
        return None
    pe = o * (1 + d * slip)
    Q = NOTIONAL / pe
    ox = p.O[x_open, j] if x_open < p.n else np.nan
    if np.isfinite(ox):
        raw, xb, t_ref, gap = ox, x_open - 1, p.time(x_open), False
    else:
        fin = np.where(np.isfinite(p.C[T:x_open, j]))[0]
        xb = T + int(fin[-1])
        raw, t_ref, gap = p.C[xb, j], p.time(xb), True
    px = raw * (1 - d * slip)
    fees = fee * (pe + px) * Q
    fund, n_fund = _funding(p, j, p.time(T), t_ref, d, Q, pe)
    price_pnl = d * (px - pe) * Q
    gross = d * (raw / o - 1.0)
    net = (price_pnl - fees + fund) / NOTIONAL
    out = {"j": j, "T": T, "d": d, "x_open": x_open, "xb": xb, "gap": gap, "gross": gross, "fund": fund / NOTIONAL,
           "fee": fees / NOTIONAL, "slip": gross - price_pnl / NOTIONAL, "net": net, "pe": pe}
    if path:
        out["path"] = _path(p, j, T, xb, d, pe, Q, slip, fee, net)
    return out


def exit_open(p: Panel, j: int, T: int, slip: float, rule: str) -> tuple[int, str]:
    """The exit bar's index (its open is the fill) and the reason."""
    if rule == "TP":
        o = p.O[T, j]
        lvl = TP_MULT * o * (1 + slip)
        with np.errstate(invalid="ignore"):
            hit = np.where(p.C[T:min(T + HOLD_H, p.n), j] >= lvl)[0]
        if hit.size:
            return T + int(hit[0]) + 1, "tp"
    return T + HOLD_H, "time"


def one(p: Panel, F: Feat, j: int, T: int, rule: str, costs: Costs, path: bool = False, d: int = 1) -> dict | None:
    sig, v7 = float(F.X["rv24"][T, j]), float(F.v7[T, j])
    sig = sig if np.isfinite(sig) else 0.0
    slip = costs.slippage(sig, v7)
    if not np.isfinite(p.O[T, j]):
        return None
    if d != 1 and rule != "H24":
        raise ValueError("short books are H24 only")
    x, reason = exit_open(p, j, T, slip, rule)
    t = trade_at(p, j, T, d, x, slip, costs.fee, path=path)
    if t is None:
        return None
    s = trade_at(p, j, T, -d, x, slip, costs.fee)
    t.update({"reason": "gap" if t["gap"] else reason, "twin_dir": 0.5 * (t["net"] + s["net"]), "s": slip,
              "v7": v7, "sigma": sig, "symbol": p.symbols[j]})
    return t


def run_book(p: Panel, F: Feat, elig: np.ndarray, S: Scores, v: Version, costs: Costs = Costs(),
             twin: bool = True, path: bool = True, seed: int = 0) -> list[dict]:
    """Every pick of version v with its direction twin and (twin=True) its random-coin twin."""
    rng = np.random.default_rng(seed)
    trades = []
    for i, h in enumerate(S.hours):
        h = int(h)
        c = S.cols[i]
        if c.size == 0 or h + HOLD_H >= p.n:
            continue
        picks = top_k(c, S.score[i], v.K)
        day = []
        for j in picks:
            t = one(p, F, int(j), h, v.exit, costs, path=path, d=v.side)
            if t is not None:
                day.append(t)
        if not day:
            continue
        tw = np.nan
        if twin:
            draw = rng.choice(c, N_TWIN, replace=c.size < N_TWIN)
            nets = [x["net"] for x in (one(p, F, int(j), h, v.exit, costs, d=v.side) for j in draw) if x is not None]
            tw = float(np.mean(nets)) if nets else np.nan
        for t in day:
            t["twin_coin"] = tw
        trades += day
    return trades


def chase_book(p: Panel, F: Feat, elig: np.ndarray, first_day: str, last_day: str, D: float = 0.20,
               costs: Costs = Costs(), down: bool = False) -> list[dict]:
    """CHASE20 (reported): every first close at +D over 24 h (eligible, repeats merged), long at the next open, 24 h.
    down=True: CHASE_DN20, the first close at -D, short at the next open (pumps/watchlist.toml [short_books])."""
    ev = find_events(p.C, elig, D, down=down)
    d = -1 if down else 1
    a, b = p.index(first_day), p.index(last_day) + 23
    out = []
    for t, j, ok in zip(ev.t, ev.j, ev.studied):
        T = int(t) + 1
        if not ok or T < a or T > b or T + HOLD_H >= p.n:
            continue
        x = one(p, F, int(j), T, "H24", costs, path=False, d=d)
        if x is not None:
            x["twin_coin"] = np.nan
            out.append(x)
    return out


# ---------------------------------------------------------------------------------------------- scoring
def frame(trades: list[dict], p: Panel) -> pd.DataFrame:
    cols = ["symbol", "j", "T", "x_open", "reason", "gross", "fee", "slip", "fund", "net", "twin_dir", "twin_coin",
            "v7", "sigma", "s"]
    t = pd.DataFrame([{k: x.get(k) for k in cols} for x in trades], columns=cols)
    t["year"] = pd.to_datetime(p.t0 + t["T"].astype("int64") * 3_600_000, unit="ms", utc=True).dt.year
    return t


def boot(t: pd.DataFrame, first_T: int, n_days: int, col: str = "net", minus: str | None = None,
         interval: float = INTERVAL, reps: int = REPS) -> dict:
    x = t[col].to_numpy(float) - (t[minus].to_numpy(float) if minus else 0.0)
    ok = np.isfinite(x)
    k = ((t["T"].to_numpy() - first_T) // 24).astype(int)[ok]
    dn = np.bincount(k, weights=x[ok], minlength=n_days)
    dc = np.bincount(k, minlength=n_days).astype(float)
    b = block_bootstrap(dn, dc, reps=reps, block=BLOCK, seed=0, interval=interval)
    mean = float(dn.sum() / dc.sum()) if dc.sum() else np.nan
    return {"mean_bp": mean * BP, "lo_bp": b["lo"] * BP, "hi_bp": b["hi"] * BP, "mde80_bp": MDE_FACTOR * b["se"] * BP,
            "n": int(dc.sum())}


def basic(t: pd.DataFrame) -> dict:
    if not len(t):
        return {"trades": 0}
    win, loss = t.loc[t["net"] > 0, "net"], t.loc[t["net"] <= 0, "net"]
    mw = float(win.mean()) if len(win) else 0.0
    ml = float(-loss.mean()) if len(loss) else 0.0
    return {"trades": int(len(t)), "gross_bp": float(t["gross"].mean() * BP), "fee_bp": float(t["fee"].mean() * BP),
            "slip_bp": float(t["slip"].mean() * BP), "fund_bp": float(t["fund"].mean() * BP),
            "net_bp": float(t["net"].mean() * BP), "twin_dir_bp": float(t["twin_dir"].mean() * BP),
            "twin_coin_bp": float(t["twin_coin"].mean() * BP) if "twin_coin" in t else float("nan"),
            "win_rate": float((t["net"] > 0).mean()), "breakeven_win_rate": ml / (mw + ml) if mw + ml > 0 else np.nan,
            "exit_reasons": {k: int(v) for k, v in t["reason"].value_counts().items()},
            "slip_bp_median_side": float(t["s"].median() * BP)}


def per_year(t: pd.DataFrame) -> dict:
    return {int(y): {"trades": int(len(g)), "net_bp": float(g["net"].mean() * BP),
                     "net_minus_twin_coin_bp": float((g["net"] - g["twin_coin"]).mean() * BP)}
            for y, g in t.groupby("year")}


def concentration(t: pd.DataFrame) -> dict:
    tot = float(t["net"].sum())
    by_coin = t.groupby("symbol")["net"].sum().sort_values(ascending=False)
    top10 = t["net"].sort_values(ascending=False).head(10).sum()
    terc = pd.qcut(t["v7"].rank(method="first"), 3, labels=["low", "mid", "high"]) if len(t) >= 3 else None
    out = {"net_usdt": tot * NOTIONAL, "top5_coins": [(s, float(v * NOTIONAL)) for s, v in by_coin.head(5).items()],
           "top10_trades_usdt": float(top10 * NOTIONAL)}
    if terc is not None:
        out["v7_tercile_net_bp"] = {str(k): float(g["net"].mean() * BP) for k, g in t.groupby(terc, observed=True)}
    return out


def gate(prec_lift_ci: list, years: dict, pooled_vs_twin: dict, need_years=(2022, 2023, 2024)) -> dict:
    g1 = bool(np.isfinite(prec_lift_ci[0]) and prec_lift_ci[0] > 1.0)
    g2 = all(y in years and years[y]["net_bp"] > 0 for y in need_years)
    g3 = bool(np.isfinite(pooled_vs_twin["lo_bp"]) and pooled_vs_twin["lo_bp"] > 0)
    g4 = all(y in years and years[y]["trades"] >= 30 for y in need_years)
    return {"G1_precision_lift": g1, "G2_net_each_year": g2, "G3_net_minus_coin_twin": g3, "G4_trades": g4,
            "passed": g1 and g2 and g3 and g4}
