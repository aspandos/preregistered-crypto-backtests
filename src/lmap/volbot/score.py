"""volbot scoring ([volbot.scoring], [volbot.gate], [volbot.pass_bar]): per-trade statistics, the day-block
bootstrap (lmap.movers.score.block_bootstrap, 97.5% intervals for 2 versions), the gate and the forward verdict."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from ..movers.data import HOUR_MS
from ..movers.score import block_bootstrap

N_VERSIONS = 2
INTERVAL = 1 - 0.05 / N_VERSIONS
MDE_FACTOR = NormalDist().inv_cdf(1 - 0.05 / (2 * N_VERSIONS)) + NormalDist().inv_cdf(0.80)
BLOCK_BACKTEST, BLOCK_FORWARD = 7, 3
MIN_TRADES = 30
BP = 1e4


def day_arrays(t: pd.DataFrame, t0: int, first_day: str, last_day: str, col) -> tuple[np.ndarray, np.ndarray]:
    """Sum of col and trade count per calendar day of [first_day, last_day] (by decision hour)."""
    d0 = pd.Timestamp(first_day, tz="UTC").value // 10**6 // (24 * HOUR_MS)
    d1 = pd.Timestamp(last_day, tz="UTC").value // 10**6 // (24 * HOUR_MS)
    n = int(d1 - d0 + 1)
    s, c = np.zeros(n), np.zeros(n)
    if len(t):
        k = ((t0 // HOUR_MS + t["T"].to_numpy(np.int64)) // 24 - d0).astype(int)
        v = col(t) if callable(col) else t[col].to_numpy()
        np.add.at(s, k, v)
        np.add.at(c, k, 1)
    return s, c


def _streak(x: np.ndarray) -> int:
    best = cur = 0
    for v in x:
        cur = cur + 1 if v <= 0 else 0
        best = max(best, cur)
    return best


def stats(t: pd.DataFrame, t0: int, period: tuple[str, str], block: int = BLOCK_BACKTEST) -> dict:
    n = len(t)
    if not n:
        return {"trades": 0}
    win, loss = t.loc[t["net"] > 0, "net"], t.loc[t["net"] <= 0, "net"]
    mw, ml = (float(win.mean()) if len(win) else 0.0), (float(-loss.mean()) if len(loss) else 0.0)
    dn, dc = day_arrays(t, t0, *period, "net")
    dd, _ = day_arrays(t, t0, *period, lambda x: (x["net"] - x["twin"]).to_numpy())
    bn = block_bootstrap(dn, dc, block=block, interval=INTERVAL)
    bd = block_bootstrap(dd, dc, block=block, interval=INTERVAL)
    by_exit = t.sort_values(["xb", "T"])
    cum = np.cumsum(by_exit["net"].to_numpy() * 1000.0)
    sym = t.groupby("symbol")["net"].sum().sort_values(ascending=False) * 1000.0
    top5_trades = t["net"].nlargest(5).sum() * 1000.0
    ev = np.concatenate([np.stack([t["T"], np.ones(n)], 1), np.stack([t["xb"] + 1, -np.ones(n)], 1)])
    ev = ev[np.lexsort((ev[:, 1], ev[:, 0]))]
    res = {
        "trades": n, "days": int(dc.size), "trades_per_day": n / max(dc.size, 1),
        "long_share": float((t["d"] > 0).mean()),
        "mean_net_bp": float(t["net"].mean() * BP), "mean_gross_bp": float(t["gross"].mean() * BP),
        "mean_fee_bp": float(t["fee"].mean() * BP), "mean_slip_bp": float(t["slip"].mean() * BP),
        "mean_fund_bp": float(t["fund"].mean() * BP), "mean_twin_bp": float(t["twin"].mean() * BP),
        "mean_net_minus_twin_bp": float((t["net"] - t["twin"]).mean() * BP),
        "mean_timing_twin_bp": float(t["timing"].mean() * BP) if "timing" in t and t["timing"].notna().any() else None,
        "ci_net_bp": [bn["lo"] * BP, bn["hi"] * BP], "ci_net_minus_twin_bp": [bd["lo"] * BP, bd["hi"] * BP],
        "se_boot_bp": bn["se"] * BP, "mde80_bp": MDE_FACTOR * bn["se"] * BP,
        "net_usdt": float(t["net"].sum() * 1000.0),
        "win_rate": float((t["net"] > 0).mean()),
        "break_even_win_rate": float(ml / (mw + ml)) if (mw + ml) > 0 else None,
        "exit_share": {r: float(v) for r, v in t["reason"].value_counts(normalize=True).items()},
        "two_sided_bars": int(t["two_sided"].astype(bool).sum()),
        "worst_losing_streak": _streak(by_exit["net"].to_numpy()),
        "max_drawdown_usdt": float(np.max(np.maximum.accumulate(np.concatenate([[0.0], cum])) - np.concatenate([[0.0], cum]))),
        "peak_open_positions": int(np.max(np.cumsum(ev[:, 1]))),
        "top5_coins": {k: float(v) for k, v in sym.head(5).items()}, "top5_coins_net_usdt": float(sym.head(5).sum()),
        "worst5_coins": {k: float(v) for k, v in sym.tail(5).items()},
        "coins": int(sym.size), "top5_trades_net_usdt": float(top5_trades),
        "moment_rows": _sub(t[t["moment"] & ~t["top20"]]), "top20_rows": _sub(t[t["top20"]]),
    }
    loss_sum = float(t.loc[t["net"] <= 0, "net"].sum())
    gap_loss = float(t.loc[(t["reason"] == "gap_stop") & (t["net"] <= 0), "net"].sum())
    res["gap_stop_share_of_loss"] = gap_loss / loss_sum if loss_sum < 0 else 0.0
    res["by_year"] = {str(y): _sub(g) for y, g in t.groupby(t["time"].dt.year)}
    return res


def _sub(t: pd.DataFrame) -> dict:
    if not len(t):
        return {"trades": 0}
    return {"trades": int(len(t)), "mean_net_bp": float(t["net"].mean() * BP),
            "mean_gross_bp": float(t["gross"].mean() * BP),
            "mean_net_minus_twin_bp": float((t["net"] - t["twin"]).mean() * BP),
            "net_usdt": float(t["net"].sum() * 1000.0), "win_rate": float((t["net"] > 0).mean())}


def gate(val: dict, pooled: dict) -> dict:
    """[volbot.gate], point estimates: >= 30 trades in 2024, 2024 mean net > 0, 2022-24 mean net - twin > 0."""
    c1 = val.get("trades", 0) >= MIN_TRADES
    c2 = c1 and val["mean_net_bp"] > 0
    c3 = pooled.get("trades", 0) > 0 and pooled["mean_net_minus_twin_bp"] > 0
    return {"trades_2024_at_least_30": bool(c1), "net_2024_above_0": bool(c2), "net_minus_twin_2022_24_above_0": bool(c3),
            "passed": bool(c1 and c2 and c3)}


def forward_verdict(fwd: dict, halves: tuple[dict, dict], gate_passed: bool) -> dict:
    """[volbot.pass_bar] on the forward days."""
    n = fwd.get("trades", 0)
    checks = {
        "1_net_ci_above_0": n > 0 and fwd["mean_net_bp"] > 0 and fwd["ci_net_bp"][0] > 0,
        "2_minus_twin_ci_above_0": n > 0 and fwd["ci_net_minus_twin_bp"][0] > 0,
        "3_both_halves_positive": all(h.get("trades", 0) > 0 and h["net_usdt"] > 0 for h in halves),
        "4_gate_passed": bool(gate_passed),
        "5_at_least_30_trades": n >= MIN_TRADES,
    }
    if all(checks.values()):
        v = "pass"
    elif n >= MIN_TRADES and fwd["mean_net_bp"] <= 0:
        v = "fail"
    else:
        v = "inconclusive"
    return {"verdict": v, "checks": {k: bool(x) for k, x in checks.items()}}
