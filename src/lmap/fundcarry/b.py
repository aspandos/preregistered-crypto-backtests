"""Study B: spot-hedged carry on the 5 liquid perps with the highest positive trailing 7-day funding that have a
Binance spot USDT pair (fundcarry/preregistration.toml [b], [b.twins], [periods], [scoring], [gate]; the readings of
points the file leaves open are [amendments.a2]).

Grid: the hourly instants of the movers panel (t0 = 2020-11-01 00:00 UTC). A leg's value at instant t is the open of
its 1h bar that starts at t, else the close of its last bar before t. So the 01:00 fill is the 01:00 open, funding
is paid at the perp open of the settlement hour (previous close if missing), and NAV at t is the liquidation value
at those prices. The liquidation test at t uses the perp high of the hour that ends at t. At an instant the engine
runs: funding, the test on the hour just ended, a delisting close, then the Monday decision or the carry check.

A decision at Monday D (or the period start) reads only: the trendml top 50 at D (bars before D), spot and perp 1h
bars in [D - 24 h, D) for the spot checks, rates settled in [D - 7 d, D), and bars in [D - 168 h, D) for slippage.
The fill then needs both legs' 01:00 bars. Data: the movers panel (perp 1h bars and funding) unchanged, and the spot
1h zips in data/raw/fundcarry_spot_1h, read in memory, never extracted.
"""
from __future__ import annotations

import dataclasses
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import RAW, ROOT
from ..movers.data import DAY_MS, GRID_START, HOUR_MS, Panel, local_symbol
from ..movers.engine import Costs as MoversCosts
from ..movers.engine import features
from . import PLAN_DIR, RESULTS, load_prereg
from .a import _clean, git_head, log, logged, ms
from .bplan import SPOT_DIR
from .engine import WEEK_MS, Book, CoinData, Costs, run
from .score import block_bootstrap, nav_summary, utc, weekly_returns

K = 5
MIN_SPOT_BARS = 20
RATIO_BAND = (0.95, 1.05)
MMR = 0.02
N_SEEDS = 100


