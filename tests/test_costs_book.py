"""lmap.costs.book on synthetic books only (no real data): the closed-form walk, no lookahead, the table rules, and
agreement with volbot3's cache reducer."""
import io
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from lmap.costs import book as bk

DAY = "2024-06-03"
DAY0 = int(pd.Timestamp(DAY, tz="UTC").value // 10**6)
MIN = 60_000


def _numeric_walk(p, d, q, n=200_000):
    """The average offset by brute force: n equal slices of q, each filled at the curve's offset."""
    xs = np.concatenate([[0.0], np.asarray(p, float) / 100])
    ds = np.concatenate([[0.0], np.asarray(d, float)])
    qs = (np.arange(n) + 0.5) / n * q
    return float(np.interp(qs, ds, xs).mean())


# ---------------------------------------------------------------------------------------------- walk
def test_walk_first_band_is_the_plans_formula():
    # MANA asks on 3 Jun 2024 (docs/data-plan.md): 0.51M within 1% -> 1,000 USDT about 0.1 bp, 10,000 about 1 bp
    assert bk.walk([1.0], [510_000], 1_000) == pytest.approx(0.5 * 1_000 / 510_000 * 0.01)
    assert bk.walk([1.0], [510_000], 10_000) * 1e4 == pytest.approx(0.98, abs=0.01)


def test_walk_matches_brute_force_across_bands():
    p, d = [0.2, 1, 2, 3, 4, 5], [50_000, 400_000, 900_000, 1_300_000, 1_600_000, 2_000_000]
    for q in (10_000, 50_000, 300_000, 1_000_000, 1_999_999):
        assert bk.walk(p, d, q) == pytest.approx(_numeric_walk(p, d, q), rel=1e-6)


def test_walk_beyond_the_last_level_does_not_fit_and_flat_bands_hold_nothing():
    assert bk.walk([1, 5], [100, 200], 201) is None
    assert bk.walk([1, 5], [100, 200], 0) == 0.0
    # 2% holds no more than 1% (a lower median): the dollars past 100 fill from 2% on
    flat = bk.walk([1, 2, 3], [100, 90, 200], 150)
    assert flat == pytest.approx(_numeric_walk([1, 2, 3], [100, 100, 200], 150), rel=1e-4)
    assert flat > bk.walk([1, 3], [100, 200], 150)


# ---------------------------------------------------------------------------------------------- table rules
def _book(stamps_ms, depth_at, levels=(-5, -4, -3, -2, -1, 1, 2, 3, 4, 5)):
    """Rows (t, pct, notional) for each stamp; depth_at(t, level) gives the cumulative notional."""
    t, pct, nt = [], [], []
    for s in stamps_ms:
        for lv in levels:
            t.append(s)
            pct.append(float(lv))
            nt.append(depth_at(s, lv))
    return np.array(t, np.int64), np.array(pct), np.array(nt, float)


def _stamps_every_30s(day0=DAY0):
    return day0 + np.arange(0, 86_400_000, 30_000)


def _wiggle(x):
    """-1, 0, +1 USDT in turn: a real book changes between snapshots (an unchanged one reads as stuck), and over a
    window the median of the wiggle is exactly 0."""
    return float((x // 30_000) % 3) - 1.0


def test_reduce_window_and_day_rules():
    s = _stamps_every_30s()
    t, pct, nt = _book(s, lambda x, lv: 1000.0 * abs(lv) + (x - DAY0) / 1e6)
    # one row from the next day and one from the day before: both left out
    t = np.concatenate([t, [DAY0 + 86_400_000 + 5_000, DAY0 - 5_000]])
    pct = np.concatenate([pct, [1.0, 1.0]])
    nt = np.concatenate([nt, [1e12, 1e12]])
    tab, qa = bk.reduce_file(t, pct, nt, DAY0)
    assert qa["outside_day"] == 2
    j1 = int(np.flatnonzero(bk.LEVELS == 1.0)[0])
    P = DAY0 + 10 * bk.HALF_MS                           # 05:00
    i = int(np.searchsorted(tab["t"], P))
    in_win = s[(s >= P - bk.HALF_MS) & (s <= P - MIN)]  # [04:30, 04:59]
    assert tab["cnt"][i, j1] == len(in_win) == 59
    assert tab["med"][i, j1] == pytest.approx(np.median(1000.0 + (in_win - DAY0) / 1e6))
    assert tab["t"][0] == DAY0 + bk.HALF_MS and tab["t"][-1] == DAY0 + 86_400_000   # 00:30 .. next 00:00
    assert qa["in_last_minute"] == 48 * 10               # the :29:30 and :59:30 stamps, one per half hour, 10 levels


def test_duplicates_last_row_wins_negative_is_empty_unknown_level_counted():
    s = DAY0 + np.arange(0, bk.HALF_MS - MIN + 1, 30_000)   # 00:00 .. 00:29:00, all in the 00:30 window
    t, pct, nt = _book(s, lambda x, lv: 100.0 * abs(lv))     # 1% and 2% differ, else the side would read as frozen
    t = np.concatenate([t, [s[0], s[1], s[2]]])
    pct = np.concatenate([pct, [1.0, 2.0, 0.7]])
    nt = np.concatenate([nt, [10_000.0, -5.0, 1.0]])         # a later duplicate, a negative duplicate, a stray level
    tab, qa = bk.reduce_file(t, pct, nt, DAY0)
    j1, j2 = (int(np.flatnonzero(bk.LEVELS == v)[0]) for v in (1.0, 2.0))
    assert qa["duplicates"] == 2 and qa["unknown_level"] == 1 and qa["empty_notional"] == 1
    assert tab["cnt"][0, j1] == len(s) and tab["cnt"][0, j2] == len(s) - 1
    assert tab["med"][0, j1] == 100.0                         # median: one 10,000 among 59 values of 100


# ---------------------------------------------------------------------------------------------- files and reading
def _zip(path, t, pct, nt, header=True):
    stamps = pd.to_datetime(t, unit="ms", utc=True).strftime("%Y-%m-%d %H:%M:%S")
    df = pd.DataFrame({"timestamp": stamps, "percentage": pct, "depth": nt / 100.0, "notional": nt})
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=header)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(path.name[:-4] + ".csv", buf.getvalue())
    path.with_suffix(".zip.ok").write_text("x")


def _table(tmp_path, depth_at, coin="AAAUSDT", header=True):
    folder, root = tmp_path / "raw", tmp_path / "derived"
    folder.mkdir(parents=True, exist_ok=True)
    t, pct, nt = _book(_stamps_every_30s(), depth_at, levels=tuple(bk.LEVELS))
    _zip(folder / f"{coin}-bookDepth-{DAY}.zip", t, pct, nt, header)
    bk._month_table.cache_clear()
    q = bk.build(coins=[coin], workers=1, folder=folder, root=root, log=lambda *_: None)
    return q, root


def test_build_and_slippage_read_the_point_before_T(tmp_path):
    q, root = _table(tmp_path, lambda x, lv: 1e6 * abs(lv) + _wiggle(x), header=False)
    assert q["built"] == 1 and not q["bad_files"]
    T = DAY0 + 10 * bk.HALF_MS + 17 * MIN                   # 05:17 -> the 05:00 point
    w = bk.slippage("AAAUSDT", T, "buy", 50_000, root)
    assert w == pytest.approx(bk.walk([0.2, 1, 2, 3, 4, 5], [2e5, 1e6, 2e6, 3e6, 4e6, 5e6], 50_000))
    c = bk.cost("AAAUSDT", pd.Timestamp(T, unit="ms"), "sell", 50_000, root)
    assert c.fee == 0.0005 and c.half_spread == 0.0002 and not c.spread_measured
    assert c.total == pytest.approx(0.0007 + w)
    assert bk.slippage("AAAUSDT", T, "buy", 6e6, root) is None          # beyond 5%
    assert bk.slippage("AAAUSDT", DAY0 + 20 * 86_400_000, "buy", 1, root) is None   # no table that day
    # the 00:00 point of the next day lives in this day's file and month
    assert bk.point("AAAUSDT", DAY0 + 86_400_000, root) is not None
    # a second build is a no-op: the month is fresh
    assert bk.build(coins=["AAAUSDT"], workers=1, folder=tmp_path / "raw", root=root, log=lambda *_: None)["fresh"] == 1


def test_no_lookahead_rows_in_the_last_minute_or_later_change_nothing(tmp_path):
    T = DAY0 + 10 * bk.HALF_MS                               # 05:00 exactly; its window is [04:30:00, 04:59:00]
    base = lambda x, lv: 1e6 * abs(lv) + _wiggle(x)          # noqa: E731
    _, r1 = _table(tmp_path / "a", base)
    later = lambda x, lv: base(x, lv) * (100.0 if x > T - MIN else 1.0)    # noqa: E731  from 04:59:30 on
    _, r2 = _table(tmp_path / "b", later)
    for side in ("buy", "sell"):
        assert bk.slippage("AAAUSDT", T, side, 3e6, r1) == bk.slippage("AAAUSDT", T, side, 3e6, r2)
        assert bk.slippage("AAAUSDT", T + 29 * MIN, side, 3e6, r1) == bk.slippage("AAAUSDT", T, side, 3e6, r2)
    # sanity: a change inside the window does move it
    inside = lambda x, lv: base(x, lv) * (100.0 if T - bk.HALF_MS <= x < T - MIN else 1.0)   # noqa: E731
    _, r3 = _table(tmp_path / "c", inside)
    assert bk.slippage("AAAUSDT", T, "buy", 3e6, r3) != bk.slippage("AAAUSDT", T, "buy", 3e6, r1)


def test_fewer_than_30_snapshots_leave_a_level_out():
    s = DAY0 + np.arange(0, 20 * 30_000, 30_000)             # 20 snapshots in the 00:30 window
    t, pct, nt = _book(s, lambda x, lv: 1e6 * abs(lv))
    tab, _ = bk.reduce_file(t, pct, nt, DAY0)
    assert tab["cnt"].max() == 20                            # kept in the table, rejected when read


# ---------------------------------------------------------------------------------------------- frozen and stuck sides
P5, P6 = DAY0 + 10 * bk.HALF_MS, DAY0 + 12 * bk.HALF_MS     # 05:00 and 06:00; windows [04:30, 04:59], [05:30, 05:59]
CLEAN = bk.walk([0.2, 1, 2, 3, 4, 5], [2e5, 1e6, 2e6, 3e6, 4e6, 5e6], 50_000)


def _in(x, P, n=60):
    """x among the first n stamps from P - 30 min (60 = the whole half hour)."""
    return P - bk.HALF_MS <= x < P - bk.HALF_MS + n * 30_000


def test_frozen_side_leaves_the_median_and_a_mostly_frozen_window_is_unmeasured(tmp_path):
    # Vision's fault: the bids' 1% and 2% stick at one small value (XRPUSDT on 2 Aug 2025: 100 USDT); asks normal
    def book(x, lv):
        if lv in (-1, -2) and (_in(x, P5) or _in(x, P6, 10)):
            return 100.0
        return 1e6 * abs(lv) + _wiggle(x)

    _, root = _table(tmp_path, book)
    assert bk.slippage("AAAUSDT", P5, "sell", 50_000, root) is None     # all 59 window snapshots frozen
    assert bk.slippage("AAAUSDT", P5, "buy", 50_000, root) == CLEAN     # the other side is fine
    med, cnt, ok = bk.point("AAAUSDT", P6, root)                        # 10 of 59 frozen: left out, the rest counts
    jm1, jm5 = (int(np.flatnonzero(bk.LEVELS == v)[0]) for v in (-1.0, -5.0))
    assert ok.all() and cnt[jm1] == 49 and cnt[jm5] == 49 and med[jm1] == 1e6
    assert bk.slippage("AAAUSDT", P6, "sell", 50_000, root) == CLEAN
    # the fault list for every coin: 70 of 2,880 bid snapshots frozen that day
    out = bk.faults(root, share=0.01)
    assert out["coin_days_frozen"] == 1
    row = pd.read_csv(root / "faults.csv").iloc[0]
    assert row["day"] == DAY and row["frozen_bid"] == round(70 / 2880, 4) and row["frozen_ask"] == 0


def test_stuck_side_is_unmeasured_and_a_short_stuck_run_is_not(tmp_path):
    # the same fault after the 2% value came back (ETHUSDT on 26 Aug 2025: bid 1% at 46,111 USDT for hours)
    def book(x, lv):
        if lv == -1 and (_in(x, P5) or _in(x, P6, 20)):
            return 46_111.0
        return 1e6 * abs(lv) + _wiggle(x)

    _, root = _table(tmp_path, book)
    assert bk.slippage("AAAUSDT", P5, "sell", 50_000, root) is None     # 58 of 59 stuck
    assert bk.slippage("AAAUSDT", P5, "buy", 50_000, root) == CLEAN
    assert bk.point("AAAUSDT", P6, root)[2].all()                       # 19 of 59 stuck: still measured
    assert bk.slippage("AAAUSDT", P6, "sell", 50_000, root) is not None


def test_an_older_table_is_refused_not_misread(tmp_path):
    _, root = _table(tmp_path, lambda x, lv: 1e6 * abs(lv) + _wiggle(x))
    path = bk.path_for(root, "AAAUSDT", DAY[:7])
    arrays, meta = bk.read_month(path)
    np.savez_compressed(path, meta=np.array(json.dumps({**meta, "version": 1})), **arrays)
    bk._month_table.cache_clear()
    with pytest.raises(RuntimeError, match="version 1"):
        bk.slippage("AAAUSDT", P5, "buy", 50_000, root)


# ---------------------------------------------------------------------------------------------- volbot3 agreement
def test_agrees_with_volbot3_reducer_on_one_and_two_percent():
    from lmap.volbot3 import cache as vc

    rng = np.random.default_rng(7)
    s = _stamps_every_30s()
    s = s[rng.random(len(s)) > 0.15]                          # gaps
    t, pct, nt = _book(s, lambda x, lv: float(rng.lognormal(12, 1)) * abs(lv), levels=tuple(bk.LEVELS))
    extra = rng.choice(len(t), 400, replace=False)            # duplicates with other values, some negative
    t = np.concatenate([t, t[extra], [DAY0 - 1000, DAY0 + 86_400_000]])
    pct = np.concatenate([pct, pct[extra], [1.0, -1.0]])
    nt = np.concatenate([nt, rng.normal(1e5, 2e5, len(extra)), [5.0, 5.0]])
    mine, _ = bk.reduce_file(t, pct, nt, DAY0)
    df = pd.DataFrame({"t": t, "pct": pct, "depth": nt / 100, "notional": nt})
    theirs, _ = vc.reduce_book_file(df, DAY0, "cumulative", [float(x) for x in bk.LEVELS])
    cols = [int(np.flatnonzero(bk.LEVELS == v)[0]) for v in (1.0, 2.0, -1.0, -2.0)]
    rows = np.searchsorted(mine["t"], theirs["t"])
    assert (mine["t"][rows] == theirs["t"]).all()
    np.testing.assert_allclose(mine["med"][rows][:, cols], theirs["med"], rtol=1e-12, equal_nan=True)
    assert (mine["cnt"][rows][:, cols] == theirs["cnt"]).all()
