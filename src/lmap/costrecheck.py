"""Measured-cost recheck of the scored strategies' saved trades (research/cost-recheck-2026-12-03.md).

Descriptive only
(3 Dec 2026). The trades the registered rules took are charged again with the per-coin cost model of `lmap.costs`
(taker fee + half-spread + book walk; data-collection's code, read here and never changed) and set beside the cost
each study charged. No verdict changes, nothing is tuned, no ledger try is added. The trade lists stay as the rules
picked them: rules whose entry threshold uses the charged cost would pick other trades under a cheaper cost, and that
would be a new version, not this recheck.

Trades: the files the studies saved in out/ (`SOURCES`). Only train and seen periods are read; already-scored test
periods and unscored held-out periods are not opened. bookDepth starts on 1 Jan 2023, so earlier trades are counted
and left out. A trade is recharged only where the model has a measured walk at its entry and at its exit; the others
are counted, never filled in.

Recharge of one trade, in the studies' own fill arithmetic (`recompute`): entry fill pe = o (1 + d c_e), exit fill
px = raw (1 - d c_x), the fee on both fill notionals, funding scaled by the size change (it is linear in the size).
c is the cost per side on top of the fee: the slippage the study charged, or half-spread + walk from the model.
volbot2's maker entries pay neither, as charged; their exits are taker. With the charged c the formula gives back the
saved net (checked on every file, `check_reproduction`).

The model, read in bulk (`CoinTable`, `side_costs`): at the latest half-hour point P <= t, as `lmap.costs.book.cost`;
the asks for a buy and the bids for a sell; levels with at least 30 snapshots; a side that is frozen or stuck is
unmeasured; the half-spread and its source (measured, fitted, floor) from `lmap.costs.spread`'s applied table at the
same point, the 2 bp floor where that table has no point. Tests check it equals `book.cost` trade by trade.

Exit times: a time or gap exit at a bar's open or close is read at that moment; a stop or target hit inside a bar is
read at that bar's open, the latest point known before the bar began (the exact second inside the bar isn't saved).

Coin groups (`coin_groups`, for the cost bar and the per-group tables): BTC and ETH; the rest of the top 10; ranks 11
to 50; the smaller coins; and new listings in their first 90 days (any coin but BTC and ETH, first 1h bar less than 90
days before). Ranks are by the previous calendar month's quote volume in the movers 1h klines (all 676 USDT
perpetuals there), so a month's group uses nothing from that month.

Raw zips are untrusted: read in memory (lmap.load.read_zip_csv), never extracted. Derived numbers are CC BY-NC-SA 4.0
with credit to Binance Vision.

Train gates (`gate_table`): the volbot family's gate windows, charged and with the model. Scored test periods
(`test_breakevens`): from the published numbers, the slippage per trade at which a verdict's arithmetic would change.
Two test periods are read, with the owner's yes (3 Dec 2026): crowd B4_sum7d_72h on BTC, priced again
with crowd's engine and interval (`crowd_test_recharge`), and movers REV_K5_24h (`movers_test_recharge`). The scored
verdicts stand; nothing is written to either study's results or test log.

Run with `.venv\\Scripts\\python.exe -I -X utf8 -m lmap.costrecheck volume|trades|bar|gates|bounds|tables|testtrades`,
in that order (BelowNormal).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA, RAW, ROOT
from .costs import book, spread

OUT = ROOT / "out" / "costrecheck"
VOLUME_CSV = DATA / "derived" / "costrecheck" / "monthly_volume.csv"
K1H = RAW / "movers_k1h"

MIN_MS, HALF_MS, HOUR_MS, DAY_MS = 60_000, 1_800_000, 3_600_000, 86_400_000
GRID_T0 = int(pd.Timestamp("2020-11-01", tz="UTC").value // 10**6)   # row 0 of the movers, volbot and s1hist grids
FEE, MAKER_FEE = 0.0005, 0.0002
BOOK_START = int(pd.Timestamp("2023-01-01", tz="UTC").value // 10**6)
BOOK_START_YEAR = 2023
LAST_DAY = int(pd.Timestamp("2026-11-01", tz="UTC").value // 10**6)  # the bar ends with the seen period, 31 Oct 2026
INTRABAR = {"stop", "tp", "gap_stop", "gap_tp", "sl"}
SRC_NAMES = ("floor", "fitted", "measured")                          # lmap.costs.spread.SOURCES, codes 0, 1, 2
GROUPS = ("BTC and ETH", "rest of top 10", "top 11-50", "smaller", "new listing (first 90 days)")
NEW_DAYS = 90


# ---------------------------------------------------------------------------------------------- the recharge
def recompute(gross, d, c_e, c_x, fee_e, fee_x, fund, c_e_ref):
    """Net, fees and slippage (fractions of the notional) of a trade with gross return `gross` (d (raw / o - 1)) when
    each side costs c on top of its fee rate; `fund` is the funding received at the size of an entry with cost c_e_ref.
    The studies' arithmetic: pe = o (1 + d c_e), px = raw (1 - d c_x), Q = N / pe, fees = (fee_e pe + fee_x px) Q."""
    gross, d = np.asarray(gross, float), np.asarray(d, float)
    g = 1.0 + d * gross
    ratio = g * (1.0 - d * c_x) / (1.0 + d * c_e)
    price = d * (ratio - 1.0)
    fees = fee_e + fee_x * ratio
    fund2 = fund * (1.0 + d * c_e_ref) / (1.0 + d * c_e)
    return price - fees + fund2, fees, gross - price, fund2


@dataclass(frozen=True)
class Source:
    study: str
    version: str
    period: str          # "train" or "seen"
    path: str            # relative to the repo
    kind: str            # "movers" (movers, volbot, volbot2 taker, volbot3), "maker" (volbot2), "s1hist"


def sources(root: Path = ROOT) -> list[Source]:
    """Every saved per-trade file of a train or seen period, in the order recharged (most trades first)."""
    out = []
    for per in ("train", "seen"):
        for v in ("D_hold", "E_bracket"):
            out.append(Source("volbot", v, per, f"out/volbot_{per}_trades_{v}.csv", "movers"))
        for v in ("D_hold_taker", "mkt_taker", "mkt_maker", "xs_hold12", "xs_hold24", "xs_maker", "xs_strong"):
            out.append(Source("volbot2", v, per, f"out/volbot2_{per}_attempts_{v}.csv",
                              "maker" if v.endswith("maker") else "movers"))
        for v in ("base", "metrics", "book", "all"):
            out.append(Source("volbot3", v, per, f"out/volbot3_{per}_trades_{v}.csv", "movers"))
    for v in ("MOM_K2_24h", "MOM_K5_24h", "MOM_K5_24h_stop", "MOM_K5_72h", "REV_K2_24h", "REV_K5_24h",
              "REV_K5_24h_stop", "REV_K5_72h"):
        out.append(Source("movers", v, "train", f"out/movers/trades_train_{v}.csv", "movers"))
    for v in ("V0_replication", "V1_strong_burst", "V2_long_hold", "V3_cross_asset", "V4_spot_agrees",
              "V5_strong_and_long"):
        out.append(Source("s1hist", v, "train", f"out/s1hist/trades_train_{v}.csv", "s1hist"))
    return [s for s in out if (root / s.path).exists()]


def load(src: Source, root: Path = ROOT) -> pd.DataFrame:
    """One trade file in a common form: coin, d, entry_ms, exit_ms, gross, fee_e, fee_x, c_e_used, c_x_used, fund
    (received, at the charged size), net_used, twin_used, notional, reason."""
    df = pd.read_csv(root / src.path)
    if src.kind in ("movers", "maker"):
        if "filled" in df:                                     # volbot2 attempts: a missed maker fill holds nothing
            df = df[df["filled"].astype(str).str.lower() == "true"]
        T, xb = df["T"].to_numpy(np.int64), df["xb"].to_numpy(np.int64)
        entry = GRID_T0 + T * HOUR_MS
        stamp = df["time"] if "time" in df else df["date"]
        given = pd.to_datetime(stamp, utc=True).to_numpy("datetime64[ms]").astype(np.int64)
        if not (given == entry).all():
            raise ValueError(f"{src.path}: decision times don't match the 2020-11-01 grid")
        intrabar = df["reason"].isin(INTRABAR).to_numpy()
        exit_ = GRID_T0 + np.where(intrabar, xb, xb + 1) * HOUR_MS
        s = df["s"].to_numpy(float)
        maker = src.kind == "maker"
        out = pd.DataFrame({
            "coin": df["symbol"].astype(str).to_numpy(), "d": df["d"].to_numpy(np.int64),
            "entry_ms": entry, "exit_ms": exit_, "gross": df["gross"].to_numpy(float),
            "fee_e": MAKER_FEE if maker else FEE, "fee_x": FEE,
            "c_e_used": 0.0 if maker else s, "c_x_used": s, "fund": df["fund"].to_numpy(float),
            "net_used": df["net"].to_numpy(float), "twin_used": df["twin"].to_numpy(float), "notional": 1000.0,
            "reason": df["reason"].astype(str).to_numpy()})
    elif src.kind == "s1hist":
        x_end = df["x_end"].to_numpy(np.int64)
        intrabar = df["reason"].isin(INTRABAR).to_numpy()
        out = pd.DataFrame({
            "coin": "BTCUSDT", "d": df["dir"].to_numpy(np.int64),
            "entry_ms": GRID_T0 + df["e"].to_numpy(np.int64) * MIN_MS,
            "exit_ms": GRID_T0 + np.where(intrabar, x_end - 1, x_end) * MIN_MS,
            "gross": df["gross"].to_numpy(float), "fee_e": FEE, "fee_x": FEE, "c_e_used": 0.0001,
            "c_x_used": 0.0001, "fund": -df["fund"].to_numpy(float),          # s1hist keeps funding paid
            "net_used": df["net"].to_numpy(float), "twin_used": df["twin"].to_numpy(float), "notional": 10000.0,
            "reason": df["reason"].astype(str).to_numpy()})
    else:
        raise ValueError(src.kind)
    out["study"], out["version"], out["period"] = src.study, src.version, src.period
    return out.reset_index(drop=True)


