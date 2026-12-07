"""Extra checks (src/lmap/extra.py): no lookahead in the two new inputs, and the statistics see a planted effect.

1. DVOL at tau ignores every hourly bar that ends after tau - 5m; the last bar that ended by then does count.
2. z_ls at tau ignores every metrics snapshot stamped after tau - 5m; the snapshot at tau - 5m does count.
3. Positive controls: a planted crowding effect gives positive Brier skill with c3 < 0; a planted DVOL effect
   is found by the DVOL context statistic.
4. Both statistics refit only on outcomes resolved before each quarter, and a set with under 30 scored samples
   never counts as support (both added by the double check of 28 Nov 2026).
"""
import json

import numpy as np
import pandas as pd
import pytest

from lmap.build import BAR_MS, ms
from lmap.config import load_prereg
from lmap.extra import HOUR, dvol_at, eval_h1_ls, eval_h2_dvol, ls_z_at, ls_z_series, read_dvol

DAY = 86_400_000


def dvol_frame(seed=1, start=ms("2024-01-01"), days=20):
    rng = np.random.default_rng(seed)
    t = np.arange(start, start + days * DAY, HOUR, dtype=np.int64)
    return pd.DataFrame({"t": t, "close": 50 * np.exp(np.cumsum(rng.normal(0, 0.01, len(t))))})


# The last tau has tau - 5m exactly on a bar end: that bar has ended and must count (pins searchsorted "right").
@pytest.mark.parametrize("tau", [ms("2024-01-05"), ms("2024-01-09") + 4 * HOUR, ms("2024-01-12") + 7 * HOUR + 30 * 60_000,
                                 ms("2024-01-07") + BAR_MS])
def test_dvol_ignores_bars_ending_after_tau_minus_5m(tau):
    dv = dvol_frame()
    times = np.arange(ms("2024-01-02"), ms("2024-01-19"), 4 * HOUR, dtype=np.int64)
    times = np.sort(np.append(times, tau))
    base = dvol_at(dv, times)
    g = dv.copy()
    late = g["t"] + HOUR > tau - BAR_MS                       # bars ending after tau - 5m
    g.loc[late, "close"] *= 3.0
    after = dvol_at(g, times)
    upto = times <= tau
    np.testing.assert_array_equal(base[upto], after[upto])
    assert not np.array_equal(base[~upto], after[~upto])       # the perturbation was real
    # positive control: the last bar that ended at or before tau - 5m sets the value at tau
    g = dv.copy()
    j = int(np.flatnonzero(~late)[-1])
    g.loc[j, "close"] *= 2.0
    k = int(np.flatnonzero(times == tau)[0])
    assert dvol_at(g, times)[k] == pytest.approx(base[k] + np.log(2.0))


def test_dvol_stale_or_missing_is_nan():
    dv = dvol_frame()
    tau = ms("2024-01-10")
    assert np.isfinite(dvol_at(dv, [tau])[0])
    gap = dv[(dv["t"] < tau - 8 * HOUR) | (dv["t"] >= tau)]  # last bar before tau ended 7 h earlier
    assert np.isnan(dvol_at(gap, [tau])[0])
    assert np.isnan(dvol_at(dv, [int(dv["t"].iloc[0])])[0])  # nothing ended before the first bar


def test_read_dvol_rejects_malformed_rows(tmp_path):
    rows = [[ms("2024-01-01") + i * HOUR, 50, 51, 49, 50 + i] for i in range(5)]
    rows += [[ms("2024-01-01"), 1, 1, 1, 60], ["x", 1, 2, 3, 4], [ms("2024-01-01") + 30, 1, 1, 1, 50], [1, 2, 3], True]
    (tmp_path / "page_000.json").write_text(json.dumps({"result": {"data": rows, "continuation": None}}))
    df, qa = read_dvol(tmp_path)
    assert len(df) == 5 and qa["malformed"] == 3 and qa["off_grid_or_out_of_range"] == 1
    assert df["close"].iloc[0] == 60.0                       # duplicate hour: the later row wins


