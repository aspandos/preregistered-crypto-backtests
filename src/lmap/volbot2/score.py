"""volbot2 scoring ([volbot2.scoring], [volbot2.gate]): per-trade and per-attempt statistics, the day-block bootstrap
(lmap.movers.score.block_bootstrap) at 99.17% for 6 versions, and the gate."""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from ..movers.score import block_bootstrap
from ..volbot.score import _streak, day_arrays

N_VERSIONS = 6
INTERVAL = 1 - 0.05 / N_VERSIONS
MDE_FACTOR = NormalDist().inv_cdf(1 - 0.05 / (2 * N_VERSIONS)) + NormalDist().inv_cdf(0.80)
BLOCK = 7
MIN_TRADES = 30
BP = 1e4


def _boot(t: pd.DataFrame, t0: int, period, col, block: int, interval: float) -> dict:
    s, c = day_arrays(t, t0, *period, col)
    b = block_bootstrap(s, c, block=block, interval=interval)
    return {"lo": b["lo"] * BP, "hi": b["hi"] * BP, "se": b["se"] * BP}


def stats(att: pd.DataFrame, t0: int, period: tuple[str, str], block: int = BLOCK, interval: float = INTERVAL) -> dict:
    """att: one row per attempt (filled or missed); trades are the filled attempts."""
    if not len(att):
        return {"attempts": 0, "trades": 0}
    t = att[att["filled"]]
    n, na = len(t), len(att)
    res = {"attempts": na, "trades": n, "missed": na - n, "filled_share": n / na,
           "filled_share_long": float(att.loc[att["d"] > 0, "filled"].mean()) if (att["d"] > 0).any() else None,
           "filled_share_short": float(att.loc[att["d"] < 0, "filled"].mean()) if (att["d"] < 0).any() else None,
           "long_share": float((att["d"] > 0).mean())}
    dm = _boot(att, t0, period, lambda x: (x["outcome"] - x["twin"]).to_numpy(), block, interval)
    do = _boot(att, t0, period, "outcome", block, interval)
    res.update({"mean_minus_twin_bp": float((att["outcome"] - att["twin"]).mean() * BP),
                "ci_minus_twin_bp": [dm["lo"], dm["hi"]],
                "mean_twin_bp": float(att["twin"].mean() * BP),
                "mean_outcome_per_attempt_bp": float(att["outcome"].mean() * BP),
                "ci_outcome_per_attempt_bp": [do["lo"], do["hi"]],
                "mean_timing_twin_bp": float(att["timing"].mean() * BP) if att["timing"].notna().any() else None})
    if not n:
        return res
    win, loss = t.loc[t["net"] > 0, "net"], t.loc[t["net"] <= 0, "net"]
    mw, ml = (float(win.mean()) if len(win) else 0.0), (float(-loss.mean()) if len(loss) else 0.0)
    bn = _boot(t, t0, period, "net", block, interval)
    days = day_arrays(t, t0, *period, "net")[1].size
    by_exit = t.sort_values(["xb", "T"])
    cum = np.cumsum(by_exit["net"].to_numpy() * 1000.0)
    cum0 = np.concatenate([[0.0], cum])
    sym = t.groupby("symbol")["net"].sum().sort_values(ascending=False) * 1000.0
    ev = np.concatenate([np.stack([t["T"], np.ones(n)], 1), np.stack([t["xb"] + 1, -np.ones(n)], 1)])
    ev = ev[np.lexsort((ev[:, 1], ev[:, 0]))]
    res.update({
        "days": int(days), "trades_per_day": n / max(days, 1),
        "mean_net_bp": float(t["net"].mean() * BP), "ci_net_bp": [bn["lo"], bn["hi"]],
        "se_boot_bp": bn["se"], "mde80_bp": MDE_FACTOR * bn["se"],
        "mean_gross_bp": float(t["gross"].mean() * BP), "mean_fee_bp": float(t["fee"].mean() * BP),
        "mean_slip_bp": float(t["slip"].mean() * BP), "mean_fund_bp": float(t["fund"].mean() * BP),
        "mean_cost_bp": float((t["fee"] + t["slip"]).mean() * BP),
        "net_usdt": float(t["net"].sum() * 1000.0), "win_rate": float((t["net"] > 0).mean()),
        "break_even_win_rate": float(ml / (mw + ml)) if (mw + ml) > 0 else None,
        "exit_share": {r: float(v) for r, v in t["reason"].value_counts(normalize=True).items()},
        "worst_losing_streak": _streak(by_exit["net"].to_numpy()),
        "max_drawdown_usdt": float(np.max(np.maximum.accumulate(cum0) - cum0)),
        "peak_open_positions": int(np.max(np.cumsum(ev[:, 1]))),
        "coins": int(sym.size), "top5_coins": {k: float(v) for k, v in sym.head(5).items()},
        "top5_coins_net_usdt": float(sym.head(5).sum()), "worst5_coins": {k: float(v) for k, v in sym.tail(5).items()},
        "top5_trades_net_usdt": float(t["net"].nlargest(5).sum() * 1000.0),
        "by_year": {str(y): sub(g) for y, g in att.groupby(att["time"].dt.year)},
    })
    if att["top20"].any() or att["moment"].any():
        res["top20_rows"] = sub(att[att["top20"]])
        res["moment_only_rows"] = sub(att[att["moment"] & ~att["top20"]])
    if "symbol" in att and att["symbol"].nunique() <= 3:
        res["by_coin"] = {s: sub(g) for s, g in att.groupby("symbol")}
    return res


def sub(att: pd.DataFrame) -> dict:
    if not len(att):
        return {"attempts": 0, "trades": 0}
    t = att[att["filled"]]
    out = {"attempts": int(len(att)), "trades": int(len(t)),
           "mean_minus_twin_bp": float((att["outcome"] - att["twin"]).mean() * BP)}
    if len(t):
        out.update({"mean_net_bp": float(t["net"].mean() * BP), "mean_gross_bp": float(t["gross"].mean() * BP),
                    "mean_cost_bp": float((t["fee"] + t["slip"]).mean() * BP),
                    "net_usdt": float(t["net"].sum() * 1000.0), "win_rate": float((t["net"] > 0).mean())})
    return out


def gate(wf: dict, val: dict, pooled: dict) -> dict:
    """[volbot2.gate], point estimates: >= 30 trades in 2022-23 and in 2024; mean net > 0 in each; 2022-24 mean
    (version - twin) per attempt > 0. Reported with it: whether the pooled net's 99.17% interval is above zero."""
    c1 = wf.get("trades", 0) >= MIN_TRADES and val.get("trades", 0) >= MIN_TRADES
    c2 = c1 and wf["mean_net_bp"] > 0 and val["mean_net_bp"] > 0
    c3 = pooled.get("attempts", 0) > 0 and pooled["mean_minus_twin_bp"] > 0
    lo = pooled.get("ci_net_bp", [np.nan])[0]
    return {"trades_at_least_30_each": bool(c1), "net_above_0_each": bool(c2),
            "minus_twin_2022_24_above_0": bool(c3), "passed": bool(c1 and c2 and c3),
            "pooled_net_interval_above_0": bool(np.isfinite(lo) and lo > 0)}
