"""No lookahead: features at decision time tau must not change when anything after tau changes.

1. Perturb every input stamped at or after tau (bars opening >= tau, OI snapshots taken >= tau,
   funding settled >= tau) and rebuild from scratch: every feature at every decision time <= tau
   is bit-identical, while the forward-looking labels do change (so the perturbation was real).
2. The one-bar safety lag: the bar [tau-5m, tau) may set the price p (its close) and the 24h range,
   but its VWAP, taker share, mark range and its OI snapshot must not reach the map at tau.
3. Refits: predictions for a quarter do not move when outcomes that resolved after its start change.
"""
import numpy as np
import pandas as pd
import pytest

from lmap.build import BAR_MS, build_features, ms
from lmap.config import assumption_sets, load_config, load_prereg
from lmap.evaluate import fit_logit, oos_predict, predict_logit, quarter_starts, training_mask

H1_FEATURES = ["p", "status", "up", "down", "a", "b", "p0_up", "mass_up", "mass_down"]
H1_LABELS = ["outcome", "y_up_first", "t_res"]
H2_LABELS = ["y_range24", "t_res"]
START = ms("2024-03-01")
DAYS = 16


def make_inputs(seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    n = DAYS * 288
    t = START - 8 * 288 * BAR_MS + np.arange(n) * BAR_MS     # 8 days of history before the first sample
    r = rng.normal(0, 0.0025, n)
    close = 30_000 * np.exp(np.cumsum(r))
    open_ = np.concatenate([[30_000.0], close[:-1]])
    wig = np.abs(rng.normal(0, 0.0012, (2, n)))
    high = np.maximum(open_, close) * np.exp(wig[0])
    low = np.minimum(open_, close) * np.exp(-wig[1])
    vol = rng.uniform(50, 500, n)
    vwap = (open_ + close) / 2
    tbs = rng.uniform(0.3, 0.7, n)
    f = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": vol,
                      "quote_volume": vwap * vol, "taker_buy_volume": vol * tbs, "vwap": vwap, "tbs": tbs,
                      "mark_high": high * 0.9999, "mark_low": low * 1.0001, "mark_close": close,
                      "oi_end": 60_000 * np.exp(np.cumsum(rng.normal(0.0002, 0.003, n)))},
                     index=pd.Index(t.astype(np.int64), name="t"))
    ft = np.arange(t[0] - t[0] % (8 * 3_600_000), t[-1], 8 * 3_600_000, dtype=np.int64)
    fu = pd.DataFrame({"calc_time": ft, "rate": rng.normal(0.0001, 0.0002, len(ft))})
    return f, fu


@pytest.fixture(scope="module")
def setup():
    pre = load_prereg()
    pre = {**pre, "h1": {**pre["h1"], "notable_ratio": 1.5}}   # more cluster pairs on a short synthetic path
    params = dict(assumption_sets(load_config())[4], name="t")  # high leverage: clusters near price
    f, fu = make_inputs()
    end = int(f.index[-1]) + BAR_MS
    return pre, params, f, fu, end


def build(f, fu, params, pre, end):
    h1, h2, _ = build_features(f, fu, params, pre, START, end)
    return h1.set_index("tau"), h2.set_index("tau")


def assert_same(a: pd.DataFrame, b: pd.DataFrame, cols, upto: int):
    a, b = a.loc[a.index <= upto, cols], b.loc[b.index <= upto, cols]
    assert len(a) and a.index.equals(b.index)
    pd.testing.assert_frame_equal(a, b, check_exact=True)


@pytest.mark.parametrize("day,hour", [(3, 0), (5, 4), (6, 12)])
def test_features_ignore_everything_from_tau_on(setup, day, hour):
    pre, params, f, fu, end = setup
    tau = START + day * 86_400_000 + hour * 3_600_000
    h1, h2 = build(f, fu, params, pre, end)
    assert (h1.loc[h1.index <= tau, "status"] == "sample").sum() >= 3, "fixture too weak: no cluster pairs"

    rng = np.random.default_rng(day)
    g, gu = f.copy(), fu.copy()
    after = g.index >= tau                                   # bars opening at or after tau
    for c in ["open", "high", "low", "close", "vwap", "mark_high", "mark_low", "mark_close"]:
        g.loc[after, c] *= np.exp(rng.normal(0, 0.03, after.sum()))
    g.loc[after, "tbs"] = rng.uniform(0, 1, after.sum())
    g.loc[after, "volume"] *= 3
    snap_after = g.index + BAR_MS >= tau                     # OI snapshots taken at or after tau
    g.loc[snap_after, "oi_end"] *= np.exp(rng.normal(0, 0.05, snap_after.sum()))
    gu.loc[gu["calc_time"] >= tau, "rate"] *= -7
    k1, k2 = build(g, gu, params, pre, end)

    assert_same(h1, k1, H1_FEATURES, tau)
    feats2 = [c for c in h2.columns if c not in H2_LABELS]
    assert_same(h2, k2, feats2, tau)
    # positive control: labels look forward, so some of them must have changed
    before1 = h1.index <= tau
    a, b = h1.loc[before1, H1_LABELS].astype(str), k1.loc[before1, H1_LABELS].astype(str)
    changed = (a != b).any(axis=1)
    changed2 = ~(h2.loc[h2.index <= tau, "y_range24"].eq(k2.loc[k2.index <= tau, "y_range24"]))
    assert changed.any() or changed2.any()


