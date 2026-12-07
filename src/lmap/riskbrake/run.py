"""riskbrake runs ([riskbrake.periods]): train (may run more than once while the code is built, each run logged) and
the seen read, once, for all three versions together. Each run writes a started line to out/riskbrake_runs.jsonl
before it computes anything and a finished line after, and refuses on uncommitted code. Paper only, not advice."""
from __future__ import annotations

import json
import math
import subprocess
import time

import numpy as np
import pandas as pd

from ..config import ROOT
from . import book as B
from . import pipeline as PL
from . import readings as R
from .data import DAY_MS, HOUR_MS, SYMBOLS, load, ms

RESULTS = ROOT / "riskbrake"
RUN_LOG = ROOT / "out" / "riskbrake_runs.jsonl"
OWN_PATHS = ("src/lmap/riskbrake", "riskbrake/preregistration.toml", "riskbrake/forward/preregistration.toml",
             "tests/test_riskbrake.py", "tests/test_riskbrake_forward.py")
PERIODS = {"train": (None, "2024-12-31"), "seen": ("2025-01-01", "2026-10-31")}
LEVEL = 1 - 0.05 / 3
BLOCK = 13
DRAWS = 1000
HOURS = (6, 12, 18)


# ---------------------------------------------------------------------------------------------- helpers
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


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def day(t) -> str:
    return pd.Timestamp(int(t), unit="ms", tz="UTC").strftime("%Y-%m-%d")


def boot(x: np.ndarray, level: float = LEVEL, block: int = BLOCK) -> dict:
    from ..slowtrend.engine import boot as sboot
    return sboot(np.asarray(x, float), level=level, block=block)


def mondays(D: np.ndarray, first_ms: int, last_day: str, offset_h: int) -> tuple[int, int]:
    """(j_first, j_exit): the first Monday decision at or after first_ms, and the Monday of the last exit fill, the
    last whose fill (decision + 1 h) is at or before 23:00 of last_day, with whole weeks in between."""
    dow = pd.to_datetime(D, unit="ms", utc=True).day_of_week.to_numpy()
    cand = np.flatnonzero((dow == 0) & (D >= first_ms))
    j0 = int(cand[0])
    end = ms(last_day) + 23 * HOUR_MS
    ok = np.flatnonzero((dow == 0) & (D + HOUR_MS <= end) & (np.arange(D.size) >= j0 + 7))
    j1 = int(ok[-1])
    assert (j1 - j0) % 7 == 0
    return j0, j1


def verdict(st: dict, hold: dict, b1: dict, b4: dict) -> dict:
    c = {"1_cagr_and_interval_above_0": bool(st["cagr"] > 0 and b1["lo"] > 0),
         "2_drawdown_at_most_three_quarters_of_hold": bool(st["max_drawdown"] <= 0.75 * hold["max_drawdown"]),
         "3_calmar_at_least_hold": bool(st["calmar"] is not None and hold["calmar"] is not None
                                        and st["calmar"] >= hold["calmar"]),
         "4_minus_twin_interval_above_0": bool(b4["lo"] > 0)}
    if st["cagr"] <= 0 or not c["2_drawdown_at_most_three_quarters_of_hold"] or not c["3_calmar_at_least_hold"]:
        v = "fail"
    elif all(c.values()):
        v = "pass"
    else:
        v = "inconclusive"
    return {"checks": c, "verdict": v, "missed": [k for k, ok in c.items() if not ok]}


def extra_judgement(st: dict, vst: dict, R_v: np.ndarray, R_vol: np.ndarray, identical: bool) -> dict:
    if identical:
        return {"judgement": "no dataset earned a place"}
    b = boot(R_v - R_vol, level=1 - 0.05 / 2)
    smaller = st["max_drawdown"] < vst["max_drawdown"]
    calmar_ok = st["calmar"] is not None and vst["calmar"] is not None and st["calmar"] >= vst["calmar"]
    if smaller and calmar_ok and b["lo"] > 0:
        j = "helped"
    elif not smaller or not calmar_ok:
        j = "no sign"
    else:
        j = "can't tell"
    return {"judgement": j, "drawdown_smaller": bool(smaller), "calmar_at_least": bool(calmar_ok),
            "minus_vol_boot_97_5": b}


def twin_dist(m: B.Market, books: list, rule_dd: float) -> dict:
    dd = np.array([B.max_drawdown(*B.marks(m, b))["max_drawdown"] for b in books])
    years = (m.D[-1] - m.D[0]) / (365.25 * DAY_MS)
    cagr = np.array([(b.V[-1] / b.V[0]) ** (1 / years) - 1 for b in books])
    q = lambda a: {"mean": float(a.mean()), "p05": float(np.percentile(a, 5)), "p50": float(np.percentile(a, 50)),
                   "p95": float(np.percentile(a, 95))}
    return {"draws": len(books), "max_drawdown": q(dd), "cagr": q(cagr),
            "rule_dd_share_of_twins_at_or_below": float((dd <= rule_dd).mean())}