def ratio_series(seed=2, start=ms("2024-01-01"), days=45):
    rng = np.random.default_rng(seed)
    t = np.arange(start, start + days * DAY, BAR_MS, dtype=np.int64)
    s = pd.Series(np.exp(0.3 + np.cumsum(rng.normal(0, 0.002, len(t)))), index=t)
    return s.drop(s.index[rng.choice(len(s), 300, replace=False)])   # some snapshots missing


@pytest.mark.parametrize("tau", [ms("2024-02-05"), ms("2024-02-07") + 4 * HOUR, ms("2024-02-10") + 20 * HOUR])
def test_ls_z_ignores_snapshots_after_tau_minus_5m(tau):
    s = ratio_series()
    s.loc[tau - BAR_MS] = s.iloc[-1]                          # make sure the snapshot at tau - 5m exists
    s = s.sort_index()
    times = np.sort(np.append(np.arange(ms("2024-02-01"), ms("2024-02-14"), 4 * HOUR, dtype=np.int64), tau))
    base = ls_z_at(ls_z_series(s), times)
    assert np.isfinite(base[times <= tau]).sum() >= 10
    g = s.copy()
    g[g.index > tau - BAR_MS] *= np.exp(np.random.default_rng(5).normal(0, 0.2, (g.index > tau - BAR_MS).sum()))
    after = ls_z_at(ls_z_series(g), times)
    upto = times <= tau
    np.testing.assert_array_equal(base[upto], after[upto])
    assert not np.allclose(base[~upto], after[~upto], equal_nan=True)
    # positive control: the snapshot stamped tau - 5m is the one z_ls at tau reads
    g = s.copy()
    g.loc[tau - BAR_MS] *= 1.5
    k = int(np.flatnonzero(times == tau)[0])
    assert ls_z_at(ls_z_series(g), times)[k] > base[k]
    g = s.drop(tau - BAR_MS)
    assert np.isnan(ls_z_at(ls_z_series(g), times)[k])       # missing snapshot: no value, no fallback


def test_ls_z_window_needs_80_percent():
    s = ratio_series(days=40)
    z = ls_z_series(s)
    first = z.first_valid_index()
    present = s.loc[:first].size
    assert present >= 6912 and s.loc[:first - BAR_MS].size < 6912


def synthetic_h1(n=4000, seed=4, effect=-1.2):
    """H1-like samples, 2021..2024, where crowding (z) pushes P(up first) down when effect < 0."""
    rng = np.random.default_rng(seed)
    tau = np.sort(rng.choice(np.arange(ms("2020-12-01"), ms("2024-12-31"), 4 * HOUR), n, replace=False)).astype(np.int64)
    a, b = rng.uniform(0.005, 0.05, n), rng.uniform(0.005, 0.05, n)
    p0 = b / (a + b)
    z = rng.normal(0, 1, n)
    lin = np.log(p0 / (1 - p0)) + effect * z
    y = (rng.uniform(size=n) < 1 / (1 + np.exp(-lin))).astype(float)
    mu, md = rng.uniform(1, 5, n), rng.uniform(1, 5, n)
    df = pd.DataFrame({"tau": tau, "status": "sample", "a": a, "b": b, "p0_up": p0, "mass_up": mu, "mass_down": md,
                       "outcome": "resolved", "y_up_first": y, "t_res": tau + rng.integers(1, 7 * DAY, n)})
    return df, z


def test_ls_statistic_finds_a_planted_crowding_effect():
    pre = load_prereg()
    pre = {**pre, "h1": {**pre["h1"], "bootstrap_reps": 300}}
    df, z = synthetic_h1()
    r = eval_h1_ls(df, z, pre, "train")
    assert r["skill_ls_vs_map"]["lo"] > 0 and r["sign_as_expected"] and r["supported"]
    r0 = eval_h1_ls(df, np.random.default_rng(9).normal(size=len(z)), pre, "train")   # unrelated z
    assert not r0["supported"]


