"""Synthetic markets for the crowd study: random-walk prices, AR(1) funding, a planted fade effect, the power check.

The power check ([crowd.power]) uses the REAL train-period funding (and metrics) only to place the trades, and
random-walk prices for every return, so no BTC or coin return is read. With a planted edge of delta bp per trade
it reports how often the registered checks would pass at the registered interval.
"""
from __future__ import annotations

import numpy as np

from ..patterns.engine import Flat
from ..patterns.score import block_bootstrap, period_bars
from .btc import B_VARIANTS, events, make_trades, score_variant
from .score import BLOCK_DAYS, INTERVAL

BARS_DAY = 288
H8 = 8 * 3_600_000


def gbm_like(f: Flat, vol_daily: float, seed: int = 0) -> Flat:
    """Random-walk prices on f's grid (same t0 and length, no missing bar), f's funding times and rates kept."""
    rng = np.random.default_rng(seed)
    r = rng.normal(0, vol_daily / np.sqrt(BARS_DAY), f.C.size)
    c = 30_000 * np.exp(np.cumsum(r))
    o = np.concatenate([[30_000.0], c[:-1]])
    return Flat(f.t0, o, c, o.copy(), f.f_t, f.f_rate, {"synthetic": True, "seed": seed})


def ar_funding(n: int, seed: int = 0, base: float = 1e-4, phi: float = 0.9, sd: float = 1e-4) -> np.ndarray:
    """An AR(1) funding series around the 0.01% baseline (for tests)."""
    rng = np.random.default_rng(seed)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + rng.normal(0, sd)
    return base + x


def synthetic_flat(n_days: int, vol_daily: float = 0.02, seed: int = 0, t0: int = 1_704_067_200_000) -> Flat:
    """A random walk with AR(1) funding every 8 h from t0 (default 2024-01-01 00:00 UTC)."""
    rng = np.random.default_rng(seed + 1000)
    n = n_days * BARS_DAY
    c = 30_000 * np.exp(np.cumsum(rng.normal(0, vol_daily / np.sqrt(BARS_DAY), n)))
    o = np.concatenate([[30_000.0], c[:-1]])
    f_t = t0 + np.arange(n_days * 3, dtype=np.int64) * H8
    return Flat(t0, o, c, o.copy(), f_t, ar_funding(f_t.size, seed), {"synthetic": True})


def plant(f: Flat, trades: list, delta: float) -> Flat:
    """Add a log drift of side x delta spread evenly over each trade's bars (entry bar to exit bar), after the
    decision only. Opens are rebuilt from the new closes."""
    c = f.C.copy()
    r = np.diff(np.log(c), prepend=np.log(f.O[0]))
    for s, e, x, *_ in trades:
        r[e:x + 1] += s * delta / (x - e + 1)
    c2 = f.O[0] * np.exp(np.cumsum(r))
    o2 = np.concatenate([[f.O[0]], c2[:-1]])
    return Flat(f.t0, o2, c2, o2.copy(), f.f_t, f.f_rate, f.qa)


def power_btc(f_real: Flat, met, period: tuple[str, str], vol_daily: float, deltas=(0.0, 0.005, 0.01, 0.02),
              seeds: int = 20, reps: int = 2000) -> dict:
    """Trades placed by the real funding of `period`; random-walk prices at vol_daily; a planted edge of delta (as a
    fraction) per trade. Per variant: trade count, sd of net, MDE, and the share of seeds passing checks 1, 2, 3
    (and all three) at the registered interval."""
    out = {}
    pb = period_bars(f_real, period)
    for name, (stat, hold_h, confirm) in B_VARIANTS.items():
        if confirm is not None and met is None:
            continue
        ev, cnt = events(f_real, met, stat, confirm)
        trades, sk = make_trades(f_real, ev, hold_h, pb)
        row = {"trades": len(trades), **cnt, **sk, "by_delta_bp": {}}
        sds = []
        cache = {(stat, confirm): (ev, cnt)}            # events depend on funding and metrics only
        for delta in deltas:
            p1 = p2 = p3 = pall = 0
            for seed in range(seeds):
                g = plant(gbm_like(f_real, vol_daily, seed), trades, delta)
                r = score_variant(g, met, name, pb, reps=reps, ev_cache=cache)
                if delta == 0.0:
                    sds.append(r["sd_net_bp"])
                c1 = r["mean_net_bp"] > 0 and r["ci_net_bp"][0] > 0
                c2 = r["ci_rule_minus_twin_dir_bp"][0] > 0
                c3 = r["ci_rule_minus_twin_time_bp"][0] > 0
                p1 += c1
                p2 += c2
                p3 += c3
                pall += c1 and c2 and c3
            row["by_delta_bp"][str(int(round(delta * 1e4)))] = {
                "check1": p1 / seeds, "check2": p2 / seeds, "check3": p3 / seeds, "checks_1_2_3": pall / seeds}
        sd = float(np.nanmean(sds)) if sds else np.nan
        row["sd_net_bp_random_walk"] = sd
        row["mde_bp"] = 2.5 * sd / np.sqrt(max(len(trades), 1))
        out[name] = row
    return out


def power_xs(trades_per_day: list[tuple[int, int]], hold_h: int, vol_daily: float = 0.05, rho: float = 0.5,
             deltas=(0.0, 0.0025, 0.005, 0.01), seeds: int = 20, reps: int = 2000, cost: float = 0.0012) -> dict:
    """Cross-section power on synthetic returns. trades_per_day[i] = (shorts, longs) on decision day i, from the real
    train universe and funding. Each trade's price return = sigma_H x (sqrt(rho) x market_day + sqrt(1 - rho) x own),
    sigma_H = vol_daily x sqrt(hold / 24); net = delta + side x return - cost. Overlap of 72 h holds across days is
    ignored, so this is optimistic for X2."""
    n_days = len(trades_per_day)
    sig = vol_daily * np.sqrt(hold_h / 24)
    out = {"days": n_days, "trades": int(sum(a + b for a, b in trades_per_day)),
           "long_share": float(sum(b for _, b in trades_per_day) / max(sum(a + b for a, b in trades_per_day), 1)),
           "by_delta_bp": {}}
    sds = []
    for delta in deltas:
        hits = 0
        for seed in range(seeds):
            rng = np.random.default_rng(seed)
            day_net, day_n, allnet = np.zeros(n_days), np.zeros(n_days), []
            for i, (ns, nl) in enumerate(trades_per_day):
                m = rng.normal()
                k = ns + nl
                if not k:
                    continue
                ret = sig * (np.sqrt(rho) * m + np.sqrt(1 - rho) * rng.normal(size=k))
                side = np.array([-1] * ns + [1] * nl)
                net = delta + side * ret - cost
                day_net[i], day_n[i] = net.sum(), k
                allnet.append(net)
            if delta == 0.0:
                sds.append(float(np.std(np.concatenate(allnet), ddof=1) * 1e4))
            lo, _ = block_bootstrap(day_net, day_n, reps=reps, block=BLOCK_DAYS, seed=0, interval=INTERVAL)
            hits += (day_net.sum() / day_n.sum() > 0) and lo > 0
        out["by_delta_bp"][str(int(round(delta * 1e4)))] = {"check1": hits / seeds}
    out["sd_net_bp_synthetic"] = float(np.mean(sds))
    out["mde_bp_naive"] = 2.5 * out["sd_net_bp_synthetic"] / np.sqrt(max(out["trades"], 1))
    return out