def level_shares(L: np.ndarray) -> dict:
    f = np.isfinite(L)
    return {"full": float((L[f] == 1).mean()), "half": float((L[f] == 0.5).mean()), "cash": float((L[f] == 0).mean())}


def episode_summary(eps: list, years: float) -> dict:
    vals = np.array([e["value"] for e in eps]) if eps else np.zeros(0)
    tot = float(vals.sum())
    srt = np.sort(vals)
    coin = np.array([e["usdt_by_coin"] for e in eps]).sum(axis=0) if eps else np.zeros(len(SYMBOLS))
    ctot = float(coin.sum())
    return {"count": len(eps), "per_year": len(eps) / years, "sum_log": tot,
            "best5": srt[-5:][::-1].tolist(), "worst5": srt[:5].tolist(),
            "best5_share": float(srt[-5:].sum() / tot) if tot else None,
            "worst5_share": float(srt[:5].sum() / tot) if tot else None,
            "usdt_by_coin": coin.tolist(),
            "bigger_coin_share": float(np.abs(coin).max() / np.abs(coin).sum()) if np.abs(coin).sum() else None,
            "sum_usdt": ctot}


# ---------------------------------------------------------------------------------------------- one period
def period_market(prep: PL.Prep, j0: int, j1: int) -> B.Market:
    h_t0, op, cl = PL.spot_hours(prep.data)
    return B.market(prep.D[j0: j1 + 1], h_t0, op, cl)


def first_decision(prep: PL.Prep, first_ms: int | None) -> int:
    L = prep.lv["VOL"].L
    D = prep.D
    if first_ms is None:
        dow = pd.to_datetime(D, unit="ms", utc=True).day_of_week.to_numpy()
        j = int(np.flatnonzero((dow == 0) & np.isfinite(L))[0])
        return int(D[j])
    return first_ms


def slow_trend_v1(last_day: str, mon: np.ndarray) -> dict:
    """Slow trend V1 over the same weeks, read-only with its own engine, files and costs."""
    from ..slowtrend import data as SD
    from ..slowtrend import engine as SE
    bars = SD.load(last_day)
    dly = SE.daily(bars.t0, bars.close)
    sig = SE.signals_at(dly, mon)
    X = SE.targets(SE.signal(sig, "V1"), SE.scale(sig, "V1"), sig.ok)
    F = SE.fills(bars.t0, bars.open, bars.close, mon)
    b = SE.simulate(F, X)
    close_ff = pd.DataFrame(bars.close).ffill().to_numpy()
    t, v = SE.marks(F, b, close_ff, bars.t0)
    st = SE.book_stats(F, b, t, v)
    return {"stats": {k: st[k] for k in ("cagr", "max_drawdown", "calmar", "sharpe", "total_return", "trades_per_year",
                                         "mean_exposure", "worst_week")},
            "R": b.R, "nav": (t, v)}


def daily_nav(t: np.ndarray, v: np.ndarray) -> pd.Series:
    return pd.Series(v, index=pd.to_datetime(t, unit="ms", utc=True)).resample("D").last().dropna()


