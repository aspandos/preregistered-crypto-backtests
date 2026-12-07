"""lmap.alt: ETH and SOL runs must never read BTC's settings by mistake or write a BTC output."""
import sys

import pytest

from lmap import config
from lmap.alt import (SYMBOLS, alt_prereg, btc_path_leaks, git_state, map_config, map_prereg, patched, paths,
                      vision_datasets)


def test_patched_redirects_every_btc_path_and_restores_it():
    for sym in SYMBOLS:
        with patched(sym) as p:
            assert btc_path_leaks(sym) == []
            assert sys.modules["lmap.load"].RAW == p["raw"]
            assert sys.modules["lmap.build"].CACHE == p["cache"]
            assert sys.modules["lmap.evaluate"].OUT == p["out"]
            assert sys.modules["lmap.carry.backtest"].TEST_LOG.parent == p["out"]
            assert sys.modules["lmap.carry.backtest"].RESULTS_DIR == p["results"]
            assert sys.modules["lmap.build"].load_config()["data"]["symbol"] == sym
            assert sys.modules["lmap.evaluate"].load_prereg()["periods"]["train"][0] == "2022-03-01"
        assert sys.modules["lmap.load"].RAW == config.RAW
        assert sys.modules["lmap.evaluate"].OUT == config.OUT
        assert sys.modules["lmap.build"].load_config()["data"]["symbol"] == "BTCUSDT"


def test_guard_finds_a_path_left_on_btc():
    with patched("ETHUSDT"):
        mod = sys.modules["lmap.build"]
        good = mod.CACHE
        mod.CACHE = config.CACHE
        try:
            assert any("lmap.build.CACHE" in x for x in btc_path_leaks("ETHUSDT"))
        finally:
            mod.CACHE = good


def test_unknown_symbol_is_refused():
    with pytest.raises(ValueError):
        with patched("DOGEUSDT"):
            pass


def test_only_the_preregistered_settings_differ_from_btc():
    btc_cfg, btc_pre = config.load_config(), config.load_prereg()
    for sym in SYMBOLS:
        cfg, pre = map_config(sym), map_prereg(sym)
        assert cfg["data"]["symbol"] == sym and btc_cfg["data"]["symbol"] == "BTCUSDT"
        assert [cfg["map"]["price_min"], cfg["map"]["price_max"]] == alt_prereg()["map_study"]["price_grid"][sym]
        for k in btc_cfg["map"]:
            if k not in ("price_min", "price_max"):
                assert cfg["map"][k] == btc_cfg["map"][k], k
        assert cfg["sensitivity"] == btc_cfg["sensitivity"]
        for k in ("h1", "h2", "robustness"):
            assert pre[k] == btc_pre[k]
        assert pre["periods"]["test"] == btc_pre["periods"]["test"]
        assert pre["periods"]["train"] == ["2022-03-01", "2024-12-31"]
        assert btc_pre["periods"]["train"] == ["2020-12-01", "2024-12-31"]
        ds = vision_datasets(sym)
        assert ds["metrics"][1] == "2021-12-01" and ds["klines_5m"][2] == "2026-10"
        assert all(sym in prefix or sym.removesuffix("USDT") + "USD_PERP" in prefix for prefix, _, _ in ds.values())


def test_carry_b_is_btcs_value():
    import tomllib
    from lmap.carry import PREREG_PATH
    am = tomllib.loads(PREREG_PATH.read_text(encoding="utf-8"))["amendments"]
    a = alt_prereg()["carry_study"]
    assert a["b_theta"] == am["b_theta"] and a["b_N"] == am["b_N"]


def test_git_state_keeps_own_outputs_out_of_dirty():
    st = git_state()
    assert all(not f.startswith(("alt/ETHUSDT/", "alt/SOLUSDT/")) and f != "alt/test_runs.jsonl"
               for f in st["dirty_files"])


def test_snapshot_diff_flags_btc_outputs_not_other_sessions_files():
    from lmap.alt import snapshot_diff
    a = {"out\\eval_test.json": (1, 1), "data\\raw\\klines_5m\\x.zip": (1, 1)}
    assert snapshot_diff(a, dict(a)) == []
    assert snapshot_diff(a, {**a, "out\\eval_test.json": (2, 2)}) == ["out\\eval_test.json"]
    assert snapshot_diff(a, {"out\\eval_test.json": (1, 1)}) == ["data\\raw\\klines_5m\\x.zip"]
    assert snapshot_diff(a, {**a, "data\\raw\\s1hist\\y.zip": (1, 1), "out\\s1hist.log": (1, 1)}) == []
    other = {**a, "out\\patterns_test_runs.jsonl": (1, 1)}             # another study's log, appended by its session
    assert snapshot_diff(other, {**other, "out\\patterns_test_runs.jsonl": (2, 2)}) == []
    for new in ("out\\synthetic.json", "data\\cache\\h1_default_taker.csv", "daytrade\\results_test.json",
                "carry\\report.md", "out/test_runs.jsonl"):
        assert snapshot_diff(a, {**a, new: (1, 1)}) == [new]


def test_paths_are_per_symbol():
    a, b = paths("ETHUSDT"), paths("SOLUSDT")
    assert a["raw"] != b["raw"] and a["raw"].is_relative_to(config.DATA / "alt")
    assert not a["cache"].is_relative_to(config.CACHE)
