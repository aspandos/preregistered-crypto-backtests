"""`python -I -X utf8 -m lmap.s1hist.rescreen`: six S1 rule changes on the train period only (exploration).

Candidates and the bar were fixed in s1hist/rescreen_train.md (commit dfb13c0) before this ran. Loads 1m data through
2024-12-31 only, so no test-period bar is read. Fills, costs and funding are lmap.s1hist.engine's; one position at a
time; a signal must also meet its condition at the signal bar's close (24 h volatility at least the train 2/3
quantile, or the trade direction with the sign of the 24 h return). "Time only" exits use a target and stop that
can't be reached. Intervals: moving 7-day blocks over calendar days of entry, 2000 reps, seed 0, at 1 - 0.05/6 and
at 95%. Writes out/s1hist_rescreen_train.json.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import OUT
from ..live_common import lower_priority
from .data import MIN_MS, load
from .drift import DAY_MIN, DAY_MS, TRAIN, regimes
from .engine import Costs, Variant, signals, trade, zscore
from .score import block_bootstrap, period_bounds

JSON_OUT = OUT / "s1hist_rescreen_train.json"
N_CAND = 6
INTERVAL = 1 - 0.05 / N_CAND
BAR_GROSS_BP = 20.0
COST_BP = 12.0
NEVER_TP, NEVER_SL = 10.0, 0.99          # a 1000% target and a 99% stop: time-only exits


@dataclass(frozen=True)
class Cand:
    name: str
    z_min: float
    condition: str          # "high_vol", "with_trend" or "none"
    direction: int          # +1 follow sign(z), -1 fade
    tp: float
    sl: float
    hold: int
    label: str


CANDS = (
    Cand("C1", 3.0, "high_vol", -1, NEVER_TP, NEVER_SL, 240, "fade |z|>=3, high vol, 240 min"),
    Cand("C2", 4.0, "high_vol", -1, NEVER_TP, NEVER_SL, 240, "fade |z|>=4, high vol, 240 min"),
    Cand("C3", 3.0, "high_vol", -1, NEVER_TP, NEVER_SL, 60, "fade |z|>=3, high vol, 60 min"),
    Cand("C4", 4.0, "none", -1, NEVER_TP, NEVER_SL, 240, "fade |z|>=4, any vol, 240 min"),
    Cand("C5", 3.0, "with_trend", 1, 0.003, 0.002, 10, "follow |z|>=3 with 24 h trend, live exits"),
    Cand("C6", 3.0, "with_trend", 1, NEVER_TP, NEVER_SL, 240, "follow |z|>=3 with 24 h trend, 240 min"),
)


def run(m, z, rv, ret24, q, c: Cand, lo: int, hi: int) -> pd.DataFrame:
    v = Variant(c.name, c.z_min, c.tp, c.sl, c.hold)
    cand = signals(m, v, z)
    cand = cand[(cand >= lo - 1) & (cand <= hi - c.hold)]
    s = c.direction * np.where(z["perp"][cand] > 0, 1, -1)
    if c.condition == "high_vol":
        ok = rv[cand] >= q[1]
    elif c.condition == "with_trend":
        ok = s * ret24[cand] > 0
    else:
        ok = np.ones(cand.size, bool)
    cand, s = cand[ok], s[ok]
    rows, next_ok, costs = [], -1, Costs()
    for t, d in zip(cand, s):
        if t < next_ok:
            continue
        tr = trade(m, int(t), int(d), v, costs, hi)
        rows.append({k: tr[k] for k in ("t", "e", "x_end", "dir", "reason", "net", "gross", "fund", "twin")})
        next_ok = tr["x_end"]
    return pd.DataFrame(rows)


def score(m, t: pd.DataFrame, lo: int, hi: int) -> dict:
    day0 = (m.t0 + lo * MIN_MS) // DAY_MS
    n_days = (m.t0 + hi * MIN_MS) // DAY_MS - day0 + 1
    k = ((m.t0 + t["e"].to_numpy() * MIN_MS) // DAY_MS - day0).astype(int)
    out = {"trades": int(len(t)), "trades_per_day": len(t) / n_days, "days_with_trades": int(np.unique(k).size)}
    day_n = np.zeros(n_days)
    np.add.at(day_n, k, 1)
    for col, x in (("gross", t["gross"]), ("net", t["net"]), ("twin", t["twin"]), ("rule_minus_twin", t["net"] - t["twin"])):
        s = np.zeros(n_days)
        np.add.at(s, k, x.to_numpy())
        b = block_bootstrap(s, day_n, block=7, interval=INTERVAL)
        b95 = block_bootstrap(s, day_n, block=7, interval=0.95)
        out[col] = {"mean_bp": float(x.mean() * 1e4), "ci_bp": [b["lo"] * 1e4, b["hi"] * 1e4],
                    "ci95_bp": [b95["lo"] * 1e4, b95["hi"] * 1e4]}
    out["sd_gross_bp"] = float(t["gross"].std(ddof=1) * 1e4)
    out["hit_rate_net"] = float((t["net"] > 0).mean())
    out["long_share"] = float((t["dir"] > 0).mean())
    out["exit_share"] = {r: float((t["reason"] == r).mean()) for r in t["reason"].unique()}
    out["mean_hold_min"] = float((t["x_end"] - t["e"]).mean())
    out["funding_bp"] = float(t["fund"].mean() * 1e4)
    years = pd.to_datetime(m.t0 + t["e"].to_numpy() * MIN_MS, unit="ms", utc=True).year
    g = t.assign(y=years).groupby("y")
    out["per_year_gross_bp"] = {str(y): [int(len(x)), float(x["gross"].mean() * 1e4)] for y, x in g}
    out["passes_bar"] = bool(out["gross"]["mean_bp"] >= BAR_GROSS_BP and out["gross"]["ci_bp"][0] > COST_BP)
    return out


def main(argv: list[str] | None = None) -> int:
    lower_priority()
    t0 = time.time()
    m = load(TRAIN[1], ("perp",))
    lo, hi = period_bounds(m, TRAIN)
    z = {"perp": zscore(m.net["perp"])}
    rv, ret24, q = regimes(m, lo, hi)
    res = {"run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "period": TRAIN,
           "last_bar_utc": str(pd.Timestamp(m.t0 + (m.n - 1) * MIN_MS, unit="ms", tz="UTC")),
           "high_vol_cut_daily_pct": float(q[1] * np.sqrt(DAY_MIN) * 100), "interval": INTERVAL,
           "bar": {"mean_gross_bp_at_least": BAR_GROSS_BP, "ci_low_above_bp": COST_BP}, "candidates": {}}
    for c in CANDS:
        t = run(m, z, rv, ret24, q, c, lo, hi)
        r = {"label": c.label, "z_min": c.z_min, "condition": c.condition, "direction": c.direction,
             "tp": c.tp, "sl": c.sl, "hold_min": c.hold, **score(m, t, lo, hi)}
        res["candidates"][c.name] = r
        print(f"{c.name} {c.label}: {r['trades']} trades, gross {r['gross']['mean_bp']:+.2f} bp "
              f"({r['gross']['ci_bp'][0]:+.2f}, {r['gross']['ci_bp'][1]:+.2f}), net {r['net']['mean_bp']:+.2f}, "
              f"pass={r['passes_bar']}", flush=True)
    res["seconds"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
