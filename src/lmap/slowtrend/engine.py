"""slowtrend engine (slowtrend/preregistration.toml): daily closes, signals, the weekly long-or-cash book, twins.

Timeline at a decision Monday m (00:00 UTC):
    ... | day m-1 (Sunday): its last 1h close = c(m) | m | bar m (00:00) | bar m+1h: fill at its open | ...
          signals read c(D) for D <= m only              no input       the trade happens here
Everything a decision uses is a daily close at or before m; the book trades at the open of the 01:00 bar (or the
first existing bar of the next 23 hours). Paper only, not advice.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
WEEK_MS = 7 * DAY_MS
CAP = 10_000.0
FEE = 0.0010
SLIP = 0.0002
COST = FEE + SLIP                    # per side, on traded notional
BAND = 0.10
VOL_TARGET = 0.40
VOL_DAYS = 30
VOL_MIN = 25
MA = (50, 100, 200)
MOM_DAYS = 182
HIST = 200
MAX_FILLED = 5
FILL_LAG_H = 1
FILL_WINDOW_H = 24                   # the 01:00 bar and the next 23
VARIANTS = ("V1", "V2", "V3", "V4")
WEEKS_A_YEAR = 365.25 / 7


# ---------------------------------------------------------------------------------------------- daily closes
@dataclass
class Daily:
    D: np.ndarray                    # (nd,) day boundaries (ms); D_j = t0 + (j + 1) days
    c: np.ndarray                    # (nd, k) close at D_j; a day with no bar takes the previous close; NaN before any
    filled: np.ndarray               # (nd, k) True where c was carried from an earlier day


def daily(t0: int, close_h: np.ndarray) -> Daily:
    """c(D) = close of the last existing 1h bar in [D - 24 h, D). t0 must be a day boundary."""
    if t0 % DAY_MS:
        raise ValueError("t0 must be 00:00 UTC")
    n, k = close_h.shape
    nd = n // 24
    C = close_h[: nd * 24].reshape(nd, 24, k)
    fin = np.isfinite(C)
    last_i = np.where(fin, np.arange(24)[None, :, None], -1).max(axis=1)
    has = last_i >= 0
    last = np.take_along_axis(C, np.maximum(last_i, 0)[:, None, :], axis=1)[:, 0, :]
    last = np.where(has, last, np.nan)
    c = pd.DataFrame(last).ffill().to_numpy()
    filled = ~has & np.isfinite(c)
    D = t0 + (np.arange(nd, dtype=np.int64) + 1) * DAY_MS
    return Daily(D, c, filled)


# ---------------------------------------------------------------------------------------------- signals
@dataclass
class Signals:
    m: np.ndarray                    # (K,) decision times
    votes: dict                      # "a50", "a100", "a200", "mom" -> (K, k) of 0.0 / 1.0, NaN where undefined
    sigma: np.ndarray                # (K, k) annualized 30-day volatility, NaN where undefined
    ok: np.ndarray                   # (K, k) the data rule allows a decision


def signals_at(d: Daily, m: np.ndarray) -> Signals:
    """Votes and volatility at each decision time m (a day boundary), from c(D) for D <= m only."""
    m = np.asarray(m, np.int64)
    K, k = m.size, d.c.shape[1]
    j_all = (m - d.D[0]) // DAY_MS
    votes = {f"a{L}": np.full((K, k), np.nan) for L in MA}
    votes["mom"] = np.full((K, k), np.nan)
    sigma = np.full((K, k), np.nan)
    ok = np.zeros((K, k), bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.log(d.c[1:] / d.c[:-1])                      # lr[t]: the return ending at D_(t+1)
    lr_ok = np.isfinite(lr) & ~d.filled[1:] & ~d.filled[:-1]
    for w in range(K):
        j = int(j_all[w])
        if j < HIST - 1 or j >= d.D.size or d.D[j] != m[w]:
            continue
        for i in range(k):
            win = d.c[j - HIST + 1: j + 1, i]
            if not np.isfinite(win).all() or d.filled[j, i] or d.filled[j - HIST + 1: j + 1, i].sum() > MAX_FILLED:
                continue
            ok[w, i] = True
            cm = win[-1]
            for L in MA:
                votes[f"a{L}"][w, i] = float(cm > win[-L:].mean())
            past = d.c[j - MOM_DAYS, i]
            if np.isfinite(past):
                votes["mom"][w, i] = float(cm > past)
            r = lr[j - VOL_DAYS: j, i]
            v = lr_ok[j - VOL_DAYS: j, i]
            if v.sum() >= VOL_MIN:
                sigma[w, i] = math.sqrt(365.0 * float(np.mean(r[v] ** 2)))
    return Signals(m, votes, sigma, ok)


def signal(sig: Signals, variant: str) -> np.ndarray:
    """s(k, i) in [0, 1] of a variant; NaN where it is undefined."""
    v = sig.votes
    if variant in ("V1", "V2"):
        return (v["a50"] + v["a100"] + v["a200"]) / 3
    if variant == "V3":
        return v["a200"].copy()
    if variant == "V4":
        return v["mom"].copy()
    raise ValueError(variant)


def scale(sig: Signals, variant: str) -> np.ndarray:
    """The volatility scale min(1, 0.40 / sigma) for V1 (NaN where sigma is undefined); 1 for the others."""
    if variant == "V1":
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.minimum(1.0, VOL_TARGET / sig.sigma)
    return np.ones_like(sig.sigma)


def targets(s: np.ndarray, sc: np.ndarray, ok: np.ndarray, half: float = 0.5) -> np.ndarray:
    """x = half x s x scale where the week allows a decision, else NaN (keep the holding)."""
    x = half * s * sc
    return np.where(ok & np.isfinite(x), x, np.nan)


# ---------------------------------------------------------------------------------------------- weeks and fills
def is_monday(t: int) -> bool:
    return t % DAY_MS == 0 and (t // DAY_MS + 3) % 7 == 0          # 1970-01-01 was a Thursday


def decision_times(first_ms: int, last_day_ms: int, offset_days: int = 0) -> np.ndarray:
    """Mondays (+ offset_days) at 00:00 UTC from the first at or after first_ms, kept while the exit fill
    (m + 7 days + 1 h) is at or before 23:00 of the last day (last_day_ms = that day's 00:00)."""
    t = -(-first_ms // DAY_MS) * DAY_MS
    while not is_monday(t - offset_days * DAY_MS):
        t += DAY_MS
    end = last_day_ms + 23 * HOUR_MS
    out = []
    while t + WEEK_MS + FILL_LAG_H * HOUR_MS <= end:
        out.append(t)
        t += WEEK_MS
    return np.array(out, np.int64)


@dataclass
class Fills:
    f: np.ndarray                    # (K+1,) fill times: each decision + 1 h, then the last exit
    P: np.ndarray                    # (K+1, k) fill price (open), NaN if no bar in the window
    lag_h: np.ndarray                # (K+1, k) hours after f of the bar used (0 normally)
    Pv: np.ndarray                   # (K+1, k) valuation price: P, else the last close before f
    rows: np.ndarray                 # (K+1,) hourly row of each f


def fills(t0: int, open_h: np.ndarray, close_h: np.ndarray, m: np.ndarray) -> Fills:
    n, k = open_h.shape
    f = np.append(m + FILL_LAG_H * HOUR_MS, m[-1] + WEEK_MS + FILL_LAG_H * HOUR_MS).astype(np.int64)
    rows = ((f - t0) // HOUR_MS).astype(np.int64)
    if rows[-1] >= n:
        raise ValueError("the last exit fill is beyond the loaded bars")
    close_ff = pd.DataFrame(close_h).ffill().to_numpy()
    P = np.full((f.size, k), np.nan)
    lag = np.full((f.size, k), -1, np.int64)
    Pv = np.full((f.size, k), np.nan)
    for w, r in enumerate(rows):
        hi = min(r + FILL_WINDOW_H, n)
        for i in range(k):
            fin = np.flatnonzero(np.isfinite(open_h[r:hi, i]))
            if fin.size:
                P[w, i] = open_h[r + fin[0], i]
                lag[w, i] = fin[0]
            Pv[w, i] = P[w, i] if np.isfinite(P[w, i]) else (close_ff[r - 1, i] if r > 0 else np.nan)
    return Fills(f, P, lag, Pv, rows)


# ---------------------------------------------------------------------------------------------- the book
@dataclass
class Book:
    V: np.ndarray                    # (K+1,) NAV before trading at each fill; V[K] after the final sale
    R: np.ndarray                    # (K,) weekly returns V[k+1] / V[k] - 1
    x_post: np.ndarray               # (K, k) share of NAV in each coin after the trades of week k
    q: np.ndarray                    # (K, k) quantities held during week k
    cash: np.ndarray                 # (K,) USDT during week k
    trades: np.ndarray               # (k,) coin trades executed
    turnover: float                  # sum of traded notional / NAV at the fill
    cost_share: float                # sum of costs / NAV at the fill
    no_fill: int                     # coin-weeks with a target but no fill bar
    V_pre_end: float                 # NAV at the last fill before the final sale (the last mark)


def simulate(F: Fills, X: np.ndarray, cost: float = COST, band: float = BAND, cash_rate: float = 0.0,
             cap: float = CAP) -> Book:
    """The weekly long-or-cash book. X (K, k): target share of NAV per coin, NaN = no decision (keep)."""
    K, k = X.shape
    q = np.zeros(k)
    cash = cap
    V = np.empty(K + 1)
    xs, qs, cs = np.empty((K, k)), np.empty((K, k)), np.empty(K)
    trades = np.zeros(k, np.int64)
    turn = cshare = 0.0
    no_fill = 0
    acc = cash_rate * 7 / 365
    for w in range(K):
        if w and acc:
            cash *= 1 + acc
        Vw = cash + float(np.dot(q, F.Pv[w]))
        V[w] = Vw
        for i in range(k):
            xt = X[w, i]
            if not np.isfinite(xt):
                continue
            p = F.P[w, i]
            if not np.isfinite(p):
                no_fill += 1
                continue
            held = q[i] * p
            if abs(xt - held / Vw) >= band or (xt == 0 and q[i] > 0):
                dn = xt * Vw - held
                if dn > 0:           # a buy never borrows: its cost comes out of the cash it uses
                    dn = min(dn, cash / (1 + cost))
                if dn == 0:
                    continue
                c = cost * abs(dn)
                cash -= dn + c
                q[i] = 0.0 if xt == 0 else q[i] + dn / p
                trades[i] += 1
                turn += abs(dn) / Vw
                cshare += c / Vw
        qs[w], cs[w] = q, cash
        xs[w] = q * F.Pv[w] / max(cash + float(np.dot(q, F.Pv[w])), 1e-12)
    if acc:
        cash *= 1 + acc
    px = np.where(np.isfinite(F.P[K]), F.P[K], F.Pv[K])
    val = float(np.dot(q, px))
    V_pre = cash + val
    sale = cost * val
    V[K] = V_pre - sale
    if val > 0:                      # the period-end sale: in turnover and costs, not counted as a trade
        turn += val / V_pre
        cshare += sale / V_pre
    R = V[1:] / V[:-1] - 1
    return Book(V, R, xs, qs, cs, trades, turn, cshare, no_fill, V_pre)


def marks(F: Fills, b: Book, close_ff: np.ndarray, t0: int) -> tuple[np.ndarray, np.ndarray]:
    """NAV at each fill (before trading) and at every 1h close in between: (times ms, values)."""
    K = b.R.size
    r0, r1 = int(F.rows[0]), int(F.rows[-1])
    rows = np.arange(r0, r1)
    wk = np.searchsorted(F.rows, rows, side="right") - 1
    hv = b.cash[wk] + np.einsum("ij,ij->i", b.q[wk], np.nan_to_num(close_ff[rows]))
    ht = t0 + (rows + 1) * HOUR_MS                                    # a bar's close is known at its end
    ft = F.f
    fv = np.append(b.V[:K], b.V_pre_end)
    t = np.concatenate([ft, ht])
    v = np.concatenate([fv, hv])
    o = np.argsort(t, kind="stable")
    return t[o], v[o]


# ---------------------------------------------------------------------------------------------- twins
def twin_time(F: Fills, s: np.ndarray, sc: np.ndarray, ok: np.ndarray, draws: int = 1000, seed: int = 0,
              half: float = 0.5, **kw) -> list[Book]:
    """TWIN_TIME: each coin's signal series circularly shifted by its own random offset in 1 .. K-1, traded by the
    same rules with the week's own volatility scale and data rule."""
    K, k = s.shape
    rng = np.random.default_rng(seed)
    off = rng.integers(1, K, size=(draws, k))
    out = []
    for d in range(draws):
        sh = np.column_stack([np.roll(s[:, i], off[d, i]) for i in range(k)])
        out.append(simulate(F, targets(sh, sc, ok, half), **kw))
    return out


def twin_signal(F: Fills, variant: str, sc: np.ndarray, ok: np.ndarray, draws: int = 1000, seed: int = 0,
                half: float = 0.5, **kw) -> list[Book]:
    """TWIN_SIGNAL: every sub-vote a fair coin flip each week (V1, V2: three votes averaged; V3, V4: one)."""
    K, k = sc.shape
    rng = np.random.default_rng(seed)
    n_votes = 3 if variant in ("V1", "V2") else 1
    out = []
    for _ in range(draws):
        s = rng.integers(0, 2, size=(n_votes, K, k)).mean(axis=0).astype(float)
        out.append(simulate(F, targets(s, sc, ok, half), **kw))
    return out


# ---------------------------------------------------------------------------------------------- statistics
def max_drawdown(t: np.ndarray, v: np.ndarray) -> dict:
    peak = np.maximum.accumulate(v)
    dd = 1 - v / peak
    i = int(dd.argmax())
    p = int(np.flatnonzero(v[: i + 1] == peak[i])[0]) if i else 0
    rec = np.flatnonzero(v[i:] >= peak[i])
    utc = lambda x: pd.Timestamp(int(x), unit="ms", tz="UTC").strftime("%Y-%m-%d")
    return {"max_drawdown": float(dd[i]), "peak": utc(t[p]), "trough": utc(t[i]),
            "recovered": utc(t[i + rec[0]]) if rec.size else None}


def book_stats(F: Fills, b: Book, t: np.ndarray, v: np.ndarray, s: np.ndarray | None = None) -> dict:
    years = (F.f[-1] - F.f[0]) / (365.25 * DAY_MS)
    tot = b.V[-1] / b.V[0]
    cagr = tot ** (1 / years) - 1 if tot > 0 else -1.0
    R = b.R
    sd = float(R.std(ddof=1))
    dd = max_drawdown(t, v)
    ser = pd.Series(v, index=pd.to_datetime(t, unit="ms", utc=True))
    per_year = {}
    prev = float(b.V[0])
    for y, g in ser.groupby(ser.index.year):
        g = g.to_numpy()
        pk = np.maximum.accumulate(np.append(prev, g))
        per_year[str(y)] = {"return": float(g[-1] / prev - 1), "max_drawdown": float((1 - np.append(prev, g) / pk).max())}
        prev = float(g[-1])
    mo = ser.resample("ME").last().dropna()
    mret = mo / mo.shift(1).fillna(float(b.V[0])) - 1
    lr = np.log1p(R)
    top5 = float(np.sort(lr)[-5:].sum())
    out = {"weeks": int(R.size), "years": years, "start_fill": pd.Timestamp(int(F.f[0]), unit="ms", tz="UTC").isoformat(),
           "end_fill": pd.Timestamp(int(F.f[-1]), unit="ms", tz="UTC").isoformat(),
           "nav_end": float(b.V[-1]), "total_return": float(tot - 1), "cagr": float(cagr),
           "vol_ann": sd * math.sqrt(WEEKS_A_YEAR), "sharpe": float(R.mean() / sd * math.sqrt(WEEKS_A_YEAR)) if sd else None,
           **dd, "calmar": float(cagr / dd["max_drawdown"]) if dd["max_drawdown"] > 0 else None,
           "worst_week": float(R.min()), "worst_month": {"month": mret.idxmin().strftime("%Y-%m"), "return": float(mret.min())},
           "per_year": per_year,
           "trades": int(b.trades.sum()), "trades_per_year": float(b.trades.sum() / years),
           "turnover_per_year": b.turnover / years, "cost_pct_per_year": 100 * b.cost_share / years,
           "mean_exposure": float(b.x_post.sum(axis=1).mean()),
           "weeks_with_a_coin_share": float((b.x_post.sum(axis=1) > 1e-9).mean()), "no_fill_coin_weeks": b.no_fill,
           "best5_share_of_log_return": top5 / float(lr.sum()) if lr.sum() > 0 else None}
    if s is not None:
        ch = np.abs(np.diff(s, axis=0))
        out["signal_changes_per_year"] = float(np.nansum(ch > 0) / years)
    return out


def boot(x: np.ndarray, level: float = 1 - 0.05 / 4, block: int = 13, reps: int = 10_000, seed: int = 0) -> dict:
    """Moving-block bootstrap of the mean (fundcarry's helper), with this study's MDE factor."""
    from statistics import NormalDist

    from ..fundcarry.score import block_bootstrap
    r = block_bootstrap(np.asarray(x, float), block=block, reps=reps, seed=seed, level=level)
    z = NormalDist().inv_cdf(1 - (1 - level) / 2) + NormalDist().inv_cdf(0.80)
    r["mde80"] = z * r["se"]
    r["mde_factor"] = z
    r.pop("mean_annualized_simple", None)
    return r


def verdict(st: dict, hold: dict, b1: dict, bd: dict) -> dict:
    c = {"1_cagr_and_interval_above_0": bool(st["cagr"] > 0 and b1["lo"] > 0),
         "2_drawdown_at_most_half_of_hold": bool(st["max_drawdown"] <= 0.5 * hold["max_drawdown"]),
         "3_calmar_at_least_hold": bool(st["calmar"] is not None and hold["calmar"] is not None
                                        and st["calmar"] >= hold["calmar"]),
         "4_minus_time_twin_interval_above_0": bool(bd["lo"] > 0)}
    if st["cagr"] <= 0 or not c["2_drawdown_at_most_half_of_hold"] or not c["3_calmar_at_least_hold"]:
        v = "fail"
    elif all(c.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"checks": c, "verdict": v, "missed": [k for k, ok in c.items() if not ok]}
