"""slowtrend runs: train once, the seen read once (slowtrend/preregistration.toml). Each run writes a started line to
out/slowtrend_runs.jsonl before it computes anything and a finished line after, and refuses on uncommitted code."""
from __future__ import annotations

import json
import subprocess
import time
from dataclasses import replace

import numpy as np
import pandas as pd

from ..config import ROOT
from . import engine as E
from .data import load, ms

RESULTS = ROOT / "slowtrend"
RUN_LOG = ROOT / "out" / "slowtrend_runs.jsonl"
OWN_PATHS = ("src/lmap/slowtrend", "slowtrend/preregistration.toml", "slowtrend/forward", "tests/test_slowtrend.py")
PERIODS = {"train": ("2017-08-01", "2024-12-31"), "seen": ("2025-01-01", "2026-10-31")}
DRAWS = 1000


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
    rows = [json.loads(x) for x in RUN_LOG.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r.get("step") == step and r.get("event") == "finished"]


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return o


def sub(F: E.Fills, i: int) -> E.Fills:
    return replace(F, P=F.P[:, [i]], lag_h=F.lag_h[:, [i]], Pv=F.Pv[:, [i]])


def hold_targets(K: int, w: list) -> np.ndarray:
    X = np.full((K, len(w)), np.nan)
    X[0] = w
    return X


def dist(books: list, F: E.Fills, close_ff: np.ndarray, t0: int) -> dict:
    """Mean and 5th / 95th percentiles of CAGR, max drawdown and Calmar over twin draws."""
    rows = []
    years = (F.f[-1] - F.f[0]) / (365.25 * E.DAY_MS)
    for b in books:
        _, v = E.marks(F, b, close_ff, t0)
        cagr = (b.V[-1] / b.V[0]) ** (1 / years) - 1
        dd = float((1 - v / np.maximum.accumulate(v)).max())
        rows.append((cagr, dd, cagr / dd if dd > 0 else np.nan))
    a = np.array(rows, float)
    q = lambda c: {"mean": float(np.nanmean(a[:, c])), "p05": float(np.nanpercentile(a[:, c], 5)),
                   "p95": float(np.nanpercentile(a[:, c], 95))}
    return {"draws": len(books), "cagr": q(0), "max_drawdown": q(1), "calmar": q(2)}


def daily_nav(t: np.ndarray, v: np.ndarray) -> pd.Series:
    s = pd.Series(v, index=pd.to_datetime(t, unit="ms", utc=True))
    return s.resample("D").last().dropna()


def run_variant(variant: str, sig: E.Signals, F: E.Fills, close_ff, t0: int, hold_st: dict, draws: int) -> dict:
    s, sc = E.signal(sig, variant), E.scale(sig, variant)
    X = E.targets(s, sc, sig.ok)
    b = E.simulate(F, X)
    t, v = E.marks(F, b, close_ff, t0)
    st = E.book_stats(F, b, t, v, s)
    b1 = E.boot(np.log1p(b.R))
    b1["cagr_lo"], b1["cagr_hi"] = float(np.expm1(b1["lo"] * E.WEEKS_A_YEAR)), float(np.expm1(b1["hi"] * E.WEEKS_A_YEAR))
    tw = E.twin_time(F, s, sc, sig.ok, draws=draws, seed=0)
    Rtw = np.mean([x.R for x in tw], axis=0)
    bd = E.boot(b.R - Rtw)
    ts = E.twin_signal(F, variant, sc, sig.ok, draws=draws, seed=0)
    Rts = np.mean([x.R for x in ts], axis=0)
    sens = {}
    for name, kw in (("costs_x2", {"cost": 2 * E.COST}), ("costs_x0", {"cost": 0.0}), ("cash_4pct", {"cash_rate": 0.04})):
        bb = E.simulate(F, X, **kw)
        tt, vv = E.marks(F, bb, close_ff, t0)
        x = E.book_stats(F, bb, tt, vv)
        sens[name] = {k: x[k] for k in ("cagr", "max_drawdown", "calmar", "sharpe", "cost_pct_per_year")}
    ones = np.where(np.isfinite(s), 1.0, np.nan)
    ba = E.simulate(F, E.targets(ones, sc, sig.ok))
    ta, va = E.marks(F, ba, close_ff, t0)
    coins = {}
    for i, sym in enumerate(("BTC", "ETH")):
        Fi = sub(F, i)
        bi = E.simulate(Fi, E.targets(s[:, [i]], sc[:, [i]], sig.ok[:, [i]], half=1.0), band=2 * E.BAND)
        ti, vi = E.marks(Fi, bi, close_ff[:, [i]], t0)
        hi = E.simulate(Fi, hold_targets(X.shape[0], [1.0]))
        th, vh = E.marks(Fi, hi, close_ff[:, [i]], t0)
        a, h = E.book_stats(Fi, bi, ti, vi, s[:, [i]]), E.book_stats(Fi, hi, th, vh)
        coins[sym] = {"rule": {k: a[k] for k in ("cagr", "max_drawdown", "calmar", "trades_per_year", "mean_exposure")},
                      "hold": {k: h[k] for k in ("cagr", "max_drawdown", "calmar")}}
    res = {"stats": st, "check1_boot_weekly_log": b1, "minus_time_twin_boot": bd,
           "twin_time": {"mean_path_cagr": float(np.prod(1 + Rtw) ** (1 / st["years"]) - 1),
                         "mean_weekly": float(Rtw.mean()), **dist(tw, F, close_ff, t0)},
           "twin_signal": {"mean_path_cagr": float(np.prod(1 + Rts) ** (1 / st["years"]) - 1),
                           "rule_minus_twin_weekly_mean": float((b.R - Rts).mean()), **dist(ts, F, close_ff, t0)},
           "always_in": {k: v_ for k, v_ in E.book_stats(F, ba, ta, va).items()
                         if k in ("cagr", "max_drawdown", "calmar", "sharpe", "mean_exposure", "trades_per_year")},
           "sensitivity": sens, "per_coin": coins,
           "verdict": E.verdict(st, hold_st, b1, bd),
           "weekly": {"R": b.R, "x_btc": b.x_post[:, 0], "x_eth": b.x_post[:, 1], "s_btc": s[:, 0], "s_eth": s[:, 1],
                      "R_twin_time": Rtw},
           "_nav": daily_nav(t, v)}
    return res


