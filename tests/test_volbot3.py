"""volbot3 on synthetic data only (no network, no real data): the zip readers, the run-date guard and the cache; the
metrics, premium and book lags (a value stamped at T or later changes no input, signal or trade); the exact
T - 5 min stamp; the half-hour window and the 48 half-hour usual level, which never overlaps the window at T; the
thin rule on the trade side; no-book and thin skips counted apart; the coverage rule, the same rows for all four
versions; volbot's walk and walk-forward reproduced; a planted signal is found and pure noise doesn't pay."""
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from lmap.movers.data import DAY_MS, HOUR_MS
from lmap.volbot import book as VB
from lmap.volbot import features as Fe
from lmap.volbot import model as M
from lmap.volbot.data import assemble
from lmap.volbot3 import book as Bk
from lmap.volbot3 import cache as Ca
from lmap.volbot3 import files as Fi
from lmap.volbot3 import inputs as In
from lmap.volbot3 import model as V3M
from lmap.volbot3 import run as R
from lmap.volbot3 import score as Sc
from lmap.volbot3.inputs import Source

T0 = 1_600_000_000_000 // DAY_MS * DAY_MS          # a UTC midnight (2020-09-13)
MIN, HALF = 60_000, 1_800_000
LEVELS = [-5.0, -4.0, -3.0, -2.0, -1.0, -0.2, 0.2, 1.0, 2.0, 3.0, 4.0, 5.0]
FAST = {**M.FIXED, "min_leaf": 200}
CFG = {"max_depth": 2, "n_trees": 60}


def day_str(ms_: int) -> str:
    return str(np.datetime64(int(ms_), "ms"))[:10]


# ---------------------------------------------------------------------------------------------- synthetic data
def synth(n_days=60, n_coins=12, seed=1, e=None, beta=0.0):
    """Random walks (hourly vol 0.5-2.5%), 5M USDT an hour, funding 1 bp every 8 h. With e (symbol -> (n,) OI log
    changes known at each decision hour) and beta, bars h .. h + 3 drift by beta x e[h]: a planted metrics signal."""
    rng = np.random.default_rng(seed)
    n = n_days * 24
    names = sorted([f"C{i:02d}USDT" for i in range(n_coins - 2)] + ["BTCUSDT", "ETHUSDT"])
    loaded = {}
    for k, sym in enumerate(names):
        vol = 0.005 + 0.02 * k / n_coins
        drift = np.zeros(n)
        if e is not None and beta:
            for lag in range(4):
                drift[lag:] += beta * e[sym][:n - lag]
        r = rng.normal(0, vol, n) + drift
        c = 100 * np.exp(np.cumsum(r))
        o = np.concatenate([[100.0], c[:-1]])
        qv = 5e6 * rng.uniform(0.5, 1.5, n)
        cols = {"open": o, "high": np.maximum(o, c) * (1 + vol / 4), "low": np.minimum(o, c) * (1 - vol / 4),
                "close": c, "quote_volume": qv, "taker_buy_quote_volume": qv * rng.uniform(0.3, 0.7, n)}
        ft = T0 + np.arange(8, n, 8, dtype=np.int64) * HOUR_MS
        loaded[sym] = ((np.arange(n), cols), (ft, np.full(ft.size, 1e-4)), {})
    return assemble(loaded, T0, n, ["synthetic", "synthetic"])


def oi_changes(d, seed=7, sd=0.02):
    rng = np.random.default_rng(seed)
    return {s: rng.normal(0, sd, d.p.n) for s in d.p.symbols}


def metrics55(d, e, seed=2):
    """The cache's metrics arrays: minute-55 snapshots, OIV(h) / OIV(h - 1) = exp(e[h]) for the value at hour h."""
    rng = np.random.default_rng(seed)
    n = d.p.n
    t = T0 + np.arange(n, dtype=np.int64) * HOUR_MS - 5 * MIN
    return {s: {"t": t, "oiv": 2e7 * np.exp(np.cumsum(e[s])), "tt": np.exp(rng.normal(0, 0.2, n)),
                "al": np.exp(rng.normal(0, 0.2, n))} for s in d.p.symbols}


def premium(d, seed=3):
    rng = np.random.default_rng(seed)
    n = d.p.n
    return {s: {"t": T0 + np.arange(n, dtype=np.int64) * HOUR_MS, "close": rng.normal(0, 3e-4, n)} for s in d.p.symbols}


def book_bins(d, seed=4, thin_p=0.05, skip=()):
    """The cache's book arrays: every half-hour point with 58 snapshots, medians with random thin spells."""
    rng = np.random.default_rng(seed)
    K = 2 * d.p.n
    out = {}
    for j, s in enumerate(d.p.symbols):
        if s in skip:
            continue
        med = 2e5 * (1 + j) * np.exp(rng.normal(0, 0.2, (K, 4)))
        med[rng.random(K) < thin_p] *= 0.3
        out[s] = {"t": T0 + np.arange(K, dtype=np.int64) * HALF, "med": med, "cnt": np.full((K, 4), 58),
                  "cnt_kept": np.full((K, 4), 58), "stuck": np.zeros((K, 2), np.int32)}
    return out


def all_files(d, drop=None):
    """Every coin has every file; drop: [(dataset, symbol, date)] to remove."""
    days = pd.date_range(pd.Timestamp(T0 - DAY_MS, unit="ms"), pd.Timestamp(T0 + d.p.n * HOUR_MS, unit="ms"),
                         freq="D").strftime("%Y-%m-%d").tolist()
    months = sorted({x[:7] for x in days})
    f = {"metrics": {s: list(days) for s in d.p.symbols}, "book": {s: list(days) for s in d.p.symbols},
         "premium": {s: list(months) for s in d.p.symbols}}
    for ds, s, dt in drop or []:
        f[ds][s] = [x for x in f[ds][s] if x != dt]
    return f


def raw_metrics(d, seed=5, syms=None):
    """Every 5-minute snapshot, as a metrics file would hold them (t, oiv, tt, al)."""
    rng = np.random.default_rng(seed)
    n5 = d.p.n * 12 + 12
    t = T0 - HOUR_MS + np.arange(n5, dtype=np.int64) * 300_000
    return {s: pd.DataFrame({"t": t, "oiv": 2e7 * np.exp(np.cumsum(rng.normal(0, 0.003, n5))),
                             "tt": np.exp(rng.normal(0, 0.2, n5)), "al": np.exp(rng.normal(0, 0.2, n5))})
            for s in (syms or d.p.symbols)}


def raw_premium(d, seed=6, syms=None):
    rng = np.random.default_rng(seed)
    return {s: pd.DataFrame({"t": T0 + np.arange(d.p.n, dtype=np.int64) * HOUR_MS, "close": rng.normal(0, 3e-4, d.p.n)})
            for s in (syms or d.p.symbols)}


