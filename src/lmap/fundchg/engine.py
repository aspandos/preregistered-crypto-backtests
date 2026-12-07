"""Universes, signals, the book, trades and twins (fundchg/preregistration.toml).

Decision bar E is the first 1h bar that starts after a settlement T. The universe at E reads bars < E only; the signal
at T reads rates settled at or before T only; a trade then reads bars E .. its exit bar and the settlements in its
hold. Fills, costs, funding and gap exits are lmap.movers.engine.trade, unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..movers.data import HOUR_MS, Panel
from ..movers.engine import MIN_BARS_7D, STABLE_BAND, Costs, trade
from .signals import changes, drops, flip_exit

TOP = 50
V7_FLOOR = 2_000_000.0
MAX_HOLD = 72
TIMING_DRAWS = 20


@dataclass(frozen=True)
class Version:
    name: str
    universe: str          # "S" (small), "T50", or a symbol such as "BTCUSDT"
    exit: str              # "flip" or "fixed"
    hold: int              # hours: the maximum hold (flip) or the fixed hold
    slots: int             # open positions at most
    capital: float         # USDT, for the drawdown check


VERSIONS = {
    "S_flip": Version("S_flip", "S", "flip", MAX_HOLD, 10, 10_000.0),
    "S_24h": Version("S_24h", "S", "fixed", 24, 10, 10_000.0),
    "T50_flip": Version("T50_flip", "T50", "flip", MAX_HOLD, 10, 10_000.0),
    "BTC_flip": Version("BTC_flip", "BTCUSDT", "flip", MAX_HOLD, 1, 1_000.0),
}
REPLICATIONS = {
    "ETH_flip": Version("ETH_flip", "ETHUSDT", "flip", MAX_HOLD, 1, 1_000.0),
    "SOL_flip": Version("SOL_flip", "SOLUSDT", "flip", MAX_HOLD, 1, 1_000.0),
}


class Universe:
    """Per decision bar E (rows) and coin (columns), from bars in [E - 168, E): bars present n7, V7 (USDT a day, the
    movers definition), stable, eligible and the V7 rank among the eligible coins (0 = most traded; ties by name)."""

    def __init__(self, p: Panel, floor: float = V7_FLOOR, top: int = TOP):
        C, QV = p.C, p.QV
        n, S = C.shape
        fin = np.isfinite(C)
        z = np.zeros((1, S))
        cf = np.vstack([z, np.cumsum(fin, axis=0)])
        cq = np.vstack([z, np.cumsum(np.nan_to_num(QV), axis=0)])
        out_band = fin & ((C < STABLE_BAND[0]) | (C > STABLE_BAND[1]))
        co = np.vstack([z, np.cumsum(out_band, axis=0)])
        E = np.arange(n)
        lo = np.maximum(E - 168, 0)
        self.n7 = cf[E] - cf[lo]
        self.v7 = (cq[E] - cq[lo]) * 168.0 / np.maximum(self.n7, 1) / 7.0
        stable = (self.n7 > 0) & ((co[E] - co[lo]) == 0)
        del cf, cq, co, out_band
        prev = np.vstack([np.zeros((1, S), bool), fin[:-1]])
        self.eligible = prev & (self.n7 >= MIN_BARS_7D) & ~stable & (E >= 168)[:, None]
        v7m = np.where(self.eligible, self.v7, -np.inf)
        order = np.argsort(-v7m, axis=1, kind="stable")
        self.rank = np.empty_like(order)
        np.put_along_axis(self.rank, order, np.broadcast_to(np.arange(S), order.shape), axis=1)
        self.floor, self.top, self.symbols = floor, top, list(p.symbols)

    def mask(self, name: str, floor: float | None = None) -> np.ndarray:
        if name == "S":
            return self.eligible & (self.rank >= self.top) & (self.v7 >= (self.floor if floor is None else floor))
        if name == "T50":
            return self.eligible & (self.rank < self.top)
        m = np.zeros_like(self.eligible)
        if name in self.symbols:
            j = self.symbols.index(name)
            m[:, j] = self.eligible[:, j]
        return m


def bar_after(p: Panel, t_ms: int) -> int:
    """Index of the first 1h bar that starts after time t_ms."""
    return int((t_ms - p.t0) // HOUR_MS) + 1


def signal_table(p: Panel) -> list[dict]:
    """Every sharp-drop settlement of every coin (any universe), with its decision bar E and its funding exit."""
    out = []
    for j in range(len(p.symbols)):
        ft, fr = np.asarray(p.f_t[j], np.int64), np.asarray(p.f_rate[j], float)
        if ft.size < 3:
            continue
        r8, d = changes(ft, fr)
        idx, zs = drops(ft, r8, d)
        for i, z in zip(idx, zs):
            tx = flip_exit(ft, d, int(i), MAX_HOLD * HOUR_MS)
            out.append({"j": j, "i": int(i), "T": int(ft[i]), "E": bar_after(p, int(ft[i])), "z": float(z),
                        "d": float(d[i]), "r8": float(r8[i]), "flip_T": tx,
                        "X_flip": bar_after(p, tx) if tx is not None else None})
    out.sort(key=lambda s: (s["E"], s["z"], s["j"]))
    return out


def exit_bar(s: dict, v: Version) -> int:
    if v.exit == "fixed":
        return s["E"] + v.hold
    x = s["X_flip"]
    return min(x, s["E"] + v.hold) if x is not None else s["E"] + v.hold


def admit(sigs: list[dict], mask: np.ndarray, v: Version, first: int, last: int) -> tuple[list[dict], dict]:
    """Signals whose E is in [first, last] and whose maximum exit bar E + hold is <= last, in the universe at E; one
    position per coin; at most v.slots open (a position is open on bars E .. X - 1). Signals at the same E compete in
    order of the most negative scaled drop z, then symbol order."""
    open_, adm = [], []
    cnt = {"signals_in_universe": 0, "skipped_same_coin": 0, "skipped_slots": 0, "settlements_slots_binding": 0}
    by_e: dict[int, list] = {}
    for s in sigs:
        if first <= s["E"] and s["E"] + v.hold <= last and mask[s["E"], s["j"]]:
            by_e.setdefault(s["E"], []).append(s)
    for e in sorted(by_e):
        open_ = [o for o in open_ if o[1] > e]
        held = {o[0] for o in open_}
        cand = sorted(by_e[e], key=lambda s: (s["z"], s["j"]))
        cnt["signals_in_universe"] += len(cand)
        want = [s for s in cand if s["j"] not in held]
        cnt["skipped_same_coin"] += len(cand) - len(want)
        free = v.slots - len(open_)
        if len(want) > free:
            cnt["settlements_slots_binding"] += 1
            cnt["skipped_slots"] += len(want) - max(free, 0)
        for s in want[:max(free, 0)]:
            x = exit_bar(s, v)
            adm.append({**s, "X": x})
            open_.append((s["j"], x))
            held.add(s["j"])
    return adm, cnt


def sigma24(p: Panel, j: int, e: int) -> float:
    lr = np.log(p.C[e - 24:e, j] / p.C[e - 25:e - 1, j])
    lr = lr[np.isfinite(lr)]
    return float(np.sqrt(np.sum(lr ** 2) * 24.0 / max(lr.size, 1)))


def run_trade(p: Panel, u: Universe, j: int, e: int, hold: int, d: int, c: Costs, path: bool = False) -> dict | None:
    sg = sigma24(p, j, e)
    slip = c.slippage(sg, float(u.v7[e, j]))
    t = trade(p, j, e, d, hold, 0.0, sg, slip, c.fee, path=path)
    if t is not None:
        t.update({"sigma": sg, "v7": float(u.v7[e, j]), "rank": int(u.rank[e, j])})
    return t


def timing_pool(p: Panel, mask: np.ndarray, j: int, first: int, last: int) -> np.ndarray:
    """Decision bars after every settlement of coin j inside [first, last] where j is in the universe."""
    ft = np.asarray(p.f_t[j], np.int64)
    e = ((ft - p.t0) // HOUR_MS).astype(np.int64) + 1
    e = e[(e >= max(first, 169)) & (e <= last)]
    return e[mask[e, j]] if e.size else e


def period_bars(p: Panel, period: tuple[str, str]) -> tuple[int, int]:
    """First bar (00:00 of the first day) and last bar (23:00 of the last day, or the panel's last row)."""
    return p.index(period[0]), min(p.index(period[1]) + 23, p.n - 1)


def run_version(p: Panel, u: Universe, sigs: list[dict], v: Version, period: tuple[str, str], c: Costs = Costs(),
                twins: bool = True, path: bool = True, seed: int = 0, floor: float | None = None,
                early: bool = False) -> tuple[list[dict], dict]:
    """All admitted trades of a version in a period, each with its random-direction and timing twins.
    floor: another V7 floor for S (sensitivity). early: enter one bar sooner, at the open of the bar that starts at T,
    with the same exit bar (sensitivity; assumes the rate is known at T)."""
    first, last = period_bars(p, period)
    mask = u.mask(v.universe, floor)
    adm, cnt = admit(sigs, mask, v, first, last)
    rng = np.random.default_rng(seed)
    pools: dict[int, np.ndarray] = {}
    trades = []
    cnt["skipped_entry_missing"] = 0
    for s in adm:
        if early:
            s = {**s, "E": s["E"] - 1}
        hold = s["X"] - s["E"]
        t = run_trade(p, u, s["j"], s["E"], hold, 1, c, path=path)
        if t is None:
            cnt["skipped_entry_missing"] += 1
            continue
        t.update({"symbol": p.symbols[s["j"]], "settle_T": s["T"], "z": s["z"], "drop": s["d"], "rate8": s["r8"],
                  "hold": hold, "exit_rule": "flip" if (v.exit == "flip" and s["X_flip"] is not None
                                                        and s["X_flip"] <= s["E"] + v.hold) else "max_hold"})
        if twins:
            sh = run_trade(p, u, s["j"], s["E"], hold, -1, c)
            t["twin_dir"] = 0.5 * (t["net"] + sh["net"])
            if s["j"] not in pools:
                pools[s["j"]] = timing_pool(p, mask, s["j"], first, last)
            pool = pools[s["j"]]
            pool = pool[pool + hold <= last]
            nets = []
            if pool.size:
                for e2 in rng.choice(pool, size=TIMING_DRAWS, replace=True):
                    t2 = run_trade(p, u, s["j"], int(e2), hold, 1, c)
                    if t2 is not None:
                        nets.append(t2["net"])
            t["twin_time"] = float(np.mean(nets)) if nets else np.nan
        trades.append(t)
    return trades, cnt
