"""Synthetic tests for the funding-change study (fundchg/preregistration.toml [tests]). No network, no real data."""
from __future__ import annotations

import numpy as np
import pytest

from lmap.fundchg.engine import Universe, Version, admit, bar_after, run_version, signal_table
from lmap.fundchg.score import base_rate, verdict
from lmap.fundchg.signals import changes, drops, flip_exit
from lmap.movers.data import HOUR_MS, Panel, ms

T0 = ms("2020-11-01")
H8 = 8 * HOUR_MS
FEE, FLOOR = 0.0005, 0.0002


def make_panel(n_hours, prices: dict, funding: dict, qv: float = 1e6) -> Panel:
    syms = sorted(prices)
    S = len(syms)
    O = np.full((n_hours, S), np.nan)
    for j, s in enumerate(syms):
        O[:, j] = prices[s]
    C = np.vstack([O[1:], O[-1:]])               # close = next open
    C = np.where(np.isfinite(O), np.where(np.isfinite(C), C, O), np.nan)
    H, L = np.fmax(O, C), np.fmin(O, C)
    QV = np.where(np.isfinite(O), qv, np.nan)
    f_t = [np.asarray(funding.get(s, ([], []))[0], np.int64) for s in syms]
    f_r = [np.asarray(funding.get(s, ([], []))[1], float) for s in syms]
    return Panel(T0, syms, O, H, L, C, QV, f_t, f_r)


def eight_hourly(days: int, rng, base=1e-4, sd=2e-5):
    t = T0 + np.arange(days * 3) * H8
    return t, rng.normal(base, sd, t.size)


def planted(days=400, every_days=10, start_day=80, jump=0.0, seed=0, sym="AAAUSDT"):
    """One coin: 8 h funding with a sharp drop to -0.3% every `every_days` days, back up at the next settlement; the
    price a random walk, multiplied by (1 + jump) from the bar after each entry bar."""
    rng = np.random.default_rng(seed)
    t, r = eight_hourly(days, rng)
    ks = np.arange(start_day * 3, days * 3 - 30, every_days * 3)
    r[ks] = -0.003
    n = days * 24
    lr = rng.normal(0, 0.005, n)
    for k in ks:
        e = bar_after(make_panel(1, {sym: [1.0]}, {}), int(t[k]))      # same rule as the engine
        lr[e + 1] += np.log1p(jump)
    price = 100 * np.exp(np.cumsum(lr))
    return make_panel(n, {sym: price}, {sym: (t, r)}), t, ks


# ---------------------------------------------------------------- signal

def test_rate8_scales_intervals_and_change_is_the_difference():
    t = np.array([0, 8, 12, 13, 14]) * HOUR_MS + T0
    r = np.array([1e-4, 1e-4, 1e-4, 1e-4, -2e-4])
    r8, d = changes(t, r)
    assert np.allclose(r8, [1e-4, 1e-4, 2e-4, 8e-4, -16e-4])
    assert np.isnan(d[0]) and np.allclose(d[1:], np.diff(r8))


def test_signal_ignores_rates_settled_after_T():
    rng = np.random.default_rng(1)
    t, r = eight_hourly(200, rng)
    k = 150 * 3
    r[k] = -0.002
    r8, d = changes(t, r)
    idx, _ = drops(t, r8, d)
    assert k in idx
    r2 = r.copy()
    r2[k + 1:] = rng.normal(-5e-3, 1e-3, r2.size - k - 1)
    r8b, db = changes(t, r2)
    idx2, _ = drops(t, r8b, db)
    assert set(idx[idx <= k]) == set(idx2[idx2 <= k])


def test_drop_must_end_below_zero_and_needs_200_reference_changes():
    rng = np.random.default_rng(2)
    t, r = eight_hourly(200, rng, base=3e-3, sd=1e-4)
    k = 150 * 3
    r[k] = 5e-4                      # a big drop that stays positive
    r8, d = changes(t, r)
    assert k not in drops(t, r8, d)[0]
    r[k] = -1e-3                     # the same coin, drop to below zero
    r8, d = changes(t, r)
    assert k in drops(t, r8, d)[0]
    k2 = 60                          # only 59 reference changes before it
    r[k2] = -1e-3
    r8, d = changes(t, r)
    assert k2 not in drops(t, r8, d)[0]


def test_flip_exit_is_the_first_later_settlement_with_change_at_or_above_zero():
    t = T0 + np.arange(20) * H8
    d = np.array([np.nan, 0, -1, -1, -2, 0.5, -1] + [0] * 13, float)
    assert flip_exit(t, d, 2, 72 * HOUR_MS) == t[5]
    assert flip_exit(t, d, 2, 16 * HOUR_MS) is None