def book_day(day0: int, seed: int, offset_s: int = 7, spacing_s: int = 30) -> pd.DataFrame:
    """One day of cumulative snapshots: notional = base x |level| x (snapshot factor), each side its own factor."""
    rng = np.random.default_rng(seed)
    ts = day0 + (offset_s + spacing_s * np.arange(86_400 // spacing_s)) * 1000
    lv = np.array(LEVELS)
    fa = np.exp(rng.normal(0, 0.3, ts.size))
    fb = np.exp(rng.normal(0, 0.3, ts.size))
    t = np.repeat(ts, lv.size)
    pct = np.tile(lv, ts.size)
    f = np.where(pct > 0, np.repeat(fa, lv.size), np.repeat(fb, lv.size))
    notional = 1e5 * np.abs(pct) * f
    return pd.DataFrame({"t": t.astype(np.int64), "pct": pct, "depth": notional / 100, "notional": notional})


def fake_rows(T, j, n_symbols):
    m = len(T)
    return Fe.Rows(np.asarray(T, np.int64), np.asarray(j, np.int64), np.zeros((m, 21)), np.zeros(m), np.zeros(m),
                   np.full(m, 0.01), np.ones(m), np.full(m, 0.05), np.full(m, 1e8), np.zeros(m, bool),
                   np.zeros(m, bool), n_symbols)


# ---------------------------------------------------------------------------------------------- files and cache
METRICS_HEAD = ",".join(Fi.METRICS_ORDER)


def _zip(path, text: str, ok: bool = True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(path.name[:-4] + ".csv", text)
    if ok:
        path.with_suffix(".zip.ok").write_text("0" * 64)


def _metrics_csv(day: str, sym: str, header=True, scale=1.0) -> str:
    t = pd.date_range(day, periods=288, freq="5min")
    rows = [f"{x:%Y-%m-%d %H:%M:%S},{sym},1,{1e6 * scale * (1 + i / 1000):.4f},1.1,{1.2 + i / 1e4:.6f},1.3,1.0"
            for i, x in enumerate(t)]
    return "\n".join(([METRICS_HEAD] if header else []) + rows) + "\n"


def _book_csv(day: str, seed: int) -> str:
    df = book_day(int(pd.Timestamp(day, tz="UTC").value // 10**6), seed, spacing_s=300)
    ts = pd.to_datetime(df["t"], unit="ms").dt.strftime("%Y-%m-%d %H:%M:%S")
    return "timestamp,percentage,depth,notional\n" + "\n".join(
        f"{a},{b:g},{c:.4f},{e:.4f}" for a, b, c, e in zip(ts, df["pct"], df["depth"], df["notional"])) + "\n"


def _premium_csv(month: str) -> str:
    t = pd.date_range(month + "-01", periods=24 * 3, freq="h", tz="UTC")
    return "\n".join(f"{int(x.value // 10**6)},0,0,0,{0.0001 * (i % 5):.6f},0,0,0,0,0,0,0" for i, x in enumerate(t)) + "\n"


@pytest.fixture
def raw(tmp_path):
    r = tmp_path / "raw"
    for day in ("2020-09-13", "2020-09-14"):
        _zip(r / "dp_metrics" / f"AAAUSDT-metrics-{day}.zip", _metrics_csv(day, "AAAUSDT"))
        _zip(r / "dp_metrics" / f"BBBUSDT-metrics-{day}.zip", _metrics_csv(day, "BBBUSDT", header=False))
        _zip(r / "dp_bookDepth" / f"AAAUSDT-bookDepth-{day}.zip", _book_csv(day, 1))
    _zip(r / "dp_metrics" / "AAAUSDT-metrics-2020-09-15.zip", "not,a,metrics\nfile\n")       # after the last day
    _zip(r / "dp_metrics" / "CCCUSDT-metrics-2020-09-13.zip", _metrics_csv("2020-09-13", "CCCUSDT"), ok=False)
    _zip(r / "dp_metrics" / "DDDUSDT-metrics-2020-09-13.zip", "create_time,oops\n2020-09-13 00:00:00,1\n")
    _zip(r / "dp_premium_1h" / "AAAUSDT-1h-2020-09.zip", _premium_csv("2020-09"))
    _zip(r / "dp_premium_1h" / "AAAUSDT-1h-2020-10.zip", "garbage")                         # after the last day
    return r


def test_listing_names_only_verified_and_dated(raw):
    lm = Fi.listing("metrics", "2020-09-14", raw)
    assert sorted(lm) == ["AAAUSDT", "BBBUSDT", "DDDUSDT"]                  # CCC has no .zip.ok marker
    assert [f[0] for f in lm["AAAUSDT"]] == ["2020-09-13", "2020-09-14"]   # the 15th is after the last day
    assert [f[0] for f in Fi.listing("premium", "2020-09-30", raw)["AAAUSDT"]] == ["2020-09"]
    with pytest.raises(Fi.LookaheadError):
        Fi.read_metrics(raw / "dp_metrics" / "AAAUSDT-metrics-2020-09-15.zip", "2020-09-14")
    with pytest.raises(Fi.LookaheadError):
        Fi.read_premium(raw / "dp_premium_1h" / "AAAUSDT-1h-2020-10.zip", "2020-09-30")


def test_readers_in_memory_with_and_without_header(raw):
    a, qa = Fi.read_metrics(raw / "dp_metrics" / "AAAUSDT-metrics-2020-09-13.zip", "2020-09-14")
    b, qb = Fi.read_metrics(raw / "dp_metrics" / "BBBUSDT-metrics-2020-09-13.zip", "2020-09-14")
    assert qa["header"] and not qb["header"] and len(a) == len(b) == 288
    np.testing.assert_array_equal(a["t"], b["t"])
    assert a["t"].iloc[0] == T0 and a["oiv"].iloc[0] == pytest.approx(1e6) and a["tt"].iloc[1] == pytest.approx(1.2001)
    with pytest.raises(ValueError):                                       # a header without the needed columns
        Fi.read_metrics(raw / "dp_metrics" / "DDDUSDT-metrics-2020-09-13.zip", "2020-09-14")
    p, _ = Fi.read_premium(raw / "dp_premium_1h" / "AAAUSDT-1h-2020-09.zip", "2020-09-30")
    assert len(p) == 72 and p["t"].iloc[0] == T0 - 12 * DAY_MS
    bk, qk = Fi.read_book(raw / "dp_bookDepth" / "AAAUSDT-bookDepth-2020-09-13.zip", "2020-09-14")
    assert qk["header"] and set(np.unique(bk["pct"])) == set(LEVELS) and qk["unparsed"] == 0
    assert not any(raw.rglob("*.csv"))                                    # nothing was extracted


@pytest.mark.parametrize("workers", [1, 2])
def test_cache_build_fresh_stale_and_bad_files(raw, tmp_path, workers):
    cr = tmp_path / f"cache{workers}"
    s = Ca.ensure("metrics", "2020-09-14", workers=workers, raw_root=raw, cache_root=cr, log=lambda *_: None)
    assert s["built"] == 3 and s["files_read"] == 4                      # AAA, BBB and DDD (unreadable) months
    assert len(s["bad_files"]) == 1 and s["bad_files"][0].startswith("DDDUSDT")
    lst = Fi.listing("metrics", "2020-09-14", raw)
    a = Ca.load_coin("metrics", "AAAUSDT", lst["AAAUSDT"], cache_root=cr)
    assert a["t"].size == 48 and (a["t"] % HOUR_MS == HOUR_MS - 5 * MIN).all()   # minute-55 snapshots only
    again = Ca.ensure("metrics", "2020-09-14", workers=1, raw_root=raw, cache_root=cr, log=lambda *_: None)
    assert again["built"] == 0 and again["fresh"] == 3
    _zip(raw / "dp_metrics" / "AAAUSDT-metrics-2020-09-12.zip", _metrics_csv("2020-09-12", "AAAUSDT"))
    with pytest.raises(RuntimeError):                                     # a new source file makes the month stale
        Ca.load_coin("metrics", "AAAUSDT", Fi.listing("metrics", "2020-09-14", raw)["AAAUSDT"], cache_root=cr)
    b = Ca.ensure("book", "2020-09-14", workers=1, mode="cumulative", levels=LEVELS, raw_root=raw, cache_root=cr,
                  log=lambda *_: None)
    assert b["built"] == 1
    bk = Ca.load_coin("book", "AAAUSDT", Fi.listing("book", "2020-09-14", raw)["AAAUSDT"], "cumulative", LEVELS, cr)
    assert bk["med"].shape[1] == 4 and (bk["t"] % HALF == 0).all()
    with pytest.raises(RuntimeError):                                     # the cache records the mode it was built in
        Ca.load_coin("book", "AAAUSDT", Fi.listing("book", "2020-09-14", raw)["AAAUSDT"], "per_band", LEVELS, cr)
    with pytest.raises(ValueError):
        Ca.ensure("book", "2020-09-14", workers=1, mode=None, raw_root=raw, cache_root=cr)


def test_source_from_cache_reads_only_up_to_the_last_day(raw, tmp_path):
    cr = tmp_path / "c"
    for ds in ("metrics", "premium"):
        Ca.ensure(ds, "2020-09-30", workers=1, raw_root=raw, cache_root=cr, log=lambda *_: None)
    src = Source.from_cache(["AAAUSDT"], "2020-09-14", None, None, datasets=("metrics", "premium"), raw_root=raw,
                            cache_root=cr)
    with pytest.raises(RuntimeError):            # that month's cache was built with the 15th: refused for this run
        src.get("metrics", "AAAUSDT")
    Ca.ensure("metrics", "2020-09-14", workers=1, raw_root=raw, cache_root=cr, log=lambda *_: None)
    assert src.files["metrics"]["AAAUSDT"] == ["2020-09-13", "2020-09-14"]   # the corrupt 15th isn't even listed
    assert src.files["premium"]["AAAUSDT"] == ["2020-09"]                    # October is after the last day
    end = pd.Timestamp("2020-09-15", tz="UTC").value // 10**6
    assert src.get("metrics", "AAAUSDT")["t"].max() < end
    p = src.get("premium", "AAAUSDT")
    assert p["t"].size == 72 and p["t"].max() < end                          # the month's bars up to the last day


# ---------------------------------------------------------------------------------------------- metrics and premium
def _src_raw(d, rm, rp, files=None):
    mem = {"metrics": {s: Ca.reduce_metrics([f])[0] for s, f in rm.items()},
           "premium": {s: Ca.reduce_premium([f])[0] for s, f in rp.items()}}
    return Source(files or all_files(d), mem)


def test_metrics_and_premium_inputs_match_their_definitions():
    d = synth(n_days=40)
    rows = Fe.build(d)
    rm, rp = raw_metrics(d), raw_premium(d)
    X = In.metrics_inputs(rows, _src_raw(d, rm, rp), d.p.t0, d.p.n, d.p.symbols)
    F = {f: i for i, f in enumerate(In.INPUTS)}
    rng = np.random.default_rng(0)
    for i in rng.choice(rows.T.size, 30, replace=False):
        T, s = int(rows.T[i]), d.p.symbols[rows.j[i]]
        t = T0 + T * HOUR_MS
        m = rm[s].set_index("t")
        b = rm["BTCUSDT"].set_index("t")
        P = rp[s].set_index("t")["close"] * 1e4
        assert X[i, F["oi_1h"]] == pytest.approx(np.log(m.loc[t - 5 * MIN, "oiv"] / m.loc[t - 65 * MIN, "oiv"]))
        assert X[i, F["oi_24h"]] == pytest.approx(np.log(m.loc[t - 5 * MIN, "oiv"] / m.loc[t - DAY_MS - 5 * MIN, "oiv"]))
        assert X[i, F["oi_lev"]] == pytest.approx(np.log(m.loc[t - 5 * MIN, "oiv"] / rows.v7[i]))
        assert X[i, F["tt_ls"]] == pytest.approx(np.log(m.loc[t - 5 * MIN, "tt"]))
        assert X[i, F["tt_ls_24h"]] == pytest.approx(np.log(m.loc[t - 5 * MIN, "tt"] / m.loc[t - DAY_MS - 5 * MIN, "tt"]))
        assert X[i, F["al_ls"]] == pytest.approx(np.log(m.loc[t - 5 * MIN, "al"]))
        assert X[i, F["btc_oi_24h"]] == pytest.approx(np.log(b.loc[t - 5 * MIN, "oiv"] / b.loc[t - DAY_MS - 5 * MIN, "oiv"]))
        assert X[i, F["prem_1"]] == pytest.approx(P.loc[t - HOUR_MS])
        assert X[i, F["prem_8"]] == pytest.approx(P.loc[t - 8 * HOUR_MS:t - HOUR_MS].mean())
        assert X[i, F["btc_prem_1"]] == pytest.approx(rp["BTCUSDT"].set_index("t")["close"].loc[t - HOUR_MS] * 1e4)


def test_metrics_premium_stamped_at_T_or_later_change_no_input():
    d = synth(n_days=40)
    rows = Fe.build(d)
    rm, rp = raw_metrics(d), raw_premium(d)
    Ts = 850
    ts = T0 + Ts * HOUR_MS
    rm2 ={s: f.assign(oiv=np.where(f["t"] >= ts, f["oiv"] * 7, f["oiv"]), tt=np.where(f["t"] >= ts, 9.0, f["tt"]),
                       al=np.where(f["t"] >= ts, -1.0, f["al"])) for s, f in rm.items()}
    rp2 = {s: f.assign(close=np.where(f["t"] >= ts, f["close"] + 0.01, f["close"])) for s, f in rp.items()}
    a = In.metrics_inputs(rows, _src_raw(d, rm, rp), d.p.t0, d.p.n, d.p.symbols)
    b = In.metrics_inputs(rows, _src_raw(d, rm2, rp2), d.p.t0, d.p.n, d.p.symbols)
    before = rows.T <= Ts
    assert before.sum() > 1000
    np.testing.assert_array_equal(a[before], b[before])
    nxt = rows.T == Ts + 1
    assert not np.allclose(a[nxt], b[nxt], equal_nan=True)            # the hour after reads the changed values
    # the stamp read for T is exactly T - 5 min: changing only that snapshot changes the row at T
    rm3 = {s: f.assign(oiv=np.where(f["t"] == ts - 5 * MIN, f["oiv"] * 2, f["oiv"])) for s, f in rm.items()}
    c = In.metrics_inputs(rows, _src_raw(d, rm3, rp), d.p.t0, d.p.n, d.p.symbols)
    at = rows.T == Ts
    F = In.INPUTS.index("oi_1h")
    np.testing.assert_allclose(c[at, F] - a[at, F], np.log(2))
    np.testing.assert_array_equal(c[rows.T < Ts], a[rows.T < Ts])


def test_missing_snapshot_and_nonpositive_ratio_are_nan_and_prem8_needs_6_of_8():
    d = synth(n_days=40)
    rows = Fe.build(d)
    Ts = 900
    ts = T0 + Ts * HOUR_MS
    rm, rp = raw_metrics(d), raw_premium(d)
    rm["C00USDT"] = rm["C00USDT"][rm["C00USDT"]["t"] != ts - 5 * MIN]                  # the T - 5 min snapshot gone
    rm["C01USDT"] = rm["C01USDT"].assign(tt=np.where(rm["C01USDT"]["t"] == ts - 5 * MIN, 0.0, rm["C01USDT"]["tt"]))
    p = rp["C02USDT"]
    rp["C02USDT"] = p[~p["t"].isin(ts - HOUR_MS * np.array([2, 3]))]                     # 6 of 8 left
    q = rp["C03USDT"]
    rp["C03USDT"] = q[~q["t"].isin(ts - HOUR_MS * np.array([2, 3, 4]))]                  # 5 of 8 left
    X = In.metrics_inputs(rows, _src_raw(d, rm, rp), d.p.t0, d.p.n, d.p.symbols)
    F = {f: i for i, f in enumerate(In.INPUTS)}
    row = lambda s: np.nonzero((rows.T == Ts) & (rows.j == d.p.symbols.index(s)))[0][0]
    i0 = row("C00USDT")
    assert all(np.isnan(X[i0, F[k]]) for k in ("oi_1h", "oi_24h", "oi_lev", "tt_ls", "tt_ls_24h", "al_ls"))
    assert np.isfinite(X[i0, F["prem_1"]])
    i1 = row("C01USDT")
    assert np.isnan(X[i1, F["tt_ls"]]) and np.isnan(X[i1, F["tt_ls_24h"]]) and np.isfinite(X[i1, F["oi_1h"]])
    i2, i3 = row("C02USDT"), row("C03USDT")
    keep = [ts - HOUR_MS * k for k in (1, 4, 5, 6, 7, 8)]
    assert X[i2, F["prem_8"]] == pytest.approx(p.set_index("t").loc[keep, "close"].mean() * 1e4)
    assert np.isnan(X[i3, F["prem_8"]]) and np.isfinite(X[i3, F["prem_1"]])


# ---------------------------------------------------------------------------------------------- the book
def _book_source(days=3, seed=11, drop=None, mutate=None):
    parts = []
    for k in range(days):
        day0 = T0 + k * DAY_MS
        df = book_day(day0, seed + k)
        if drop is not None:
            df = df[~drop(df["t"])]
        if mutate is not None:
            df = mutate(df)
        parts.append(Ca.reduce_book_file(df, day0, "cumulative", LEVELS)[0])
    n = days * 24
    files = {"book": {"AUSDT": [day_str(T0 + k * DAY_MS) for k in range(days)]}}
    return Source(files, {"book": {"AUSDT": Ca.reduce_book(parts)}}), n, pd.concat(
        [book_day(T0 + k * DAY_MS, seed + k) for k in range(days)])


def _brute(snaps: pd.DataFrame, T: int, level: float):
    """D and U at hour T from the raw snapshots, by the registered definition."""
    s = snaps[np.abs(snaps["pct"] - level) < 1e-9]

    def D(t):
        w = s[(s["t"] >= t - 30 * MIN) & (s["t"] <= t - MIN)]
        return float(w["notional"].median()) if len(w) >= 30 else np.nan

    t = T0 + T * HOUR_MS
    vals = np.array([D(t - HALF * j) for j in range(1, 49)])
    ok = np.isfinite(vals)
    return D(t), (float(np.median(vals[ok])) if ok.sum() >= 36 else np.nan)


def test_book_window_and_usual_level_match_the_definition():
    src, n, snaps = _book_source()
    T = np.arange(10, n)
    B = In.book_at_rows(fake_rows(T, np.zeros(T.size), 1), src, T0, n, ["AUSDT"])
    for i, Ti in enumerate(T):
        for col, lv in ((0, 1.0), (1, 2.0), (2, -1.0), (3, -2.0)):
            dv, uv = _brute(snaps, int(Ti), lv)
            np.testing.assert_allclose([B[i, col], B[i, 4 + col]], [dv, uv], rtol=1e-12, equal_nan=True)
    # data start at hour 0, so hour T has 2T - 1 valid half-hours before it: U needs 36, from T = 19 on
    assert np.isnan(B[T <= 18, 4:]).all() and np.isfinite(B[T >= 19]).all()


def test_book_stamped_in_the_last_minute_or_later_changes_nothing_and_usual_never_overlaps():
    Ts = 50
    ts = T0 + Ts * HOUR_MS
    base, n, _ = _book_source()
    late, _, _ = _book_source(mutate=lambda df: df.assign(notional=np.where(df["t"] > ts - MIN, df["notional"] * 50,
                                                                            df["notional"])))
    T = np.arange(20, n)
    rows = fake_rows(T, np.zeros(T.size), 1)
    a = In.book_at_rows(rows, base, T0, n, ["AUSDT"])
    b = In.book_at_rows(rows, late, T0, n, ["AUSDT"])
    np.testing.assert_array_equal(a[T <= Ts], b[T <= Ts])
    assert not np.allclose(a[T == Ts + 1], b[T == Ts + 1])
    # the window at T moves D at T but not U at T: U's latest half-hour ends at T - 31 min
    win, _, _ = _book_source(mutate=lambda df: df.assign(notional=np.where((df["t"] >= ts - 30 * MIN) & (df["t"] <= ts - MIN),
                                                                           df["notional"] * 50, df["notional"])))
    c = In.book_at_rows(rows, win, T0, n, ["AUSDT"])
    at = T == Ts
    assert (c[at, :4] > 10 * a[at, :4]).all()
    np.testing.assert_array_equal(c[at, 4:], a[at, 4:])


def test_book_window_needs_30_snapshots():
    Ts = 40
    ts = T0 + Ts * HOUR_MS
    w = lambda t: (t >= ts - 30 * MIN) & (t <= ts - MIN)
    # 58 snapshots in the window: drop 29 (29 left) for D(T) NaN; drop 28 (30 left) keeps it
    def dropper(k):
        def f(t):
            idx = np.nonzero(w(t.to_numpy()))[0]
            snaps = np.unique(t.to_numpy()[idx])[:k]
            return t.isin(snaps)
        return f
    T = np.array([Ts])
    s29, n, _ = _book_source(drop=dropper(29))
    s28, _, _ = _book_source(drop=dropper(28))
    b29 = In.book_at_rows(fake_rows(T, [0], 1), s29, T0, n, ["AUSDT"])
    b28 = In.book_at_rows(fake_rows(T, [0], 1), s28, T0, n, ["AUSDT"])
    assert np.isnan(b29[0, :4]).all() and np.isfinite(b28[0, :4]).all()
    assert (In.book_skip(np.array([1]), b29) == In.SKIP_NO_BOOK).all()


# ---------------------------------------------------------------------------------------------- amendment a2
def test_frozen_side_test():
    v = pd.DataFrame({"ask1": [100.0, 1e5, 1e5, np.nan, 5.0], "ask2": [100.5, 1e5 + 1.05, 1e5 + 1.2, 7.0, 5.0],
                      "bid1": [10.0, 3.0, 3.0, 3.0, 2e6], "bid2": [20.0, 3.0, 3.5, np.nan, 2e6 + 3.5]})
    fa, fb = Ca.frozen_sides(v)
    assert fa.tolist() == [True, True, False, False, True]          # within 1e-6 x |2%| + 1 USDT; a missing value isn't
    assert fb.tolist() == [False, True, True, False, False]
    w, _, _ = Ca.drop_frozen(v)
    assert np.isnan(w.loc[[0, 1, 4], ["ask1", "ask2"]].to_numpy()).all() and w.loc[2, "ask1"] == 1e5
    assert np.isnan(w.loc[[1, 2], ["bid1", "bid2"]].to_numpy()).all() and w.loc[0, "bid1"] == 10.0


def _freeze(lo_ms: int, hi_ms: int, value: float = 500.0, sign: int = 1):
    """Freeze one side (asks for sign 1) at a small constant for the snapshots stamped in [lo, hi)."""
    def f(df):
        hit = (df["t"] >= lo_ms) & (df["t"] < hi_ms) & np.isin(df["pct"], [sign * 1.0, sign * 2.0])
        return df.assign(notional=np.where(hit, value, df["notional"]))
    return f


def test_frozen_side_is_left_out_before_the_median():
    day0 = T0
    df = book_day(day0, 3)
    df = _freeze(day0 + 10 * HOUR_MS, day0 + 12 * HOUR_MS)(df)                    # asks 10:00-11:59, every snapshot
    five = np.unique(df["t"][(df["t"] >= day0 + 13 * HOUR_MS) & (df["t"] < day0 + 13 * HOUR_MS + 29 * MIN)])[:5]
    df = _freeze(int(five[0]), int(five[-1]) + 1)(df)                             # 5 snapshots in 13:00-13:28
    part, qa = Ca.reduce_book_file(df, day0, "cumulative", LEVELS)
    assert (qa["frozen_ask"], qa["frozen_bid"]) == (240 + 5, 0)
    at = {int((t - day0) // HALF): i for i, t in enumerate(part["t"])}            # half-hour number -> row
    for h in (21, 22, 23, 24):                                                    # points 10:30 .. 12:00: all frozen
        i = at[h]
        assert (part["cnt"][i, :2] == 0).all() and np.isnan(part["med"][i, :2]).all()
        assert (part["cnt_kept"][i] == 58).all() and (part["cnt"][i, 2:] == 58).all()
    i = at[27]                                                                    # 13:30: 53 valid ask snapshots
    assert part["cnt"][i, 0] == 53 and part["cnt_kept"][i, 0] == 58
    w = df[(df["t"] >= day0 + 13 * HOUR_MS) & (df["t"] <= day0 + 13 * HOUR_MS + 29 * MIN) & (df["pct"] == 1.0)
           & ~df["t"].isin(five)]
    assert part["med"][i, 0] == pytest.approx(float(w["notional"].median()))
    assert (part["cnt"][at[20]] == 58).all()                                      # 10:00 (window 09:30-09:59) untouched


def test_frozen_side_gives_no_book_not_thin(monkeypatch):
    lo, hi = T0 + DAY_MS + 6 * HOUR_MS, T0 + DAY_MS + 10 * HOUR_MS                # day 2, asks frozen 06:00-09:59
    src, n, snaps = _book_source(mutate=_freeze(lo, hi))
    T = np.array([24 + 9, 24 + 9, 24 + 11])
    rows = fake_rows(T, np.zeros(T.size), 1)
    d = np.array([1, -1, 1], np.int8)                                             # long hits the asks, short the bids
    B = In.book_at_rows(rows, src, T0, n, ["AUSDT"])
    Bn_ = In.book_at_rows(rows, src, T0, n, ["AUSDT"], rule="no_stuck")
    Bk_ = In.book_at_rows(rows, src, T0, n, ["AUSDT"], rule="kept")
    code = In.book_skip(d, B)
    assert code[0] == In.SKIP_NO_BOOK and code[1] == In.SKIP_NONE                 # frozen asks: no book; bids trade
    assert In.caused_no_book(d, Bn_, Bk_).tolist() == [True, False, False]       # a2's skip
    assert not In.caused_no_book(d, B, Bn_).any()                                # a frozen run isn't a stuck one
    # 11:00, after the freeze: D is back, and U is the median of the valid windows only (8 frozen ones left out)
    clean = snaps[~((snaps["t"] >= lo) & (snaps["t"] < hi) & np.isin(snaps["pct"], [1.0, 2.0]))]
    dv, uv = _brute(clean, 24 + 11, 1.0)
    np.testing.assert_allclose([B[2, 0], B[2, 4]], [dv, uv], rtol=1e-12)
    assert code[2] == In.SKIP_NONE
    # the rule as first written (no a2, no a3: frozen sides kept as values) would have called the same signal thin
    monkeypatch.setattr(Ca, "drop_frozen", lambda v: (v, np.zeros(len(v), bool), np.zeros(len(v), bool)))
    raw, _, _ = _book_source(mutate=_freeze(lo, hi))
    assert In.book_skip(d, In.book_at_rows(rows, raw, T0, n, ["AUSDT"], rule="no_stuck"))[0] == In.SKIP_THIN
    # a2's report: frozen side-snapshots inside the windows, by range (8 half-hours x 58 on day 2)
    fc = In.fault_counts(src, ["AUSDT"], {"day1": (T0 + HALF, T0 + DAY_MS + HALF),
                                          "day2": (T0 + DAY_MS + HALF, T0 + 2 * DAY_MS + HALF)})
    assert (fc["day1"]["ask_frozen"], fc["day2"]["ask_frozen"], fc["day2"]["bid_frozen"]) == (0, 8 * 58, 0)
    assert fc["day2"]["ask_snapshots"] == 48 * 58 and fc["day2"]["ask_frozen_share"] == pytest.approx(8 / 48)
    assert fc["day2"]["ask_stuck_windows"] == fc["day2"]["bid_stuck_windows"] == 0


def _stick(lo_ms: int, hi_ms: int):
    """Asks stuck in [lo, hi): every snapshot's 1% value repeats the last one before lo (2% stays live: not frozen)."""
    def f(df):
        one = df["pct"] == 1.0
        before = df[one & (df["t"] < lo_ms)]
        hold = float(before["notional"].iloc[-1]) if len(before) else 1e5
        hit = one & (df["t"] >= lo_ms) & (df["t"] < hi_ms)
        return df.assign(notional=np.where(hit, hold, df["notional"]))
    return f


def test_stuck_side_counts_and_the_half_threshold():
    day0 = T0
    base = book_day(day0, 5)
    stamps = np.unique(base["t"][(base["t"] >= day0 + 13 * HOUR_MS) & (base["t"] <= day0 + 13 * HOUR_MS + 29 * MIN)])
    assert stamps.size == 58
    for k, stuck in ((29, True), (28, False)):                                   # 29 of 58 is half: stuck
        df = _stick(int(stamps[1]), int(stamps[k]) + 1)(base)                     # snapshots 1..k repeat snapshot 0
        part, qa = Ca.reduce_book_file(df, day0, "cumulative", LEVELS)
        i = int(np.nonzero(part["t"] == day0 + 13 * HOUR_MS + HALF)[0][0])
        assert part["stuck"][i].tolist() == [k, 0] and qa["stuck_ask"] == k and qa["frozen_ask"] == 0
        assert In.stuck_mask(part["cnt"], part["stuck"])[i].tolist() == [stuck, stuck, False, False]
        assert part["cnt"][i, 0] == 58                                            # stuck snapshots stay in the median
    # the day's first snapshot has no previous one in its file: never stuck (the second, repeating it, is)
    first = book_day(day0, 6)
    s0, s1 = np.unique(first["t"])[:2]
    one = first["pct"] == 1.0
    first.loc[one & (first["t"] == s1), "notional"] = float(first.loc[one & (first["t"] == s0), "notional"].iloc[0])
    assert Ca.reduce_book_file(first, day0, "cumulative", LEVELS)[1]["stuck_ask"] == 1


def test_stuck_side_gives_no_book_and_is_counted_apart():
    lo, hi = T0 + DAY_MS + 6 * HOUR_MS, T0 + DAY_MS + 10 * HOUR_MS                # day 2, asks stuck 06:00-09:59
    src, n, snaps = _book_source(mutate=_stick(lo, hi))
    T = np.array([24 + 9, 24 + 9, 24 + 11])
    rows = fake_rows(T, np.zeros(T.size), 1)
    d = np.array([1, -1, 1], np.int8)
    B = In.book_at_rows(rows, src, T0, n, ["AUSDT"])
    Bn_ = In.book_at_rows(rows, src, T0, n, ["AUSDT"], rule="no_stuck")
    Bk_ = In.book_at_rows(rows, src, T0, n, ["AUSDT"], rule="kept")
    code = In.book_skip(d, B)
    assert code.tolist() == [In.SKIP_NO_BOOK, In.SKIP_NONE, In.SKIP_NONE]       # stuck asks: no book; bids trade
    assert In.book_skip(d, Bn_)[0] == In.SKIP_NONE                              # without a3 the stale book passes
    assert In.caused_no_book(d, B, Bn_).tolist() == [True, False, False]        # a3's skip
    assert not In.caused_no_book(d, Bn_, Bk_).any()                             # not a2's
    # 11:00, after the spell: U is the median of the windows that weren't stuck (8 stuck ones left out)
    D = {}
    for k in range(1, 49):
        t = T0 + (24 + 11) * HOUR_MS - k * HALF
        w = snaps[(snaps["t"] >= t - 30 * MIN) & (snaps["t"] <= t - MIN) & (snaps["pct"] == 1.0)]
        D[k] = np.nan if (t - 30 * MIN >= lo and t - MIN < hi) or len(w) < 30 else float(w["notional"].median())
    vals = np.array(list(D.values()))
    assert np.isnan(vals).sum() == 8
    assert B[2, 4] == pytest.approx(float(np.nanmedian(vals)))
    fc = In.fault_counts(src, ["AUSDT"], {"day2": (T0 + DAY_MS + HALF, T0 + 2 * DAY_MS + HALF)})["day2"]
    assert (fc["ask_stuck_windows"], fc["ask_windows"], fc["bid_stuck_windows"], fc["ask_frozen"]) == (8, 48, 0, 0)


def test_a2_and_a3_no_book_skips_are_counted_apart():
    d = synth(n_days=40)
    r = Fe.build(d)
    jj = np.bincount(r.j).argmax()
    rr = r.select(r.j == jj)
    sig = np.ones(rr.T.size, np.int8)
    t0_, _, _ = Bk.run_book(d.p, rr, sig, timing=False)
    Ti = int(t0_["T"].iloc[10])
    i = int(np.nonzero(rr.T == Ti)[0][0])
    skip = np.zeros(rr.T.size, np.int8)
    skip[i], skip[i + 1], skip[i + 2] = In.SKIP_NO_BOOK, In.SKIP_NO_BOOK, In.SKIP_THIN
    fz, st = np.zeros(rr.T.size, bool), np.zeros(rr.T.size, bool)
    fz[[i, i + 2]] = True                                                         # a thin skip is never a2's or a3's
    st[[i + 1, i + 2]] = True
    _, c, _ = Bk.run_book(d.p, rr, sig, skip, timing=False, caused={"frozen": fz, "stuck": st})
    assert (c["skipped_no_book"], c["skipped_no_book_frozen"], c["skipped_no_book_stuck"], c["skipped_thin"]) == (2, 1, 1, 1)
    _, c0, _ = Bk.run_book(d.p, rr, sig, skip, timing=False)
    assert c0["skipped_no_book_frozen"] == c0["skipped_no_book_stuck"] == 0 and c0["skipped_no_book"] == 2


def test_snapshot_values_cumulative_and_per_band():
    df = pd.DataFrame({"t": [5] * 6 + [7] * 5, "pct": [-2, -1, -0.2, 0.2, 1, 2, -2, -1, -0.2, 0.2, 1],
                       "depth": 1.0, "notional": [9, 4, 1, 2, 5, 11, 8, 3, 1, 2, 5]})
    lv = [-2.0, -1.0, -0.2, 0.2, 1.0, 2.0]
    cu = Ca.snapshot_values(df, "cumulative", lv)
    assert cu.loc[5].tolist() == [5, 11, 4, 9] and np.isnan(cu.loc[7, "ask2"]) and cu.loc[7, "bid2"] == 8
    pb = Ca.snapshot_values(df, "per_band", lv)
    assert pb.loc[5].tolist() == [2 + 5, 2 + 5 + 11, 1 + 4, 1 + 4 + 9]
    assert np.isnan(pb.loc[7, "ask2"]) and pb.loc[7, "ask1"] == 7      # the +2 band is missing at t = 7


def test_book_file_bins_use_the_window_and_the_files_own_day():
    day0 = T0
    df = book_day(day0, 3)
    extra = df[df["t"] < day0 + 60_000].assign(t=lambda x: x["t"] - 60_000)              # stamps of the day before
    part, qa = Ca.reduce_book_file(pd.concat([extra, df]), day0, "cumulative", LEVELS)
    assert qa["outside_day"] == len(extra)
    assert part["t"][0] == day0 + HALF and part["t"][-1] == day0 + DAY_MS
    assert (part["cnt"] == 58).all()                                    # 7 s + 30 s steps: 58 in [t - 30 min, t - 1 min]


def test_thin_rule_reads_the_trade_side():
    U = 100.0
    rows = np.array([
        [U, U, 0.3 * U, 0.3 * U, U, U, U, U],      # bids thin, asks normal
        [0.3 * U, U, U, U, U, U, U, U],            # ask 1% thin
        [U, 0.49 * U, U, U, U, U, U, U],           # ask 2% thin
        [0.5 * U, 0.5 * U, U, U, U, U, U, U],      # exactly half: not thin (strict)
        [U, U, U, U, np.nan, U, U, U],             # ask U1 not valid
    ])
    long_ = In.book_skip(np.ones(5, np.int8), rows)
    short = In.book_skip(-np.ones(5, np.int8), rows)
    assert long_.tolist() == [0, 2, 2, 0, 1]
    assert short.tolist() == [2, 0, 0, 0, 0]
    assert In.book_skip(np.zeros(5, np.int8), rows).tolist() == [0] * 5
    assert In.book_skip(np.ones(5, np.int8), rows, factor=0.4).tolist() == [0, 2, 0, 0, 1]


def test_book_cost_slippage():
    r = fake_rows([10, 11, 12], [0, 0, 0], 1)
    B = np.full((3, 8), np.nan)
    B[0, 0], B[1, 2] = 100_000.0, 50_000.0
    s, kept = Bk.book_cost_slip(r, np.array([1, -1, 1]), B)
    assert s[0] == pytest.approx(0.0002 + 0.5 * 0.01 * 1000 / 100_000) and s[1] == pytest.approx(0.0002 + 0.0001)
    assert s[2] == pytest.approx(r.slip(1.0)[2]) and kept == 1


# ---------------------------------------------------------------------------------------------- walk and model
def test_walk_without_filter_is_volbots_walk():
    d = synth(n_days=40)
    r = Fe.build(d)
    sig = VB.signals(r, np.random.default_rng(1).normal(0, 0.3, r.T.size))
    a, ca = VB.run_book(d.p, r, sig, "D_hold")
    b, cb, _ = Bk.run_book(d.p, r, sig)
    assert len(a) == len(b) > 100 and ca["skipped_held"] == cb["skipped_held"]
    for col in ("T", "j", "d", "net", "twin", "timing", "gross", "fund"):
        np.testing.assert_allclose(a[col].to_numpy(float), b[col].to_numpy(float))


def test_no_book_and_thin_counted_apart_and_a_skip_holds_nothing():
    d = synth(n_days=40)
    r = Fe.build(d)
    jj = np.bincount(r.j).argmax()
    rr = r.select(r.j == jj)
    sig = np.ones(rr.T.size, np.int8)
    t0_, c0, _ = Bk.run_book(d.p, rr, sig, timing=False)                     # no filter: one trade every 4 hours
    Ti = int(t0_["T"].iloc[10])                                              # an hour the coin is free
    i = int(np.nonzero(rr.T == Ti)[0][0])
    assert rr.T[i + 1] == Ti + 1 and rr.T[i + 2] == Ti + 2
    skip = np.zeros(rr.T.size, np.int8)
    skip[i], skip[i + 1] = In.SKIP_THIN, In.SKIP_NO_BOOK
    skip[i - 1] = In.SKIP_THIN                                               # the coin is held then: counted as held
    t1, c1, ex = Bk.run_book(d.p, rr, sig, skip, timing=False, would_be=True)
    assert (c1["skipped_thin"], c1["skipped_no_book"]) == (1, 1)             # i - 1 was held: not counted as thin
    assert ex["would_be"]["code"].tolist() == [2, 1]
    assert (ex["checked"]["code"] != 0).sum() == 2
    T1 = set(t1["T"])
    assert Ti not in T1 and Ti + 1 not in T1 and Ti + 2 in T1                # a skip holds nothing
    pd.testing.assert_frame_equal(t1[t1["T"] < Ti].reset_index(drop=True), t0_[t0_["T"] < Ti].reset_index(drop=True))
    assert c1["signals"] == c0["signals"]
    full = np.full(rr.T.size, In.SKIP_THIN, np.int8)
    tz, cz, _ = Bk.run_book(d.p, rr, sig, full, timing=False)
    assert len(tz) == 0 and cz["skipped_held"] == 0 and cz["skipped_thin"] == cz["signals"] - cz["skipped_period_end"]


def test_walk_forward_with_volbots_inputs_is_volbots():
    d = synth(n_days=60)
    r = Fe.build(d)
    mid = int(np.median(r.T))
    seg = [(mid, mid, d.p.n)]
    a, fa = M.walk_forward(r, CFG, seg, int(r.T.min()), FAST)
    b, fb = V3M.walk_forward(r, CFG, seg, int(r.T.min()), Fe.FEATURES, FAST)
    np.testing.assert_array_equal(a, b)
    assert fa[0]["importances"] == fb[0]["importances"]
    assert V3M.chosen_cfg() == {"max_depth": 3, "n_trees": 300}


def test_row_keys_are_volbots_rows():
    d = synth(n_days=40)
    r = Fe.build(d, T_min=800)
    T, j = In.row_keys(d, T_min=800)
    np.testing.assert_array_equal(T, r.T)
    np.testing.assert_array_equal(j, r.j)


# ---------------------------------------------------------------------------------------------- coverage
def test_coverage_rule():
    d = synth(n_days=40)
    r = Fe.build(d)
    day = lambda T: day_str(T0 + T * HOUR_MS)
    Tm = 34 * 24
    D = day(Tm)
    files = all_files(d, drop=[("metrics", "C00USDT", D), ("book", "C01USDT", D), ("book", "C02USDT", day(Tm - 24))])
    cov = In.coverage(r.T, r.j, T0, d.p.symbols, files)
    on = lambda s, T: (r.j == d.p.symbols.index(s)) & (r.T >= T) & (r.T < T + 24)
    assert not cov[on("C00USDT", Tm)].any() and not cov[on("C00USDT", Tm + 24)].any()      # T's day and the next
    assert cov[on("C00USDT", Tm + 48)].all() and cov[on("C00USDT", Tm - 24)].all()
    assert not cov[on("C01USDT", Tm)].any() and not cov[on("C01USDT", Tm + 24)].any()
    assert not cov[on("C02USDT", Tm - 24)].any() and not cov[on("C02USDT", Tm)].any()
    assert cov[on("C03USDT", Tm)].all()
    nb = In.coverage(r.T, r.j, T0, d.p.symbols, files, use_book=False)                 # amendment a1
    assert nb[on("C01USDT", Tm)].all() and not nb[on("C00USDT", Tm)].any()
    f2 = all_files(d, drop=[("metrics", "BTCUSDT", D)])
    assert not In.coverage(r.T, r.j, T0, d.p.symbols, f2)[(r.T >= Tm) & (r.T < Tm + 48)].any()
    month = D[:7]
    f3 = all_files(d)
    f3["premium"]["C03USDT"] = [m for m in f3["premium"]["C03USDT"] if m != month]
    c3 = In.coverage(r.T, r.j, T0, d.p.symbols, f3)
    mrow = np.array([day(int(T))[:7] == month for T in r.T])
    assert not c3[mrow & (r.j == d.p.symbols.index("C03USDT"))].any()


def test_book_partial_amendment_a1(tmp_path):
    lst = tmp_path / "listing.jsonl"
    rows = [{"ds": "bookDepth", "vsym": s, "names": [f"{s}-bookDepth-2025-03-0{k}.zip" for k in (1, 2)]}
            for s in ("AAAUSDT", "BBBUSDT")]
    lst.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8")
    raw = tmp_path / "raw"
    _zip(raw / "dp_bookDepth" / "AAAUSDT-bookDepth-2025-03-01.zip", "x")
    a = R.book_partial("2025-01-01", "2026-10-31", lst, raw)
    assert a["partial"] and a["missing_coins"] == ["BBBUSDT"]
    _zip(raw / "dp_bookDepth" / "BBBUSDT-bookDepth-2025-03-02.zip", "x")      # a missing day is not a cut
    assert not R.book_partial("2025-01-01", "2026-10-31", lst, raw)["partial"]


# ---------------------------------------------------------------------------------------------- the whole pipeline
def _pipeline(n_days=90, n_coins=12, beta=0.0, seed=3, drop=None, skip_book=(), mutate=None, sens=False,
              use_book=True, keep=None):
    probe = synth(n_days=n_days, n_coins=n_coins, seed=seed)
    e = oi_changes(probe)
    d = synth(n_days=n_days, n_coins=n_coins, seed=seed, e=e, beta=beta)
    mem = {"metrics": metrics55(d, e), "premium": premium(d), "book": book_bins(d, skip=skip_book)}
    if mutate is not None:
        mem = mutate(mem)
    src = Source(all_files(d, drop), mem)
    rows = Fe.build(d)
    mid = 24 * (n_days // 2)
    half = mid + 24 * ((n_days - n_days // 2) // 2)
    periods = {"y2023": (day_str(T0 + mid * HOUR_MS), day_str(T0 + (half - 24) * HOUR_MS)),
               "y2024": (day_str(T0 + half * HOUR_MS), day_str(T0 + (d.p.n - 1) * HOUR_MS)),
               "pooled_2023_24": (day_str(T0 + mid * HOUR_MS), day_str(T0 + (d.p.n - 1) * HOUR_MS))}
    res = R.compute(d, rows, src, [(mid, mid, d.p.n)], int(rows.T.min()), (mid, d.p.n), periods, (2020,), "synthetic",
                    log=lambda *_: None, use_book=use_book, cfg=CFG, fixed=FAST, sensitivities=sens, keep=keep)
    return d, rows, res, mid


def test_all_four_versions_get_the_same_coverage():
    keep = {}
    Tm = 24 * 60
    drop = [("metrics", "C04USDT", day_str(T0 + Tm * HOUR_MS))]
    d, rows, res, mid = _pipeline(n_days=80, drop=drop, skip_book=("C05USDT",), sens=True, keep=keep)
    V = res["versions"]
    assert len({V[v]["coverage_key_sha"] for v in R.VERSIONS}) == 1
    assert len({V[v]["coverage_rows"] for v in R.VERSIONS}) == 1
    covered_keys = set(keep["rows_covered"].key().tolist())
    for v in R.VERSIONS:
        t = keep["trades"][v]
        assert len(t) > 30 and set(t["key"]).issubset(covered_keys)
        off = (t["symbol"] == "C04USDT") & (t["T"] >= Tm) & (t["T"] < Tm + 48)
        assert not off.any()                                                     # outside the coverage: no version trades
    # no book for C05: base and metrics trade it, book and all skip it as no book (not thin)
    for v in ("base", "metrics"):
        assert (keep["trades"][v]["symbol"] == "C05USDT").any()
    for v in ("book", "all"):
        assert not (keep["trades"][v]["symbol"] == "C05USDT").any()
        assert V[v]["counts"]["skipped_no_book"] > 0 and V[v]["counts"]["skipped_thin"] > 0
        assert set(V[v]["factors"]) == {"factor_1/3", "factor_2/3"}
        assert V[v]["would_be"]["pooled_2023_24"]["thin"]["trades"] == V[v]["counts"]["skipped_thin"]
    for v in R.VERSIONS:
        assert set(V[v]["sensitivity"]) == {"slip_x0", "slip_x0.5", "slip_x2", "fee_0.0004", "book_cost"}
        g = Sc.gate(V[v]["y2023"], V[v]["y2024"], V[v]["pooled_2023_24"])
        assert set(g) >= {"passed", "pooled_net_interval_above_0"}
    assert "minus_base" in V["metrics"] and "minus_base" not in V["base"]
    assert res["reference_dhold_all_rows"]["pooled_2023_24"]["trades"] > 0
    assert res["coverage"]["covered_rows"] < res["coverage"]["span_rows"]


def test_values_stamped_at_T_or_later_change_no_signal_or_trade():
    n_days = 80
    mid = 24 * (n_days // 2)
    Ts = mid + 24 * 10 + 7
    ts = T0 + Ts * HOUR_MS

    def late(mem):
        out = {"metrics": {}, "premium": {}, "book": {}}
        rng = np.random.default_rng(9)
        for s, a in mem["metrics"].items():
            out["metrics"][s] = {**a, "oiv": np.where(a["t"] >= ts, a["oiv"] * np.exp(rng.normal(0, 0.5, a["t"].size)),
                                                      a["oiv"]),
                                 "tt": np.where(a["t"] >= ts, a["tt"] * 3, a["tt"])}
        for s, a in mem["premium"].items():
            out["premium"][s] = {**a, "close": np.where(a["t"] >= ts, a["close"] + 0.01, a["close"])}
        for s, a in mem["book"].items():                  # a half-hour point after T holds snapshots stamped >= T
            out["book"][s] = {**a, "med": np.where((a["t"] > ts)[:, None], a["med"] * 0.01, a["med"])}
        return out

    ka, kb = {}, {}
    _pipeline(n_days=n_days, beta=0.25, keep=ka)
    _pipeline(n_days=n_days, beta=0.25, mutate=late, keep=kb)
    ra = ka["rows_covered"]
    before = ra.T <= Ts
    for m in ("base", "metrics"):
        np.testing.assert_array_equal(ka["signals"][m][before], kb["signals"][m][before])
    np.testing.assert_array_equal(ka["book"][before], kb["book"][before])
    for v in R.VERSIONS:
        a, b = ka["trades"][v], kb["trades"][v]
        a, b = a[a["T"] <= Ts], b[b["T"] <= Ts]
        assert len(a) == len(b) > 30
        for col in ("T", "j", "d", "net", "twin", "timing"):
            np.testing.assert_array_equal(a[col].to_numpy(float), b[col].to_numpy(float))
    assert not np.array_equal(ka["zhat"]["metrics"][ka["covered"]][~before], kb["zhat"]["metrics"][kb["covered"]][~before])
    assert (kb["trades"]["book"]["T"] > Ts).sum() < (ka["trades"]["book"]["T"] > Ts).sum()   # the thin books after T bite


def test_planted_metrics_signal_is_found():
    keep = {}
    d, rows, res, mid = _pipeline(n_days=100, n_coins=14, beta=0.25, keep=keep)
    V = res["versions"]
    zm, zb, cov = keep["zhat"]["metrics"], keep["zhat"]["base"], keep["covered"]
    cm = M.correlation(zm[cov], rows.z[cov])["corr"]
    cb = M.correlation(zb[cov], rows.z[cov])["corr"]
    assert cm > 0.15 and cm > cb + 0.05
    p = V["metrics"]["pooled_2023_24"]
    assert p["trades"] > 200 and p["mean_net_bp"] > 30 and p["mean_net_minus_twin_bp"] > 30
    assert V["metrics"]["minus_base"]["pooled_2023_24"]["net_bp"] > 0
    assert V["all"]["pooled_2023_24"]["mean_net_minus_twin_bp"] > 30
    imp = res["fits"]["metrics"][0]["importances"]
    assert max(imp, key=imp.get) == "oi_1h"


def test_pure_noise_does_not_pay():
    keep = {}
    d, rows, res, mid = _pipeline(n_days=100, n_coins=14, beta=0.0, keep=keep)
    cov = keep["covered"]
    for m in ("base", "metrics"):
        assert abs(M.correlation(keep["zhat"][m][cov], rows.z[cov])["corr"]) < 0.06
    for v in R.VERSIONS:
        t = keep["trades"][v]
        if len(t) >= 30:
            diff = (t["net"] - t["twin"]).to_numpy()
            assert abs(diff.mean()) < 3.5 * diff.std(ddof=1) / np.sqrt(diff.size)
            assert t["net"].mean() < 0.002


def test_seen_without_book_reads_base_and_metrics_only():
    d, rows, res, mid = _pipeline(n_days=70, use_book=False, beta=0.25)
    V = res["versions"]
    assert "not_read" in V["book"] and "not_read" in V["all"]
    assert V["base"]["pooled_2023_24"]["trades"] > 0 and V["metrics"]["pooled_2023_24"]["trades"] > 0
    assert set(V["metrics"]["minus_base"]) == {"y2023", "y2024", "pooled_2023_24"}


def test_stats_interval_gate_and_paired_bootstrap():
    assert Sc.INTERVAL == pytest.approx(0.9875) and Sc.MDE_FACTOR == pytest.approx(3.34, abs=0.01)
    d = synth(n_days=40)
    r = Fe.build(d)
    sig = np.where(np.arange(r.T.size) % 5 == 0, 1, 0).astype(np.int8)
    t, _, _ = Bk.run_book(d.p, r, sig)
    per = (day_str(T0 + int(r.T.min()) * HOUR_MS), day_str(T0 + int(r.T.max()) * HOUR_MS))
    s = Sc.stats(t, d.p.t0, per)
    assert s["interval"] == Sc.INTERVAL and s["ci_net_bp"][0] <= s["mean_net_bp"] <= s["ci_net_bp"][1]
    assert s["mean_cost_bp"] == pytest.approx(s["mean_fee_bp"] + s["mean_slip_bp"])
    z = Sc.minus_base(t, t, d.p.t0, per)
    assert z["net_bp"] == 0 and z["ci_net_bp"] == [0, 0]
    g = Sc.gate({"trades": 31, "mean_net_bp": 1.0}, {"trades": 29, "mean_net_bp": 1.0},
                {"trades": 60, "mean_net_minus_twin_bp": 1.0, "ci_net_bp": [-1, 3]})
    assert not g["passed"] and not g["trades_at_least_30_each_year"] and g["minus_twin_2023_24_above_0"]


def test_report_renders_train_and_seen(tmp_path, monkeypatch):
    from lmap.volbot3 import report as Rp
    _, _, res, _ = _pipeline(n_days=70, sens=True)
    for v in R.VERSIONS:
        x = res["versions"][v]
        x["gate"] = Sc.gate(x["y2023"], x["y2024"], x["pooled_2023_24"])
    run = {"utc": "2026-12-01T00:00:00Z", "git_head": "abc1234", "dirty": False, "seconds": 600}
    out = {"registered_in": "6cd8735", "amendments_in": "f4bb2a1", "run": run, "model": "d3_t300",
           "book_format": {"mode": "cumulative", "levels": LEVELS}, **res}
    (tmp_path / "r.json").write_text(json.dumps(out, default=float), encoding="utf-8")
    _, _, sres, _ = _pipeline(n_days=70, use_book=False, sens=True)
    ren = {"y2023": "y2025", "y2024": "y2026_jan_oct", "pooled_2023_24": "pooled_2025_26"}

    def rename(x):
        if isinstance(x, dict):
            return {ren.get(k, k): rename(v) for k, v in x.items()}
        return x
    seen = {"label": "seen, not evidence", "amendment_a1": {"partial": True}, "run": run, **rename(sres)}
    (tmp_path / "s.json").write_text(json.dumps(seen, default=float), encoding="utf-8")
    monkeypatch.setattr(Rp, "RESULTS", tmp_path / "r.json")
    monkeypatch.setattr(Rp, "SEEN", tmp_path / "s.json")
    monkeypatch.setattr(Rp, "REPORT", tmp_path / "report.md")
    Rp.write_report()
    txt = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "## The answer in one screen" in txt and "Ledger total" in txt and "98.75%" in txt
    assert all(f"| {v}, 2023 |" in txt for v in R.VERSIONS)
    assert "not read (amendment a1)" in txt and "Amendment a1 applied" in txt
    assert "by other studies" in txt and "Pre-registered in `volbot3/preregistration.toml`" in txt


def test_report_header_names_the_registration_and_each_amendment():
    """On this repository's history: registration 6cd8735, then a1, a2, a3 (the report showed the a3 commit as the
    registration before this)."""
    from lmap.volbot3 import report as Rp
    if not R._git("cat-file", "-t", "7cd73d0"):
        pytest.skip("no git history")
    line = Rp._prereg_line({"registered_in": "7cd73d0"})
    assert "(commit 6cd8735)" in line and "a1 f4bb2a1, a2 5be2008, a3 7cd73d0" in line


def test_ledger_entries_are_valid_and_never_written_by_tests(monkeypatch):
    from lmap import ledger as lg
    got = []
    monkeypatch.setattr(lg, "append", lambda entries, path=None: got.extend(entries))
    _, _, res, _ = _pipeline(n_days=70)
    for v in R.VERSIONS:
        x = res["versions"][v]
        x["gate"] = Sc.gate(x["y2023"], x["y2024"], x["pooled_2023_24"])
    R.ledger_train(res)
    assert [e["id"] for e in got] == [f"volbot3/{v}/train-2023-2024" for v in R.VERSIONS]
    assert all(e["tries"] == 1 and e["kind"] == "train-screen" and e["ref"] == "volbot3/results_train.json" for e in got)
    seen = {"versions": {**{v: {"pooled_2025_26": {"trades": 5, "mean_net_bp": 1.0, "mean_net_minus_twin_bp": 0.5}}
                                for v in ("base", "metrics")}, "book": {"not_read": "a1"}, "all": {"not_read": "a1"}}}
    R.ledger_seen(seen)
    assert got[-1]["tries"] == 0 and got[-1]["verdict"] == "seen, not evidence" and "book:" not in got[-1]["note"]
    for e in got:
        lg.validate(e, [])
        lg.block(e)


def test_load_check_metrics_premium_and_names(raw, monkeypatch):
    from lmap.volbot3 import loadcheck as Lc
    monkeypatch.setattr(Lc, "RAW", raw)
    m = Lc._metrics_sample([("AAAUSDT", "2020-09-13", "AAAUSDT-metrics-2020-09-13.zip"),
                            ("BBBUSDT", "2020-09-13", "BBBUSDT-metrics-2020-09-13.zip"),
                            ("DDDUSDT", "2020-09-13", "DDDUSDT-metrics-2020-09-13.zip")], "2020-09-14")
    assert m["header_share"] == 0.5 and len(m["bad_files"]) == 1 and m["on_5min_grid_share"] == 1.0
    assert m["stamps_outside_file_day"] == 0 and m["spacing_most_common"] == {"300 s": 574}
    assert any(k.startswith("text") for k in m["stamp_formats"]) and m["rows"] == 576
    p = Lc._premium_sample([("AAAUSDT", "2020-09", "AAAUSDT-1h-2020-09.zip")], "2020-09-30")
    assert p["on_hour_grid_share"] == 1.0 and p["open_time_units"] == {"epoch ms": 1} and p["stamps_outside_file_month"] == 0
    idx = Fi.listing("metrics", "2020-09-14", raw)
    part = Lc._names_part("metrics", idx, "2020-09-14", "0000-00-00")
    assert part["coins"] == 3 and part["files"] == 5 and part["gaps_inside_coin_span"] == 0
    assert Lc._gaps(["2020-09-13", "2020-09-16"], False) == 2 and Lc._gaps(["2020-07", "2020-09"], True) == 1


def test_load_check_decides_the_book_format(tmp_path, monkeypatch):
    from lmap.volbot3 import loadcheck as Lc
    raw = tmp_path / "raw"
    _zip(raw / "dp_bookDepth" / "AAAUSDT-bookDepth-2023-01-01.zip", _book_csv("2023-01-01", 1))
    df = book_day(int(pd.Timestamp("2023-01-02", tz="UTC").value // 10**6), 2, spacing_s=300)
    rng = np.random.default_rng(0)
    df["notional"] = rng.uniform(1e4, 1e5, len(df))                         # per band: falls somewhere
    ts = pd.to_datetime(df["t"], unit="ms").dt.strftime("%Y-%m-%d %H:%M:%S")
    _zip(raw / "dp_bookDepth" / "BBBUSDT-bookDepth-2023-01-02.zip", "timestamp,percentage,depth,notional\n" + "\n".join(
        f"{a},{b:g},{c:.4f},{e:.4f}" for a, b, c, e in zip(ts, df["pct"], df["depth"], df["notional"])) + "\n")
    no2 = df[np.abs(df["pct"]) != 2.0]
    ts2 = pd.to_datetime(no2["t"], unit="ms").dt.strftime("%Y-%m-%d %H:%M:%S")
    _zip(raw / "dp_bookDepth" / "CCCUSDT-bookDepth-2023-01-02.zip", "timestamp,percentage,depth,notional\n" + "\n".join(
        f"{a},{b:g},{c:.4f},{e:.4f}" for a, b, c, e in zip(ts2, no2["pct"], no2["depth"], no2["notional"])) + "\n")
    monkeypatch.setattr(Lc, "RAW", raw)
    cu = Lc._book_sample([("AAAUSDT", "2023-01-01", "AAAUSDT-bookDepth-2023-01-01.zip")], "2024-12-31")
    assert cu["mode"] == "cumulative" and cu["levels_ok"] and cu["levels"] == LEVELS
    assert cu["stamps_outside_file_day"] == 0 and cu["header_share"] == 1.0
    assert cu["frozen_sides_a2"]["snapshots"] == 288 and cu["frozen_sides_a2"]["ask"] == cu["frozen_sides_a2"]["bid"] == 0
    assert cu["stuck_windows_a3"]["ask_windows"] == 48 and cu["stuck_windows_a3"]["ask_stuck"] == 0
    pb = Lc._book_sample([("BBBUSDT", "2023-01-02", "BBBUSDT-bookDepth-2023-01-02.zip")], "2024-12-31")
    assert pb["mode"] == "per_band"
    miss = Lc._book_sample([("CCCUSDT", "2023-01-02", "CCCUSDT-bookDepth-2023-01-02.zip")], "2024-12-31")
    assert not miss["levels_ok"]
    lc = tmp_path / "load_check.json"
    lc.write_text(json.dumps({"datasets": {"book": miss}}), encoding="utf-8")
    monkeypatch.setattr(R, "LOAD_CHECK", lc)
    with pytest.raises(SystemExit):
        R.book_format()
    lc.write_text(json.dumps({"datasets": {"book": cu}}), encoding="utf-8")
    assert R.book_format() == ("cumulative", LEVELS)


def test_prereg_matches_code():
    import tomllib
    R.check_prereg(tomllib.loads(R.PREREG.read_text(encoding="utf-8")))
    assert In.FACTOR == 0.5 and (In.BOOK_MIN_SNAPS, In.USUAL_N, In.USUAL_MIN) == (30, 48, 36)
    assert (In.PREM_N, In.PREM_MIN) == (8, 6) and Ca.METRIC_LAG_MS == 5 * MIN


def test_extras_capital_return_and_drawdown():
    """volbot3/extras.md: capital = 1,000 USDT x most open at once ([T, xb)); drawdown of cumulative net in exit order."""
    from lmap.volbot3 import extras as Ex
    tr = pd.DataFrame({"T": [10, 12, 14, 30], "xb": [15, 16, 20, 40], "net": [0.02, -0.03, -0.01, 0.05]})
    tr["net_usdt"] = tr["net"] * Ex.NOTIONAL
    cap, most = Ex.capital(tr, 0, 100)
    assert (cap, most) == (3000.0, 3)                     # 14 is inside [10,15) and [12,16)
    assert Ex.drawdown_usdt(tr) == pytest.approx(40.0)    # +20, -10, -20 (exit order 15, 16, 20), then +30
    one = tr.iloc[[0]].assign(xb=15)
    assert Ex.capital(pd.concat([one, one.assign(T=15, xb=18)]), 0, 100)[1] == 1   # exit bar frees the slot


def test_extras_buy_and_hold_waits_in_cash_for_the_first_close():
    from lmap.volbot3 import extras as Ex
    C = np.full((6, 2), np.nan)
    C[:, 0] = [100, 50, 100, 200, 200, 150]
    C[3:, 1] = [10, np.nan, 20]                           # coin 1 starts at row 3; a missing close carries the last
    bh = Ex.buy_and_hold(C, [0, 1], 0, 6, 2000.0)
    # coin 0: 1000 -> 1500; coin 1: cash 1000 until row 3, then 1000 -> 2000; basket 2000 -> 3500
    assert bh["return"] == pytest.approx(0.75)
    # basket: 2000, 1500, 2000, 3000, 3000, 3500 -> deepest fall 500 from 2000
    assert bh["max_drawdown"] == pytest.approx(0.25)