def check_reproduction(df: pd.DataFrame) -> float:
    """Largest |recomputed - saved| net with the charged costs; about 1e-15 when the file is read right."""
    net, *_ = recompute(df["gross"], df["d"], df["c_e_used"], df["c_x_used"], df["fee_e"], df["fee_x"], df["fund"],
                        df["c_e_used"])
    return float(np.max(np.abs(net - df["net_used"].to_numpy()))) if len(df) else 0.0


# ---------------------------------------------------------------------------------------------- the model, in bulk
ASK_COLS = np.flatnonzero(book.LEVELS > 0)[np.argsort(book.LEVELS[book.LEVELS > 0])]
BID_COLS = np.flatnonzero(book.LEVELS < 0)[np.argsort(-book.LEVELS[book.LEVELS < 0])]
ABS_LEVELS = np.abs(book.LEVELS[ASK_COLS])
assert np.allclose(ABS_LEVELS, np.abs(book.LEVELS[BID_COLS]))


def walk_vec(D: np.ndarray, V: np.ndarray, q: np.ndarray, p: np.ndarray = ABS_LEVELS) -> np.ndarray:
    """`lmap.costs.book.walk` row by row: D (n, L) cumulative USDT per level, V (n, L) which levels count, p (L,)
    percent ascending, q (n,) USDT. NaN where q doesn't fit or no level counts; 0 for q <= 0."""
    n = len(q)
    q = np.asarray(q, float)
    x0, d0, acc = np.zeros(n), np.zeros(n), np.zeros(n)
    res = np.full(n, np.nan)
    done = q <= 0
    res[done] = 0.0
    with np.errstate(invalid="ignore", divide="ignore"):
        for i in range(len(p)):
            x1, d1 = p[i] / 100.0, D[:, i]
            m = V[:, i] & ~done
            rise = m & (d1 > d0)
            take = np.where(rise, np.minimum(q, d1) - d0, 0.0)
            acc = np.where(rise, acc + x0 * take + (x1 - x0) / np.where(rise, d1 - d0, 1.0) * take * take / 2.0, acc)
            fin = rise & (q <= d1)
            res[fin] = acc[fin] / q[fin]
            done = done | fin
            d0 = np.where(rise & ~fin, d1, d0)
            x0 = np.where(m, x1, x0)
    return res