# ---- data ---------------------------------------------------------------------------------------
@dataclass
class Market:
    perp: Panel                    # the movers panel: perp 1h bars and funding, columns = perp symbols
    spot: Panel                    # spot 1h bars on the same grid (spot units), columns = spot symbols
    pairs: dict                    # perp -> (spot symbol, k): the spot leg holds k x the perp quantity
    universe: object               # D (ms) -> perp symbols of the top 50, in order
    qa: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.t = self.perp.t0 + np.arange(self.perp.n, dtype=np.int64) * HOUR_MS
        self.pj = {s: j for j, s in enumerate(self.perp.symbols)}
        self.sj = {s: j for j, s in enumerate(self.spot.symbols)}

    def row(self, T: int) -> int:
        return int((T - self.perp.t0) // HOUR_MS)


def _spot_symbol(sym: str, last_month: str, t0: int, end_ms: int):
    from ..load import KLINE_COLS, _ms, read_zip_csv
    name = local_symbol(sym)
    files = []
    for p in sorted((RAW / SPOT_DIR).glob(f"{name}-1h-*.zip")):
        mo = p.name[len(name) + 4:len(name) + 11]
        if p.name == f"{name}-1h-{mo}.zip" and mo <= last_month and p.with_suffix(".zip.ok").exists():
            files.append(p)
    qa = {"files": len(files)}
    if not files:
        return sym, None, qa
    df = pd.concat([read_zip_csv(p, KLINE_COLS) for p in files], ignore_index=True)
    df["open_time"] = _ms(df["open_time"])
    qa["rows"] = int(len(df))
    qa["off_grid"] = int((df["open_time"] % HOUR_MS != 0).sum())
    df = df[(df["open_time"] % HOUR_MS == 0) & (df["open_time"] >= t0) & (df["open_time"] <= end_ms)]
    qa["duplicates"] = int(df["open_time"].duplicated().sum())
    df = df.drop_duplicates("open_time", keep="last")
    zero = df["count"].astype(float) <= 0
    qa["zero_trade_rows"] = int(zero.sum())
    df = df[~zero]
    idx = ((df["open_time"].to_numpy(np.int64) - t0) // HOUR_MS).astype(np.int64)
    return sym, (idx, {c: df[c].astype(float).to_numpy() for c in ("open", "high", "low", "close", "quote_volume")}), qa


def load_spot(symbols: list, last_day: str, t0: int, n: int, workers: int = 4) -> Panel:
    """Spot 1h bars of `symbols` on the movers grid, months up to last_day's, rows up to last_day 23:00 (bar start).
    A bar with no trades counts as missing, as in the movers panel."""
    end_ms = ms(last_day + "T00:00:00Z") + DAY_MS - 1
    arr = {c: np.full((n, len(symbols)), np.nan) for c in ("open", "high", "low", "close", "quote_volume")}
    per = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for sym, bars, qa in ex.map(lambda s: _spot_symbol(s, last_day[:7], t0, end_ms), symbols):
            per[sym] = qa
            if bars is None:
                continue
            j = symbols.index(sym)
            idx, cols = bars
            for c in arr:
                arr[c][idx, j] = cols[c]
    qa = {"symbols": len(symbols), "without_files": sorted(s for s, q in per.items() if q["files"] == 0),
          "files": sum(q["files"] for q in per.values()), "rows": sum(q.get("rows", 0) for q in per.values()),
          "off_grid_rows": sum(q.get("off_grid", 0) for q in per.values()),
          "duplicate_rows": sum(q.get("duplicates", 0) for q in per.values()),
          "zero_trade_rows": sum(q.get("zero_trade_rows", 0) for q in per.values()),
          "bars": int(np.isfinite(arr["close"]).sum())}
    return Panel(t0, list(symbols), arr["open"], arr["high"], arr["low"], arr["close"], arr["quote_volume"],
                 [np.zeros(0, np.int64)] * len(symbols), [np.zeros(0)] * len(symbols), qa)


def load_market(last_day: str) -> Market:
    """The movers panel and trendml's universe (both unchanged), the spot pairs of data/fundcarry/plan.json and their
    spot bars. Nothing after last_day 23:59:59 UTC is loaded."""
    from ..movers.data import load
    from ..trendml.data import build
    t0 = time.time()
    p = load(last_day)
    st = build(p)
    order, P0 = st.order, p.t0
    del st
    plan = json.loads((PLAN_DIR / "plan.json").read_text(encoding="utf-8"))
    pairs = {perp: (v["spot"], float(v["k"])) for perp, v in plan["mapped"].items() if perp in p.symbols}
    if "BTCUSDT" not in pairs:
        pairs["BTCUSDT"] = ("BTCUSDT", 1.0)
    spots = sorted({s for s, _ in pairs.values()})
    sp = load_spot(spots, last_day, p.t0, p.n)

    def universe(D: int) -> list:
        return [p.symbols[j] for j in order[int((D - P0) // DAY_MS)][:50]]

    qa = {"panel": p.qa, "spot": sp.qa, "pairs": len(pairs), "pairs_not_in_panel":
          sorted(s for s in plan["mapped"] if s not in p.symbols), "load_seconds": round(time.time() - t0, 1)}
    return Market(p, sp, pairs, universe, qa)


# ---- the Monday inputs (data before D only) -----------------------------------------------------
def trailing(ft: np.ndarray, fr: np.ndarray, D: int) -> float:
    """Sum of the rates settled in [D - 7 d, D)."""
    a = int(np.searchsorted(ft, D - WEEK_MS, side="left"))
    b = int(np.searchsorted(ft, D, side="left"))
    return float(fr[a:b].sum())


def week(m: Market, D: int) -> dict:
    """The universe, the spot checks and the trailing funding at decision D, plus each leg's 01:00 bar."""
    h = m.row(D)
    pj, sj = m.pj, m.sj
    U = m.universe(D)
    out = {"D": int(D), "universe": len(U), "no_pair": [], "few_spot_bars": [], "ratio_excluded": [], "no_ratio": [],
           "F": {}, "ratio": {}}
    for name in U:
        if name not in m.pairs:
            out["no_pair"].append(name)
            continue
        spot, k = m.pairs[name]
        j, js = pj[name], sj[spot]
        sC, pC = m.spot.C[h - 24:h, js], m.perp.C[h - 24:h, j]
        have = np.isfinite(sC)
        both = have & np.isfinite(pC)
        ratio = float(np.median(pC[both] / (k * sC[both]))) if both.any() else float("nan")
        if int(have.sum()) < MIN_SPOT_BARS:
            out["few_spot_bars"].append(name)
        elif not np.isfinite(ratio):
            out["no_ratio"].append(name)
        elif not (RATIO_BAND[0] <= ratio <= RATIO_BAND[1]):
            out["ratio_excluded"].append([name, ratio])
        else:
            out["F"][name] = trailing(m.perp.f_t[j], m.perp.f_rate[j], D)
            out["ratio"][name] = ratio
    pos = [n for n, f in out["F"].items() if f > 0]
    out["picks"] = sorted(pos, key=lambda n: (-out["F"][n], n))[:K]
    out["eligible"] = sorted(out["F"])
    return out


def fill_ok(m: Market, D: int, name: str) -> bool:
    """Both legs' 01:00 bars on D exist (the bar that opens at D + 1 h)."""
    h = m.row(D) + 1
    if h >= m.perp.n:
        return False
    spot, _ = m.pairs[name]
    return bool(np.isfinite(m.perp.O[h, m.pj[name]]) and np.isfinite(m.spot.O[h, m.sj[spot]]))


def slippage(m: Market, D: int, mult: float = 1.0) -> dict:
    """The movers model per leg, s = 0.0002 + sigma24 x sqrt(1000 / V7), from each leg's own bars before D."""
    h = m.row(D)
    c = MoversCosts(slip_mult=mult)
    fp, fs = features(m.perp, h), features(m.spot, h)
    out = {}
    for name, (spot, _) in m.pairs.items():
        j, js = m.pj[name], m.sj[spot]
        out[name] = (float(c.slippage(float(fs["sigma"][js]), float(fs["v7"][js]))),
                     float(c.slippage(float(fp["sigma"][j]), float(fp["v7"][j]))))
    return out


def decision_days(m: Market, first_D: int, end_ms: int) -> list[int]:
    """The first decision, then each Monday 00:00 whose 01:00 fill is at or before end_ms."""
    from .engine import mondays
    return [int(first_D)] + [int(x) for x in mondays(first_D, end_ms - HOUR_MS)]


# ---- weights ------------------------------------------------------------------------------------
def _fill(m: Market, D: int, names: list, skipped: list) -> dict:
    w = {}
    for n in names:
        if fill_ok(m, D, n):
            w[n] = 1.0 / K
        else:
            skipped.append([utc(D), n])
    return w


def weights_b1(m: Market, weeks: list[dict]) -> tuple[list[dict], list]:
    skipped: list = []
    return [_fill(m, wk["D"], wk["picks"], skipped) for wk in weeks], skipped


def weights_random(m: Market, weeks: list[dict], seed: int) -> tuple[list[dict], list]:
    """5 coins drawn uniformly (without replacement) from the week's eligible universe, any funding sign."""
    rng = np.random.default_rng(seed)
    out, skipped = [], []
    for wk in weeks:
        E = wk["eligible"]
        draw = [E[i] for i in sorted(rng.choice(len(E), size=min(K, len(E)), replace=False))] if E else []
        out.append(_fill(m, wk["D"], draw, skipped))
    return out, skipped


def weights_btc(m: Market, weeks: list[dict]) -> tuple[list[dict], list]:
    skipped: list = []
    out = []
    for wk in weeks:
        w = _fill(m, wk["D"], ["BTCUSDT"], skipped)
        out.append({n: 1.0 for n in w})
    return out, skipped


# ---- books --------------------------------------------------------------------------------------
def _instant(O: np.ndarray, C: np.ndarray) -> np.ndarray:
    """The open at t, else the close of the last bar before t (NaN before the first bar)."""
    n = C.size
    idx = np.where(np.isfinite(C), np.arange(n), -1)
    last = np.maximum.accumulate(idx)
    prev = np.full(n, -1)
    prev[1:] = last[:-1]
    pc = np.where(prev >= 0, C[np.maximum(prev, 0)], np.nan)
    return np.where(np.isfinite(O), O, pc)


@dataclass
class Prep:
    m: Market
    weeks: list                    # week() per decision
    fills: np.ndarray              # fill instants (D + 1 h)
    start_ms: int
    end_ms: int
    base: dict                     # perp -> CoinData without slippage, all settlements
    slips: dict                    # mult -> {perp: (spot slip array, perp slip array)}
    stops: dict = field(default_factory=dict)


def prepare(m: Market, first_D: int, end_ms: int) -> Prep:
    t = m.t
    end_ms = int(t[min(m.row(end_ms), t.size - 1)])          # the last hourly instant at or before the period end
    Ds = decision_days(m, first_D, end_ms)
    weeks = [week(m, D) for D in Ds]
    fills = np.array(Ds, np.int64) + HOUR_MS
    base = {}
    for name, (spot, k) in m.pairs.items():
        j, js = m.pj[name], m.sj[spot]
        pp = _instant(m.perp.O[:, j], m.perp.C[:, j])
        spx = k * _instant(m.spot.O[:, js], m.spot.C[:, js])
        high = np.concatenate([[np.nan], m.perp.H[:-1, j]])
        ft = (m.perp.f_t[j] // HOUR_MS) * HOUR_MS
        base[name] = CoinData(name, spx, pp, pp, high, pp, ft.astype(np.int64), m.perp.f_rate[j].astype(float),
                              int(t[0]), MMR)
    return Prep(m, weeks, fills, int(fills[0]), int(end_ms), base, {})


def slip_arrays(pr: Prep, mult: float) -> dict:
    """Per perp, the spot and perp slippage at every instant: the estimate made at the decision that opened the week."""
    if mult in pr.slips:
        return pr.slips[mult]
    n = pr.m.perp.n
    per_week = [slippage(pr.m, wk["D"], mult) for wk in pr.weeks]
    rows = np.clip(np.searchsorted(pr.fills, pr.m.t, side="right") - 1, 0, len(pr.weeks) - 1)
    out = {}
    for name in pr.m.pairs:
        s = np.array([pw[name][0] for pw in per_week])
        p = np.array([pw[name][1] for pw in per_week])
        out[name] = (s[rows], p[rows])
    pr.slips[mult] = out
    assert all(a.size == n for a, _ in out.values())
    return out


def stop_in(pr: Prep, name: str, w: int):
    """A leg that stops trading inside week w's hold (its bar in the hold's last hour is missing): the instant after
    its last bar, the close prices of [b] delisting, and which leg stopped. None if both legs trade through."""
    key = (name, w)
    if key in pr.stops:
        return pr.stops[key]
    m = pr.m
    a = m.row(int(pr.fills[w]))
    i1 = m.row(pr.end_ms)
    b = m.row(int(pr.fills[w + 1])) if w + 1 < len(pr.fills) else i1
    spot, k = m.pairs[name]
    legs = {"perp": m.perp.C[:, m.pj[name]], "spot": k * m.spot.C[:, m.sj[spot]]}
    ends = {}
    for leg, C in legs.items():
        seg = np.isfinite(C[a:b])
        if seg.size == 0 or seg[-1]:
            continue
        have = np.flatnonzero(seg)
        if have.size == 0:
            continue
        ends[leg] = a + int(have[-1]) + 1
    if not ends:
        pr.stops[key] = None
        return None
    e = min(ends.values())
    px = {}
    for leg, C in legs.items():
        fin = np.flatnonzero(np.isfinite(C[:e]))
        px[leg] = float(C[fin[-1]]) if fin.size else float("nan")
    who = "+".join(sorted(leg for leg, x in ends.items() if x == e))
    later = {leg: bool(np.isfinite(legs[leg][b:]).any()) for leg in ends if ends[leg] == e}
    res = {"k": e, "spot_px": px["spot"], "perp_px": px["perp"], "leg": who, "traded_again_later": later,
           "utc": utc(int(m.t[e])), "coin": name, "week": utc(int(pr.fills[w]))}
    pr.stops[key] = res
    return res


def book(pr: Prep, W: list[dict], L: float, cap: float, rf: float, costs: Costs, mult: float = 1.0):
    """One continuous book with the weekly weights W (perp -> weight per decision). Only the coins held in some week
    are passed to the engine, each with its settlements inside its own held weeks (a coin's funding is paid only to a
    held short, so this changes no number; it keeps the event loop short)."""
    names = sorted({n for w in W for n, v in w.items() if v > 0})
    idx = {n: i for i, n in enumerate(names)}
    sl = slip_arrays(pr, mult)
    coins, closes = [], {}
    for n in names:
        held = [w for w, ww in enumerate(W) if ww.get(n, 0) > 0]
        d = pr.base[n]
        keep = np.zeros(d.f_t.size, bool)
        for w in held:
            lo = pr.fills[w]
            hi = pr.fills[w + 1] if w + 1 < len(pr.fills) else pr.end_ms
            keep |= (d.f_t > lo) & (d.f_t <= hi)
            s = stop_in(pr, n, w)
            if s is not None:
                closes.setdefault(s["k"], []).append((idx[n], s["spot_px"], s["perp_px"], f"{s['leg']} stopped"))
        coins.append(dataclasses.replace(d, f_t=d.f_t[keep], f_rate=d.f_rate[keep], slip_s=sl[n][0], slip_p=sl[n][1]))
    fill_w = {int(f): w for w, f in enumerate(pr.fills)}

    def fn(T: int) -> dict:
        return {idx[n]: v for n, v in W[fill_w[int(T)]].items() if v > 0}

    r = run(coins, pr.m.t, pr.start_ms, pr.end_ms, fn, L, cap, rf, costs, dec_offset_ms=HOUR_MS, closes=closes)
    if [d["t"] for d in r.decisions] != [int(f) for f in pr.fills]:
        raise RuntimeError("the engine's decisions differ from the planned fills")
    return r, coins


# ---- one book's details -------------------------------------------------------------------------
def whole_weeks(r) -> list[int]:
    """Decision bars that start a whole Monday-to-Monday week (the opening stub on a non-Monday is left out)."""
    return [d["k"] for d in r.decisions
            if pd.Timestamp(d["t"], unit="ms", tz="UTC").weekday() == 0 and d["t"] % DAY_MS == HOUR_MS]


def dd_of_capital(t: np.ndarray, nav: np.ndarray, cap: float) -> dict:
    """Largest fall from the running peak as a share of capital (CRITERIA.md section 2's paper-drawdown rule)."""
    fall = np.maximum.accumulate(nav) - nav
    i = int(fall.argmax())
    return {"usdt": float(fall[i]), "of_capital": float(fall[i] / cap), "at": utc(int(t[i]))}


def b_result(r, coins: list[CoinData], W: list[dict], pr: Prep, L: float, cap: float, rf: float, c: Costs,
             details: bool = True) -> dict:
    s = nav_summary(r.t, r.nav, cap, bar_ms=0)
    s["drawdown_of_capital"] = dd_of_capital(r.t, r.nav, cap)
    s.update({"liquidations": sum(p.n_liqs for p in r.pos), "topups": sum(p.n_topups for p in r.pos),
              "resizes": r.n_resizes, "growth_scaled_down": r.n_scaled})
    if not details:
        return s
    i0 = int(np.searchsorted(pr.m.t, pr.start_ms))
    last = i0 + len(r.t) - 1
    bk = Book(coins, L, cap, rf, c)
    bk.pos, bk.pool = r.pos, r.pool
    by = {}
    for i, (d, p) in enumerate(zip(coins, r.pos)):
        ss, sp = bk.slips(i, last)
        spx, ppx = float(d.spot[last]), float(d.perp[last])
        ef = p.qs * spx * (1 - ss) * c.spot_fee + p.qp * ppx * (1 + sp) * c.perp_fee if (p.qs or p.qp) else 0.0
        es = p.qs * spx * ss + p.qp * ppx * sp if (p.qs or p.qp) else 0.0
        val = float(bk.value(i, last, last + 1)[0]) if p.on else 0.0
        net = val - p.flow
        fees, slip = p.fees + ef, p.slip_cost + es
        by[d.name] = {"net": net, "funding": p.funding, "fees": fees, "slippage": slip,
                      "price_basis_rest": net - p.funding + fees + slip, "liquidations": p.n_liqs,
                      "topups": p.n_topups, "traded": p.traded, "open_at_end": bool(p.qs > 0 or p.qp > 0),
                      "weeks_held": int(sum(1 for w in W if w.get(d.name, 0) > 0)),
                      "mean_weight": float(np.mean([w.get(d.name, 0.0) for w in W]))}
    pnl = float(r.nav[-1] - cap)
    tot = {k: sum(v[k] for v in by.values()) for k in ("net", "funding", "fees", "slippage", "price_basis_rest")}
    ranked = sorted(by, key=lambda n: -by[n]["net"])
    top5 = sum(by[n]["net"] for n in ranked[:5])
    years = (r.t[-1] - r.t[0]) / (365.25 * DAY_MS)
    held = [sum(1 for v in w.values() if v > 0) for w in W]
    s.update({
        "funding_usdt": tot["funding"], "fees_usdt": tot["fees"], "slippage_usdt": tot["slippage"],
        "price_basis_rest_usdt": tot["price_basis_rest"], "net_usdt": pnl,
        "net_identity_error": abs(tot["net"] - pnl),
        "turnover_per_year": sum(p.traded for p in r.pos) / float(np.mean(r.nav)) / years,
        "coins_ever_held": len(by), "top5_coins": ranked[:5], "top5_net_usdt": top5,
        "top5_share_of_net": (top5 / pnl) if pnl else None,
        "picks_per_week": {str(k): held.count(k) for k in sorted(set(held))},
        "weeks_all_usdt": int(sum(1 for x in held if x == 0)), "decisions": len(W),
        "by_coin": dict(sorted(by.items(), key=lambda kv: -kv[1]["net"])),
        "events": [{**e, "utc": utc(e["t"])} for e in r.events],
    })
    return s


# ---- the study ----------------------------------------------------------------------------------
def evaluate(last_day: str, first_D: int, end_ms: int, seeds: int = N_SEEDS) -> dict:
    pre = load_prereg()
    cm = pre["common"]
    cap, rf, L0 = float(cm["capital_usdt"]), float(cm["reserve_frac"]), float(cm["scored_leverage"])
    base = Costs(float(cm["spot_taker"]), float(cm["perp_taker"]), 0.0)
    t0 = time.time()
    m = load_market(last_day)
    print(f"loaded in {time.time() - t0:.0f} s", flush=True)
    pr = prepare(m, first_D, end_ms)
    t = m.t
    i0 = int(np.searchsorted(t, pr.start_ms))
    out = {"data_qa": m.qa, "period": [utc(pr.start_ms), utc(int(t[m.row(end_ms)]))], "first_decision": utc(first_D),
           "grid_last_instant": utc(int(t[-1])),
           "settlements_off_the_hour": int(sum(int((ft % HOUR_MS != 0).sum()) for ft in m.perp.f_t)),
           "settlements_after_last_day": int(sum(int((ft > t[-1] + HOUR_MS - 1).sum()) for ft in m.perp.f_t))}
    Wb, sk_b = weights_b1(m, pr.weeks)
    Wbtc, sk_btc = weights_btc(m, pr.weeks)

    def books(c: Costs, mult: float, levs=(L0,), n_seeds: int = seeds, details: bool = False):
        res = {}
        for L in levs:
            r, coins = book(pr, Wb, L, cap, rf, c, mult)
            res[f"B1_{L:g}x"] = (r, coins, Wb)
        r, coins = book(pr, Wbtc, L0, cap, rf, c, mult)
        res["BTC_2x"] = (r, coins, Wbtc)
        rnd = []
        for sd in range(n_seeds):
            Wr, _ = weights_random(m, pr.weeks, sd)
            r, coins = book(pr, Wr, L0, cap, rf, c, mult)
            rnd.append((r, coins, Wr))
        return res, rnd

    t1 = time.time()
    main, rnd = books(base, 1.0, levs=(1.0, 2.0, 3.0))
    print(f"main books in {time.time() - t1:.0f} s", flush=True)
    b1 = main["B1_2x"][0]
    ks = whole_weeks(b1)
    for v in list(main.values()) + rnd:
        if whole_weeks(v[0]) != ks:
            raise RuntimeError("books have different decision bars")
    wk_b1 = weekly_returns(b1.nav, i0, ks)
    wk_btc = weekly_returns(main["BTC_2x"][0].nav, i0, ks)
    wk_seeds = np.array([weekly_returns(r.nav, i0, ks) for r, _, _ in rnd])
    wk_rnd = wk_seeds.mean(axis=0)
    out["books"] = {k: b_result(r, coins, W, pr, float(k.split("_")[1][:-1]), cap, rf, base)
                    for k, (r, coins, W) in main.items()}
    seed_res = [b_result(r, coins, W, pr, L0, cap, rf, base, details=False) for r, coins, W in rnd]
    yrs = sorted(out["books"]["B1_2x"]["years"])
    cagrs = np.array([x["cagr"] if x["cagr"] is not None else -1.0 for x in seed_res])
    out["random"] = {
        "seeds": len(rnd), "years_mean": {y: float(np.mean([x["years"][y] for x in seed_res])) for y in yrs},
        "years_p5_p95": {y: [float(np.quantile([x["years"][y] for x in seed_res], q)) for q in (0.05, 0.95)] for y in yrs},
        "cagr_mean": float(cagrs.mean()), "cagr_median": float(np.median(cagrs)),
        "cagr_p5_p95": [float(np.quantile(cagrs, 0.05)), float(np.quantile(cagrs, 0.95))],
        "seeds_cagr_at_least_5pct": int((cagrs >= 0.05).sum()),
        "b1_cagr_rank_share": float((cagrs < out["books"]["B1_2x"]["cagr"]).mean()),
        "liquidations_mean": float(np.mean([x["liquidations"] for x in seed_res])),
        "seeds_with_liquidation": int(sum(1 for x in seed_res if x["liquidations"] > 0)),
        "max_drawdown_of_capital_mean": float(np.mean([x["drawdown_of_capital"]["of_capital"] for x in seed_res])),
        "skipped_picks_seed0": len(weights_random(m, pr.weeks, 0)[1]),
        "per_seed": [{"seed": i, "cagr": x["cagr"], "years": x["years"], "liquidations": x["liquidations"],
                      "dd_of_capital": x["drawdown_of_capital"]["of_capital"]} for i, x in enumerate(seed_res)],
    }
    out["weekly"] = {"B1": block_bootstrap(wk_b1), "RANDOM": block_bootstrap(wk_rnd), "BTC": block_bootstrap(wk_btc),
                     "B1_minus_RANDOM": block_bootstrap(wk_b1 - wk_rnd), "B1_minus_BTC": block_bootstrap(wk_b1 - wk_btc)}
    out["weekly_blocks_sensitivity"] = {f"{bl}w": {"B1": block_bootstrap(wk_b1, block=bl),
                                                   "B1_minus_RANDOM": block_bootstrap(wk_b1 - wk_rnd, block=bl)}
                                        for bl in (1, 4, 26)}
    excl: dict = {}
    for wk in pr.weeks:
        for n, ratio in wk["ratio_excluded"]:
            excl.setdefault(n, []).append([utc(wk["D"]), ratio])
    held_b1 = [set(w) for w in Wb]
    out["b_counts"] = {
        "decisions": len(pr.weeks), "whole_weeks_scored": len(ks) - 1,
        "universe_mean": float(np.mean([wk["universe"] for wk in pr.weeks])),
        "no_spot_pair_mean": float(np.mean([len(wk["no_pair"]) for wk in pr.weeks])),
        "eligible_mean": float(np.mean([len(wk["eligible"]) for wk in pr.weeks])),
        "positive_funding_mean": float(np.mean([sum(1 for f in wk["F"].values() if f > 0) for wk in pr.weeks])),
        "few_spot_bars_total": int(sum(len(wk["few_spot_bars"]) for wk in pr.weeks)),
        "no_ratio_total": int(sum(len(wk["no_ratio"]) for wk in pr.weeks)),
        "ratio_guard_exclusions_total": int(sum(len(wk["ratio_excluded"]) for wk in pr.weeks)),
        "ratio_guard_excluded": excl,
        "picks_total": int(sum(len(wk["picks"]) for wk in pr.weeks)),
        "skipped_picks": sk_b, "btc_twin_skipped": sk_btc,
        "coins_ever_picked": sorted({n for w in held_b1 for n in w}),
        "delistings_during_a_hold": [e for e in out["books"]["B1_2x"]["events"] if e["event"] == "close"],
        "never_held_weeks_with_universe_empty": int(sum(1 for wk in pr.weeks if wk["universe"] == 0)),
    }
    out["decisions"] = [{"utc": utc(wk["D"]), "universe": wk["universe"], "eligible": len(wk["eligible"]),
                         "picks": wk["picks"], "held": sorted(Wb[w]),
                         "F": {n: wk["F"][n] for n in wk["picks"]},
                         "B1": float(b1.nav[b1.decisions[w]["k"] - i0]),
                         "RANDOM_mean": float(np.mean([r.nav[r.decisions[w]["k"] - i0] for r, _, _ in rnd])),
                         "BTC": float(main["BTC_2x"][0].nav[b1.decisions[w]["k"] - i0])}
                        for w, wk in enumerate(pr.weeks)]
    t2 = time.time()
    sens = {}
    for name, c, mult in (("slippage_x0", base, 0.0), ("slippage_x2", base, 2.0),
                          ("perp_taker_0.04%", Costs(base.spot_fee, 0.0004, 0.0), 1.0)):
        sb, sr = books(c, mult)
        w1 = weekly_returns(sb["B1_2x"][0].nav, i0, ks)
        wr = np.array([weekly_returns(r.nav, i0, ks) for r, _, _ in sr]).mean(axis=0)
        sens[name] = {k: {"cagr": nav_summary(r.t, r.nav, cap, bar_ms=0)["cagr"],
                          "years": nav_summary(r.t, r.nav, cap, bar_ms=0)["years"]} for k, (r, _, _) in sb.items()}
        sens[name]["RANDOM_cagr_mean"] = float(np.mean([nav_summary(r.t, r.nav, cap, bar_ms=0)["cagr"] or -1.0
                                                        for r, _, _ in sr]))
        sens[name]["B1_minus_RANDOM"] = block_bootstrap(w1 - wr)
        print(f"sensitivity {name} done", flush=True)
    out["sensitivity"] = sens
    out["run_seconds"] = round(time.time() - t0, 1)
    out["sensitivity_seconds"] = round(time.time() - t2, 1)
    return out


def gate(res: dict) -> dict:
    b = res["books"]["B1_2x"]
    yrs = {y: b["years"].get(y) for y in ("2021", "2022", "2023", "2024")}
    w, d = res["weekly"]["B1"], res["weekly"]["B1_minus_RANDOM"]
    checks = {"1_cagr_at_least_5pct": b["cagr"] is not None and b["cagr"] >= 0.05,
              "2_weekly_mean_interval_above_0": w["lo"] > 0,
              "3_B1_minus_RANDOM_interval_above_0": d["lo"] > 0,
              "4_each_year_2021_2024_positive": all(v is not None and v > 0 for v in yrs.values()),
              "5_no_liquidation_2x": b["liquidations"] == 0,
              "6_max_drawdown_under_20pct_of_capital": b["drawdown_of_capital"]["of_capital"] < 0.20}
    if all(checks.values()):
        verdict = "pass"
    elif not (checks["1_cagr_at_least_5pct"] and checks["5_no_liquidation_2x"]
              and checks["6_max_drawdown_under_20pct_of_capital"]) or w["hi"] < 0:
        verdict = "fail"
    else:
        verdict = "inconclusive"
    return {"checks": checks, "years": yrs, "verdict": verdict}


def ledger_total() -> dict:
    from ..ledger import load, summary
    return summary(load())


def run_step(step: str, note: str = "") -> dict:
    pre = load_prereg()
    per = pre["periods"]
    head, dirty = git_head()
    if dirty:
        raise SystemExit(f"uncommitted changes in {dirty}: commit the code before a {step} run")
    if step == "b-train" and logged("b-train") and not note:
        raise SystemExit("B1's train run is logged already; a rerun needs --note with the reason")
    if step == "b-seen":
        if not logged("b-train"):
            raise SystemExit("the seen read runs after the train run")
        if logged("b-seen") and not note:
            raise SystemExit("the seen period was already read once; a rerun needs --note with the reason")
    log({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "started",
         "git_head": head, "note": note})
    if step == "b-train":
        first_D, end = ms(per["b_train"][0]), ms(per["b_train"][1])
        res = evaluate(per["b_train"][1][:10], first_D, end)
        res["gate"] = gate(res)
        path = RESULTS / "results_b_train.json"
    else:
        from .engine import mondays
        first_D = mondays(ms(per["seen"][0]) - 1, ms(per["seen"][0]) + WEEK_MS)[0]
        end = ms(per["seen"][1])
        res = evaluate(per["seen"][1][:10], first_D, end)
        res["status"] = per["seen_status"]
        path = RESULTS / "results_b_seen.json"
    res.update({"step": step, "git_head": head, "note": note, "ledger_at_run": ledger_total(),
                "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    path.write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    fin = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "finished",
           "git_head": head, "out": str(path.relative_to(ROOT)),
           "B1_2x_cagr": res["books"]["B1_2x"]["cagr"], "BTC_2x_cagr": res["books"]["BTC_2x"]["cagr"],
           "RANDOM_2x_cagr_mean": res["random"]["cagr_mean"]}
    if "gate" in res:
        fin["gate"] = res["gate"]["verdict"]
    log(fin)
    return res