# ---------------------------------------------------------------- universe

def test_universe_reads_only_bars_before_E_and_splits_S_from_T50():
    n = 400
    rng = np.random.default_rng(3)
    walk = lambda: 50 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    p = make_panel(n, {"AUSDT": walk(), "BUSDT": walk(), "CUSDT": walk()}, {})
    p.QV[:, 0], p.QV[:, 1], p.QV[:, 2] = 4e6, 2e5, 2e4         # V7 = 96M, 4.8M, 0.48M a day
    E = 300
    u = Universe(p, floor=2e6, top=1)
    before = (u.v7[E].copy(), u.rank[E].copy(), u.eligible[E].copy())
    p2 = make_panel(n, {"AUSDT": walk(), "BUSDT": walk(), "CUSDT": walk()}, {})
    p2.O[:E], p2.C[:E], p2.H[:E], p2.L[:E] = p.O[:E], p.C[:E], p.H[:E], p.L[:E]
    p2.QV[:E] = p.QV[:E]
    p2.QV[E:] = 9e9
    u2 = Universe(p2, floor=2e6, top=1)
    assert np.allclose(before[0], u2.v7[E]) and (before[1] == u2.rank[E]).all() and (before[2] == u2.eligible[E]).all()
    assert u.mask("T50")[E].tolist() == [True, False, False]
    assert u.mask("S")[E].tolist() == [False, True, False]
    assert u.mask("S", floor=1e5)[E].tolist() == [False, True, True]


def test_stable_coin_is_never_eligible():
    n = 400
    p = make_panel(n, {"USDCUSDT": np.full(n, 1.0001), "XUSDT": 10 * np.exp(np.linspace(0, 0.3, n))}, {})
    u = Universe(p, floor=0, top=0)
    assert not u.eligible[300, 0] and u.eligible[300, 1]


# ---------------------------------------------------------------- trades

def one_coin(days=120, k_day=100, rates_after=(1e-4,), price=None, seed=4):
    rng = np.random.default_rng(seed)
    t, r = eight_hourly(days, rng)
    k = k_day * 3
    r[k] = -0.003
    r[k + 1:k + 1 + len(rates_after)] = rates_after
    n = days * 24
    px = price if price is not None else 100 + 0.01 * np.arange(n)
    return make_panel(n, {"AAAUSDT": px}, {"AAAUSDT": (t, r)}), t, k


def run1(p, exit="flip", hold=72):
    u = Universe(p, floor=0, top=0)
    v = Version("x", "AAAUSDT", exit, hold, 1, 1000.0)
    sigs = signal_table(p)
    return run_version(p, u, sigs, v, ("2020-11-01", "2021-02-27"), path=True)