def test_safety_lag_last_bar_never_reaches_the_map(setup):
    pre, params, f, fu, end = setup
    tau = START + 4 * 86_400_000                             # a daily (H1 + H2) decision time
    h1, h2 = build(f, fu, params, pre, end)
    k = int(np.searchsorted(f.index, tau - BAR_MS))          # the bar [tau-5m, tau)
    g = f.copy()
    g.iloc[k, g.columns.get_loc("vwap")] *= 1.01
    g.iloc[k, g.columns.get_loc("tbs")] = 0.99
    g.iloc[k, g.columns.get_loc("mark_high")] *= 1.05
    g.iloc[k, g.columns.get_loc("mark_low")] *= 0.95
    g.iloc[k, g.columns.get_loc("oi_end")] *= 1.5            # the snapshot at tau
    k1, k2 = build(g, fu, params, pre, end)
    assert_same(h1, k1, H1_FEATURES, tau)
    assert_same(h2, k2, [c for c in h2.columns if c not in H2_LABELS], tau)

    # positive control: the snapshot at tau - 5m (end of the bar before) does reach the map
    g = f.copy()
    g.iloc[k - 1, g.columns.get_loc("oi_end")] *= 1.5
    k1, k2 = build(g, fu, params, pre, end)
    assert k2.loc[tau, "total_mass"] != h2.loc[tau, "total_mass"]


def test_oi_snapshot_lands_on_the_bar_it_closes():
    """load.assemble: the snapshot stamped T is oi_end of the bar [T - 5m, T). The tests above build on that
    convention (they perturb oi_end where index + 5m >= tau), so they cannot catch a shift in load.py itself.
    out/qa.json checks it on the real files (|dOI| vs volume peaks at lag 0); this pins the code."""
    from lmap.load import assemble

    t = ms("2024-03-01") + np.arange(6, dtype=np.int64) * BAR_MS
    kl = pd.DataFrame({c: np.full(len(t), 1.0) for c in
                       ["open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume"]}, index=t)
    mk = pd.DataFrame({c: np.full(len(t), 1.0) for c in ["high", "low", "close"]}, index=t)
    snap_t = np.concatenate([[t[0] - BAR_MS], t, [t[-1] + BAR_MS]])
    oi = pd.Series(1000.0 + np.arange(len(snap_t)), index=snap_t)          # a different value at every 5m mark
    f = assemble(kl, mk, oi, int(t[0]), int(t[-1]) + BAR_MS)
    np.testing.assert_array_equal(f["oi_end"].to_numpy(), oi.loc[t + BAR_MS].to_numpy())
    assert not np.array_equal(f["oi_end"].to_numpy(), oi.loc[t].to_numpy())   # a shift by one bar would show


def test_refit_uses_only_outcomes_resolved_before_the_quarter():
    rng = np.random.default_rng(3)
    n = 3000
    tau = np.sort(rng.integers(ms("2021-01-01"), ms("2023-01-01"), n)).astype(np.int64)
    t_res = tau + rng.integers(1, 7 * 86_400_000, n)
    x = rng.normal(size=n)
    y = (rng.uniform(size=n) < 1 / (1 + np.exp(-x))).astype(float)
    X = {"m": np.column_stack([np.ones(n), x])}
    usable = np.ones(n, bool)
    qs = quarter_starts(ms("2022-01-01"), ms("2023-01-01"))
    hi = ms("2023-01-01")
    base, _ = oos_predict(X, y, tau, t_res, usable, ms("2021-01-01"), qs, hi, fit_logit, predict_logit)
    for i, Q in enumerate(qs):
        Qn = qs[i + 1] if i + 1 < len(qs) else hi
        y2 = y.copy()
        late = t_res >= Q                                    # includes samples made before Q but resolved after
        assert (late & (tau < Q)).any()
        y2[late] = 1 - y2[late]
        p2, _ = oos_predict(X, y2, tau, t_res, usable, ms("2021-01-01"), qs, hi, fit_logit, predict_logit)
        q = (tau >= Q) & (tau < Qn)
        np.testing.assert_array_equal(base["m"][q], p2["m"][q])
        assert not training_mask(tau, t_res, usable, 0, Q)[late].any()
