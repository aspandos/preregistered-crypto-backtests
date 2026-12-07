"""Two after-the-fact checks of B1's results. They are reported, never scored, and change no verdict.

  btc-exposure  Why the B-engine BTC twin earns more than carry (a) in 2022-23. For each year it reports the funding
                received and the hedged notional / NAV at each settlement for three books: carry (a) as A1's twin ran it
                (lmap.carry.backtest.simulate unchanged, from 2020-01-01), carry (a) from B's first fill, and the
                B-engine BTC twin as b.evaluate builds it. Each book's fund() is wrapped to log the payment, and is
                restored afterwards. Nothing else changes.
  mark-check    Each B1 liquidation against the mark price. The engine tests the perp's last-price high of the hour
                ending at the event (b.prepare); this reads that hour's mark-price high from data/raw/dp_mark_1h (data
                plan batch b1, checksummed, read in memory). A month not downloaded yet is listed as missing.

Writes fundcarry/checks.json; each command replaces only its own key.
`python -I -X utf8 -m lmap.fundcarry.checks btc-exposure|mark-check`
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd

from . import RESULTS, load_prereg
from .a import ms
from .score import utc

OUT_FILE = RESULTS / "checks.json"
HOUR = 3_600_000


def _per_year(rows: list, t_nav: np.ndarray, nav: np.ndarray, cap: float) -> dict:
    """rows: (t_ms, payment, hedged notional). The NAV at a settlement is the run's NAV at that instant."""
    df = pd.DataFrame(rows, columns=["t", "pay", "notional"])
    j = np.clip(np.searchsorted(t_nav, df["t"].to_numpy()), 0, len(nav) - 1)
    df["expo"] = df["notional"] / nav[j]
    df["rate"] = df["pay"] / df["notional"]
    df["year"] = pd.to_datetime(df["t"], unit="ms", utc=True).dt.year
    s = pd.Series(nav, index=pd.to_datetime(t_nav, unit="ms", utc=True))
    last = s.resample("YE").last()
    base = last.shift(1)
    base.iloc[0] = cap
    out = {}
    for y, g in df.groupby("year"):
        at = last.index.year == y
        out[str(y)] = {"return": float((last[at] / base[at] - 1).iloc[0]),
                       "funding_usdt": float(g["pay"].sum()),
                       "rate_sum_on_notional": float(g["rate"].sum()),
                       "hedged_over_nav_mean": float(g["expo"].mean()),
                       "hedged_over_nav_min": float(g["expo"].min()),
                       "hedged_over_nav_max": float(g["expo"].max()), "payments": int(len(g))}
    return out


def btc_exposure() -> dict:
    from ..carry import load_carry_prereg
    from ..carry.backtest import simulate
    from ..carry.book import Book as CarryBook
    from ..carry.book import Costs as CarryCosts
    from ..carry.data import load_market as carry_market
    from . import b as B
    from . import engine as E

    pre = load_prereg()
    cm, per = pre["common"], pre["periods"]
    cap, rf, L = float(cm["capital_usdt"]), float(cm["reserve_frac"]), float(cm["scored_leverage"])
    first_D, end_b = ms(per["b_train"][0]), ms(per["b_train"][1])
    out = {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "target_hedged_over_nav": 1 / (1 + 1 / L + rf), "books": {}}

    # carry (a): simulate() calls fund() only while the short is open and then policy(k) at that settlement
    rec: list = []
    m_btc = carry_market(ms("2019-12-01T00:00:00Z"), ms(per["a_train"][1]))
    pre_c = load_carry_prereg()
    cc = CarryCosts(float(cm["spot_taker"]), float(cm["perp_taker"]), 0.0001)     # a.evaluate's costs

    def policy(k):
        if k is not None and rec and rec[-1][0] is None:
            rec[-1][0] = int(m_btc.f_t[k])
        return True                                    # always on, as policy=None

    orig = CarryBook.fund

    def fund(self, rate, mark):
        rec.append([None, self.qp * mark * rate, self.qp * mark])
        return orig(self, rate, mark)

    CarryBook.fund = fund
    try:
        for label, s_ms in (("carry_a_from_2020", ms(per["a_train"][0])), ("carry_a_from_b_first_fill", first_D + HOUR)):
            rec.clear()
            r = simulate(m_btc, L, pre_c, s_ms, ms(per["a_train"][1]), policy=policy, costs=cc)
            if any(x[0] is None for x in rec):
                raise RuntimeError("a funding payment without its settlement time")
            ev = [e for e in r.book.events if e["event"] in ("resize", "topup")]
            out["books"][label] = {
                "start": utc(s_ms), "funding_usdt": float(r.book.funding),
                "logged_funding_usdt": float(sum(x[1] for x in rec)),
                "years": _per_year(rec, r.t, r.nav, cap),
                "resizes": [{"utc": utc(e["t"]), "why": e["why"]} for e in ev if e["event"] == "resize"],
                "topups_by_year": {y: sum(1 for e in ev if e["event"] == "topup" and utc(e["t"])[:4] == y)
                                   for y in sorted({utc(e["t"])[:4] for e in ev})}}
    finally:
        CarryBook.fund = orig

    # the B-engine BTC twin
    recb: list = []
    m = B.load_market(per["b_train"][1][:10])
    pr = B.prepare(m, first_D, end_b)
    W, _ = B.weights_btc(m, pr.weeks)
    eorig = E.Book.fund

    def efund(self, i, k, rate):
        p = self.pos[i]
        if p.qp > 0:
            fp = float(self.coins[i].f_price[k])
            recb.append((int(m.t[k]), p.qp * fp * rate, p.qp * fp))
        return eorig(self, i, k, rate)

    E.Book.fund = efund
    try:
        r, coins = B.book(pr, W, L, cap, rf, B.Costs(float(cm["spot_taker"]), float(cm["perp_taker"]), 0.0), 1.0)
    finally:
        E.Book.fund = eorig
    lam = [d["lam"] for d in r.decisions]
    out["books"]["b_engine_btc"] = {
        "start": utc(pr.start_ms), "funding_usdt": float(sum(p.funding for p in r.pos)),
        "logged_funding_usdt": float(sum(x[1] for x in recb)), "years": _per_year(recb, r.t, r.nav, cap),
        "decisions": len(r.decisions), "decisions_growth_scaled_down": int(sum(1 for x in lam if x < 1)),
        "resizes": int(r.n_resizes)}
    return out