def test_ls_set_with_under_30_samples_is_never_supported():
    """One held-out sample where the z_ls model wins: the one-sample interval has zero width and sits above zero,
    as for low_lev_taker in the real test scoring. The set is inconclusive, so it must not count as support."""
    pre = load_prereg()
    pre = {**pre, "h1": {**pre["h1"], "bootstrap_reps": 300}}
    df, z = synthetic_h1()
    one = df.iloc[[0]].copy()
    one["tau"] = ms("2025-02-03")
    one["t_res"] = one["tau"] + DAY
    one[["a", "b", "p0_up", "y_up_first"]] = [0.02, 0.02, 0.5, 0.0]   # crowded long, the long cluster below hit first
    r = eval_h1_ls(pd.concat([df, one], ignore_index=True), np.append(z, 3.0), pre, "test")
    assert r["n"] == 1 and r["skill_ls_vs_map"]["verdict"] == "beats baseline" and r["sign_as_expected"]
    assert r["inconclusive"] and not r["supported"]


def test_extra_refits_ignore_outcomes_resolved_after_the_quarter():
    """Both statistics: changing every outcome that resolved at or after Q leaves the fits for Q and earlier
    unchanged, and changes a later fit (positive control). Catches extra.py passing anything but t_res."""
    Q = ms("2023-04-01")
    pre = load_prereg()
    pre = {**pre, "h1": {**pre["h1"], "bootstrap_reps": 20}, "h2": {**pre["h2"], "bootstrap_reps": 20}}
    df, z = synthetic_h1()
    g = df.copy()
    late = g["t_res"] >= Q
    g.loc[late, "y_up_first"] = 1 - g.loc[late, "y_up_first"]
    a, b = eval_h1_ls(df, z, pre, "train")["coefficients"], eval_h1_ls(g, z, pre, "train")["coefficients"]
    df2, ldv = synthetic_h2()
    g2 = df2.copy()
    g2.loc[g2["t_res"] >= Q, "y_range24"] += 1.0
    c, d = eval_h2_dvol(df2, ldv, pre, "train")["coefficients"], eval_h2_dvol(g2, ldv, pre, "train")["coefficients"]
    q = str(pd.Timestamp(Q, unit="ms").date())
    for old, new, keys in ((a, b, ("map", "map_ls")), (c, d, ("controls6", "map6", "controls7", "map7"))):
        assert [r["quarter"] for r in old] == [r["quarter"] for r in new] and q in [r["quarter"] for r in old]
        for ro, rn in zip(old, new):
            if ro["quarter"] <= q:
                assert all(ro[k] == rn[k] for k in keys), ro["quarter"]
        assert any(ro[k] != rn[k] for ro, rn in zip(old, new) if ro["quarter"] > q for k in keys)


def synthetic_h2(seed=6):
    """H2-like daily rows, 2020-12..2024-12, where ln DVOL drives the target and the map term does nothing."""
    rng = np.random.default_rng(seed)
    tau = np.arange(ms("2020-12-01"), ms("2024-12-31"), DAY, dtype=np.int64)
    n = len(tau)
    ldv = np.log(50) + 0.4 * rng.normal(size=n)
    df = pd.DataFrame({"tau": tau, "c_range24": rng.normal(-3.5, 0.3, n), "c_rv7d": np.exp(rng.normal(-6, 0.2, n)),
                       "c_abs_funding": np.abs(rng.normal(0, 1e-4, n)), "c_sign_funding": np.sign(rng.normal(size=n)),
                       "c_oi_ratio": np.exp(rng.normal(0, 0.02, n)), "c_weekend": (np.arange(n) % 7 >= 5).astype(float),
                       "frac2": rng.uniform(0.01, 0.2, n), "t_res": tau + DAY})
    df["y_range24"] = -3.5 + 0.8 * (ldv - np.log(50)) + rng.normal(0, 0.1, n)
    ldv[tau < ms("2021-03-24")] = np.nan                     # DVOL starts later than the features
    return df, ldv


def test_dvol_context_finds_a_planted_dvol_effect():
    pre = load_prereg()
    pre = {**pre, "h2": {**pre["h2"], "bootstrap_reps": 300}}
    df, ldv = synthetic_h2()
    r = eval_h2_dvol(df, ldv, pre, "train")
    assert r["context_dvol_vs_six_controls"]["lo"] > 0
    assert r["map_vs_controls_dvol"]["verdict"] != "beats baseline"
    assert r["first_day"] >= "2022-01-01"