def evaluate_period(prep: PL.Prep, j0: int, j1: int, draws: int = DRAWS, full: bool = True) -> dict:
    m = period_market(prep, j0, j1)
    N = m.N
    co = prep.costs
    years = (m.D[-1] - m.D[0]) / (365.25 * DAY_MS)
    hold = {}
    navs = {}
    for name, w in (("HOLD", [0.5, 0.5]), ("HOLD_BTC", [1.0, 0.0]), ("HOLD_ETH", [0.0, 1.0])):
        hb = B.hold(m, w, co)
        Rh = B.weekly(m, hb)
        hold[name] = {**B.stats(m, hb, Rh), "R": Rh}
        navs[name] = daily_nav(*B.marks(m, hb))
    hst = hold["HOLD"]
    ones = np.ones(N)
    ba = B.simulate(m, ones, co)
    Ra = B.weekly(m, ba)
    ast = B.stats(m, ba, Ra)
    navs["ALWAYS_IN"] = daily_nav(*B.marks(m, ba))
    out = {"weeks": N // 7, "first_decision": day(m.D[0]), "last_exit_fill": day(m.D[-1]) + " 01:00",
           "benchmarks": {k: {kk: vv for kk, vv in v.items() if kk != "R"} for k, v in hold.items()},
           "always_in": ast, "versions": {}}
    if not full:
        for v in R.VERSIONS:
            L = prep.lv[v].L[j0:j1]
            b = B.simulate(m, L, co)
            out["versions"][v] = {"stats": B.stats(m, b, B.weekly(m, b))}
        return out
    Rv = {}
    for v in R.VERSIONS:
        lvv = prep.lv[v]
        L = lvv.L[j0:j1]
        b = B.simulate(m, L, co)
        Rw = B.weekly(m, b)
        Rv[v] = Rw
        st = B.stats(m, b, Rw)
        t, vv = B.marks(m, b)
        navs[v] = daily_nav(t, vv)
        b1 = boot(np.log1p(Rw))
        b1["cagr_lo"] = float(np.expm1(b1["lo"] * 365.25 / 7))
        b1["cagr_hi"] = float(np.expm1(b1["hi"] * 365.25 / 7))
        tw = B.twin(m, L, co, draws=draws, seed=0)
        Rtw = np.mean([B.weekly(m, x) for x in tw], axis=0)
        b4 = boot(Rw - Rtw)
        eps = B.episodes(L, b, ba)
        sens = {}
        for name, c2 in (("costs_x2", co.variant(mult=2.0)), ("costs_x0", co.variant(mult=0.0)),
                         ("flat_0.12pct", co.variant(flat_all=0.0012)), ("half_spread_x1.7", co.variant(hs_mult=1.7)),
                         ("half_spread_x2.5", co.variant(hs_mult=2.5))):
            bb = B.simulate(m, L, c2)
            x = B.stats(m, bb, B.weekly(m, bb))
            sens[name] = {k: x[k] for k in ("cagr", "max_drawdown", "calmar", "cost_pct_per_year")}
        bb = B.simulate(m, L, co, cash_rate=0.04)
        x = B.stats(m, bb, B.weekly(m, bb))
        sens["cash_4pct"] = {k: x[k] for k in ("cagr", "max_drawdown", "calmar", "cost_pct_per_year")}
        coins = {}
        for i, sym in enumerate(SYMBOLS):
            bi = B.simulate(m, L, co, coins=[i], weight=1.0, band=2 * B.BAND)
            xi = B.stats(m, bi, B.weekly(m, bi))
            hi = hold["HOLD_BTC" if i == 0 else "HOLD_ETH"]
            coins[sym] = {"rule": {k: xi[k] for k in ("cagr", "max_drawdown", "calmar", "fills_per_year", "stops")},
                          "hold": {k: hi[k] for k in ("cagr", "max_drawdown", "calmar")}}
        pnl = np.array(st["pnl_by_coin"])
        stops = [{"date": day(m.D[j]), "coin": SYMBOLS[i], "avg_price": a, "last_close": c,
                  "close_vs_avg": c / a - 1,
                  "exit_vs_avg_after_cost": next(((f[4] * (1 - f[5])) / a - 1 for f in b.fills
                                                  if f[0] == j and f[1] == i and f[2] < 0), None),
                  "days_out": _days_out(b.Lc[:, i], j)}
                 for j, i, a, c in b.stops]
        res = {"stats": st, "check1_boot_weekly_log": b1, "minus_twin_boot": b4,
               "mde80": {"check1_weekly_log": b1["mde80"], "check4_weekly": b4["mde80"],
                         "check1_sharpe_equiv": b1["mde80"] / (np.log1p(Rw).std(ddof=1)) * math.sqrt(365.25 / 7)},
               "twin": {"mean_weekly": float(Rtw.mean()),
                        "mean_path_cagr": float(np.prod(1 + Rtw) ** (1 / years) - 1),
                        **twin_dist(m, tw, st["max_drawdown"])},
               "verdict": verdict(st, hst, b1, b4),
               "levels": level_shares(L), "episodes": episode_summary(eps, years), "episode_list": eps,
               "stops": stops, "sensitivity": sens, "per_coin": coins,
               "bigger_coin_profit_share": float(np.abs(pnl).max() / np.abs(pnl).sum()) if np.abs(pnl).sum() else None,
               "carried_days": int(lvv.carried[j0:j1].sum()),
               "families_in_score_days": {f: int(sum(f in x for x in lvv.fams[j0:j1])) for f in R.FAMILIES},
               "weekly": {"R": Rw, "R_twin": Rtw}}
        out["versions"][v] = res
    for v in ("ALL", "EARNED"):
        ident = v == "EARNED" and all(x == ("candles",) or x == () for x in prep.lv["EARNED"].fams[j0:j1])
        out["versions"][v]["extra_data"] = extra_judgement(out["versions"][v]["stats"], out["versions"]["VOL"]["stats"],
                                                           Rv[v], Rv["VOL"], ident)
    out["hold_R"] = hold["HOLD"]["R"]
    out["_navs"] = navs
    out["_m"] = m
    return out