def mark_check() -> dict:
    from ..config import RAW
    from ..load import KLINE_COLS, _ms, read_zip_csv

    folder = RAW / "dp_mark_1h"
    rows = []
    for period in ("train", "seen"):
        res = json.loads((RESULTS / f"results_b_{period}.json").read_text(encoding="utf-8"))
        for e in res["books"]["B1_2x"]["events"]:
            if e["event"] != "liquidation":
                continue
            bar = int(e["t"]) - HOUR                       # b.prepare: high at t is the bar that opens at t - 1 h
            sym, mo = e["coin"], utc(bar)[:7]
            z = folder / f"{sym}-1h-{mo}.zip"
            row = {"period": period, "coin": sym, "event_utc": e["utc"], "bar_utc": utc(bar),
                   "liq_px": float(e["liq_px"]), "margin_lost_usdt": float(e["lost"]), "file": z.name}
            if not (z.exists() and z.with_suffix(".zip.ok").exists()):
                row["result"] = "missing (not downloaded yet)"
            else:
                df = read_zip_csv(z, KLINE_COLS)
                t = np.asarray(_ms(df["open_time"]), dtype=np.int64)
                hit = np.flatnonzero(t == bar)
                if hit.size == 0:
                    row["result"] = "no mark bar for that hour"
                else:
                    mh = float(df["high"].astype(float).to_numpy()[hit[0]])
                    row["mark_high"] = mh
                    row["result"] = ("mark also reached the liquidation price" if mh >= row["liq_px"] else
                                     "mark stayed below: a mark-price test would not liquidate in this hour")
            rows.append(row)
    return {"made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": "data/raw/dp_mark_1h",
            "liquidations": rows, "checked": sum(1 for r in rows if "mark_high" in r),
            "missing": sum(1 for r in rows if r["result"].startswith("missing"))}


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"btc-exposure": btc_exposure, "mark-check": mark_check}.get(cmd)
    if fn is None:
        raise SystemExit("usage: python -I -X utf8 -m lmap.fundcarry.checks btc-exposure|mark-check")
    res = fn()
    cur = json.loads(OUT_FILE.read_text(encoding="utf-8")) if OUT_FILE.exists() else {}
    cur[cmd] = res
    OUT_FILE.write_text(json.dumps(cur, indent=1), encoding="utf-8")
    if cmd == "mark-check":
        for r in res["liquidations"]:
            print(r["period"], r["coin"], r["bar_utc"], "liq", round(r["liq_px"], 6), "mark high",
                  r.get("mark_high"), "->", r["result"], flush=True)
    else:
        for k, v in res["books"].items():
            print(k, v["start"], {y: (round(x["return"] * 100, 2), round(x["funding_usdt"]),
                                      round(x["hedged_over_nav_mean"], 3)) for y, x in v["years"].items()}, flush=True)
    print("wrote", OUT_FILE, flush=True)


if __name__ == "__main__":
    main()