def test_entry_at_first_bar_after_T_and_flip_exit_after_next_settlement():
    p, t, k = one_coin(rates_after=(1e-4,))           # next change is >= 0
    trades, cnt = run1(p)
    tr = [x for x in trades if x["settle_T"] == t[k]]
    assert len(tr) == 1
    x = tr[0]
    E = int((t[k] - T0) // HOUR_MS) + 1
    assert x["T"] == E and x["hold"] == 8 and x["exit_rule"] == "flip"
    s = x["s"]
    pe, px = p.O[E, 0] * (1 + s), p.O[E + 8, 0] * (1 - s)
    assert x["gross"] == pytest.approx(p.O[E + 8, 0] / p.O[E, 0] - 1)
    q = 1000 / pe
    fund = 1e-4 * q * p.O[E + 7, 0]                   # the settlement at T + 8 h (bar E + 7) is paid by the long
    assert x["n_fund"] == 1
    assert x["net"] == pytest.approx(((px - pe) * q - FEE * (pe + px) * q - fund) / 1000)


def test_max_hold_and_fixed_hold():
    p, t, k = one_coin(rates_after=tuple(-0.003 - 1e-4 * i for i in range(1, 12)))   # keeps falling for 88 h
    x = [x for x in run1(p)[0] if x["settle_T"] == t[k]][0]
    assert x["hold"] == 72 and x["exit_rule"] == "max_hold"
    x = [x for x in run1(p, "fixed", 24)[0] if x["settle_T"] == t[k]][0]
    assert x["hold"] == 24


def test_negative_rate_pays_the_long():
    p, t, k = one_coin(rates_after=(-0.002, 5e-4))    # still falling? no: -0.002 > -0.003, change >= 0 -> exit
    x = [x for x in run1(p)[0] if x["settle_T"] == t[k]][0]
    assert x["hold"] == 8 and x["fund"] > 0
    assert x["fund"] == pytest.approx(0.002 * (1000 / (p.O[x["T"], 0] * (1 + x["s"]))) * p.O[x["T"] + 7, 0] / 1000)


def test_missing_exit_bar_sells_at_the_last_close():
    p, t, k = one_coin(rates_after=(1e-4,))
    E = int((t[k] - T0) // HOUR_MS) + 1
    for a in (p.O, p.H, p.L, p.C, p.QV):
        a[E + 3:, 0] = np.nan                         # delisted three bars after entry
    x = [x for x in run1(p)[0] if x["settle_T"] == t[k]][0]
    assert x["reason"] == "gap" and x["gross"] == pytest.approx(p.C[E + 2, 0] / p.O[E, 0] - 1)


def test_one_position_per_coin_and_the_slot_order():
    mask = np.ones((500, 3), bool)
    v = Version("x", "S", "fixed", 24, 2, 2000.0)
    sigs = [{"j": 0, "E": 100, "z": -5.0, "X_flip": None, "T": 0, "d": 0, "r8": 0},
            {"j": 1, "E": 100, "z": -9.0, "X_flip": None, "T": 0, "d": 0, "r8": 0},
            {"j": 2, "E": 100, "z": -7.0, "X_flip": None, "T": 0, "d": 0, "r8": 0},
            {"j": 1, "E": 110, "z": -9.0, "X_flip": None, "T": 0, "d": 0, "r8": 0},     # coin held: skipped
            {"j": 0, "E": 124, "z": -1.0, "X_flip": None, "T": 0, "d": 0, "r8": 0}]     # slot free again at 124
    adm, cnt = admit(sigs, mask, v, 0, 499)
    assert [(a["j"], a["E"]) for a in adm] == [(1, 100), (2, 100), (0, 124)]
    assert cnt["skipped_slots"] == 1 and cnt["skipped_same_coin"] == 1


def test_direction_twin_on_a_flat_price_is_minus_the_round_trip_costs():
    p, t, k = one_coin(rates_after=(0.0,), price=np.full(120 * 24, 100.0))
    x = [x for x in run1(p)[0] if x["settle_T"] == t[k]][0]
    s = x["s"]
    assert s == pytest.approx(FLOOR)                  # flat price: no impact term
    assert x["twin_dir"] == pytest.approx(-2 * FEE - 2 * s, abs=2e-6)


# ---------------------------------------------------------------- end to end

def test_planted_jump_is_found_and_no_plant_is_not():
    p, t, ks = planted(jump=0.25)
    u = Universe(p, floor=0, top=0)
    v = Version("x", "S", "flip", 72, 10, 10000.0)
    sigs = signal_table(p)
    tr, _ = run_version(p, u, sigs, v, ("2020-11-01", "2021-12-05"))
    assert len(tr) >= 25 and np.mean([x["net"] for x in tr]) > 0.2
    br = base_rate(p, u, sigs, ("2020-11-01", "2021-12-05"))
    assert br["signals"]["high_+20%"] == 1.0
    # recall counts settlements: each planted jump is within 24 h of 3 settlements (T - 16 h, T - 8 h, T), one a signal
    assert br["all_settlements"]["recall_jumps20_that_were_signals"] == pytest.approx(1 / 3)
    p0, _, _ = planted(jump=0.0)
    tr0, _ = run_version(p0, Universe(p0, floor=0, top=0), signal_table(p0), v, ("2020-11-01", "2021-12-05"))
    g = np.array([x["gross"] for x in tr0])
    assert len(g) >= 25 and abs(g.mean()) < 4 * g.std(ddof=1) / np.sqrt(g.size)


def test_verdict_rules():
    good = {"trades": 40, "mean_net_bp": 30.0, "net": {"mean_bp": 30.0, "lo_bp": 5.0},
            "minus_twin_dir": {"lo_bp": 3.0}, "minus_twin_time": {"lo_bp": 1.0},
            "per_year": {"2025": {"mean_net_bp": 10.0}, "2026": {"mean_net_bp": 50.0}}, "max_drawdown_frac": 0.1}
    assert verdict(good, {"trades": 100, "mean_net_bp": 2.0})["verdict"] == "pass"
    assert verdict(good, {"trades": 100, "mean_net_bp": -2.0})["verdict"] == "inconclusive"
    bad = {**good, "mean_net_bp": -1.0, "net": {"mean_bp": -1.0, "lo_bp": -9.0}}
    assert verdict(bad, {"trades": 100, "mean_net_bp": 2.0})["verdict"] == "fail"
    few = {**bad, "trades": 20}
    assert verdict(few, {"trades": 100, "mean_net_bp": 2.0})["verdict"] == "inconclusive"
