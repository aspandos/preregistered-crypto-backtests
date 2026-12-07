"""Study A: spot-hedged carry in BTC, ETH and SOL, weighted each Monday by trailing 7-day funding
(fundcarry/preregistration.toml [a], [a.twins], [periods], [scoring], [gate]).

Data: the carry study's 5m frames, loaded with lmap.carry.data.load_market unchanged (ETH and SOL through
lmap.alt.patched, so they read data/alt/<SYM>/raw). The BTC twin is lmap.carry.backtest.simulate unchanged.
A run loads bars and settlements up to its period's end only.
"""
from __future__ import annotations

import json
import subprocess
import time

import numpy as np
import pandas as pd

from ..config import ROOT
from . import RESULTS, RUN_LOG, load_prereg
from .engine import CoinData, Costs, run
from .score import BAR_MS, block_bootstrap, nav_summary, utc, weekly_returns

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
OWN_PATHS = ["src/lmap/fundcarry", "tests/test_fundcarry.py", "fundcarry/preregistration.toml"]


def ms(s: str) -> int:
    return int(pd.Timestamp(s.replace("Z", ""), tz="UTC").value // 10**6)


# ---- data ---------------------------------------------------------------------------------------
def load_coins(load_start: str, end: str):
    """The three coins on one 5m grid from load_start (for the trailing window) to end."""
    from ..carry.data import load_market
    a, b = ms(load_start), ms(end)
    out, qa, m_btc = [], {}, None
    for sym in COINS:
        t0 = time.time()
        if sym == "BTCUSDT":
            m = load_market(a, b)
            start = ms("2020-01-01T00:00:00Z")
            m_btc = m
        else:
            from ..alt import patched
            from ..alt.steps import carry_start
            with patched(sym) as p:
                m = load_market(a, b)
                s, _ = carry_start(sym, p)
            start = ms(s)
        out.append(CoinData(sym, m.spot, m.perp, m.mark_open, m.mark_high, m.mark_close,
                            m.f_t.astype(np.int64), m.f_rate.astype(float), int(start), 0.004))
        qa[sym] = {**m.qa, "carry_start": utc(start), "load_seconds": round(time.time() - t0, 1)}
        if len(out) > 1 and not np.array_equal(m.t, grid):
            raise SystemExit(f"{sym}: the 5m grid differs from BTC's")
        grid = m.t
    return grid, out, m_btc, qa


# ---- weights (funding settled strictly before T only) -------------------------------------------
def weights_a1(coins: list[CoinData]):
    def fn(T: int) -> dict:
        F = {i: c.trailing(T) for i, c in enumerate(coins) if c.eligible(T)}
        pos = {i: f for i, f in F.items() if f > 0}
        tot = sum(pos.values())
        return {i: f / tot for i, f in pos.items()} if tot > 0 else {}
    return fn


def weights_eq(coins: list[CoinData]):
    def fn(T: int) -> dict:
        el = [i for i, c in enumerate(coins) if c.eligible(T)]
        return {i: 1.0 / len(el) for i in el} if el else {}
    return fn


# ---- one book's details -------------------------------------------------------------------------
def book_result(r, coins: list[CoinData], cap: float, c: Costs, i0: int, grid: np.ndarray) -> dict:
    """The final NAV is the value if closed at the last bar, so the exit fee and slippage are counted here too."""
    s = nav_summary(r.t, r.nav, cap)
    by = {d.name: {"funding": p.funding, "fees_trades": p.fees, "slippage_trades": p.slip_cost,
                   "payments": p.n_payments, "topups": p.n_topups, "topup_usdt": p.topup_usdt,
                   "liquidations": p.n_liqs, "liq_lost": p.liq_lost, "traded": p.traded,
                   "open_at_end": bool(p.qs > 0 or p.qp > 0)} for d, p in zip(coins, r.pos)}
    last = i0 + len(r.t) - 1
    exit_fee = exit_slip = 0.0
    for d, p, name in zip(coins, r.pos, by):
        sp, pp = float(d.spot[last]), float(d.perp[last])
        fee = p.qs * sp * (1 - c.slip) * c.spot_fee + p.qp * pp * (1 + c.slip) * c.perp_fee if p.qs or p.qp else 0.0
        sl = (p.qs * sp + p.qp * pp) * c.slip if p.qs or p.qp else 0.0
        by[name]["exit_fee"], by[name]["exit_slippage"] = fee, sl
        exit_fee += fee
        exit_slip += sl
    funding = sum(v["funding"] for v in by.values())
    fees = sum(v["fees_trades"] for v in by.values()) + exit_fee
    slip = sum(v["slippage_trades"] for v in by.values()) + exit_slip
    pnl = float(r.nav[-1] - cap)
    dec = r.decisions[1:]
    names = [d.name for d in coins]
    years = (r.t[-1] + BAR_MS - r.t[0]) / (365.25 * 86_400_000)
    s.update({
        "funding_usdt": funding, "fees_usdt": fees, "slippage_usdt": slip,
        "price_basis_rest_usdt": pnl - funding + fees + slip,
        "liquidations": sum(p.n_liqs for p in r.pos), "topups": sum(p.n_topups for p in r.pos),
        "resizes": r.n_resizes, "growth_scaled_down": r.n_scaled,
        "turnover_per_year": sum(p.traded for p in r.pos) / float(np.mean(r.nav)) / years,
        "by_coin": by,
        "mean_weight": {n: float(np.mean([x["w"].get(n, 0.0) for x in dec])) if dec else 0.0 for n in names},
        "weeks_held": {n: int(sum(1 for x in dec if x["w"].get(n, 0.0) > 0)) for n in names},
        "weeks_all_usdt": int(sum(1 for x in dec if not x["w"])), "mondays": len(dec),
        "events": [{**e, "utc": utc(e["t"])} for e in r.events][:50],
    })
    return s


def btc_twin(m_btc, L: float, start: int, end: int, c: Costs):
    from ..carry import load_carry_prereg
    from ..carry.backtest import simulate
    from ..carry.book import Costs as CarryCosts
    pre = load_carry_prereg()
    return simulate(m_btc, L, pre, start, end, costs=CarryCosts(c.spot_fee, c.perp_fee, c.slip))


def btc_result(r, cap: float) -> dict:
    s = nav_summary(r.t, r.nav, cap)
    b = r.book
    s.update({"funding_usdt": b.funding, "fees_usdt_trades": b.fees, "liquidations": b.n_liqs, "topups": b.n_topups,
              "resizes": b.n_resizes})
    return s


# ---- the study ----------------------------------------------------------------------------------
def git_head() -> tuple[str, list]:
    def g(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout
    dirty = [ln[3:] for ln in g("status", "--porcelain", "--untracked-files=all", "--", *OWN_PATHS).splitlines()]
    return g("rev-parse", "HEAD").strip(), dirty


def log(entry: dict) -> None:
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(RUN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def logged(step: str) -> list:
    if not RUN_LOG.exists():
        return []
    return [json.loads(x) for x in RUN_LOG.read_text(encoding="utf-8").splitlines() if x.strip()
            and json.loads(x).get("step") == step and json.loads(x).get("event") == "finished"]


def evaluate(load_start: str, start: str, end: str) -> dict:
    pre = load_prereg()
    cm = pre["common"]
    cap, rf, L0 = float(cm["capital_usdt"]), float(cm["reserve_frac"]), float(cm["scored_leverage"])
    base = Costs(float(cm["spot_taker"]), float(cm["perp_taker"]), 0.0001)
    grid, coins, m_btc, qa = load_coins(load_start, end)
    s_ms, e_ms = ms(start), ms(end)
    i0 = int(np.searchsorted(grid, s_ms, "left"))
    out = {"data_qa": qa, "period": [start, end], "loaded_from": load_start,
           "grid_last_bar": utc(int(grid[-1])),
           "settlements_after_end": int(sum(int((c.f_t > grid[-1]).sum()) for c in coins))}

    def books(c: Costs, levs=(L0,)):
        res = {}
        for L in levs:
            res[f"A1_{L:g}x"] = run(coins, grid, s_ms, e_ms, weights_a1(coins), L, cap, rf, c)
        res["EQ_2x"] = run(coins, grid, s_ms, e_ms, weights_eq(coins), L0, cap, rf, c)
        res["BTC_2x"] = btc_twin(m_btc, L0, s_ms, e_ms, c)
        return res

    t0 = time.time()
    main = books(base, levs=(1.0, 2.0, 3.0))
    a1 = main["A1_2x"]
    ks = [d["k"] for d in a1.decisions[1:]]           # Monday decision bars (the opening stub left out)
    wk = {"A1": weekly_returns(a1.nav, i0, ks), "EQ": weekly_returns(main["EQ_2x"].nav, i0, ks),
          "BTC": weekly_returns(main["BTC_2x"].nav, i0, ks)}
    out["books"] = {k: (btc_result(v, cap) if k.startswith("BTC") else book_result(v, coins, cap, base, i0, grid))
                    for k, v in main.items()}
    boot = {"A1": block_bootstrap(wk["A1"]), "EQ": block_bootstrap(wk["EQ"]), "BTC": block_bootstrap(wk["BTC"]),
            "A1_minus_BTC": block_bootstrap(wk["A1"] - wk["BTC"]), "A1_minus_EQ": block_bootstrap(wk["A1"] - wk["EQ"])}
    out["weekly"] = boot
    out["weekly_blocks_sensitivity"] = {f"{b}w": {"A1_minus_BTC": block_bootstrap(wk["A1"] - wk["BTC"], block=b),
                                                  "A1": block_bootstrap(wk["A1"], block=b)} for b in (1, 4, 26)}
    names = [c.name for c in coins]
    out["decisions"] = [{"utc": utc(d["t"]), "w": d["w"], "lam": d["lam"],
                         "F": {n: (coins[i].trailing(d["t"]) if coins[i].eligible(d["t"]) else None)
                               for i, n in enumerate(names)},
                         "A1": float(a1.nav[d["k"] - i0]), "EQ": float(main["EQ_2x"].nav[d["k"] - i0]),
                         "BTC": float(main["BTC_2x"].nav[d["k"] - i0])} for d in a1.decisions]
    sens = {}
    for name, c in (("slippage_x0", Costs(base.spot_fee, base.perp_fee, 0.0)),
                    ("slippage_x2", Costs(base.spot_fee, base.perp_fee, 0.0002)),
                    ("perp_taker_0.04%", Costs(base.spot_fee, 0.0004, base.slip))):
        b = books(c)
        w1, wb = weekly_returns(b["A1_2x"].nav, i0, ks), weekly_returns(b["BTC_2x"].nav, i0, ks)
        sens[name] = {k: {"cagr": nav_summary(v.t, v.nav, cap)["cagr"], "years": nav_summary(v.t, v.nav, cap)["years"]}
                      for k, v in b.items()}
        sens[name]["A1_minus_BTC"] = block_bootstrap(w1 - wb)
    out["sensitivity"] = sens
    out["run_seconds"] = round(time.time() - t0, 1)
    return out


def gate(res: dict) -> dict:
    b = res["books"]["A1_2x"]
    yrs = {y: v for y, v in b["years"].items() if "2020" <= y <= "2024"}
    d = res["weekly"]["A1_minus_BTC"]
    checks = {"1_cagr_at_least_5pct": b["cagr"] is not None and b["cagr"] >= 0.05,
              "2_years_positive_4_of_5": sum(1 for v in yrs.values() if v > 0) >= 4,
              "3_no_liquidation_2x": b["liquidations"] == 0,
              "4_A1_minus_BTC_interval_above_0": d["lo"] > 0}
    if all(checks.values()):
        verdict = "pass"
    elif not (checks["1_cagr_at_least_5pct"] and checks["2_years_positive_4_of_5"] and checks["3_no_liquidation_2x"]) \
            or d["hi"] < 0:
        verdict = "fail"
    else:
        verdict = "inconclusive"
    return {"checks": checks, "years_positive": sum(1 for v in yrs.values() if v > 0), "verdict": verdict}


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return o


def run_step(step: str, note: str = "") -> dict:
    pre = load_prereg()
    per = pre["periods"]
    head, dirty = git_head()
    if dirty:
        raise SystemExit(f"uncommitted changes in {dirty}: commit the code before a {step} run")
    if step == "a-seen":
        if not logged("a-train"):
            raise SystemExit("the seen read runs after the train run")
        if logged("a-seen") and not note:
            raise SystemExit("the seen period was already read once; a rerun needs --note with the reason")
    log({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "started",
         "git_head": head, "note": note})
    if step == "a-train":
        res = evaluate("2019-12-01T00:00:00Z", per["a_train"][0], per["a_train"][1])
        res["gate"] = gate(res)
        path = RESULTS / "results_a_train.json"
    else:
        res = evaluate("2024-12-01T00:00:00Z", per["seen"][0], per["seen"][1])
        res["status"] = pre["periods"]["seen_status"]
        path = RESULTS / "results_a_seen.json"
    res.update({"step": step, "git_head": head, "note": note,
                "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    path.write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    fin = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "finished",
           "git_head": head, "out": str(path.relative_to(ROOT)),
           "A1_2x_cagr": res["books"]["A1_2x"]["cagr"], "EQ_2x_cagr": res["books"]["EQ_2x"]["cagr"],
           "BTC_2x_cagr": res["books"]["BTC_2x"]["cagr"]}
    if "gate" in res:
        fin["gate"] = res["gate"]["verdict"]
    log(fin)
    return res
