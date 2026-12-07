"""Historical carry backtest on Binance BTCUSDT (spot + USDⓈ-M perp), definitions in carry/preregistration.toml.

Event order at each funding time T (the bar that opens at T):
  1. funding paid on the position held at T, at the mark price at T (the bar's mark open);
  2. liquidation test on that bar's mark high, with the position as it was;
  3. decision / rebalance check, filled at that bar's close (T + 5 min), spot and perp at their 5m closes
     plus 1 bp slippage and taker fees. Variant (b) decides on rates settled at or before T only.
Between funding times the book doesn't change, so NAV and the liquidation test run vectorized over the bars.
NAV = value if closed at that bar's close (exit fees and slippage included), so every return is net of
entry and exit costs. Returns are on the whole capital (spot + short margin + reserve).

`--period tuning` loads data only up to the end of the tuning period and picks variant (b)'s theta and N.
`--period all` is the one scoring of every variant incl. the held-out period; it needs (b)'s pick logged as
an amendment in the pre-registration first, and appends each run to out/carry_test_runs.jsonl.
"""
from __future__ import annotations

import calendar
import json
import math
import subprocess
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import OUT, ROOT
from . import PREREG_PATH, load_carry_prereg
from .book import Book, Costs
from .data import REST_DIR, Market, load_market

DAY_MS = 86_400_000
BAR_MS = 300_000
OUT_DIR = OUT / "carry"
RESULTS_DIR = ROOT / "carry"
TEST_LOG = OUT / "carry_test_runs.jsonl"


def jdefault(o):
    """json.dumps default: numpy scalars to Python numbers."""
    return o.item() if hasattr(o, "item") else str(o)


