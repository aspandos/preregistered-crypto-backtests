"""Liquidation-price formula and the map's add / clear / decay steps."""
import math

import numpy as np
import pytest

from lmap.build import BAND_BINS, Grid, LiqMap, bar_entries, h1_clusters, liq_price, near_fraction, oi_changes
from lmap.config import assumption_sets, load_config, load_prereg


@pytest.fixture
def params():
    return assumption_sets(load_config())[0]


@pytest.fixture
def grid(params):
    return Grid.from_map_cfg(params)


def test_liq_price_formula():
    # 10x long at 100 with 0.4% maintenance margin: 100 * (1 - 0.1 + 0.004) = 90.4
    assert liq_price(100.0, 10, 0.004, "long") == pytest.approx(90.4)
    assert liq_price(100.0, 10, 0.004, "short") == pytest.approx(109.6)
    assert liq_price(60_000.0, 100, 0.004, "long") == pytest.approx(60_000 * 0.994)
    # broadcasts over entries x tiers
    out = liq_price(np.array([[100.0], [200.0]]), np.array([5, 50]), 0.004, "short")
    assert out.shape == (2, 2)
    assert out[1, 1] == pytest.approx(200 * (1 + 0.02 - 0.004))


def test_grid_bands_are_whole_bins(grid, params):
    assert grid.n % BAND_BINS == 0
    assert BAND_BINS * params["bin_width_log"] == pytest.approx(load_prereg()["h1"]["band_width_log"])
    i = grid.index(np.array([50_000.0]))[0]
    assert grid.centre(i) == pytest.approx(50_000, rel=params["bin_width_log"])


def test_entries_land_on_the_right_bins_with_the_right_mass(grid, params):
    iL, aL, iS, aS = bar_entries(grid, params, np.array([50_000.0]), np.array([0.5]), np.array([10.0]))
    lev = np.array(params["leverage"], float)
    mm = params["maintenance_margin"]
    np.testing.assert_array_equal(iL[0], grid.index(50_000 * (1 - 1 / lev + mm)))
    np.testing.assert_array_equal(iS[0], grid.index(50_000 * (1 + 1 / lev - mm)))
    # 10 BTC new OI * leveraged share, split by the leverage weights; taker share 0.5 -> both sides weight 1
    want = 10 * params["leveraged_share"] * np.array(params["leverage_weights"])
    np.testing.assert_allclose(aL[0], want)
    np.testing.assert_allclose(aS[0], want)


def test_taker_split_tilts_toward_the_aggressor(grid, params):
    p = dict(params, side_split="taker")
    _, aL, _, aS = bar_entries(grid, p, np.array([50_000.0]), np.array([0.75]), np.array([4.0]))
    assert aL.sum() == pytest.approx(4 * p["leveraged_share"] * 1.5)
    assert aS.sum() == pytest.approx(4 * p["leveraged_share"] * 0.5)
    p = dict(params, side_split="even")
    _, aL, _, aS = bar_entries(grid, p, np.array([50_000.0]), np.array([0.75]), np.array([4.0]))
    assert aL.sum() == pytest.approx(aS.sum())


def test_oi_down_adds_nothing(grid, params):
    _, aL, _, aS = bar_entries(grid, params, np.array([50_000.0]), np.array([0.5]), np.array([-3.0]))
    assert aL.sum() == 0 and aS.sum() == 0


K = 1000.0   # test prices in thousands (the grid starts at 3,000)
NONE = (np.array([], dtype=np.int64), np.array([]))


def test_clear_removes_only_crossed_levels(grid):
    m = LiqMap(grid)
    iL = grid.index(np.array([90.0, 95.0, 99.0]) * K)
    iS = grid.index(np.array([101.0, 105.0, 110.0]) * K)
    m.add(iL, np.ones(3), iS, np.ones(3))
    # mark low 96k hits the long level at 99k only; mark high 104k hits the short at 101k only
    m.clear(grid.first_bin_centre_ge(96 * K), grid.last_bin_centre_le(104 * K))
    L, S = m.actual()
    assert L[iL].tolist() == [1.0, 1.0, 0.0]
    assert S[iS].tolist() == [0.0, 1.0, 1.0]
    # adding again after a clear is still seen by later clears (bookkeeping of hiL / loS)
    m.add(grid.index(np.array([97.0 * K])), np.array([2.0]), *NONE)
    m.clear(grid.first_bin_centre_ge(92 * K), grid.last_bin_centre_le(100 * K))
    L, _ = m.actual()
    assert L.sum() == pytest.approx(1.0)       # only the level at 90k survives
    # a level exactly at a bin centre equal to the mark low is cleared (">=")
    i = grid.index(np.array([80.0 * K]))
    m.add(i, np.array([1.0]), *NONE)
    m.clear(grid.first_bin_centre_ge(float(grid.centre(i[0]))), 0)
    assert m.actual()[0][i[0]] == 0.0


def test_decay_scales_both_sides_and_survives_renormalisation(grid):
    m = LiqMap(grid)
    m.add(grid.index(np.array([90.0 * K])), np.array([8.0]), grid.index(np.array([110.0 * K])), np.array([4.0]))
    m.decay(0.25)
    L, S = m.actual()
    assert L.sum() == pytest.approx(6.0) and S.sum() == pytest.approx(3.0)
    for _ in range(200):                        # 0.5**200 forces several renormalisations
        m.decay(0.5)
    m.add(grid.index(np.array([95.0 * K])), np.array([1.0]), *NONE)
    L, S = m.actual()
    assert L.sum() == pytest.approx(1.0, rel=1e-9)
    assert S.sum() < 1e-50


def test_oi_changes_skip_long_gaps_and_never_look_ahead():
    oi = np.array([10.0, 11.0, np.nan, 13.0] + [np.nan] * 20 + [20.0, 21.0])
    d, prev, skipped = oi_changes(oi)
    assert d[1] == 1.0
    assert d[3] == 2.0                          # across a 1-bar gap, applied when the snapshot arrives
    assert d[24] == 0.0 and skipped == 1        # 21-bar gap: timing unknown, not applied
    assert d[25] == 1.0
    assert np.all(d[[0, 2]] == 0)


def test_cluster_pick_and_baseline(grid):
    pre = load_prereg()
    m = LiqMap(grid)
    p = 100.0 * K
    # background: small even mass over +-15%, plus one big short band at +2% and long band at -4%
    lv = np.exp(np.linspace(math.log(86 * K), math.log(114 * K), 400))
    below, above = lv[lv < 99.5 * K], lv[lv > 100.5 * K]
    m.add(grid.index(below), np.full(len(below), 0.1), grid.index(above), np.full(len(above), 0.1))
    m.add(grid.index(np.array([96.0 * K])), np.array([50.0]), grid.index(np.array([102.0 * K])), np.array([30.0]))
    c = h1_clusters(grid, m.L, m.S, m.scale, p, pre["h1"])
    assert c["status"] == "sample"
    assert c["up"] == pytest.approx(102.0 * K, rel=0.003) and c["down"] == pytest.approx(96.0 * K, rel=0.003)
    assert c["p0_up"] == pytest.approx(c["b"] / (c["a"] + c["b"]))
    assert c["p0_up"] > 0.5                     # the down cluster is farther, so up-first is likelier
    assert c["mass_down"] > c["mass_up"]
    L, S = m.actual()
    assert 0 < near_fraction(grid, L, S, p, 0.02) < near_fraction(grid, L, S, p, 0.15) <= 1
