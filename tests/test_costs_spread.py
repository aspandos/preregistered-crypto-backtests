"""lmap.costs.spread on synthetic data only: the tick rule, the bookTicker reducer (window, order, crossed books),
the zip reader's guards, the kline inputs without lookahead, the fit, and the labels cost() reports."""
import io
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from lmap.costs import book as bk
from lmap.costs import spread as sp

DAY = "2023-08-16"
DAY0 = int(pd.Timestamp(DAY, tz="UTC").value // 10**6)
MIN, HALF, HOUR, DAYMS = 60_000, 1_800_000, 3_600_000, 86_400_000


# ---------------------------------------------------------------------------------------------- tick
def test_tick_ignores_a_few_off_grid_prices_and_needs_prices():
    # BTC-like: 0.10 steps (1e7 units), plus a handful of 0.01-step rows, as on BTCUSDT 2024-02-16
    v = np.array([5_189_840_000_000 + k * 10_000_000 for k in range(500)] + [5_189_840_000_000 + 1_000_000 * 3])
    c = np.ones(len(v), np.int64)
    assert sp.tick_from_counts(v, c) == 10_000_000
    assert sp.tick_from_counts(v[:2], c[:2]) == 10_000_000 * 1   # 518984.0 and 518984.1: 0.1 divides both
    assert sp.tick_from_counts(np.array([], np.int64), np.array([])) is None
    # 5 x 10^k steps are found too
    assert sp.tick_from_counts(np.arange(1, 400) * 500_000, np.ones(399)) == 500_000


# ---------------------------------------------------------------------------------------------- reducer
def _stream(changes, day0=DAY0):
    """Rows (t, bid, ask): changes is [(offset_ms, bid, ask)], held until the next change."""
    t = np.array([day0 + o for o, _, _ in changes], np.int64)
    return t, np.array([b for _, b, _ in changes], float), np.array([a for _, _, a in changes], float)


def test_reducer_time_weights_the_window_and_ignores_the_last_minute():
    # 100.00 / 100.02 from 00:00, then 100.00 / 100.06 from 00:10 (3 ticks); the 00:30 point sees 00:00..00:29
    rows = _stream([(5, 100.0, 100.02), (10 * MIN, 100.0, 100.06), (29 * MIN + 30_000, 100.0, 100.50)])
    out, qa = sp.reduce_ticker([rows], DAY0)
    hs1, hs3 = 0.02 / 200.02, 0.06 / 200.06
    # samples at seconds 0..1740: second 0 has no state yet (the first row is at 5 ms), seconds 1..599 one tick,
    # 600..1740 three ticks (the row at exactly 00:10:00 is seen by the sample stamped 00:10:00); the change at
    # 00:29:30 falls in the last minute and isn't seen
    assert out["n"][0] == 1740
    assert out["mean"][0] == pytest.approx((599 * hs1 + 1141 * hs3) / 1740)
    assert out["median"][0] == pytest.approx(hs3)
    assert out["t"][0] == DAY0 + HALF
    # the 01:00 point sees the 0.50 spread held since 00:29:30
    assert out["mean"][1] == pytest.approx(0.5 / 200.5)
    assert qa["tick_units"] == 2_000_000 and qa["rows"] == 3


def test_reducer_is_order_free_across_and_inside_chunks():
    rng = np.random.default_rng(1)
    k = np.sort(rng.choice(np.arange(1, DAYMS, 7), 4000, replace=False))
    bid = 50.0 + np.round(rng.normal(0, 0.5, len(k)), 2)
    ask = bid + 0.01 * rng.integers(1, 5, len(k))
    t = DAY0 + k
    ref, _ = sp.reduce_ticker([(t, bid, ask)], DAY0)
    # two time-sorted halves interleaved row by row (BTCUSDT 2024-02-16), read in uneven chunks
    h = len(t) // 2
    order = np.ravel(np.column_stack([np.arange(h), np.arange(h, 2 * h)]))
    tt, bb, aa = t[order], bid[order], ask[order]
    chunks = [(tt[a:b], bb[a:b], aa[a:b]) for a, b in ((0, 777), (777, 2500), (2500, len(tt)))]
    got, qa = sp.reduce_ticker(chunks, DAY0)
    assert qa["disorder"] > 0
    for key in ("n", "mean", "median", "p90"):
        np.testing.assert_allclose(got[key], ref[key], rtol=1e-12, equal_nan=True)


def test_crossed_book_is_unknown_until_the_next_good_row_and_other_days_are_dropped():
    rows = _stream([(-5_000, 1.0, 1.1), (0, 100.0, 100.02), (5 * MIN, 100.0, 99.99), (8 * MIN, 100.0, 100.02),
                    (DAYMS + 5, 1.0, 1.1)])
    out, qa = sp.reduce_ticker([rows], DAY0)
    assert qa["crossed"] == 1 and qa["outside_day"] == 2
    assert out["n"][0] == 1741 - 180                    # 05:00 to 07:59 crossed: 180 seconds without a state
    assert out["mean"][0] == pytest.approx(0.02 / 200.02)


# ---------------------------------------------------------------------------------------------- zip reader
def _ticker_zip(path, t, b, a, header=True, extra=""):
    df = pd.DataFrame({"update_id": np.arange(len(t)), "best_bid_price": b, "best_bid_qty": 1.0,
                       "best_ask_price": a, "best_ask_qty": 1.0, "transaction_time": t, "event_time": t + 3})
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=header)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(path.name[:-4] + ".csv", buf.getvalue() + extra)
        if extra == "two members":
            z.writestr("other.csv", "x")
    path.with_suffix(".zip.ok").write_text("x")


