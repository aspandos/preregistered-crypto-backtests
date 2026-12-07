"""Top-movers engine, as fixed in movers/preregistration.toml: eligibility and ranking at 00:00 UTC, fills, stop,
time exit, funding, costs and the random-direction twin. Every input of a decision at T comes from bars that closed
at or before T; a trade then reads only bars in [T, T + hold]."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import HOUR_MS, Panel

NOTIONAL = 1000.0
MIN_BARS_7D = 150
MIN_QV24 = 5_000_000.0
STABLE_BAND = (0.98, 1.02)


@dataclass(frozen=True)
class Variant:
    name: str
    momentum: bool
    K: int
    hold: int            # hours
    stop: float          # x sigma24; 0 = no stop

    @property
    def setting(self) -> tuple:
        return (self.K, self.hold, self.stop)


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005
    floor: float = 0.0002          # half-spread floor per side
    slip_mult: float = 1.0         # sensitivity: scales the whole slippage (floor and impact)

    def slippage(self, sigma: float, v7: float) -> float:
        impact = sigma * np.sqrt(NOTIONAL / v7) if v7 > 0 else 0.0
        return self.slip_mult * (self.floor + impact)


def features(p: Panel, T: int) -> dict:
    """Per-symbol features at decision hour T (the 00:00 bar's index); only rows < T are read."""
    C, QV = p.C[T - 168:T], p.QV[T - 168:T]
    c_end, c_prev = p.C[T - 1], p.C[T - 25]
    n7 = np.isfinite(C).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        qv24 = np.nansum(QV[-24:], axis=0)
        v7 = np.nansum(QV, axis=0) * 168.0 / np.maximum(n7, 1) / 7.0
        lr = np.log(p.C[T - 24:T] / p.C[T - 25:T - 1])
        n24 = np.isfinite(lr).sum(axis=0)
        # n24 == 0 can't happen for an eligible coin with 150 of 168 bars, but keep sigma defined (0) if it does
        sigma = np.sqrt(np.nansum(lr ** 2, axis=0) * 24.0 / np.maximum(n24, 1))
        inside = (C >= STABLE_BAND[0]) & (C <= STABLE_BAND[1])
        stable = (n7 > 0) & np.all(inside | ~np.isfinite(C), axis=0)
        r24 = c_end / c_prev - 1.0
    elig = (np.isfinite(c_end) & np.isfinite(c_prev) & (n7 >= MIN_BARS_7D) & (qv24 >= MIN_QV24) & ~stable
            & np.isfinite(r24))
    return {"r24": r24, "sigma": sigma, "v7": v7, "qv24": qv24, "n7": n7, "stable": stable, "eligible": elig}


def rank(f: dict, K: int) -> tuple[np.ndarray, np.ndarray]:
    """Gainers (r24 > 0, highest first) and losers (r24 < 0, lowest first), the first K each; ties by symbol name
    (columns are in name order and the sort is stable)."""
    r, e = f["r24"], f["eligible"]
    g = np.where(e & (r > 0))[0]
    lo = np.where(e & (r < 0))[0]
    g = g[np.argsort(-r[g], kind="stable")][:K]
    lo = lo[np.argsort(r[lo], kind="stable")][:K]
    return g, lo


def _funding(p: Panel, j: int, t_entry: int, t_ref: int, d: int, Q: float, pe: float) -> tuple[float, int]:
    ft, fr = p.f_t[j], p.f_rate[j]
    a, b = np.searchsorted(ft, t_entry, side="right"), np.searchsorted(ft, t_ref, side="right")
    if b <= a:
        return 0.0, 0
    total = 0.0
    for t, rate in zip(ft[a:b], fr[a:b]):
        h = int((t - p.t0) // HOUR_MS)
        pf = p.O[h, j] if 0 <= h < p.n and np.isfinite(p.O[h, j]) else pe
        total += -d * rate * Q * pf
    return total, b - a


def trade(p: Panel, j: int, T: int, d: int, hold: int, stop: float, sigma: float, slip: float, fee: float,
          path: bool = False) -> dict | None:
    """One trade of 1,000 USDT notional opened at the open of bar T. None if the entry bar is missing."""
    o = p.O[T, j]
    if not np.isfinite(o):
        return None
    pe = o * (1 + d * slip)
    Q = NOTIONAL / pe
    end = T + hold
    raw = None
    if stop > 0:
        lvl = pe * np.exp(-d * stop * sigma)
        with np.errstate(invalid="ignore"):
            hit = (p.L[T:end, j] <= lvl) if d > 0 else (p.H[T:end, j] >= lvl)
        if hit.any():
            k = int(np.argmax(hit))
            ob = p.O[T + k, j]
            raw = min(ob, lvl) if d > 0 else max(ob, lvl)
            xb, reason = T + k, "stop"
            t_ref = p.time(xb)
    if raw is None:
        ox = p.O[end, j] if end < p.n else np.nan
        if np.isfinite(ox):
            raw, xb, reason, t_ref = ox, end - 1, "time", p.time(end)
        else:
            fin = np.where(np.isfinite(p.C[T:end, j]))[0]
            xb = T + int(fin[-1])
            raw, reason, t_ref = p.C[xb, j], "gap", p.time(xb)
    px = raw * (1 - d * slip)
    fees = fee * (pe + px) * Q
    fund, n_fund = _funding(p, j, p.time(T), t_ref, d, Q, pe)
    price_pnl = d * (px - pe) * Q
    gross = d * (raw / o - 1.0)
    net = (price_pnl - fees + fund) / NOTIONAL
    out = {"j": j, "T": T, "d": d, "xb": xb, "reason": reason, "gross": gross, "fund": fund / NOTIONAL,
           "fee": fees / NOTIONAL, "slip": gross - (price_pnl / NOTIONAL), "net": net, "n_fund": n_fund,
           "fund_missing": bool(n_fund == 0 and (t_ref - p.time(T)) >= 8 * HOUR_MS), "s": slip}
    if path:
        out["path"] = _path(p, j, T, xb, d, pe, Q, slip, fee, net)
    return out


def _path(p: Panel, j: int, T: int, xb: int, d: int, pe: float, Q: float, slip: float, fee: float,
          net: float) -> np.ndarray:
    """Open value (USDT) at the close of bars T .. xb: marked at each close with the exit fee and slippage, funding
    accrued so far; the last value is the realized net."""
    c = p.C[T:xb + 1, j].copy()
    # carry the last close over missing bars (the entry bar always exists)
    ok = np.isfinite(c)
    c = c[np.maximum.accumulate(np.where(ok, np.arange(c.size), 0))]
    pxm = c * (1 - d * slip)
    val = d * (pxm - pe) * Q - fee * (pe + pxm) * Q
    ft, fr = p.f_t[j], p.f_rate[j]
    a = np.searchsorted(ft, p.time(T), side="right")
    if ft.size > a:
        closes = p.t0 + (np.arange(T, xb + 1) + 1) * HOUR_MS
        b = np.searchsorted(ft, closes[-1], side="right")
        if b > a:
            h = ((ft[a:b] - p.t0) // HOUR_MS).astype(int)
            pf = np.where(np.isfinite(p.O[np.clip(h, 0, p.n - 1), j]), p.O[np.clip(h, 0, p.n - 1), j], pe)
            cash = np.cumsum(-d * fr[a:b] * Q * pf)
            k = np.searchsorted(ft[a:b], closes, side="right")
            val = val + np.where(k > 0, cash[np.maximum(k - 1, 0)], 0.0)
    val[-1] = net * NOTIONAL
    return val


def decision_hours(p: Panel, period: tuple[str, str], hold: int) -> list[int]:
    """00:00 UTC of every day of the period whose time exit T + hold is at or before 00:00 of the period's last day."""
    first, last_day0 = p.index(period[0]), p.index(period[1])
    return [T for T in range(first, last_day0 + 1, 24) if T + hold <= last_day0 and T >= 168]


def run_variant(p: Panel, v: Variant, period: tuple[str, str], c: Costs = Costs(), feats: dict | None = None,
                twin_cache: dict | None = None, path: bool = True) -> tuple[list, dict]:
    """All trades of one variant in the period, each with its twin. Returns (trades, counts)."""
    trades, counts = [], {"decisions": 0, "selected": 0, "skipped_entry_missing": 0, "eligible": []}
    for T in decision_hours(p, period, v.hold):
        f = feats[T] if feats is not None and T in feats else features(p, T)
        counts["decisions"] += 1
        counts["eligible"].append(int(f["eligible"].sum()))
        g, lo = rank(f, v.K)
        for leg, idx in (("gainer", g), ("loser", lo)):
            sign = 1 if leg == "gainer" else -1
            d = sign if v.momentum else -sign
            for j in idx:
                counts["selected"] += 1
                sig, slip = float(f["sigma"][j]), c.slippage(float(f["sigma"][j]), float(f["v7"][j]))
                t = trade(p, int(j), T, d, v.hold, v.stop, sig, slip, c.fee, path=path)
                if t is None:
                    counts["skipped_entry_missing"] += 1
                    continue
                key = (int(j), T, v.hold, v.stop, c)
                if twin_cache is not None and key in twin_cache:
                    tw = twin_cache[key]
                else:
                    a = trade(p, int(j), T, 1, v.hold, v.stop, sig, slip, c.fee)
                    b = trade(p, int(j), T, -1, v.hold, v.stop, sig, slip, c.fee)
                    tw = 0.5 * (a["net"] + b["net"])
                    if twin_cache is not None:
                        twin_cache[key] = tw
                t.update({"twin": tw, "leg": leg, "r24": float(f["r24"][j]), "sigma": sig, "v7": float(f["v7"][j]),
                          "qv24": float(f["qv24"][j]), "symbol": p.symbols[int(j)]})
                trades.append(t)
    return trades, counts
