"""volbot3/extras.md: return against cash and drawdown against buy-and-hold of the same coins, per version, train period
only. Descriptive (not in the pre-registration), defined in volbot3/extras.md (9b731f8) before any train result.

  .venv\\Scripts\\python.exe -I -X utf8 -m lmap.volbot3.extras [train|seen]  -> volbot3/extras_<period>.json

The seen period uses the same definitions, added after the seen read had printed its numbers (see extras.md).
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from ..config import ROOT
from ..movers.data import HOUR_MS, ms
from .run import SEEN_LAST_DAY, TRAIN_LAST_DAY, VERSIONS

NOTIONAL = 1000.0
PERIODS = {"train": ("2023-01-01", TRAIN_LAST_DAY), "seen": ("2025-01-01", SEEN_LAST_DAY)}
TRADES = ROOT / "out" / "volbot3_{label}_trades_{v}.csv"


def capital(tr: pd.DataFrame, lo: int, hi: int) -> tuple[float, int]:
    """1,000 USDT x the most positions open at once (a trade is open from its entry bar T to its exit bar xb)."""
    if not len(tr):
        return 0.0, 0
    n = hi - lo
    delta = np.zeros(n + 1, np.int64)
    a = np.clip(tr["T"].to_numpy(np.int64) - lo, 0, n)
    b = np.clip(tr["xb"].to_numpy(np.int64) - lo, 0, n)
    np.add.at(delta, a, 1)
    np.add.at(delta, b, -1)
    most = int(np.cumsum(delta)[:n].max())
    return NOTIONAL * most, most


def drawdown_usdt(tr: pd.DataFrame) -> float:
    """Largest peak-to-trough fall of cumulative net USDT, closed trades in exit order (from 0 at the start)."""
    if not len(tr):
        return 0.0
    cum = np.r_[0.0, tr.sort_values(["xb", "T"])["net_usdt"].cumsum().to_numpy()]
    return float((np.maximum.accumulate(cum) - cum).max())


def buy_and_hold(C: np.ndarray, cols: list[int], lo: int, hi: int, cap: float) -> dict:
    """Equal weight over the coins, each share in cash until the coin's first close in [lo, hi), then held to the end
    (missing closes carry the last one). Return and max drawdown of the basket value, both as a share of cap."""
    if not cols or cap <= 0:
        return {"coins": len(cols), "return": None, "max_drawdown": None}
    share = cap / len(cols)
    px = pd.DataFrame(C[lo:hi][:, cols]).ffill().to_numpy()
    val = np.zeros(hi - lo)
    for k in range(len(cols)):
        c = px[:, k]
        ok = np.isfinite(c)
        if not ok.any():
            val += share
            continue
        first = int(np.argmax(ok))
        v = np.full(hi - lo, share)
        v[first:] = share * c[first:] / c[first]
        val += v
    dd = float((np.maximum.accumulate(val) - val).max())
    return {"coins": len(cols), "return": float(val[-1] / cap - 1), "max_drawdown": dd / cap}


def run(label: str = "train") -> dict:
    from ..volbot.data import load
    first_day, last_day = PERIODS[label]
    d = load(last_day)
    p = d.p
    lo = (ms(first_day) - p.t0) // HOUR_MS
    hi = (ms(last_day) + 24 * HOUR_MS - p.t0) // HOUR_MS
    out = {"definitions": "volbot3/extras.md (9b731f8)", "period": f"{first_day}..{last_day}", "versions": {}}
    if label == "seen":
        out["note"] = "seen, not evidence; definitions applied after the seen read printed its numbers"
    for v in VERSIONS:
        path = str(TRADES).format(label=label, v=v)
        try:
            tr = pd.read_csv(path)
        except FileNotFoundError:
            out["versions"][v] = {"not_read": path}
            continue
        tr = tr[(tr["T"] >= lo) & (tr["T"] < hi)].copy()
        tr["net_usdt"] = tr["net"] * NOTIONAL
        cap, most = capital(tr, lo, hi)
        net = float(tr["net_usdt"].sum())
        cols = sorted({p.symbols.index(s) for s in tr["symbol"].unique()})
        out["versions"][v] = {
            "trades": int(len(tr)), "most_open_at_once": most, "capital_usdt": cap, "net_usdt": round(net, 2),
            "return_against_cash": net / cap if cap else None,
            "max_drawdown_usdt": round(drawdown_usdt(tr), 2),
            "max_drawdown_share_of_capital": drawdown_usdt(tr) / cap if cap else None,
            "buy_and_hold_same_coins": buy_and_hold(p.C, cols, lo, hi, cap)}
    (ROOT / "volbot3" / f"extras_{label}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    from ..movers.__main__ import below_normal
    below_normal()
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else "train"), indent=1))