def ms(s: str) -> int:
    return calendar.timegm(time.strptime(s.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")) * 1000


def utc(x: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(x) / 1000))


@dataclass
class Run:
    t: np.ndarray
    nav: np.ndarray
    book: Book
    f_used: np.ndarray      # indices into the market's funding arrays inside the run
    trades: int


def simulate(m: Market, L: float, pre: dict, start_ms: int, end_ms: int, policy=None,
             allow_topup: bool = True, costs: Costs | None = None) -> Run:
    c = costs or Costs.from_prereg(pre, live=False)
    mmr = float(pre["margin"]["maintenance_margin"])
    book = Book.new(float(L), float(pre["capital_usdt"]), float(pre["reserve_frac"]), mmr)
    t, spot, perp, mo, mh, mc = m.t, m.spot, m.perp, m.mark_open, m.mark_high, m.mark_close
    i0 = int(np.searchsorted(t, start_ms, "left"))
    i1 = int(np.searchsorted(t, end_ms, "right")) - 1
    nav = np.empty(i1 - i0 + 1)
    sk, pk, pfk = (1 - c.slip) * (1 - c.spot_fee), 1 + c.slip, (1 + c.slip) * c.perp_fee

    def navs(a: int, b: int) -> np.ndarray:
        return (book.qs * spot[a:b] * sk + book.wallet + book.qp * (book.avg - perp[a:b] * pk)
                - book.qp * perp[a:b] * pfk + book.cash)

    def bars(a: int, b: int) -> None:
        if a >= b:
            return
        if book.qp > 0:
            hit = np.flatnonzero(mh[a:b] >= book.liq_price())
            if hit.size:
                j = a + int(hit[0])
                nav[a - i0:j - i0] = navs(a, j)
                extra = book.qp * (1 + mmr) * float(mh[j:b].max()) - book.wallet - book.qp * book.avg
                book.check_liq(float(mh[j]), t=int(t[j]), extra_needed=extra)
                nav[j - i0:b - i0] = navs(j, b)
                return
        nav[a - i0:b - i0] = navs(a, b)

    fidx = np.searchsorted(t, m.f_t)
    inside = np.flatnonzero((fidx > i0) & (fidx <= i1))
    inside = inside[t[fidx[inside]] == m.f_t[inside]]
    if (policy(None) if policy else True):
        book.open(spot[i0], perp[i0], c, t=int(t[i0]))
    nav[0] = navs(i0, i0 + 1)[0]
    cur = i0 + 1
    for k in inside:
        fi = int(fidx[k])
        bars(cur, fi)
        if book.qp > 0:
            book.fund(float(m.f_rate[k]), float(mo[fi]))
            if mh[fi] >= book.liq_price():
                extra = book.qp * (1 + mmr) * float(mh[fi]) - book.wallet - book.qp * book.avg
                book.check_liq(float(mh[fi]), t=int(t[fi]), extra_needed=extra)
        want = policy(int(k)) if policy else True
        s, p, tt = float(spot[fi]), float(perp[fi]), int(t[fi])
        if want and not book.on:
            book.open(s, p, c, t=tt)
        elif not want and book.on:
            book.close(s, p, c, t=tt)
        elif book.on:
            book.rebalance(float(mc[fi]), s, s, p, p, c, t=tt, allow_topup=allow_topup)
        nav[fi - i0] = navs(fi, fi + 1)[0]
        cur = fi + 1
    bars(cur, i1 + 1)
    return Run(t[i0:i1 + 1], nav, book, inside, book.n_trades)


def on_off_policy(m: Market, theta: float, n_neg: int, window: int):
    """Variant (b): enter when the trailing mean of the last `window` settled rates >= theta; exit when the
    last n_neg settled rates are all < 0. Uses rates at or before the decision time only."""
    r = pd.Series(m.f_rate)
    mean = r.rolling(window, min_periods=window).mean().to_numpy()
    neg = (r < 0).astype(int)
    negrun = neg.groupby((neg == 0).cumsum()).cumsum().to_numpy()
    st = {"on": False}

    def policy(k):
        if k is None:
            st["on"] = False
            return False
        if not st["on"] and not math.isnan(mean[k]) and mean[k] >= theta:
            st["on"] = True
        elif st["on"] and negrun[k] >= n_neg:
            st["on"] = False
        return st["on"]

    return policy


def thetas(pre: dict) -> list[tuple[str, float]]:
    b = pre["variants"]["b_on_off"]
    out = []
    for h in b["theta_H_days"]:
        out.append((f"H={h}", 0.0 if h == "inf" else b["round_trip_cost"] / (3 * float(h))))
    return out


# ---- summaries --------------------------------------------------------------------------------------
def summarize(run: Run, cap: float) -> dict:
    nav, t = run.nav, run.t
    s = pd.Series(nav, index=pd.to_datetime(t, unit="ms", utc=True))

    def period(freq: str) -> pd.Series:
        last = s.resample(freq).last().dropna()
        base = last.shift(1)
        base.iloc[0] = cap
        return last / base - 1

    years, months = period("YE"), period("ME")
    peak = np.maximum.accumulate(nav)
    dd = 1 - nav / peak
    days = (t[-1] + BAR_MS - t[0]) / DAY_MS
    b = run.book
    out = {
        "start": utc(t[0]), "end": utc(t[-1] + BAR_MS), "days": round(days, 2),
        "nav_end": float(nav[-1]), "total_return": float(nav[-1] / cap - 1),
        "cagr": float((nav[-1] / cap) ** (365.25 / days) - 1) if days >= 365 and nav[-1] > 0 else None,
        "annualized_simple": float((nav[-1] / cap - 1) * 365.25 / days),
        "years": {str(k.year): float(v) for k, v in years.items()},
        "worst_month": {"month": months.idxmin().strftime("%Y-%m"), "return": float(months.min())},
        "max_drawdown": float(dd.max()), "max_drawdown_at": utc(t[int(dd.argmax())]),
        "funding_usdt": b.funding, "fees_usdt": b.fees, "payments": b.n_funding, "trades": b.n_trades,
        "topups": b.n_topups, "topup_usdt": b.topup_usdt, "resizes": b.n_resizes, "liquidations": b.n_liqs,
        "liq_lost_usdt": b.liq_lost,
        "liq_events": [{"utc": utc(e["t"]), "liq_px": e["liq_px"], "lost": e["lost"],
                        "extra_margin_needed": e["extra_margin_needed"]} for e in b.events if e["event"] == "liquidation"],
    }
    return out


def funding_stats(m: Market, start_ms: int, end_ms: int) -> dict:
    sel = (m.f_t >= start_ms) & (m.f_t <= end_ms)
    r, ft = m.f_rate[sel], m.f_t[sel]
    best, cur, best_end = 0, 0, None
    for i, x in enumerate(r):
        cur = cur + 1 if x < 0 else 0
        if cur > best:
            best, best_end = cur, i
    out = {"payments": int(len(r)), "negative_share": float((r < 0).mean()) if len(r) else None,
           "mean_rate": float(r.mean()) if len(r) else None,
           "mean_annualized_on_notional": float(r.mean() * 3 * 365.25) if len(r) else None,
           "longest_negative_payments": int(best)}
    if best:
        a, z = ft[best_end - best + 1], ft[best_end]
        out["longest_negative_from"], out["longest_negative_to"] = utc(a), utc(z)
        out["longest_negative_days"] = round((z - a) / DAY_MS + 1 / 3, 2)
    return out


def margin_to_survive(m: Market, pre: dict, start_ms: int, end_ms: int) -> dict:
    """[carry.scoring] risk_events, 'without any top-ups': the initial margin, as a multiple of the short's
    notional at entry, that would have kept a never-touched short alive from start to end. Funding received
    counts toward the margin. Per BTC: need(t) = (1 + mmr) * mark_high(t) - entry - funding_so_far(t)."""
    mmr = float(pre["margin"]["maintenance_margin"])
    i0 = int(np.searchsorted(m.t, start_ms, "left"))
    i1 = int(np.searchsorted(m.t, end_ms, "right")) - 1
    entry = float(m.perp[i0])
    fidx = np.searchsorted(m.t, m.f_t)
    ins = (fidx > i0) & (fidx <= i1)
    pay = np.zeros(i1 - i0 + 1)
    np.add.at(pay, fidx[ins] - i0, m.mark_open[fidx[ins]] * m.f_rate[ins])
    need = (1 + mmr) * m.mark_high[i0:i1 + 1] - entry - np.cumsum(pay)
    j = int(need.argmax())
    return {"entry_px": entry, "multiple_of_notional": float(need[j] / entry),
            "worst_at": utc(m.t[i0 + j]), "mark_high_there": float(m.mark_high[i0 + j]),
            "given_at_1x_2x_3x": [1.0, 0.5, 1 / 3]}


def market_for(pre: dict, period: str) -> tuple[Market, int, int]:
    d = pre["data"]
    rest = (REST_DIR / "manifest.json").exists()
    start = ms(d["start_if_rest_approved"] if rest else d["start_if_rest_declined"])
    end = ms(d["end"])
    if period == "tuning":   # the grid and the funding list stop at the tuning end; nothing later reaches the engine
        end = ms(pre["periods"]["tuning"][1]) // BAR_MS * BAR_MS
    m = load_market(start, end)
    if m.qa.get("first_spot") is None:
        raise SystemExit("no spot klines in data/raw/carry_spot_5m: run `python -I -X utf8 -m lmap.carry download` "
                         "after the owner's yes")
    if period == "tuning":
        m = m.slice_until(end)
    return m, start, end


def tuning(pre: dict) -> dict:
    """Pick (b)'s theta and N on the tuning period only (data after it isn't loaded)."""
    m, start, end = market_for(pre, "tuning")
    cap, L = float(pre["capital_usdt"]), float(pre["scored_leverage"])
    b = pre["variants"]["b_on_off"]
    grid = []
    for name, th in thetas(pre):
        for n in b["N_grid"]:
            r = simulate(m, L, pre, start, end, on_off_policy(m, th, int(n), int(b["signal_window"])))
            sm = summarize(r, cap)
            grid.append({"theta_name": name, "theta": th, "N": int(n), "cagr": sm["cagr"],
                         "total_return": sm["total_return"], "trades": sm["trades"], "liquidations": sm["liquidations"],
                         "max_drawdown": sm["max_drawdown"]})
    best = max(g["cagr"] for g in grid)
    tied = [g for g in grid if best - g["cagr"] <= 0.001]
    pick = sorted(tied, key=lambda g: (-g["theta"], -g["N"]))[0]
    a = {f"{l:g}x": summarize(simulate(m, l, pre, start, end), cap) for l in pre["leverages"]}
    res = {"period": [utc(start), utc(end + BAR_MS)], "qa": m.qa, "grid": grid, "pick": pick, "a_tuning": a,
           "funding": funding_stats(m, start, end), "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "tuning.json").write_text(json.dumps(res, indent=1, default=jdefault))
    print(json.dumps({"pick": pick, "qa": m.qa}, indent=1, default=jdefault))
    for g in grid:
        print(f"  {g['theta_name']:>8} theta={g['theta']:.6f} N={g['N']}  CAGR {g['cagr'] * 100:6.2f}%  "
              f"trades {g['trades']:4d}  maxDD {g['max_drawdown'] * 100:5.2f}%")
    return res


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def score_all(pre: dict, raw_pre: dict, note: str = "") -> dict:
    """The one scoring run: every variant on all years and on the held-out period."""
    amend = raw_pre.get("amendments", {})
    if "b_theta" not in amend or "b_N" not in amend:
        raise SystemExit("variant (b)'s theta and N must be logged under [amendments] (committed) before scoring")
    if _git("status", "--porcelain", "--", str(PREREG_PATH.relative_to(ROOT))):
        raise SystemExit("carry/preregistration.toml has uncommitted changes: commit them before scoring")
    m, start, end = market_for(pre, "all")
    cap = float(pre["capital_usdt"])
    ho0, ho1 = ms(pre["periods"]["held_out"][0]), ms(pre["periods"]["held_out"][1])
    bcfg = pre["variants"]["b_on_off"]
    pol = lambda: on_off_policy(m, float(amend["b_theta"]), int(amend["b_N"]), int(bcfg["signal_window"]))  # noqa: E731
    variants = {"a_always_on": lambda: None, "b_on_off": pol}
    res = {"period": [utc(start), utc(end + BAR_MS)], "held_out": [utc(ho0), utc(ho1 + BAR_MS)], "qa": m.qa,
           "b_params": {"theta": amend["b_theta"], "N": amend["b_N"]}, "variants": {},
           "funding": {"all": funding_stats(m, start, end), "tuning": funding_stats(m, start, ho0 - 1),
                       "held_out": funding_stats(m, ho0, ho1)}}
    for name, mk in variants.items():
        v = {}
        for L in pre["leverages"]:
            k = f"{L:g}x"
            v[k] = {"continuous": summarize(simulate(m, L, pre, start, end, mk()), cap),
                    "held_out": summarize(simulate(m, L, pre, ho0, ho1, mk()), cap),
                    "no_topups": summarize(simulate(m, L, pre, start, end, mk(), allow_topup=False), cap)}
        res["variants"][name] = v
        nav2 = simulate(m, float(pre["scored_leverage"]), pre, start, end, mk())
        np.savez_compressed(OUT_DIR / f"nav_{name}_2x.npz", t=nav2.t, nav=nav2.nav)
    # 2-month windows for the live agreement check (scored leverage), fresh book each day in the held-out
    for name, mk in variants.items():
        win = []
        d = ho0
        while d + 61 * DAY_MS <= ho1 + BAR_MS:
            r = simulate(m, float(pre["scored_leverage"]), pre, d, d + 61 * DAY_MS - BAR_MS, mk())
            win.append((r.nav[-1] / cap - 1) * 365.25 / 61)
            d += DAY_MS
        w = np.array(win)
        res[f"two_month_windows_{name[0]}_2x"] = {
            "n": int(len(w)), "p10": float(np.percentile(w, 10)), "p50": float(np.percentile(w, 50)),
            "p90": float(np.percentile(w, 90)), "share_below_5pct": float((w < 0.05).mean()),
            "share_negative": float((w < 0).mean())}
    res["margin_to_survive_no_topups"] = {"all": margin_to_survive(m, pre, start, end),
                                          "held_out": margin_to_survive(m, pre, ho0, ho1)}
    res["criteria_3"] = {name: criteria3(v[f"{float(pre['scored_leverage']):g}x"]) for name, v in res["variants"].items()}
    res["run_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    res["git_head"] = _git("rev-parse", "--short", "HEAD")
    res["note"] = note
    with open(TEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"utc": res["run_utc"], "git_head": res["git_head"], "b_params": res["b_params"],
                            "period": res["period"], "criteria_3": res["criteria_3"], "note": note},
                           default=jdefault) + "\n")
    return res


def criteria3(v: dict) -> dict:
    """CRITERIA.md section 3 (proposed thresholds), on the scored-leverage book."""
    yrs = {y: r for y, r in v["continuous"]["years"].items() if 2020 <= int(y) <= 2026}
    pos = sum(1 for r in yrs.values() if r > 0)
    ho = v["held_out"]
    checks = {
        "years_positive": f"{pos} of {len(yrs)}", "years_ok": pos >= 5,
        "held_out_positive": ho["total_return"] > 0,
        "held_out_cagr": ho["cagr"], "held_out_cagr_ok": ho["cagr"] is not None and ho["cagr"] >= 0.05,
        "no_liquidation_2x": v["continuous"]["liquidations"] == 0 and ho["liquidations"] == 0,
        "topups": v["continuous"]["topups"], "resizes": v["continuous"]["resizes"],
    }
    checks["verdict"] = "pass" if all(checks[k] for k in ("years_ok", "held_out_positive", "held_out_cagr_ok",
                                                          "no_liquidation_2x")) else "fail"
    return checks


def run(period: str = "tuning", note: str = "") -> None:
    import tomllib
    from ..live_common import lower_priority
    lower_priority()
    raw = tomllib.loads(PREREG_PATH.read_text(encoding="utf-8"))
    pre = raw["carry"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if period == "tuning":
        tuning(pre)
        return
    res = score_all(pre, raw, note)
    (OUT_DIR / "results.json").write_text(json.dumps(res, indent=1, default=jdefault))
    from .report import write_report
    write_report(res, pre)
    print(json.dumps(res["criteria_3"], indent=1, default=jdefault))