class CoinTable:
    """Every half-hour point of one coin: the bookDepth table (t, med, cnt, side ok) joined with the applied
    half-spread table (hs, src; the 2 bp floor and src 0 where it has no point)."""

    def __init__(self, coin: str, book_root: Path | None = None, spread_root: Path | None = None):
        from .movers.data import local_symbol
        self.local = local_symbol(coin)
        broot = Path(book_root or book.DERIVED)
        sroot = Path(spread_root or spread.OUT_ROOT)
        months = sorted(p.stem for p in (broot / self.local).glob("*.npz") if not p.stem.endswith(".tmp"))
        parts = [book._month_table(str(broot), self.local, m) for m in months]
        parts = [x for x in parts if x is not None and len(x[0])]
        if parts:
            self.t = np.concatenate([x[0] for x in parts])
            self.med = np.concatenate([x[1] for x in parts])
            self.cnt = np.concatenate([x[2] for x in parts])
            self.ok = book.side_ok(np.concatenate([x[3] for x in parts]), np.concatenate([x[4] for x in parts]),
                                   np.concatenate([x[5] for x in parts]))
        else:
            self.t = np.zeros(0, np.int64)
            self.med = np.zeros((0, len(book.LEVELS)))
            self.cnt = np.zeros((0, len(book.LEVELS)), np.int16)
            self.ok = np.zeros((0, 2), bool)
        self.hs = np.full(len(self.t), book.HALF_SPREAD_FLOOR)
        self.src = np.zeros(len(self.t), np.int8)
        for m in months:
            path = spread.table_path(sroot, self.local, m)
            if not path.exists():
                continue
            with np.load(path, allow_pickle=False) as z:
                if json.loads(str(z["meta"])).get("version") != spread.MODEL_VERSION:
                    raise RuntimeError(f"{path}: spread table version differs from {spread.MODEL_VERSION}")
                ts, hs, src = z["t"], z["hs"], z["src"]
            i = np.searchsorted(self.t, ts)
            hit = (i < len(self.t)) & (self.t[np.minimum(i, max(len(self.t) - 1, 0))] == ts) if len(self.t) else \
                np.zeros(len(ts), bool)
            self.hs[i[hit]] = hs[hit]
            self.src[i[hit]] = src[hit]

    def rows(self, t_ms: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(row index, found) of the latest half-hour point P <= t for each t."""
        P = np.asarray(t_ms, np.int64) // HALF_MS * HALF_MS
        if not len(self.t):
            return np.zeros(len(P), np.int64), np.zeros(len(P), bool)
        i = np.minimum(np.searchsorted(self.t, P), len(self.t) - 1)
        return i, self.t[i] == P

    def walk(self, i: np.ndarray, found: np.ndarray, side: np.ndarray, q: np.ndarray, use_02: bool = True) -> np.ndarray:
        """Walk per side at rows i (NaN where not measured): side +1 buys into the asks, -1 sells into the bids.
        use_02=False leaves out the ±0.2% level (in the files from 15 Jan 2026), giving the walk the model would read
        with the 1% first band of the earlier files: a side check of that resolution change, not the model."""
        buy = np.asarray(side) > 0
        n = len(i)
        D = np.empty((n, len(ABS_LEVELS)))
        C = np.empty((n, len(ABS_LEVELS)), np.int64)
        if n:
            D[buy], D[~buy] = self.med[i[buy]][:, ASK_COLS], self.med[i[~buy]][:, BID_COLS]
            C[buy], C[~buy] = self.cnt[i[buy]][:, ASK_COLS], self.cnt[i[~buy]][:, BID_COLS]
        side_ok = np.where(buy, self.ok[i, 1], self.ok[i, 0]) if len(self.t) else np.zeros(n, bool)
        V = (C >= book.MIN_SNAPSHOTS) & np.isfinite(D) & (found & side_ok)[:, None]
        if not use_02:
            V[:, np.abs(ABS_LEVELS - 0.2) < book.PCT_TOL] = False
        w = walk_vec(np.where(np.isfinite(D), D, 0.0), V, q)
        w[~(found & side_ok)] = np.nan
        return w


def side_costs(tab: CoinTable, t_ms, side, q) -> dict:
    """Per row: half-spread, its source code, the walk (NaN: no measured book cost) and the point's row."""
    i, found = tab.rows(t_ms)
    side = np.asarray(side)
    w = tab.walk(i, found, side, np.asarray(q, float))
    hs = np.where(found, tab.hs[i] if len(tab.t) else book.HALF_SPREAD_FLOOR, book.HALF_SPREAD_FLOOR)
    src = np.where(found, tab.src[i] if len(tab.t) else 0, 0).astype(np.int8)
    side_ok = np.where(side > 0, tab.ok[i, 1], tab.ok[i, 0]) if len(tab.t) else np.zeros(len(i), bool)
    # why there is no walk: 0 measured, 1 no book point (no file that day, or under 30 snapshots), 2 the side is
    # frozen or stuck, 3 no valid level or the order doesn't fit within 5%
    why = np.where(np.isfinite(w), 0, np.where(~found, 1, np.where(~side_ok, 2, 3))).astype(np.int8)
    return {"hs": hs, "src": src, "walk": w, "why": why}


class Tables:
    """A small cache of CoinTables (one coin at a time is the usual pattern)."""

    def __init__(self, size: int = 6, book_root: Path | None = None, spread_root: Path | None = None):
        self.size, self.book_root, self.spread_root = size, book_root, spread_root
        self._c: OrderedDict = OrderedDict()

    def __call__(self, coin: str) -> CoinTable:
        if coin not in self._c:
            self._c[coin] = CoinTable(coin, self.book_root, self.spread_root)
            if len(self._c) > self.size:
                self._c.popitem(last=False)
        self._c.move_to_end(coin)
        return self._c[coin]


def charge(df: pd.DataFrame, tables: Tables) -> pd.DataFrame:
    """Add the model's costs to a common-form trade frame: per side hs, src and walk for the trade's own direction
    (hs_e, src_e, walk_e at entry; hs_x, src_x, walk_x at exit) and the opposite direction's walks (for the twin),
    then the recharged fees, slippage, net (NaN where a side isn't measured) and the twin moved by the same cost
    change averaged over both directions."""
    df = df.copy()
    n = len(df)
    for k in ("hs_e", "hs_x", "walk_e", "walk_x", "walk_e_opp", "walk_x_opp"):
        df[k] = np.nan
    df["src_e"], df["src_x"] = np.int8(-1), np.int8(-1)
    df["why_e"], df["why_x"] = np.int8(-1), np.int8(-1)
    g = 1.0 + df["d"].to_numpy(float) * df["gross"].to_numpy(float)
    for coin, idx in df.groupby("coin").indices.items():
        tab = tables(coin)
        sub = df.iloc[idx]
        d = sub["d"].to_numpy(np.int64)
        qe = sub["notional"].to_numpy(float)
        qx = qe * g[idx]
        e = side_costs(tab, sub["entry_ms"].to_numpy(), d, qe)
        x = side_costs(tab, sub["exit_ms"].to_numpy(), -d, qx)
        ie, fe = tab.rows(sub["entry_ms"].to_numpy())
        ix, fx = tab.rows(sub["exit_ms"].to_numpy())
        df.loc[df.index[idx], "hs_e"], df.loc[df.index[idx], "src_e"] = e["hs"], e["src"]
        df.loc[df.index[idx], "hs_x"], df.loc[df.index[idx], "src_x"] = x["hs"], x["src"]
        df.loc[df.index[idx], "walk_e"], df.loc[df.index[idx], "walk_x"] = e["walk"], x["walk"]
        df.loc[df.index[idx], "why_e"], df.loc[df.index[idx], "why_x"] = e["why"], x["why"]
        df.loc[df.index[idx], "walk_e_opp"] = tab.walk(ie, fe, -d, qe)
        df.loc[df.index[idx], "walk_x_opp"] = tab.walk(ix, fx, d, qx)
    maker = (df["c_e_used"].to_numpy() == 0) & (df["fee_e"].to_numpy() == MAKER_FEE)
    c_e = np.where(maker, 0.0, df["hs_e"] + df["walk_e"])
    c_x = (df["hs_x"] + df["walk_x"]).to_numpy()
    args = (df["gross"], df["d"])
    net_u, fees_u, slip_u, _ = recompute(*args, df["c_e_used"], df["c_x_used"], df["fee_e"], df["fee_x"], df["fund"],
                                         df["c_e_used"])
    net_m, fees_m, slip_m, fund_m = recompute(*args, c_e, c_x, df["fee_e"], df["fee_x"], df["fund"], df["c_e_used"])
    walk_e_avg = 0.5 * (df["walk_e"] + df["walk_e_opp"])
    walk_x_avg = 0.5 * (df["walk_x"] + df["walk_x_opp"])
    c_e_t = np.where(maker, 0.0, df["hs_e"] + walk_e_avg)
    _, fees_t, slip_t, _ = recompute(*args, c_e_t, df["hs_x"] + walk_x_avg, df["fee_e"], df["fee_x"], df["fund"],
                                     df["c_e_used"])
    df["measured"] = np.isfinite(net_m) & (maker | np.isfinite(df["walk_e"].to_numpy())) & \
        np.isfinite(df["walk_x"].to_numpy())
    df["cost_used"] = fees_u + slip_u
    df["cost_meas"] = np.where(df["measured"], fees_m + slip_m, np.nan)
    df["net_meas"] = np.where(df["measured"], net_m, np.nan)
    df["twin_meas"] = np.where(df["measured"] & np.isfinite(fees_t + slip_t),
                               df["twin_used"] + (fees_u + slip_u) - (fees_t + slip_t), np.nan)
    df["maker_entry"] = maker
    we, wx = df["why_e"].to_numpy(), df["why_x"].to_numpy()
    df["why"] = np.where(maker | (we == 0), wx, we).astype(np.int8)       # the first side without a measured walk
    df["reprod_err"] = np.abs(net_u - df["net_used"].to_numpy())
    return df


# ---------------------------------------------------------------------------------------------- coin groups
def _volume_one(local: str, folder: Path = K1H) -> list[dict]:
    from .load import KLINE_COLS, read_zip_csv
    rows = []
    for path in sorted(folder.glob(f"{local}-1h-*.zip")):
        if not (path.parent / (path.name + ".ok")).exists() or not path.name.startswith(local + "-1h-"):
            continue
        month = path.stem.rsplit("-1h-", 1)[1]
        try:
            df = read_zip_csv(path, KLINE_COLS)
        except Exception:
            rows.append({"coin": local, "month": month, "quote_volume": np.nan, "first_ms": np.nan, "bad": 1})
            continue
        ot = pd.to_numeric(df["open_time"], errors="coerce")
        qv = pd.to_numeric(df["quote_volume"], errors="coerce")
        ot = np.where(ot >= 10**14, ot // 1000, ot)
        rows.append({"coin": local, "month": month, "quote_volume": float(np.nansum(qv)),
                     "first_ms": float(np.nanmin(ot)) if len(ot) else np.nan, "bad": 0})
    return rows


def _worker_init() -> None:
    from .movers.__main__ import below_normal
    below_normal()


def monthly_volume(workers: int = 4, folder: Path = K1H, log=print) -> pd.DataFrame:
    """coin, month, quote_volume (USDT), first_ms (first 1h bar of that month's file) for every movers 1h zip."""
    coins = sorted({p.name.split("-1h-")[0] for p in folder.glob("*-1h-*.zip")})
    rows, t0 = [], time.time()
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
        futs = [ex.submit(_volume_one, c, folder) for c in coins]
        for k, f in enumerate(as_completed(futs), 1):
            rows += f.result()
            if k % 100 == 0 or k == len(coins):
                log(f"  volume: {k}/{len(coins)} coins, {(time.time() - t0) / 60:.1f} min", flush=True)
    df = pd.DataFrame(rows).sort_values(["coin", "month"]).reset_index(drop=True)
    VOLUME_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(VOLUME_CSV, index=False)
    return df


def coin_groups(vol: pd.DataFrame) -> tuple[dict, dict]:
    """({(coin, month): rank-based group}, {coin: listing ms}). The rank of month M is by quote volume in M - 1 among
    coins with volume then; a coin with no volume in M - 1 is 'smaller' unless it is new (decided per moment)."""
    vol = vol.dropna(subset=["quote_volume"])
    listing = vol.groupby("coin")["first_ms"].min().to_dict()
    months = sorted(vol["month"].unique())
    nxt = {m: str(pd.Period(m, "M") + 1) for m in months}
    out = {}
    for m, g in vol[vol["quote_volume"] > 0].groupby("month"):
        r = g.sort_values("quote_volume", ascending=False)["coin"].to_numpy()
        for k, c in enumerate(r, 1):
            if c in ("BTCUSDT", "ETHUSDT"):
                grp = GROUPS[0]
            elif k <= 10:
                grp = GROUPS[1]
            elif k <= 50:
                grp = GROUPS[2]
            else:
                grp = GROUPS[3]
            out[(c, nxt[m])] = grp
    return out, listing


def group_of(coin_local: np.ndarray, t_ms: np.ndarray, ranks: dict, listing: dict) -> np.ndarray:
    """The group of each (coin, moment): new listing first (except BTC and ETH), else the month's rank group."""
    t_ms = np.asarray(t_ms, np.int64)
    coin_local = np.asarray(coin_local).astype(str)
    month = t_ms.astype("datetime64[ms]").astype("datetime64[M]").astype(str)
    major = np.isin(coin_local, ["BTCUSDT", "ETHUSDT"])
    codes, uniq = pd.factorize(pd.Series(coin_local) + "|" + pd.Series(month))
    vals = np.array([ranks.get(tuple(u.split("|")), GROUPS[0] if u.split("|")[0] in ("BTCUSDT", "ETHUSDT")
                               else GROUPS[3]) for u in uniq] + [GROUPS[3]], dtype=object)
    out = vals[codes]
    first = pd.Series(coin_local).map(listing).to_numpy(float)
    new = ~major & np.isfinite(first) & (t_ms - np.nan_to_num(first, nan=0.0) < NEW_DAYS * DAY_MS)
    out[new] = GROUPS[4]
    return out


# ---------------------------------------------------------------------------------------------- summaries
def _bp(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return round(float(x.mean() * 1e4), 2) if len(x) else float("nan")


def summarize(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Per group: trades, measured, not measured; cost and net per trade (bp) as charged on all trades and on the
    measured ones, and with the model on the measured ones; net - twin both ways; the half-spread sources of the
    taker sides (shares) and the mean half-spread and walk per side."""
    rows = []
    for key, g in df.groupby(by, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        m = g[g["measured"].astype(bool)]
        taker_e = m[~m["maker_entry"].astype(bool)]
        srcs = np.concatenate([taker_e["src_e"].to_numpy(), m["src_x"].to_numpy()])
        hs = np.concatenate([taker_e["hs_e"].to_numpy(), m["hs_x"].to_numpy()])
        wk = np.concatenate([taker_e["walk_e"].to_numpy(), m["walk_x"].to_numpy()])
        r = dict(zip(by, key))
        r.update({
            "trades": len(g), "measured": len(m), "not_measured": int(len(g) - len(m)),
            "no_point": int((g.get("why", pd.Series(dtype=float)) == 1).sum()),
            "faulty_side": int((g.get("why", pd.Series(dtype=float)) == 2).sum()),
            "no_fit": int((g.get("why", pd.Series(dtype=float)) == 3).sum()),
            "cost_used_all": _bp(g["cost_used"]), "net_used_all": _bp(g["net_used"]),
            "cost_used": _bp(m["cost_used"]), "cost_meas": _bp(m["cost_meas"]),
            "net_used": _bp(m["net_used"]), "net_meas": _bp(m["net_meas"]),
            "net_minus_twin_used": _bp(m["net_used"] - m["twin_used"]),
            "net_minus_twin_meas": _bp(m["net_meas"] - m["twin_meas"]),
            "slip_used_side": _bp(np.concatenate([taker_e["c_e_used"].to_numpy(), m["c_x_used"].to_numpy()])),
            "hs_side": _bp(hs), "walk_side": _bp(wk),
            "src_measured": round(float((srcs == 2).mean()), 4) if len(srcs) else np.nan,
            "src_fitted": round(float((srcs == 1).mean()), 4) if len(srcs) else np.nan,
            "src_floor": round(float((srcs == 0).mean()), 4) if len(srcs) else np.nan})
        rows.append(r)
    return pd.DataFrame(rows)


def period_label(df: pd.DataFrame) -> np.ndarray:
    y = pd.to_datetime(df["entry_ms"].to_numpy(), unit="ms").year.to_numpy()
    lab = np.where(df["entry_ms"] < BOOK_START, "before 2023 (no bookDepth)",
                   np.where(df["period"] == "train", "train 2023-24", "seen 2025-Oct 26"))
    return lab, y


def run_trades(log=print, root: Path = ROOT) -> dict:
    """Recharge every saved file; write out/costrecheck/trades_<study>.parquet-free CSVs and the summaries."""
    OUT.mkdir(parents=True, exist_ok=True)
    srcs = sources(root)
    frames, qa = [], []
    for s in srcs:
        df = load(s, root)
        err = check_reproduction(df)
        qa.append({"file": s.path, "rows": len(df), "max_reproduction_error": err})
        if err > 1e-9:
            raise ValueError(f"{s.path}: the charged net isn't reproduced (max error {err})")
        frames.append(df)
        log(f"  loaded {s.path}: {len(df):,} trades, reproduction error {err:.1e}", flush=True)
    allt = pd.concat(frames, ignore_index=True)
    lab, yr = period_label(allt)
    allt["span"], allt["year"] = lab, yr
    todo = allt[allt["entry_ms"] >= BOOK_START]
    t0 = time.time()
    # one coin at a time, so each coin's tables load once
    tables = Tables(size=2)
    charged = []
    coins = sorted(todo["coin"].unique())
    for k, c in enumerate(coins, 1):
        charged.append(charge(todo[todo["coin"] == c], tables))
        if k % 50 == 0 or k == len(coins):
            log(f"  charged {k}/{len(coins)} coins, {(time.time() - t0) / 60:.1f} min", flush=True)
    early = allt[allt["entry_ms"] < BOOK_START]
    _, e_fees, e_slip, _ = recompute(early["gross"], early["d"], early["c_e_used"], early["c_x_used"],
                                     early["fee_e"], early["fee_x"], early["fund"], early["c_e_used"])
    early = early.assign(measured=False, maker_entry=(early["c_e_used"] == 0) & (early["fee_e"] == MAKER_FEE),
                         cost_used=e_fees + e_slip)
    done = pd.concat(charged + [early], ignore_index=True)
    done["measured"] = done["measured"].astype(bool)
    done["maker_entry"] = done["maker_entry"].astype(bool)
    vol = pd.read_csv(VOLUME_CSV)
    ranks, listing = coin_groups(vol)
    from .movers.data import local_symbol
    locals_ = np.array([local_symbol(c) for c in done["coin"]])
    done["group"] = group_of(locals_, done["entry_ms"].to_numpy(), ranks, listing)
    keep = ["study", "version", "period", "span", "year", "coin", "group", "d", "entry_ms", "exit_ms", "reason",
            "gross", "fund", "net_used", "twin_used", "cost_used", "measured", "maker_entry", "hs_e", "src_e",
            "walk_e", "hs_x", "src_x", "walk_x", "why_e", "why_x", "why", "cost_meas", "net_meas", "twin_meas",
            "c_e_used", "c_x_used", "reprod_err"]
    done[keep].to_csv(OUT / "trades_recharged.csv.gz", index=False)
    per = summarize(done, ["study", "version", "span"])
    per.to_csv(OUT / "per_version.csv", index=False)
    years = summarize(done[done["measured"]], ["study", "version", "year"])
    years.to_csv(OUT / "per_version_year.csv", index=False)
    groups = summarize(done[done["measured"] & (done["study"] != "s1hist")], ["study", "group"])
    groups.to_csv(OUT / "per_study_group.csv", index=False)
    meta = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": qa,
            "spread_model_sha256": hashlib.sha256(spread.model_path().read_bytes()).hexdigest(),
            "trades_total": int(len(done)), "trades_from_2023": int(len(todo)),
            "measured": int(done["measured"].sum()), "seconds": round(time.time() - t0)}
    (OUT / "trades_meta.json").write_text(json.dumps(meta, indent=1))
    return meta


# ---------------------------------------------------------------------------------------------- the cost bar
BAR_Q = (1_000.0, 10_000.0)


def _bar_coin(local: str, ranks: dict, listing: dict, book_root: Path | None = None,
              spread_root: Path | None = None) -> pd.DataFrame | None:
    """Every point of one coin to Oct 2026: year, group, round-trip cost at each Q (fee + half-spread + walk, both
    sides at the same point; NaN where a side isn't measured or Q doesn't fit), the half-spread and its source."""
    tab = CoinTable(local, book_root, spread_root)
    keep = tab.t < LAST_DAY
    t = tab.t[keep]
    if not len(t):
        return None
    i = np.flatnonzero(keep)
    found = np.ones(len(i), bool)
    out = {"year": pd.to_datetime(t, unit="ms").year.to_numpy(np.int16),
           "group": group_of(np.full(len(t), local), t, ranks, listing), "hs": tab.hs[i], "src": tab.src[i]}
    up, down = np.ones(len(i), np.int64), -np.ones(len(i), np.int64)
    for q in BAR_Q:
        qq = np.full(len(i), q)
        wb, ws = tab.walk(i, found, up, qq), tab.walk(i, found, down, qq)
        out[f"rt_{int(q)}"] = 2 * FEE + 2 * tab.hs[i] + wb + ws
        out[f"walk_{int(q)}"] = wb + ws
        out[f"walk1_{int(q)}"] = tab.walk(i, found, up, qq, use_02=False) + tab.walk(i, found, down, qq, use_02=False)
    out["has_02"] = (tab.cnt[i][:, ASK_COLS[0]] >= book.MIN_SNAPSHOTS) & (tab.cnt[i][:, BID_COLS[0]] >= book.MIN_SNAPSHOTS)
    df = pd.DataFrame(out)
    df["coin"] = local
    return df


def _bar_task(a: tuple) -> pd.DataFrame | None:
    return _bar_coin(*a)


def _agg(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(by, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        r = dict(zip(by, key))
        r["points"], r["coins"] = len(g), g["coin"].nunique()
        for q in BAR_Q:
            x = g[f"rt_{int(q)}"].to_numpy(float)
            ok = np.isfinite(x)
            r[f"unmeasured_{int(q)}"] = round(float((~ok).mean()), 4)
            if ok.any():
                r[f"rt_median_{int(q)}"] = round(float(np.median(x[ok])) * 1e4, 2)
                r[f"rt_mean_{int(q)}"] = round(float(np.mean(x[ok])) * 1e4, 2)
                r[f"rt_p90_{int(q)}"] = round(float(np.quantile(x[ok], 0.9)) * 1e4, 2)
                r[f"walk_median_{int(q)}"] = round(float(np.median(g[f"walk_{int(q)}"].to_numpy(float)[ok])) * 1e4, 3)
        ok = np.isfinite(g["rt_1000"].to_numpy(float))
        hs = g["hs"].to_numpy(float)[ok]
        src = g["src"].to_numpy()[ok]
        r["hs_median"] = round(float(np.median(hs)) * 1e4, 2) if ok.any() else np.nan
        r["hs_mean"] = round(float(np.mean(hs)) * 1e4, 2) if ok.any() else np.nan
        for code, name in enumerate(SRC_NAMES):
            r[f"src_{name}"] = round(float((src == code).mean()), 4) if ok.any() else np.nan
        rows.append(r)
    return pd.DataFrame(rows)


def _resolution(df: pd.DataFrame) -> pd.DataFrame:
    """On points with the ±0.2% level on both sides: the round-trip walk read with it and without it (the 1% first
    band of the files before 15 Jan 2026), per group. The ratio says how far the earlier files understate the walk if
    books had the same shape then."""
    rows = []
    sub = df[df["has_02"]]
    for grp, g in sub.groupby("group", sort=True):
        r = {"group": grp, "points": len(g)}
        for q in BAR_Q:
            a, b = g[f"walk_{int(q)}"].to_numpy(float), g[f"walk1_{int(q)}"].to_numpy(float)
            ok = np.isfinite(a) & np.isfinite(b)
            r[f"walk_02_median_{int(q)}"] = round(float(np.median(a[ok])) * 1e4, 3)
            r[f"walk_1pct_median_{int(q)}"] = round(float(np.median(b[ok])) * 1e4, 3)
            r[f"walk_02_mean_{int(q)}"] = round(float(np.mean(a[ok])) * 1e4, 3)
            r[f"walk_1pct_mean_{int(q)}"] = round(float(np.mean(b[ok])) * 1e4, 3)
            r[f"ratio_median_{int(q)}"] = round(float(np.median(a[ok] / np.maximum(b[ok], 1e-12))), 2)
        rows.append(r)
    return pd.DataFrame(rows)


def run_bar(workers: int = 4, log=print) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    vol = pd.read_csv(VOLUME_CSV)
    ranks, listing = coin_groups(vol)
    coins = sorted(p.name for p in book.DERIVED.iterdir() if p.is_dir())
    parts, t0 = [], time.time()
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
        futs = [ex.submit(_bar_task, (c, ranks, listing)) for c in coins]
        for k, f in enumerate(as_completed(futs), 1):
            r = f.result()
            if r is not None:
                for q in BAR_Q:
                    for col in ("rt", "walk", "walk1"):
                        r[f"{col}_{int(q)}"] = r[f"{col}_{int(q)}"].astype(np.float32)
                r["hs"] = r["hs"].astype(np.float32)
                parts.append(r)
            if k % 50 == 0 or k == len(coins):
                log(f"  bar: {k}/{len(coins)} coins, {(time.time() - t0) / 60:.1f} min", flush=True)
    df = pd.concat(parts, ignore_index=True)
    by_gy = _agg(df, ["group", "year"])
    by_g = _agg(df, ["group"])
    by_y = _agg(df, ["year"])
    by_gy.to_csv(OUT / "bar_group_year.csv", index=False)
    by_g.to_csv(OUT / "bar_group.csv", index=False)
    by_y.to_csv(OUT / "bar_year.csv", index=False)
    _resolution(df).to_csv(OUT / "bar_resolution_2026.csv", index=False)
    meta = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "coins": len(parts), "points": int(len(df)),
            "spread_model_sha256": hashlib.sha256(spread.model_path().read_bytes()).hexdigest(),
            "seconds": round(time.time() - t0)}
    (OUT / "bar_meta.json").write_text(json.dumps(meta, indent=1))
    return meta


# ---------------------------------------------------------------------------------------------- train gates
# The windows of the volbot family's train gates (each study's [gate] block). Check 2 is "mean net per trade > 0" in
# each window but the pooled one; check 3 is the pooled mean (net - twin) > 0.
GATE_WINDOWS = {"volbot": {"2024": (2024,), "2022-24": (2022, 2023, 2024)},
                "volbot2": {"2022-23": (2022, 2023), "2024": (2024,), "2022-24": (2022, 2023, 2024)},
                "volbot3": {"2023": (2023,), "2024": (2024,), "2023-24": (2023, 2024)}}


def gate_table(df: pd.DataFrame, per_attempt: dict | None = None) -> pd.DataFrame:
    """Per version and gate window: mean net and mean (net - twin), as charged and with the model, in bp.

    Divided by the attempts where `per_attempt[(study, version, window)]` gives them (volbot2 counts unfilled maker
    attempts as 0), else by the trades. A trade with no measured book cost keeps its charged numbers. 2022 has no
    bookDepth: its trades get the version's mean 2023 change per trade, and the row says so (`estimate_2022`)."""
    per_attempt = per_attempt or {}
    df = df[df["period"] == "train"]
    meas = df["measured"].astype(bool).to_numpy()
    df = df.assign(measured=meas,
                   mixed=np.where(meas, df["net_meas"], df["net_used"]),
                   mixed_tw=np.where(meas, df["net_meas"] - df["twin_meas"], df["net_used"] - df["twin_used"]))
    rows = []
    for study, wins in GATE_WINDOWS.items():
        for v, g in df[df["study"] == study].groupby("version", sort=False):
            m23 = g[(g["year"] == 2023) & g["measured"]]
            d_net = float((m23["net_meas"] - m23["net_used"]).mean()) if len(m23) else 0.0
            d_tw = float(((m23["net_meas"] - m23["twin_meas"]) - (m23["net_used"] - m23["twin_used"])).mean()) \
                if len(m23) else 0.0
            for w, yrs in wins.items():
                h = g[g["year"].isin(yrs)]
                n_early = int((h["year"] < BOOK_START_YEAR).sum())
                per = per_attempt.get((study, v, w), len(h))
                rows.append({
                    "study": study, "version": v, "window": w, "trades": len(h), "divided_by": per,
                    "recharged": int(h["measured"].sum()), "before_2023": n_early,
                    "no_book_cost": int(len(h) - h["measured"].sum() - n_early),
                    "net_charged": round(h["net_used"].sum() / per * 1e4, 2),
                    "net_model": round((h["mixed"].sum() + n_early * d_net) / per * 1e4, 2),
                    "minus_twin_charged": round((h["net_used"] - h["twin_used"]).sum() / per * 1e4, 2),
                    "minus_twin_model": round((h["mixed_tw"].sum() + n_early * d_tw) / per * 1e4, 2),
                    "estimate_2022": n_early > 0})
    return pd.DataFrame(rows)


def run_gates(root: Path = ROOT) -> pd.DataFrame:
    df = pd.read_csv(OUT / "trades_recharged.csv.gz",
                     usecols=["study", "version", "period", "year", "net_used", "net_meas", "twin_used", "twin_meas",
                              "measured"])
    r2 = json.loads((root / "volbot2" / "results_train.json").read_text(encoding="utf-8"))
    per_attempt = {}
    for v, x in r2["versions"].items():
        for w, k in (("2022-23", "y2022_23"), ("2024", "y2024"), ("2022-24", "pooled_2022_24")):
            per_attempt[("volbot2", v, w)] = int(x[k]["attempts"])
    out = gate_table(df, per_attempt)
    out.to_csv(OUT / "gates_train.csv", index=False)
    return out


# ---------------------------------------------------------------------------------------------- scored test bounds
ALLTRADES = ROOT / "out" / "alltrades_2026-11-29.json"


def test_breakevens(rows: list[dict]) -> pd.DataFrame:
    """For every scored test variant in the all-trades file (published numbers; no test trade is read or recharged):
    the measured slippage per trade (bp, round trip) below which its verdict's arithmetic would change.

    - `fail_if_slippage_at_least`: a fail (>= 30 trades, mean net <= 0) stays a fail only while the slippage is at least
      net + charged slippage; at a lower slippage the mean would be positive. Blank where that bound is <= 0 (no
      slippage turns it) or the verdict isn't a fail.
    - `check1_if_slippage_below`: the net interval's low end clears zero only below lo + charged slippage (a constant
      cost shift moves a bootstrap interval by the same amount). Blank where that is <= 0. Check 1 is one of several
      pass checks; the others are in each study's results."""
    out = []
    for r in rows:
        if r.get("period") != "test":
            continue
        net, slip = float(r["net_bp"]), float(r.get("slip_bp") or 0.0)
        lo = (r.get("net_ci") or [None])[0]
        fail_bound = net + slip if r.get("verdict") == "fail" else None
        lo_bound = None if lo is None else float(lo) + slip
        out.append({"study": r["study"], "variant": r["variant"], "coin": r["coin"], "unit": r["unit"],
                    "trades": int(r["trades"]), "verdict": r.get("verdict", ""), "net": round(net, 2),
                    "slippage_charged": round(slip, 2), "net_ci_low": None if lo is None else round(float(lo), 1),
                    "fail_if_slippage_at_least": round(fail_bound, 2) if fail_bound and fail_bound > 0 else None,
                    "check1_if_slippage_below": round(lo_bound, 2) if lo_bound and lo_bound > 0 else None})
    return pd.DataFrame(out)


def run_bounds(path: Path = ALLTRADES) -> pd.DataFrame:
    d = json.loads(path.read_text(encoding="utf-8"))
    out = test_breakevens(d["backtests"])
    out.to_csv(OUT / "test_breakevens.csv", index=False)
    return out


# ---------------------------------------------------------------------------------------------- two test periods
# With the owner's yes
# (3 Dec 2026), these two scored test variants' trades are read and charged with the model. Descriptive: the scored
# verdicts stand; nothing is written to crowd/results_test.json, the movers results or either test log, and no ledger
# try is added. Every other test period stays unread.
CROWD_TEST = ROOT / "crowd" / "results_test.json"
CROWD_VARIANT = "B4_sum7d_72h"
MOVERS_TEST = Source("movers", "REV_K5_24h", "test", "out/movers/trades_test_REV_K5_24h.csv", "movers")
BAR_MS = 300_000                                                       # crowd's 5m grid
KEEP = ("trades", "mean_net_bp", "ci_net_bp", "mean_rule_minus_twin_dir_bp", "ci_rule_minus_twin_dir_bp",
        "mean_rule_minus_twin_time_bp", "ci_rule_minus_twin_time_bp", "mean_cost_bp", "mean_funding_bp",
        "per_year_usdt", "max_drawdown_frac")


def price2(f, s: int, e: int, x: int, c_e: float, c_x: float, fee: float = FEE, path: bool = False) -> dict:
    """`lmap.patterns.engine.price` with a cost per side (c_e at the entry, c_x at the exit) in place of its one slip:
    entry fill o (1 + s c_e), exit fill and marks at close (1 - s c_x), the fee on both, funding at the entry fill.
    Equal to `price` when c_e = c_x = its slip (tested)."""
    from .patterns.engine import funding
    o, cx = f.O[e], f.C[x]
    pe = o * (1 + s * c_e)
    ratio = cx * (1 - s * c_x) / pe
    fund, ks, cum = funding(f, e, x, pe, s)
    out = {"net": s * (ratio - 1) - fee * (1 + ratio) - fund, "gross": s * (cx / o - 1), "fund": fund}
    out["cost"] = out["gross"] - out["net"] - fund
    if path:
        closes = f.C[e:x + 1].copy()
        if not np.isfinite(closes[0]):
            closes[0] = o
        for j in range(1, closes.size):
            if not np.isfinite(closes[j]):
                closes[j] = closes[j - 1]
        r = closes * (1 - s * c_x) / pe
        val = s * (r - 1) - fee * (1 + r)
        f_acc = np.zeros(closes.size)
        for k, v in zip(ks, cum):
            f_acc[k - e:] = v
        val = val - f_acc
        val[-1] = out["net"]
        out["path"] = val
    return out


def equity2(f, trades: list, pb: tuple[int, int], capital: float) -> np.ndarray:
    """`lmap.patterns.engine.equity` for trades (s, e, x, c_e, c_x), each with its own costs."""
    lo, hi = pb
    inc = np.zeros(hi - lo + 1)
    for s, e, x, c_e, c_x in trades:
        v = price2(f, int(s), int(e), int(x), float(c_e), float(c_x), path=True)["path"] * capital
        g = int(e) - lo
        inc[g] += v[0]
        inc[g + 1:g + v.size] += np.diff(v)
    return capital + np.cumsum(inc)


def position_costs(tab: CoinTable, f, s, e, x, q: float) -> dict:
    """The model's cost per side for positions (s, e, x) on a 5m grid, of notional q: the entry at bar e's open, the
    exit at bar x's close sized at the exit's notional. c_e, c_x are NaN where that side's walk isn't measured."""
    s, e, x = (np.atleast_1d(np.asarray(v, np.int64)) for v in (s, e, x))
    a = side_costs(tab, f.t0 + e * BAR_MS, s, np.full(s.size, float(q)))
    b = side_costs(tab, f.t0 + (x + 1) * BAR_MS, -s, q * f.C[x] / f.O[e])
    return {"c_e": a["hs"] + a["walk"], "c_x": b["hs"] + b["walk"], "hs_e": a["hs"], "hs_x": b["hs"],
            "walk_e": a["walk"], "walk_x": b["walk"], "src_e": a["src"], "src_x": b["src"],
            "why_e": a["why"], "why_x": b["why"]}


def _keep(r: dict) -> dict:
    return {k: r.get(k) for k in KEEP}


def _max_diff(a: dict, b: dict) -> float:
    """Largest absolute difference between two summaries' numbers (bp, USDT and the drawdown fraction)."""
    d = []
    for k in KEEP:
        x, y = a.get(k), b.get(k)
        if isinstance(x, dict):
            d += [abs(x[j] - y.get(j, np.nan)) for j in x]
        elif isinstance(x, list):
            d += [abs(i - j) for i, j in zip(x, y)]
        else:
            d.append(abs(x - y))
    return float(np.nanmax(d))


def crowd_test_recharge(f=None, tab: CoinTable | None = None, path: Path = CROWD_TEST, variant: str = CROWD_VARIANT,
                        reps: int | None = None) -> dict:
    """crowd's B4 test trades priced again with crowd's own engine and interval: first at the charged 1 bp a side
    (which must give back the published numbers), then at the model's cost per side. The trade list is the one scored:
    B4's rule doesn't look at costs. Both twins get the model's costs too: the direction twin at each direction's own
    costs, the timing twin at every settlement of the period. A side without a measured walk keeps the charged 1 bp
    and is counted; a sensitivity charges those sides the 2 bp floor. Returns the published, rerun and measured
    summaries, and crowd's pass-bar arithmetic on the measured ones (a reading; the scored verdict stands)."""
    from .crowd import btc as cb
    from .crowd import score as cs
    from .crowd.__main__ import TEST_YEARS
    from .patterns.engine import Costs, Flat
    from .patterns.score import period_bars
    res = json.loads(path.read_text(encoding="utf-8"))
    pub, train = res["test"][variant], res["train"][variant]
    period = tuple(res["periods"]["test"])
    if f is None:
        from .crowd.__main__ import load_symbol
        f = Flat.from_market(load_symbol(res["symbol"], period[1]))
    tab = CoinTable(res["symbol"]) if tab is None else tab
    pb = period_bars(f, period)
    lo, hi = pb
    hold_h = cb.B_VARIANTS[variant][1]
    n = hold_h * cb.BARS_PER_HOUR
    tl = pub["trade_list"]
    s = np.array([int(r[1]) for r in tl], np.int64)
    e = np.array([f.bar_index(int(pd.Timestamp(r[0]).value // 10**6)) + 1 for r in tl], np.int64)
    x = e + n - 1
    c0 = Costs().slip
    fill = lambda c, alt=c0: np.where(np.isfinite(c), c, alt)
    own, opp = position_costs(tab, f, s, e, x, cb.NOTIONAL), position_costs(tab, f, -s, e, x, cb.NOTIONAL)
    ok = np.isfinite(own["c_e"]) & np.isfinite(own["c_x"])

    te = ((f.f_t - f.t0) // BAR_MS).astype(np.int64) + 1             # cb.timing_twin's settlements
    te = te[(te >= lo) & (te + n - 1 <= hi)]
    te = te[np.isfinite(f.O[te]) & np.isfinite(f.C[te + n - 1])]
    tw_cost = {d: position_costs(tab, f, np.full(te.size, d), te, te + n - 1, cb.NOTIONAL) for d in (1, -1)}

    def twin_time(alt: float | None) -> dict:
        """alt None: the charged cost everywhere; else the model, with alt on sides it doesn't measure."""
        out = {}
        for d in (1, -1):
            a = fill(tw_cost[d]["c_e"], alt) if alt is not None else np.full(te.size, c0)
            b = fill(tw_cost[d]["c_x"], alt) if alt is not None else np.full(te.size, c0)
            out[d] = float(np.mean([price2(f, d, int(k), int(k) + n - 1, a[i], b[i])["net"]
                                    for i, k in enumerate(te)])) if te.size else np.nan
        return out

    def frame(a, b, oa, ob, tw) -> pd.DataFrame:
        rows = []
        for i in range(s.size):
            si, ei, xi = int(s[i]), int(e[i]), int(x[i])
            p = price2(f, si, ei, xi, a[i], b[i])
            long_, short_ = ((a[i], b[i]), (oa[i], ob[i])) if si > 0 else ((oa[i], ob[i]), (a[i], b[i]))
            twin_dir = 0.5 * (price2(f, 1, ei, xi, *long_)["net"] + price2(f, -1, ei, xi, *short_)["net"])
            rows.append({"day": (ei - lo) // cb.BARS_PER_DAY, "dir": si, "net": p["net"], "gross": p["gross"],
                         "cost": p["cost"], "fund": p["fund"], "twin_dir": twin_dir, "twin_time": tw[si],
                         "entry_ms": f.t0 + ei * BAR_MS, "hold_h": hold_h})
        return pd.DataFrame(rows, columns=cs.COLUMNS)

    n_days = (hi - lo + 1) // cb.BARS_PER_DAY
    kw = {} if reps is None else {"reps": reps}
    dd, years = res.get("drawdown_limit"), TEST_YEARS
    flat = np.full(s.size, c0)
    out = {}
    # "model": unmeasured sides keep the charged 1 bp; "model_floor" (sensitivity): they pay the 2 bp floor
    alts = {"charged": None, "model": c0, "model_floor": book.HALF_SPREAD_FLOOR}
    for label, alt in alts.items():
        a, b, oa, ob = (flat,) * 4 if alt is None else (fill(own["c_e"], alt), fill(own["c_x"], alt),
                                                         fill(opp["c_e"], alt), fill(opp["c_x"], alt))
        tw = twin_time(alt)
        t = frame(a, b, oa, ob, tw)
        eq = equity2(f, list(zip(s, e, x, a, b)), pb, cb.CAPITAL)
        r = cs.summarize(t, n_days, eq, cb.CAPITAL, cb.NOTIONAL, **kw)
        out[label] = {**_keep(r), "twin_time_bp": {"long": tw[1] * 1e4, "short": tw[-1] * 1e4},
                      "verdict_arithmetic": cs.verdict(r, train, dd, years),
                      "round_trip_cost_per_side_sum_bp": float(np.mean(a + b) * 1e4),
                      "first_entry_utc": r.get("first_entry_utc")}
    tw_ok = {d: np.isfinite(tw_cost[d]["c_e"]) & np.isfinite(tw_cost[d]["c_x"]) for d in (1, -1)}
    walk, hs, src = np.r_[own["walk_e"], own["walk_x"]], np.r_[own["hs_e"], own["hs_x"]], np.r_[own["src_e"],
                                                                                                own["src_x"]]
    ms_ = np.isfinite(walk)
    rt = (own["c_e"] + own["c_x"])[ok]
    return {
        "variant": variant, "symbol": res["symbol"], "period": list(period), "trades": int(s.size),
        "published": {**_keep(pub), "twin_time_bp": pub.get("twin_time_bp"), "verdict": res["verdicts"][variant]},
        # the trade list keeps time, side and the statistic's value, not the net: the check is the whole summary
        "reproduction": {"max_summary_diff": _max_diff(out["charged"], pub),
                         "first_entry_matches": out["charged"]["first_entry_utc"] == pub.get("first_entry_utc"),
                         "verdict_matches": out["charged"]["verdict_arithmetic"]["verdict"]
                         == res["verdicts"][variant]["verdict"]},
        "rerun_charged": out["charged"],
        "model": out["model"],
        "model_unmeasured_at_floor": out["model_floor"],
        "trades_measured_both_sides": int(ok.sum()),
        "unmeasured_why": {"entry": np.bincount(own["why_e"], minlength=4).tolist(),
                           "exit": np.bincount(own["why_x"], minlength=4).tolist()},
        "sides": {"all": int(walk.size), "measured": int(ms_.sum()),
                  "half_spread_source_on_measured": {SRC_NAMES[k]: int(np.sum(src[ms_] == k)) for k in range(3)},
                  "floor_on_unmeasured": int(np.sum(src[~ms_] == 0))},
        "model_on_measured_bp": {"half_spread_mean_per_side": float(np.mean(hs[ms_]) * 1e4) if ms_.any() else None,
                                 "walk_mean_per_side": float(np.mean(walk[ms_]) * 1e4) if ms_.any() else None,
                                 "round_trip_mean": float(np.mean(rt) * 1e4) if rt.size else None,
                                 "round_trip_max": float(np.max(rt) * 1e4) if rt.size else None},
        "timing_twin_settlements": int(te.size),
        "timing_twin_unmeasured": {"long": int((~tw_ok[1]).sum()), "short": int((~tw_ok[-1]).sum())},
        "direction_twin_unmeasured": int((~(np.isfinite(opp["c_e"]) & np.isfinite(opp["c_x"]))).sum()),
    }


def movers_test_recharge(src: Source = MOVERS_TEST, tables: Tables | None = None, root: Path = ROOT,
                         groups: bool = True) -> dict:
    """movers REV_K5_24h's test trades charged with the model exactly as the train and seen files (`charge`): the
    measured trades with the model's costs, the others counted and, in the "mixed" mean, kept at their charged cost.
    The verdict's arithmetic (fail: at least 30 test trades and a mean net <= 0) on the model's numbers; the
    published interval and the other checks are in the movers results."""
    df = charge(load(src, root), tables or Tables(2))
    m = df["measured"].to_numpy()
    args = (df["gross"], df["d"])
    _, _, slip_u, _ = recompute(*args, df["c_e_used"], df["c_x_used"], df["fee_e"], df["fee_x"], df["fund"],
                                df["c_e_used"])
    _, _, slip_m, _ = recompute(*args, df["hs_e"] + df["walk_e"], df["hs_x"] + df["walk_x"], df["fee_e"],
                                df["fee_x"], df["fund"], df["c_e_used"])
    df["slip_used"], df["slip_meas"] = np.asarray(slip_u), np.where(m, slip_m, np.nan)
    df["net_mixed"] = np.where(m, df["net_meas"], df["net_used"])
    df["year"] = pd.to_datetime(df["entry_ms"], unit="ms", utc=True).dt.year
    if groups:
        ranks, listing = coin_groups(pd.read_csv(VOLUME_CSV))
        from .movers.data import local_symbol
        df["group"] = group_of(np.array([local_symbol(c) for c in df["coin"]]), df["entry_ms"].to_numpy(), ranks,
                               listing)

    def block(d: pd.DataFrame) -> dict:
        mm = d["measured"].to_numpy()
        return {"trades": int(len(d)), "measured": int(mm.sum()),
                "net_charged_bp": _bp(d["net_used"]), "net_charged_on_measured_bp": _bp(d["net_used"][mm]),
                "net_model_bp": _bp(d["net_meas"][mm]), "net_mixed_bp": _bp(d["net_mixed"]),
                "slip_charged_bp": _bp(d["slip_used"]), "slip_charged_on_measured_bp": _bp(d["slip_used"][mm]),
                "slip_model_bp": _bp(d["slip_meas"][mm]),
                "usdt_charged": round(float(d["net_used"].sum() * 1000.0), 1),
                "usdt_mixed": round(float(d["net_mixed"].sum() * 1000.0), 1)}

    out = {"variant": src.version, "reproduction_max_error": float(df["reprod_err"].max()), "all": block(df),
           "by_year": {str(y): block(g) for y, g in df.groupby("year")},
           "unmeasured_why": {str(k): int(v) for k, v in df.loc[~df["measured"], "why"].value_counts().items()},
           "half_spread_source_share_on_measured": {
               SRC_NAMES[k]: float(np.mean(np.r_[df.loc[m, "src_e"], df.loc[m, "src_x"]] == k)) for k in range(3)},
           "model_on_measured_bp": {
               "half_spread_per_side": _bp(np.r_[df.loc[m, "hs_e"], df.loc[m, "hs_x"]]),
               "walk_per_side": _bp(np.r_[df.loc[m, "walk_e"], df.loc[m, "walk_x"]])}}
    if groups:
        out["by_group"] = {g: block(df[df["group"] == g]) for g in GROUPS if (df["group"] == g).any()}
    a = out["all"]
    out["verdict_arithmetic"] = {
        "fail_on_measured": bool(a["measured"] >= 30 and not a["net_model_bp"] > 0),
        "fail_on_mixed": bool(a["trades"] >= 30 and not a["net_mixed_bp"] > 0)}
    return out


def run_testtrades() -> dict:
    """Both recharges, written to out/costrecheck/test_recharge.json."""
    out = {"note": "3 Dec 2026; descriptive, the scored verdicts stand",
           "crowd": crowd_test_recharge(), "movers": movers_test_recharge()}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "test_recharge.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    return out


# ---------------------------------------------------------------------------------------------- tables
TABLES_MD = ROOT / "research" / "cost-recheck-2026-12-03-tables.md"


STUDY_ORDER = ("volbot", "volbot2", "volbot3", "movers", "s1hist")
SPANS = ("before 2023 (no bookDepth)", "train 2023-24", "seen 2025-Oct 26")


def _ordered(df: pd.DataFrame, last: str) -> pd.DataFrame:
    """Rows by study, then version in the order the files were read, then `last` (a span or a year)."""
    vers = {v: i for i, v in enumerate(pd.unique(df["version"]))}
    key = df[last].map({s: i for i, s in enumerate(SPANS)}) if last == "span" else df[last].astype(int)
    return (df.assign(_s=df["study"].map({k: i for i, k in enumerate(STUDY_ORDER)}), _v=df["version"].map(vers),
                      _l=key).sort_values(["_s", "_v", "_l"]).drop(columns=["_s", "_v", "_l"]))


def _md(df: pd.DataFrame, cols: dict) -> str:
    """A markdown table of the given columns, renamed; NaN as a blank."""
    d = df[list(cols)].rename(columns=cols)
    head = "| " + " | ".join(d.columns) + " |\n|" + "---|" * len(d.columns) + "\n"
    body = ""
    for _, r in d.iterrows():
        cells = []
        for v in r:
            if isinstance(v, (bool, np.bool_)):
                cells.append("yes" if v else "")
            elif isinstance(v, float):
                cells.append("" if not np.isfinite(v) else (f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"))
            elif isinstance(v, (int, np.integer)):
                cells.append(f"{v:,}")
            else:
                cells.append(str(v))
        body += "| " + " | ".join(cells) + " |\n"
    return head + body


def write_tables(path: Path = TABLES_MD) -> str:
    per = pd.read_csv(OUT / "per_version.csv")
    years = pd.read_csv(OUT / "per_version_year.csv")
    groups = pd.read_csv(OUT / "per_study_group.csv")
    gy = pd.read_csv(OUT / "bar_group_year.csv")
    g = pd.read_csv(OUT / "bar_group.csv")
    res = pd.read_csv(OUT / "bar_resolution_2026.csv")
    tmeta = json.loads((OUT / "trades_meta.json").read_text())
    bmeta = json.loads((OUT / "bar_meta.json").read_text())
    by = pd.read_csv(OUT / "bar_year.csv")
    gates = pd.read_csv(OUT / "gates_train.csv") if (OUT / "gates_train.csv").exists() else None
    bounds = pd.read_csv(OUT / "test_breakevens.csv") if (OUT / "test_breakevens.csv").exists() else None
    for d in (per, groups):
        for k in ("src_measured", "src_fitted", "src_floor"):
            d[k] = (d[k] * 100).round(1)
    for d in (gy, g, by):
        for k in ("unmeasured_1000", "src_floor", "src_fitted", "src_measured"):
            d[k] = (d[k] * 100).round(1)
    for d in (gy, g, by):
        d["slip_median_1000"] = (d["rt_median_1000"] - 2 * FEE * 1e4).round(2)
        d["slip_median_10000"] = (d["rt_median_10000"] - 2 * FEE * 1e4).round(2)
    for d in (years, gy, by):
        d["year"] = d["year"].astype(str)
    grp = {k: i for i, k in enumerate(GROUPS)}
    gy = gy.sort_values(["group", "year"], key=lambda s: s.map(grp) if s.name == "group" else s)
    g = g.sort_values("group", key=lambda s: s.map(grp))
    res = res.sort_values("group", key=lambda s: s.map(grp))
    per, years = _ordered(per, "span"), _ordered(years, "year")
    groups = groups.assign(_s=groups["study"].map({k: i for i, k in enumerate(STUDY_ORDER)}),
                           _g=groups["group"].map(grp)).sort_values(["_s", "_g"])
    early = per[per["span"] == SPANS[0]]
    per = per[per["span"] != SPANS[0]]
    main_cols = {"study": "Study", "version": "Version", "span": "Period", "trades": "Trades",
                 "measured": "Recharged", "no_point": "No book point", "faulty_side": "Frozen or stuck side",
                 "no_fit": "No level fits", "cost_used": "Cost charged", "cost_meas": "Cost measured",
                 "net_used": "Net charged", "net_meas": "Net measured", "net_minus_twin_used": "Net − twin charged",
                 "net_minus_twin_meas": "Net − twin measured"}
    gate_part, bound_part = [], []
    if gates is not None:
        gates = gates.assign(_s=gates["study"].map({k: i for i, k in enumerate(STUDY_ORDER)}))
        gate_part = [
            "\n## 2. The volbot family's train gates, charged and with the model\n",
            "Check 2 of each gate is \"mean net per trade > 0\" in each window but the pooled one, check 3 the pooled "
            "mean (net − twin) > 0. Means over all the window's trades (volbot2: over its attempts, as its gate "
            "counts them); a trade with no measured book cost keeps its charged numbers. 2022 has no bookDepth, so "
            "a window with 2022 in it adds the version's mean 2023 change per trade to its 2022 trades (marked "
            "\"2022 estimated\").\n",
            _md(gates.sort_values("_s", kind="stable"),
                {"study": "Study", "version": "Version", "window": "Window", "trades": "Trades",
                 "divided_by": "Divided by", "recharged": "Recharged", "before_2023": "Before 2023",
                 "no_book_cost": "No book cost", "net_charged": "Net charged", "net_model": "Net, model",
                 "minus_twin_charged": "Net − twin charged", "minus_twin_model": "Net − twin, model",
                 "estimate_2022": "2022 estimated"})]
    if bounds is not None:
        hit = bounds[bounds["fail_if_slippage_at_least"].notna() | bounds["check1_if_slippage_below"].notna()]
        bound_part = [
            "\n## 3. Scored test variants: where the slippage line could move the arithmetic\n",
            f"From the published test numbers in out/alltrades_2026-11-29.json ({len(bounds)} variants); no test "
            "trade was read or recharged. \"Stays a fail while slippage ≥\": below this slippage per trade the test "
            "mean would be above zero. \"Check 1 holds if slippage <\": below this the net interval's low end would "
            f"clear zero. The other {len(bounds) - len(hit)} variants have neither bound above zero: not even zero "
            "slippage would move them.\n",
            _md(hit, {"study": "Study", "variant": "Variant", "coin": "Coin", "trades": "Trades",
                      "verdict": "Verdict as scored", "net": "Net", "slippage_charged": "Slippage charged",
                      "net_ci_low": "Net interval, low end",
                      "fail_if_slippage_at_least": "Stays a fail while slippage ≥",
                      "check1_if_slippage_below": "Check 1 holds if slippage <"})]
    parts = [
        "# Measured-cost recheck: tables (3 Dec 2026)\n",
        "Written by `.venv\\Scripts\\python.exe -I -X utf8 -m lmap.costrecheck tables` from out/costrecheck/ "
        "(code `src/lmap/costrecheck.py`). The summary and the reading are in "
        "[cost-recheck-2026-12-03.md](cost-recheck-2026-12-03.md). Descriptive only: no verdict changes. Paper "
        "money on public Binance data; not advice. Derived numbers: CC BY-NC-SA 4.0, credit Binance Vision.\n",
        f"Recharge run {tmeta['utc']}: {tmeta['trades_total']:,} saved trades read, {tmeta['trades_from_2023']:,} "
        f"from 2023 on, {tmeta['measured']:,} recharged. Cost bar run {bmeta['utc']}: {bmeta['points']:,} "
        f"half-hour points of {bmeta['coins']} coins. Spread model SHA-256 {tmeta['spread_model_sha256'][:12]}… "
        f"(both runs: {'same' if tmeta['spread_model_sha256'] == bmeta['spread_model_sha256'] else 'DIFFERENT'}).\n",
        "Units: bp of the trade's notional per trade (round trip). Costs are fee + slippage; \"charged\" is what the "
        "study charged, \"measured\" is the cost model (fee + half-spread + book walk) on the same trades. In "
        "sections 1, 4 and 5 the cost, net and net − twin columns are on the recharged trades only; trades with no "
        "measured book cost are counted by cause and left out of both columns. Trade counts are rows of the saved "
        "files: volbot D_hold and volbot2 D_hold_taker are the same trades, saved twice.\n",
        "## 1. Every saved trade file, per period\n",
        _md(per, main_cols),
        "\nNot recharged: the same files' trades before 2023 (bookDepth starts on 1 Jan 2023). As charged, all "
        "trades:\n",
        _md(early, {"study": "Study", "version": "Version", "trades": "Trades", "cost_used_all": "Cost charged",
                    "net_used_all": "Net charged"}),
        "\nPer side, on the recharged trades: the slippage charged against the model's half-spread and walk, and "
        "where the half-spread came from (taker sides; % of sides).\n",
        _md(per, {"study": "Study", "version": "Version", "span": "Period", "slip_used_side": "Slippage charged a side",
                  "hs_side": "Half-spread a side", "walk_side": "Walk a side", "src_measured": "Spread measured %",
                  "src_fitted": "fitted %", "src_floor": "floor (2 bp) %"}),
        *gate_part,
        *bound_part,
        "\n## 4. By year (recharged trades only)\n",
        _md(years, {"study": "Study", "version": "Version", "year": "Year", "measured": "Trades",
                    "cost_used": "Cost charged", "cost_meas": "Cost measured", "net_used": "Net charged",
                    "net_meas": "Net measured", "net_minus_twin_used": "Net − twin charged",
                    "net_minus_twin_meas": "Net − twin measured"}),
        "\n## 5. By coin group, every version of a study pooled (variant-trades)\n",
        _md(groups, {"study": "Study", "group": "Group", "measured": "Variant-trades", "cost_used": "Cost charged",
                     "cost_meas": "Cost measured", "slip_used_side": "Slippage charged a side",
                     "hs_side": "Half-spread a side", "walk_side": "Walk a side", "src_floor": "Spread floor %"}),
        "\n## 6. The cost bar: round trip at one moment, by coin group\n",
        "Every half-hour point from 1 Jan 2023 to 31 Oct 2026 where both sides are measured: 2 × 5 bp fee + 2 × "
        "half-spread + the walk of a buy and a sell of Q USDT. Groups by the previous month's volume rank; new "
        "listings are coins in their first 90 days. \"Slippage\" is the median round trip less the 10 bp fee. "
        "\"No book cost\" is the share of points where a side isn't measured.\n",
        _md(g, {"group": "Group", "points": "Points", "coins": "Coins", "rt_median_1000": "Median, 1k",
                "rt_mean_1000": "Mean, 1k", "rt_p90_1000": "90th pct, 1k", "slip_median_1000": "Slippage, 1k",
                "rt_median_10000": "Median, 10k", "rt_mean_10000": "Mean, 10k", "rt_p90_10000": "90th pct, 10k",
                "slip_median_10000": "Slippage, 10k", "hs_median": "Half-spread median",
                "unmeasured_1000": "No book cost %", "src_floor": "Spread floor %"}),
        "\n### By group and year\n",
        _md(gy, {"group": "Group", "year": "Year", "coins": "Coins", "rt_median_1000": "Median, 1k",
                 "rt_mean_1000": "Mean, 1k", "rt_p90_1000": "90th pct, 1k", "rt_median_10000": "Median, 10k",
                 "rt_mean_10000": "Mean, 10k", "rt_p90_10000": "90th pct, 10k", "hs_median": "Half-spread median",
                 "walk_median_1000": "Round-trip walk median, 1k", "walk_median_10000": "Round-trip walk median, 10k",
                 "unmeasured_1000": "No book cost %", "src_measured": "Spread measured %"}),
        "\n### By year, every coin\n",
        _md(by, {"year": "Year", "coins": "Coins", "points": "Points", "rt_median_1000": "Median, 1k",
                 "rt_mean_1000": "Mean, 1k", "rt_median_10000": "Median, 10k", "rt_mean_10000": "Mean, 10k",
                 "unmeasured_1000": "No book cost %", "src_measured": "Spread measured %",
                 "src_fitted": "fitted %", "src_floor": "floor %"}),
        "\n## 7. Side check: the ±0.2% level (in the files from 15 Jan 2026)\n",
        "On 2026 points with ±0.2% on both sides: the round-trip walk read with it (the model) and without it (the "
        "1% first band every earlier file has), bp; the ratio is the median of the per-point ratios.\n",
        _md(res, {"group": "Group", "points": "Points", "walk_02_median_1000": "With ±0.2%, median 1k",
                  "walk_1pct_median_1000": "1% band only, median 1k", "ratio_median_1000": "Median ratio, 1k",
                  "walk_02_median_10000": "With ±0.2%, median 10k", "walk_1pct_median_10000": "1% band only, median 10k",
                  "ratio_median_10000": "Median ratio, 10k"}),
    ]
    text = "\n".join(parts)
    path.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="lmap.costrecheck")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("volume", help="monthly quote volume and first bar per coin from the movers 1h klines")
    v.add_argument("--workers", type=int, default=4)
    sub.add_parser("trades", help="recharge every saved train and seen trade file")
    b = sub.add_parser("bar", help="the cost bar by coin group and year")
    b.add_argument("--workers", type=int, default=4)
    sub.add_parser("gates", help="the volbot family's train gates, charged and with the model (after trades)")
    sub.add_parser("bounds", help="scored test variants: the slippage at which the verdict's arithmetic changes")
    sub.add_parser("tables", help="write research/cost-recheck-2026-12-03-tables.md from out/costrecheck/")
    sub.add_parser("testtrades", help="crowd B4 (BTC) and movers REV_K5_24h test trades with the model (owner's yes)")
    ap.add_argument("--log", help="append output to this file (for a run started without a console)")
    a = ap.parse_args(argv)
    if a.log:
        sys.stdout = sys.stderr = open(a.log, "a", buffering=1, encoding="utf-8")
        print(f"started {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} pid {os.getpid()}: {a.cmd}")
    from .movers.__main__ import below_normal
    below_normal()
    if a.cmd == "volume":
        df = monthly_volume(a.workers)
        print(json.dumps({"rows": len(df), "coins": int(df["coin"].nunique()), "bad": int(df["bad"].sum())}))
    elif a.cmd == "trades":
        print(json.dumps(run_trades(), indent=1))
    elif a.cmd == "bar":
        print(json.dumps(run_bar(a.workers), indent=1))
    elif a.cmd == "gates":
        print(run_gates().to_string(index=False))
    elif a.cmd == "bounds":
        b = run_bounds()
        print(b[b["fail_if_slippage_at_least"].notna() | b["check1_if_slippage_below"].notna()].to_string(index=False))
    elif a.cmd == "tables":
        write_tables()
        print(f"wrote {TABLES_MD}")
    elif a.cmd == "testtrades":
        print(json.dumps(run_testtrades(), indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1:])