def test_zip_reader_with_and_without_header_and_its_guards(tmp_path):
    t, b, a = _stream([(1_000, 10.0, 10.01), (90_000, 10.0, 10.03)])
    for header in (True, False):
        p = tmp_path / f"AAAUSDT-bookTicker-{DAY}.zip"
        _ticker_zip(p, t, b, a, header)
        got = list(sp.iter_ticker(p, chunk_rows=1))
        assert len(got) == 2 and got[1][0][0] == t[1] and got[0][2][0] == 10.01
    bad = tmp_path / f"BBBUSDT-bookTicker-{DAY}.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("BBBUSDT.csv", "a,b,c\n1,2,3\n")
    with pytest.raises(ValueError, match="header"):
        list(sp.iter_ticker(bad))
    two = tmp_path / f"CCCUSDT-bookTicker-{DAY}.zip"
    _ticker_zip(two, t, b, a, extra="two members")
    with pytest.raises(ValueError, match="members"):
        list(sp.iter_ticker(two))
    # a bad file is skipped and listed by the pass, not raised
    q = sp.build_ticker(coins=["BBBUSDT"], workers=1, folder=tmp_path, root=tmp_path / "out", log=lambda *a, **k: None)
    assert q["tasks"] == 0                                  # no .ok marker, not listed
    (tmp_path / f"BBBUSDT-bookTicker-{DAY}.zip.ok").write_text("x")
    q = sp.build_ticker(coins=["BBBUSDT"], workers=1, folder=tmp_path, root=tmp_path / "out", log=lambda *a, **k: None)
    assert q["built"] == 0 and len(q["bad"]) == 1


# ---------------------------------------------------------------------------------------------- kline inputs
def _bars(start, n, step, price=lambda i: 2.0 + 0.001 * (i % 7), rng=0.002):
    o = start + step * np.arange(n, dtype=np.int64)
    c = np.array([price(i) for i in range(n)])
    return pd.DataFrame({"open_time": o, "high": c * (1 + rng), "low": c * (1 - rng), "close": c})


def test_bar_inputs_read_only_bars_closed_by_P_minus_one_minute():
    P = np.array([DAY0 + 20 * HALF], np.int64)              # 10:00
    m = _bars(DAY0, 1440, MIN)
    price, vol = sp.bar_features(m, P, "1m")
    # the last bar used opens at 09:58 and closes at 09:58:59.999
    assert price[0] == m.loc[m["open_time"] == P[0] - 2 * MIN, "close"].iloc[0]
    assert vol[0] == pytest.approx(np.log(1.002 / 0.998) / np.sqrt(4 * np.log(2)))
    later = m.copy()
    later.loc[later["open_time"] >= P[0] - MIN, ["high", "low", "close"]] *= np.array([3.0, 0.5, 2.0])
    assert sp.bar_features(later, P, "1m") == (price, vol)
    h = _bars(DAY0 - 2 * DAYMS, 72, HOUR)
    hp, hv = sp.bar_features(h, P, "1h")
    assert hp[0] == h.loc[h["open_time"] == P[0] - 2 * HOUR, "close"].iloc[0]   # 08:00 bar, closed 08:59:59.999
    h2 = h.copy()
    h2.loc[h2["open_time"] >= P[0] - HOUR, ["high", "low", "close"]] *= 5.0
    assert sp.bar_features(h2, P, "1h") == (hp, hv)
    # too few bars in the window (09:30 to 09:39 only): no volatility, but the 09:39 close is recent enough
    p_short, v_short = sp.bar_features(m.iloc[:580], P, "1m")
    assert np.isnan(v_short[0]) and p_short[0] == m["close"].iloc[579]
    # nothing in the last 30 minutes: no price either
    assert np.isnan(sp.bar_features(m.iloc[:560], P, "1m")[0][0])