def _days_out(Lc: np.ndarray, j: int) -> int:
    k = 0
    while j + k < Lc.size and Lc[j + k] == 0:
        k += 1
    return k


def reading_stats(prep: PL.Prep, j0: int, j1: int) -> dict:
    out = {"readings": {}, "families": {}}
    for r in R.READINGS:
        x = prep.rd[r][j0:j1]
        bk = prep.rk.book[r][j0:j1]
        out["readings"][r] = {"valid_days": {s: int(np.isfinite(x[:, i]).sum()) for i, s in enumerate(SYMBOLS)},
                              "book_rank_days": int(np.isfinite(bk).sum()),
                              "share_rank_above_0.80": float((bk[np.isfinite(bk)] > 0.8).mean()) if np.isfinite(bk).any() else None}
    fam = {f: prep.rk.family[f][j0:j1] for f in R.FAMILIES}
    for f, p in fam.items():
        out["families"][f] = {"days": int(np.isfinite(p).sum()), "in_score_days": int(prep.rk.in_score[f][j0:j1].sum()),
                              "share_above_0.80": float((p[np.isfinite(p)] > 0.8).mean()) if np.isfinite(p).any() else None}
    corr = {}
    for a in R.FAMILIES:
        for b in R.FAMILIES:
            if a < b:
                ok = np.isfinite(fam[a]) & np.isfinite(fam[b])
                corr[f"{a}~{b}"] = (float(pd.Series(fam[a][ok]).rank().corr(pd.Series(fam[b][ok]).rank()))
                                    if ok.sum() > 30 else None)          # Spearman: Pearson on ranks
    out["rank_correlation"] = corr
    return out


def evaluate(step: str, draws: int = DRAWS, log_=print) -> dict:
    lo, last_day = PERIODS[step]
    t0 = time.time()
    d = load(last_day, log=log_)
    prep = PL.prepare(d, 0, log=log_)
    log_(f"  readings, ranks and levels ({time.time() - t0:.0f} s)")
    first = first_decision(prep, None if lo is None else ms(lo))
    j0, j1 = mondays(prep.D, first, last_day, 0)
    for v in R.VERSIONS:                          # all three trade the same weeks
        miss = int((~np.isfinite(prep.lv[v].L[j0:j1])).sum())
        if miss:
            raise AssertionError(f"{v} has no level on {miss} days of the {step} period")
    res = evaluate_period(prep, j0, j1, draws)
    log_(f"  versions, twins and sensitivities ({time.time() - t0:.0f} s)")
    m = res.pop("_m")
    navs = res.pop("_navs")
    mon = prep.D[j0:j1:7]
    st1 = slow_trend_v1(last_day, mon)
    navs["SLOW_TREND_V1"] = daily_nav(*st1.pop("nav"))
    st1["minus_hold_weekly_mean"] = float((st1["R"] - res["hold_R"]).mean())
    res["slow_trend_v1"] = st1
    hours = {}
    for h in HOURS:
        ph = PL.prepare(d, h, log=lambda *_: None)
        a, b_ = mondays(ph.D, int(prep.D[j0]) + h * HOUR_MS, last_day, h)
        r = evaluate_period(ph, a, b_, full=False)
        hours[f"{h:02d}:00"] = {v: {k: r["versions"][v]["stats"][k] for k in ("cagr", "max_drawdown", "calmar")}
                                for v in R.VERSIONS}
        hours[f"{h:02d}:00"]["HOLD"] = {k: r["benchmarks"]["HOLD"][k] for k in ("cagr", "max_drawdown", "calmar")}
    res["decision_hours"] = hours
    log_(f"  decision hours ({time.time() - t0:.0f} s)")
    res["reading_stats"] = reading_stats(prep, j0, j1)
    res["earning"] = {str(y): e for y, e in prep.earned.items()}
    res["earned_families_by_year"] = {str(y): e["families"] for y, e in prep.earned.items()}
    cost_kinds = {}
    for (i, T), p in prep.costs.parts.items():
        if prep.D[j0] <= T <= prep.D[j1] + B.FILL_WINDOW_H * HOUR_MS:
            k = "none" if p is None else p[1]
            cost_kinds[k] = cost_kinds.get(k, 0) + 1
    res["cost_lookups_in_period"] = cost_kinds
    nav = pd.DataFrame(navs)
    res.update({"period": [day(prep.D[j0]), last_day], "step": step,
                "daily_nav": {"dates": [x.strftime("%Y-%m-%d") for x in nav.index], **{c: nav[c].to_numpy() for c in nav}},
                "levels_daily": {"dates": [day(x) for x in prep.D[j0:j1]],
                                 **{v: prep.lv[v].L[j0:j1] for v in R.VERSIONS}},
                "qa": {"data": d.qa, "fill_fallbacks": int(((m.T - (m.D[:, None] + HOUR_MS)) > 0).sum()),
                       "no_fill_bar": int((m.T < 0).sum())},
                "seconds": round(time.time() - t0)})
    return res


