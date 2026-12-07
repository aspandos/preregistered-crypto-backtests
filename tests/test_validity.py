"""Map validity helpers: the matched comparison recovers a planted effect, and a bar's crossing flag
uses only the map built from earlier bars (plus the bar's own open and mark range, by design)."""
import numpy as np
import pytest

from lmap.config import assumption_sets, load_config, load_prereg
from lmap.evaluate import power_h1
from lmap.validity import crossings, matched_effect

from test_lookahead import make_inputs


def test_matched_effect_recovers_planted_effect_despite_confounding():
    rng = np.random.default_rng(1)
    n = 40 * 288
    cell = rng.integers(0, 20, n)
    treat = rng.random(n) < 0.02 + 0.03 * (cell >= 15)       # treated bars sit in the big-bar cells
    y = cell * 2.0 + rng.normal(0, 1, n) + 1.0 * treat       # y grows with the cell; true effect = 1
    day = np.arange(n) // 288
    e = matched_effect(y, treat, cell, day, block_days=3, reps=300)
    naive = y[treat].mean() - y[~treat].mean()
    assert naive > 3                                           # the raw difference is mostly confounding
    assert abs(e["effect"] - 1.0) < 0.15 and e["lo"] < 1.0 < e["hi"]


def test_matched_effect_handles_no_treated_bars():
    e = matched_effect(np.ones(100), np.zeros(100, bool), np.zeros(100, int), np.arange(100) // 10)
    assert np.isnan(e["effect"]) and e["n_treated"] == 0


def test_crossing_flag_ignores_the_bar_and_later_oi_and_flow():
    pre = load_prereg()
    pre = {**pre, "h1": {**pre["h1"], "notable_ratio": 1.5}}
    params = dict(assumption_sets(load_config())[4], name="t")
    f, _ = make_inputs()
    base = crossings(f, params, pre)
    assert base["crossL"].sum() + base["crossS"].sum() > 10, "fixture too weak"
    k = len(f) // 2
    g = f.copy()
    rng = np.random.default_rng(3)
    for c in ["oi_end", "vwap", "tbs"]:                       # bar k's own OI change and flow, and everything later
        g.iloc[k:, g.columns.get_loc(c)] *= np.exp(rng.normal(0, 0.05, len(g) - k))
    for c in ["open", "high", "low", "close", "mark_high", "mark_low"]:   # prices from bar k+1 on
        g.iloc[k + 1:, g.columns.get_loc(c)] *= np.exp(rng.normal(0, 0.03, len(g) - k - 1))
    pert = crossings(g, params, pre)
    assert base.iloc[:k + 1][["crossL", "crossS", "massL", "massS"]].equals(pert.iloc[:k + 1][["crossL", "crossS", "massL", "massS"]])
    assert not base.iloc[k + 1:].equals(pert.iloc[k + 1:])    # the perturbation was real


@pytest.mark.parametrize("n,effect,inconclusive", [(16, 0.35, True), (400, 0.10, False), (344, 0.05, True)])
def test_power_rule(n, effect, inconclusive):
    p = power_h1(n, effect, 0.5)
    assert p["inconclusive"] is inconclusive
    assert 700 < p["needed_for_5pp"] < 900                     # about 785 samples to see 5 pp at p0 = 0.5