def weekdays(d: E.Daily, bars, first_ms: int, last_day: str, variants) -> dict:
    out = {}
    close_ff = pd.DataFrame(bars.close).ffill().to_numpy()
    for o in range(1, 7):
        m = E.decision_times(first_ms + o * E.DAY_MS, ms(last_day), offset_days=o)
        sig = E.signals_at(d, m)
        F = E.fills(bars.t0, bars.open, bars.close, m)
        hb = E.simulate(F, hold_targets(m.size, [0.5, 0.5]))
        ht, hv = E.marks(F, hb, close_ff, bars.t0)
        hs = E.book_stats(F, hb, ht, hv)
        row = {"first_decision": pd.Timestamp(int(m[0]), unit="ms", tz="UTC").strftime("%Y-%m-%d %a"),
               "weeks": int(m.size), "HOLD": {k: hs[k] for k in ("cagr", "max_drawdown", "calmar")}}
        for v in variants:
            s, sc = E.signal(sig, v), E.scale(sig, v)
            b = E.simulate(F, E.targets(s, sc, sig.ok))
            t, val = E.marks(F, b, close_ff, bars.t0)
            x = E.book_stats(F, b, t, val)
            row[v] = {k: x[k] for k in ("cagr", "max_drawdown", "calmar", "trades_per_year")}
        out[["Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][o - 1]] = row
    return out


def evaluate(step: str, draws: int = DRAWS) -> dict:
    lo, last_day = PERIODS[step]
    bars = load(last_day)
    d = E.daily(bars.t0, bars.close)
    first = ms(lo + "T00:00:00Z")
    m = E.decision_times(first, ms(last_day))
    if step == "train":                          # the first Monday with 200 daily closes of both coins
        sig0 = E.signals_at(d, m)
        good = sig0.ok.all(axis=1) & np.isfinite(sig0.sigma).all(axis=1)
        m = m[int(np.argmax(good)):]
    sig = E.signals_at(d, m)
    F = E.fills(bars.t0, bars.open, bars.close, m)
    close_ff = pd.DataFrame(bars.close).ffill().to_numpy()
    books, navs = {}, {}
    for name, w in (("HOLD", [0.5, 0.5]), ("HOLD_BTC", [1.0, 0.0]), ("HOLD_ETH", [0.0, 1.0])):
        hb = E.simulate(F, hold_targets(m.size, w))
        ht, hv = E.marks(F, hb, close_ff, bars.t0)
        books[name] = E.book_stats(F, hb, ht, hv)
        navs[name] = daily_nav(ht, hv)
    hb2 = E.simulate(F, hold_targets(m.size, [0.5, 0.5]), cost=2 * E.COST)
    t2, v2 = E.marks(F, hb2, close_ff, bars.t0)
    hold_x2 = E.book_stats(F, hb2, t2, v2)
    variants = {}
    for v in E.VARIANTS:
        r = run_variant(v, sig, F, close_ff, bars.t0, books["HOLD"], draws)
        navs[v] = r.pop("_nav")
        variants[v] = r
    nav = pd.DataFrame(navs)
    qa = {"bars": bars.qa, "daily_filled": {s: int(d.filled[:, i].sum()) for i, s in enumerate(bars.symbols)},
          "weeks_without_decision": {s: int((~sig.ok[:, i]).sum()) for i, s in enumerate(bars.symbols)},
          "fill_fallbacks": {s: int((F.lag_h[:, i] > 0).sum()) for i, s in enumerate(bars.symbols)},
          "no_fill_bar": {s: int((F.lag_h[:, i] < 0).sum()) for i, s in enumerate(bars.symbols)}}
    return {"period": [lo, last_day], "first_decision": pd.Timestamp(int(m[0]), unit="ms", tz="UTC").isoformat(),
            "last_decision": pd.Timestamp(int(m[-1]), unit="ms", tz="UTC").isoformat(), "weeks": int(m.size),
            "costs": {"per_side": E.COST, "fee": E.FEE, "slippage": E.SLIP, "band": E.BAND},
            "benchmarks": books, "hold_costs_x2": {k: hold_x2[k] for k in ("cagr", "max_drawdown", "calmar")},
            "variants": variants, "weekdays": weekdays(d, bars, int(m[0]) if step == "train" else first, last_day,
                                                       E.VARIANTS),
            "weekly_decisions": [pd.Timestamp(int(x), unit="ms", tz="UTC").strftime("%Y-%m-%d") for x in m],
            "daily_nav": {"dates": [x.strftime("%Y-%m-%d") for x in nav.index], **{c: nav[c].to_numpy() for c in nav}},
            "qa": qa}


def ledger_entries(step: str) -> list[dict]:
    """research/ledger.toml entries of one committed result file (appended with lmap.ledger.append)."""
    res = json.loads((RESULTS / f"results_{step}.json").read_text(encoding="utf-8"))
    hold = res["benchmarks"]["HOLD"]
    out = []
    for v, r in res["variants"].items():
        st, b1, bd, tw = r["stats"], r["check1_boot_weekly_log"], r["minus_time_twin_boot"], r["twin_time"]
        note = (f"spot long/cash BTC+ETH, weekly; CAGR {100 * st['cagr']:.1f}% (98.75%: {100 * b1['cagr_lo']:.1f}.."
                f"{100 * b1['cagr_hi']:.1f}), max DD {100 * st['max_drawdown']:.1f}%; HOLD 50/50 {100 * hold['cagr']:.1f}% a "
                f"year, max DD {100 * hold['max_drawdown']:.1f}%; Calmar {st['calmar']:.2f} vs HOLD {hold['calmar']:.2f}; "
                f"rule - TWIN_TIME {100 * bd['mean'] * E.WEEKS_A_YEAR:.1f}% a year ({100 * bd['lo'] * E.WEEKS_A_YEAR:.1f}.."
                f"{100 * bd['hi'] * E.WEEKS_A_YEAR:.1f}); {st['trades_per_year']:.1f} trades a year")
        if step == "train":
            note += "; missed: " + (", ".join(r["verdict"]["missed"]) or "none")
        # the seen read is the same 4 versions read again: kind train-screen with tries 0 (fundcarry's convention), so
        # the ledger doesn't count them as new scored versions
        out.append({"id": f"slowtrend/{v}/{step}", "study": "slowtrend",
                    "kind": "backtest" if step == "train" else "train-screen", "coin": "BTCUSDT+ETHUSDT",
                    "period": f"{step} {res['first_decision'][:10]}..{res['period'][1]}",
                    "verdict": r["verdict"]["verdict"] if step == "train" else "seen, not evidence",
                    "trades": int(st["trades"]), "unit": "% a year (CAGR, spot long/cash, compounding, after costs)",
                    "net": 100 * st["cagr"], "twin": 100 * tw["mean_path_cagr"],
                    "net_minus_twin": 100 * (st["cagr"] - tw["mean_path_cagr"]), "counts_stop_rule": "no",
                    "tries": 1 if step == "train" else 0, "ref": f"slowtrend/results_{step}.json (code {res['git_head'][:7]})",
                    "note": note + ("" if step == "train" else "; the registered seen read, once; tries 0 (same version as train)"),
                    "added": time.strftime("%Y-%m-%d", time.gmtime())})
    return out


def ledger_total() -> dict:
    from ..ledger import load as lload, summary
    return summary(lload())


def run_step(step: str, note: str = "") -> dict:
    head, dirty = git_head()
    if dirty:
        raise SystemExit(f"uncommitted changes in {dirty}: commit the code before a {step} run")
    if logged(step) and not note:
        raise SystemExit(f"the {step} run is logged already; a rerun needs --note with the reason")
    if step == "seen" and not logged("train"):
        raise SystemExit("the seen read runs after the train run")
    log({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "started",
         "git_head": head, "note": note})
    res = evaluate(step)
    res.update({"step": step, "status": "scored once (pass bar agreed 29 Nov 2026 19:29 UTC)" if step == "train"
                else "seen, not evidence", "git_head": head, "note": note, "ledger_at_run": ledger_total(),
                "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    path = RESULTS / f"results_{step}.json"
    path.write_text(json.dumps(_clean(res), indent=1), encoding="utf-8")
    fin = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "finished",
           "git_head": head, "out": str(path.relative_to(ROOT)).replace("\\", "/"),
           "verdicts": {v: r["verdict"]["verdict"] for v, r in res["variants"].items()},
           "cagr": {v: round(r["stats"]["cagr"], 4) for v, r in res["variants"].items()},
           "hold_cagr": round(res["benchmarks"]["HOLD"]["cagr"], 4)}
    log(fin)
    print(json.dumps(fin, indent=1), flush=True)
    return res