def _kline_zip(path, bars, ok=True):
    rows = [f"{o},{c},{h},{lo},{c},1,{o + MIN - 1},1,1,1,1,0" for o, h, lo, c in
            zip(bars["open_time"], bars["high"], bars["low"], bars["close"])]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.name[:-4] + ".csv", "\n".join(rows) + "\n")
    if ok:
        (path.parent / (path.name + ".ok")).write_text("x")


def test_1m_reads_daily_files_where_the_monthly_file_is_missing(tmp_path, monkeypatch):
    mon, day = tmp_path / "m", tmp_path / "d"
    mon.mkdir(), day.mkdir()
    monkeypatch.setattr(sp, "K1M_MONTHLY", mon)
    monkeypatch.setattr(sp, "K1M_DAILY", day)
    nov30 = int(pd.Timestamp("2026-11-30", tz="UTC").value // 10**6)
    dec1, dec2 = nov30 + DAYMS, nov30 + 2 * DAYMS
    _kline_zip(mon / "XUSDT-1m-2026-11.zip", _bars(nov30 - 29 * DAYMS, 30 * 1440, MIN))
    _kline_zip(day / "XUSDT-1m-2026-12-01.zip", _bars(dec1, 1440, MIN, price=lambda i: 3.0))
    _kline_zip(day / "XUSDT-1m-2026-12-02.zip", _bars(dec2, 1440, MIN, price=lambda i: 4.0), ok=False)  # unverified
    got = sp.read_klines("XUSDT", "1m", nov30 + DAYMS - 10 * MIN, dec2 + 10 * MIN)
    assert len(got) == 10 + 1440                     # Nov from the monthly file, 1 Dec daily, 2 Dec not verified
    assert got["close"].iloc[-1] == 3.0 and got["open_time"].is_monotonic_increasing
    _kline_zip(mon / "XUSDT-1m-2026-12.zip", _bars(dec1, 2 * 1440, MIN, price=lambda i: 5.0))
    got = sp.read_klines("XUSDT", "1m", dec1, dec2 + 10 * MIN)
    assert len(got) == 1440 + 10 and set(got["close"]) == {5.0}   # a monthly file wins over the daily ones


def test_daily_tick_uses_only_the_days_before():
    h = _bars(DAY0 - 8 * DAYMS, 9 * 24, HOUR, price=lambda i: 2.0 + 0.001 * (i % 40), rng=0.0)
    h["high"] += 0.003                                       # every price on the 0.001 grid
    h["low"] -= 0.002
    ticks = sp.daily_ticks(h, np.array([DAY0], np.int64))
    assert ticks[0] == 100_000                               # 0.001
    # a coarser grid on the day itself changes nothing
    h2 = h.copy()
    h2.loc[h2["open_time"] >= DAY0, ["high", "low", "close"]] = 2.5
    assert sp.daily_ticks(h2, np.array([DAY0], np.int64))[0] == 100_000
    # too few distinct prices: unknown
    flat = _bars(DAY0 - 8 * DAYMS, 9 * 24, HOUR, price=lambda i: 2.0 + 0.01 * (i % 3), rng=0.0)
    assert np.isnan(sp.daily_ticks(flat, np.array([DAY0], np.int64))[0])


# ---------------------------------------------------------------------------------------------- fit
def _synthetic_sample(seed=3, coins=12, days=6, beta=(4.0, 0.6, -0.25, 0.4)):
    # tick/price is kept small enough that half a tick never binds, so the floor doesn't bend the fit
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(coins):
        u = rng.normal(0, 0.3)
        for d in range(days):
            for j in range(20):
                tp, d1, vol = 10 ** rng.uniform(-7, -6), 10 ** rng.uniform(5, 8), 10 ** rng.uniform(-3.5, -2)
                y = beta[0] + beta[1] * np.log(tp) + beta[2] * np.log(d1) + beta[3] * np.log(vol) + u
                rows.append({"coin": f"C{c}USDT", "date": f"2023-0{5 + d % 4}-{10 + d}", "t": j,
                             "month": f"2023-0{5 + d % 4}", "mean": np.exp(y + rng.normal(0, 0.1)),
                             "tick_units": 1.0, "price_1h": 1e-8 / tp, "d1": d1, "vol_1h": vol, "true_u": u})
    return pd.DataFrame(rows)


def test_fit_recovers_the_coefficients_and_coin_offsets():
    df = _synthetic_sample()
    m = sp.fit(df, "1h")
    assert m["beta"][1] == pytest.approx(0.6, abs=0.03)
    assert m["beta"][2] == pytest.approx(-0.25, abs=0.02)
    assert m["beta"][3] == pytest.approx(0.4, abs=0.03)
    u = df.groupby("coin")["true_u"].first()
    est = pd.Series(m["offsets"])
    centred = (u - u.mean()) - (est - est.mean())
    assert centred.abs().max() < 0.05
    assert m["smear"] == pytest.approx(np.exp(0.1 ** 2 / 2), rel=0.02)
    hs, ok = sp.predict(m, df)
    assert ok.all() and np.median(np.abs(np.log(hs / df["mean"]))) < 0.12


def test_prediction_never_goes_below_half_a_tick_and_missing_inputs_are_not_predicted():
    m = {"variant": "1h", "beta": [-30.0, 0.0, 0.0, 0.0], "offsets": {}, "smear": 1.0}
    df = pd.DataFrame({"coin": ["A", "A"], "tick_units": [1_000.0, 1_000.0], "price_1h": [0.5, 0.5],
                       "d1": [1e6, np.nan], "vol_1h": [1e-3, 1e-3]})
    hs, ok = sp.predict(m, df)
    assert ok.tolist() == [True, False]
    assert hs[0] == pytest.approx(0.5 * 1e-5 / 0.5)


def test_one_day_coin_moves_less_than_a_ten_day_coin():
    rng = np.random.default_rng(5)
    rows = [{"coin": f"C{c}", "date": d, "r": rng.normal(rng.normal(0, 0.3) if d == 0 else 0, 0.4)}
            for c in range(2, 30) for d in range(8)]
    rows += [{"coin": "ONE", "date": 0, "r": 1.0}] + [{"coin": "TEN", "date": d, "r": 1.0 + 0.4 * (-1) ** d}
                                                      for d in range(10)]
    off, sigma2, tau2 = sp.coin_offsets(pd.DataFrame(rows))
    assert sigma2 > 0 and tau2 > 0
    assert 0 < off["ONE"] < off["TEN"] < 1.0
    assert off["ONE"] == pytest.approx(tau2 / (tau2 + sigma2))


# ---------------------------------------------------------------------------------------------- labels in cost()
def _write_table(root, local, month, t, hs, src):
    p = sp.table_path(root, local, month)
    p.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(p, meta=np.array(json.dumps({"version": sp.MODEL_VERSION})), t=np.asarray(t, np.int64),
                        hs=np.asarray(hs, float), src=np.asarray(src, np.int8),
                        tick_price=np.zeros(len(t), np.float32))


def test_half_spread_reads_the_point_before_T_with_its_label(tmp_path):
    sp._TABLES.clear()
    t = DAY0 + HALF * np.arange(1, 5)
    _write_table(tmp_path, "AAAUSDT", DAY[:7], t, [1e-4, 2e-4, 3e-4, 4e-4], [2, 1, 0, 1])
    assert sp.half_spread("AAAUSDT", DAY0 + HALF + 29 * MIN, tmp_path) == (1e-4, "measured")
    assert sp.half_spread("AAAUSDT", DAY0 + 2 * HALF, tmp_path) == (2e-4, "fitted")
    assert sp.half_spread("AAAUSDT", DAY0 + 3 * HALF + 5, tmp_path) == (3e-4, "floor")
    assert sp.half_spread("AAAUSDT", DAY0 + 40 * HALF, tmp_path) == (bk.HALF_SPREAD_FLOOR, "floor")   # no point
    assert sp.half_spread("ZZZUSDT", DAY0 + 2 * HALF, tmp_path) == (bk.HALF_SPREAD_FLOOR, "floor")    # no table


def test_cost_uses_the_applied_half_spread(tmp_path, monkeypatch):
    sp._TABLES.clear()
    monkeypatch.setattr(bk, "slippage", lambda *a, **k: 1e-5)
    _write_table(tmp_path, "AAAUSDT", DAY[:7], [DAY0 + HALF], [0.7e-4], [1])
    c = bk.cost("AAAUSDT", DAY0 + HALF + MIN, "buy", 1_000, spread_root=tmp_path)
    assert (c.half_spread, c.spread_source, c.spread_measured) == (0.7e-4, "fitted", False)
    assert c.total == pytest.approx(0.0005 + 0.7e-4 + 1e-5)
    c = bk.cost("AAAUSDT", DAY0 + 5 * HALF, "buy", 1_000, spread_root=tmp_path)
    assert (c.half_spread, c.spread_source) == (bk.HALF_SPREAD_FLOOR, "floor")