# ---------------------------------------------------------------------------------------------- runs and ledger
def ledger_total() -> dict:
    from ..ledger import load as lload, summary
    return summary(lload())


def run_step(step: str, note: str = "", draws: int = DRAWS) -> dict:
    head, dirty = git_head()
    if dirty:
        raise SystemExit(f"uncommitted changes in {dirty}: commit the code before a {step} run")
    if step == "seen":
        if logged("seen"):
            raise SystemExit("the seen read is logged already; it is read once")
        if not logged("train"):
            raise SystemExit("the seen read runs after the train run")
    log({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "started",
         "git_head": head, "note": note})
    res = evaluate(step, draws)
    res.update({"status": "train, not evidence" if step == "train" else "seen, not evidence", "git_head": head,
                "note": note, "ledger_at_run": ledger_total(),
                "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    path = RESULTS / f"results_{step}.json"
    path.write_text(json.dumps(clean(res), indent=1), encoding="utf-8")
    fin = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "event": "finished",
           "git_head": head, "out": str(path.relative_to(ROOT)).replace("\\", "/"),
           "reads": {v: r["verdict"]["verdict"] for v, r in res["versions"].items()},
           "cagr": {v: round(r["stats"]["cagr"], 4) for v, r in res["versions"].items()},
           "max_drawdown": {v: round(r["stats"]["max_drawdown"], 4) for v, r in res["versions"].items()},
           "hold": {"cagr": round(res["benchmarks"]["HOLD"]["cagr"], 4),
                    "max_drawdown": round(res["benchmarks"]["HOLD"]["max_drawdown"], 4)}}
    log(fin)
    print(json.dumps(fin, indent=1), flush=True)
    return res


def ledger_entries(step: str) -> list[dict]:
    """One train-screen entry per read (the three versions together): tries 3 on train, 0 on the seen read."""
    res = json.loads((RESULTS / f"results_{step}.json").read_text(encoding="utf-8"))
    hold = res["benchmarks"]["HOLD"]
    parts = []
    for v, r in res["versions"].items():
        st, tw = r["stats"], r["twin"]
        parts.append(f"{v} CAGR {100 * st['cagr']:.1f}%, max DD {100 * st['max_drawdown']:.1f}%, Calmar "
                     f"{st['calmar']:.2f}, twin {100 * tw['mean_path_cagr']:.1f}%, read {r['verdict']['verdict']}")
    best = max(res["versions"], key=lambda v: res["versions"][v]["stats"]["cagr"])
    bst = res["versions"][best]
    note = (f"BTC+ETH spot, daily brake (full/half/cash), measured costs; HOLD {100 * hold['cagr']:.1f}% a year, max DD "
            f"{100 * hold['max_drawdown']:.1f}%; " + "; ".join(parts) +
            ("; three versions in one read (tries 3)" if step == "train" else
             "; the registered seen read, once, the same three versions as train (tries 0)"))
    return [{"id": f"riskbrake/{step}", "study": "riskbrake", "kind": "train-screen", "coin": "BTCUSDT+ETHUSDT",
             "period": f"{step} {res['period'][0]}..{res['period'][1]}",
             "verdict": "train only, not evidence" if step == "train" else "seen, not evidence",
             "trades": int(sum(r["stats"]["fills"] for r in res["versions"].values())),
             "unit": "% a year (CAGR, spot long/cash, compounding, after costs)",
             "net": 100 * bst["stats"]["cagr"], "twin": 100 * bst["twin"]["mean_path_cagr"],
             "net_minus_twin": 100 * (bst["stats"]["cagr"] - bst["twin"]["mean_path_cagr"]),
             "counts_stop_rule": "no", "tries": 3 if step == "train" else 0,
             "ref": f"riskbrake/results_{step}.json (code {res['git_head'][:7]})",
             "note": f"net and twin are {best}'s (the best CAGR of the three); " + note,
             "added": time.strftime("%Y-%m-%d", time.gmtime())}]
