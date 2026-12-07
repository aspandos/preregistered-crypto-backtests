"""The steps of alt/preregistration.toml [process], one symbol at a time, each calling BTC's study code unchanged."""
from __future__ import annotations

import copy
import json
import math
import os
import re
import shutil
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

from ..config import ROOT, load_config
from . import (MAX_DOWNLOAD_BYTES, alt_prereg, git_state, log_event, logged_runs, map_config, patched,
               vision_datasets)

DAY_MS = 86_400_000
DAYTRADE_PREREG = ROOT / "daytrade" / "preregistration.toml"


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def _dump(obj, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_clean(obj), indent=1, default=str), encoding="utf-8")


def _copy(src, dst) -> None:
    if src.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


# ------------------------------------------------------------------ download

def download(sym: str) -> dict:
    from .. import download as dl
    cfg = load_config()["data"]
    with patched(sym) as p:
        items = []
        for ds, (prefix, lo, hi) in vision_datasets(sym).items():
            for key, size in dl.list_prefix(cfg["listing_url"], prefix):
                m = re.search(r"-(\d{4}-\d\d(?:-\d\d)?)\.zip$", key)
                if m and lo <= m.group(1) <= hi:
                    items.append((ds, key, size))
        total = sum(s for *_, s in items)
        print(f"{sym}: {len(items)} zips, {total / 1e6:.1f} MB in range", flush=True)
        if total > MAX_DOWNLOAD_BYTES:
            raise SystemExit(f"{sym}: {total / 1e6:.0f} MB is over the 500 MB stop line; ask the owner first")
        for ds in {d for d, _, _ in items}:
            (p["raw"] / ds).mkdir(parents=True, exist_ok=True)
        counts, failures = {}, []
        with ThreadPoolExecutor(max_workers=cfg["max_parallel"]) as ex:
            futs = [ex.submit(dl.fetch_one, cfg["download_url"], d, k) for d, k, _ in items]
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    key, status = f.result()
                except Exception as e:   # network error after retries
                    key, status = "?", f"error:{type(e).__name__}"
                counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
                if status not in ("ok", "skip"):
                    failures.append((key, status))
                if i % 500 == 0:
                    print(f"  {i}/{len(items)} {counts}", flush=True)
        per_ds = {}
        for d, _, s in items:
            per_ds.setdefault(d, [0, 0])
            per_ds[d][0] += 1
            per_ds[d][1] += s
        man = {"symbol": sym, "items": len(items), "bytes": total, "counts": counts, "failures": failures,
               "datasets": {d: {"zips": n, "bytes": b, "range": vision_datasets(sym)[d][1:]} for d, (n, b) in per_ds.items()},
               "sha256": "every zip checked against Binance's .CHECKSUM file (lmap.download.fetch_one)",
               "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        (p["raw"] / "manifest.json").write_text(json.dumps(man, indent=1))
        _dump(man, p["results"] / "download_manifest.json")
        print(sym, "done", counts, f"failures={len(failures)}", flush=True)
        return man


# ------------------------------------------------------------------ study 1: liquidation map

def load(sym: str) -> dict:
    """lmap.load on the symbol's files, then the pre-registered grid check (stop if a level could fall off the grid)."""
    from .. import load as ld
    cfg = map_config(sym)
    with patched(sym) as p:
        f = ld.run(cfg)
        m = cfg["map"]
        low = np.fmin(f["low"].to_numpy(float), f["vwap"].to_numpy(float))
        high = np.fmax(f["high"].to_numpy(float), f["vwap"].to_numpy(float))
        lmin = min(m["leverage"])
        lowest = float(np.nanmin(low)) * (1 - 1 / lmin + m["maintenance_margin"])
        highest = float(np.nanmax(high)) * (1 + 1 / lmin - m["maintenance_margin"])
        chk = {"price_min": m["price_min"], "price_max": m["price_max"], "lowest_possible_long_level": lowest,
               "highest_possible_short_level": highest,
               "ok": bool(lowest > m["price_min"] and highest < m["price_max"])}
        _dump(chk, p["results"] / "map_grid_check.json")
        _copy(p["out"] / "qa.json", p["results"] / "map_qa.json")
        print(sym, "grid check", chk, flush=True)
        if not chk["ok"]:
            raise SystemExit(f"{sym}: a liquidation level could fall off the price grid; stop (alt/preregistration.toml)")
        return chk


def build(sym: str) -> None:
    from .. import build as bd
    with patched(sym) as p:
        bd.run(cfg=map_config(sym))
        _copy(p["cache"] / "build_info.json", p["results"] / "map_build_info.json")


def synthetic(sym: str) -> None:
    from .. import synthetic as sy
    with patched(sym) as p:
        sy.run(cfg=map_config(sym))
        _copy(p["out"] / "synthetic.json", p["results"] / "map_synthetic.json")


def map_train(sym: str) -> None:
    from .. import evaluate as ev
    with patched(sym) as p:
        ev.run(period="train", cfg=map_config(sym))
        _copy(p["out"] / "eval_train.json", p["results"] / "map_eval_train.json")


def validity(sym: str) -> None:
    from .. import validity as va
    with patched(sym) as p:
        va.run(cfg=map_config(sym))
        _copy(p["out"] / "validity.json", p["results"] / "map_validity.json")


# ------------------------------------------------------------------ study 2: day-trade rules

def _daytrade_prereg() -> dict:
    return tomllib.loads(DAYTRADE_PREREG.read_text(encoding="utf-8"))


def _dt_score(m, period: tuple[str, str]) -> dict:
    from ..daytrade.rules import RULES
    from ..daytrade.score import score_rule
    d_lo, d_hi = m.day_index(period[0]), m.day_index(period[1])
    out = {}
    for rule in RULES:
        t0 = time.time()
        out[rule] = score_rule(m, rule, (d_lo, d_hi))
        print(f"  {rule}: {out[rule]['trades']} trades, {time.time() - t0:.0f} s", flush=True)
    return out


def daytrade_train(sym: str) -> dict:
    """As `lmap.daytrade train`: data loaded through the train end only; code checks, no tuning."""
    from ..daytrade.data import load as dt_load
    pr = _daytrade_prereg()
    period = tuple(pr["daytrade"]["periods"]["train"])
    with patched(sym) as p:
        m = dt_load(period[1])
        print(sym, "daytrade data:", m.qa, flush=True)
        res = {"symbol": sym, "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **git_state(),
               "period": period, "data_qa": m.qa, "rules": _dt_score(m, period)}
        _dump(res, p["results"] / "daytrade_results_train.json")
        return res


# ------------------------------------------------------------------ study 3: funding carry

def carry_start(sym: str, p: dict) -> tuple[str, dict]:
    """alt/preregistration.toml [carry_study]: ETH 2020-01-01 00:00; SOL the first funding at or after 00:00 UTC of
    the day after its first perp bar, at which the bar has a spot close, a perp close and a mark high."""
    a = alt_prereg()["carry_study"]
    if sym == "ETHUSDT":
        return a["start_ETHUSDT"], {"rule": "fixed in the pre-registration"}
    from ..carry.data import _klines
    from ..load import read_funding
    perp, spot, mark = _klines(["klines_5m"]), _klines(["carry_spot_5m"]), _klines(["mark_5m"])
    fu = read_funding(p["raw"] / "funding")[0]
    ft = ((fu["calc_time"].astype("int64") + 30_000) // 60_000 * 60_000).to_numpy()
    first_perp = int(perp.index.min())
    day_after = (first_perp // DAY_MS + 1) * DAY_MS
    for t in np.sort(ft[ft >= day_after]):
        t = int(t)
        ok = (t in perp.index and np.isfinite(float(perp.at[t, "close"])) and t in spot.index
              and np.isfinite(float(spot.at[t, "close"])) and t in mark.index and np.isfinite(float(mark.at[t, "high"])))
        if ok:
            s = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t / 1000))
            return s, {"rule": "first funding with spot, perp and mark bars, from the day after the first perp bar",
                       "first_perp_bar_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(first_perp / 1000)),
                       "first_spot_bar_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(spot.index.min()) / 1000))}
    raise SystemExit(f"{sym}: no funding time with all three prices")


def carry_pre(sym: str, start: str) -> dict:
    from ..carry import load_carry_prereg
    pre = copy.deepcopy(load_carry_prereg())
    pre["symbol"] = sym
    pre["venue"] = f"Binance: spot {sym} (long leg) + USD-M perpetual {sym} (short leg)"
    pre["data"]["start_if_rest_declined"] = start   # no REST data here, so market_for() starts at this time
    return pre


def _carry_b(raw_btc: dict) -> tuple[float, int]:
    am, a = raw_btc["amendments"], alt_prereg()["carry_study"]
    if float(am["b_theta"]) != float(a["b_theta"]) or int(am["b_N"]) != int(a["b_N"]):
        raise SystemExit("variant (b) values differ between carry/preregistration.toml and alt/preregistration.toml")
    return float(am["b_theta"]), int(am["b_N"])


def carry_check(sym: str) -> dict:
    """Tuning period only (start..2022-12-31), code checks: (a) at 1x/2x/3x and (b) with BTC's fixed values."""
    from ..carry import PREREG_PATH
    from ..carry import backtest as bt
    raw = tomllib.loads(PREREG_PATH.read_text(encoding="utf-8"))
    theta, n = _carry_b(raw)
    with patched(sym) as p:
        start, how = carry_start(sym, p)
        pre = carry_pre(sym, start)
        m, s, e = bt.market_for(pre, "tuning")
        if m.qa.get("leading_bars_without_prices"):
            raise SystemExit(f"{sym}: bars without prices at the carry start {start}: {m.qa}")
        cap = float(pre["capital_usdt"])
        res = {"symbol": sym, "start": start, "start_rule": how, "period": [bt.utc(s), bt.utc(e + bt.BAR_MS)],
               "qa": m.qa, "b_params": {"theta": theta, "N": n}, "funding": bt.funding_stats(m, s, e),
               "a": {f"{L:g}x": bt.summarize(bt.simulate(m, L, pre, s, e), cap) for L in pre["leverages"]},
               "b_2x": bt.summarize(bt.simulate(m, 2.0, pre, s, e, bt.on_off_policy(
                   m, theta, n, int(pre["variants"]["b_on_off"]["signal_window"]))), cap),
               "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **git_state()}
        _dump(res, p["results"] / "carry_tuning_period_check.json")
        print(sym, "carry check", {"start": start, "qa": m.qa}, flush=True)
        return res


# ------------------------------------------------------------------ held-out scoring, once per symbol and study

def _guard(sym: str, study: str, note: str) -> str:
    st = git_state()
    if st["dirty"]:
        raise SystemExit(f"refusing to score {sym} {study}: uncommitted changes {st['dirty_files']}")
    if logged_runs(sym, study):
        if not note:
            raise SystemExit(f"{sym} {study} was already scored (alt/test_runs.jsonl): a rerun needs --note saying why")
        return note
    return note or f"First and only held-out scoring of {study} on {sym} (alt/preregistration.toml)."


def test_map(sym: str, note: str = "") -> dict:
    from .. import evaluate as ev
    note = _guard(sym, "map", note)
    with patched(sym) as p:
        log_event(sym, "map", "started", note=note)
        os.environ["LMAP_TEST_NOTE"] = f"{sym}: {note}"
        try:
            res = ev.run(period="test", cfg=map_config(sym))
        except BaseException as e:
            log_event(sym, "map", "crashed", error=repr(e)[:300])
            raise
        _copy(p["out"] / "eval_test.json", p["results"] / "map_eval_test.json")
        s = res["summary"]
        log_event(sym, "map", "finished", verdicts={k: s[k]["verdicts"] for k in ("h1", "h2")},
                  n_beats={k: s[k]["n_beats"] for k in ("h1", "h2")})
        return res


def test_daytrade(sym: str, note: str = "") -> dict:
    """As `lmap.daytrade test`: train and test scored from one load through the test end; the pass bar of amendment 1."""
    from ..daytrade.data import load as dt_load
    from ..daytrade.rules import RULES
    from ..daytrade.score import verdict
    pr = _daytrade_prereg()
    am = pr.get("amendments", {})
    if not am.get("pass_bar_agreed"):
        raise SystemExit("the day-trade pass bar isn't agreed in daytrade/preregistration.toml")
    dd_limit = float(am.get("pass_bar_drawdown_limit", 0.20))
    periods = {k: tuple(v) for k, v in pr["daytrade"]["periods"].items() if k in ("train", "test")}
    note = _guard(sym, "daytrade", note)
    with patched(sym) as p:
        log_event(sym, "daytrade", "started", note=note)
        try:
            m = dt_load(periods["test"][1])
            print(sym, "daytrade data:", m.qa, flush=True)
            train, test = _dt_score(m, periods["train"]), _dt_score(m, periods["test"])
            verdicts = {r: verdict(test[r], train[r], dd_limit, ["2025", "2026"]) for r in RULES}
        except BaseException as e:
            log_event(sym, "daytrade", "crashed", error=repr(e)[:300])
            raise
        res = {"symbol": sym, "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **git_state(),
               "note": note, "periods": periods, "drawdown_limit": dd_limit, "data_qa": m.qa,
               "train": train, "test": test, "verdicts": verdicts}
        _dump(res, p["results"] / "daytrade_results_test.json")
        log_event(sym, "daytrade", "finished", verdicts={r: v["verdict"] for r, v in verdicts.items()},
                  test_mean_net_bp={r: round(float(test[r]["mean_net_bp"]), 2) for r in RULES})
        return res


def test_carry(sym: str, note: str = "") -> dict:
    from ..carry import PREREG_PATH
    from ..carry import backtest as bt
    raw = tomllib.loads(PREREG_PATH.read_text(encoding="utf-8"))
    _carry_b(raw)
    note = _guard(sym, "carry", note)
    with patched(sym) as p:
        start, how = carry_start(sym, p)
        pre = carry_pre(sym, start)
        log_event(sym, "carry", "started", note=note, start=start)
        try:
            res = bt.score_all(pre, raw, f"{sym}: {note}")
        except BaseException as e:
            log_event(sym, "carry", "crashed", error=repr(e)[:300])
            raise
        res.update({"symbol": sym, "start_rule": how})
        _dump(res, p["results"] / "carry_results.json")
        log_event(sym, "carry", "finished", criteria_3={k: v["verdict"] for k, v in res["criteria_3"].items()},
                  held_out_cagr={k: v["held_out_cagr"] for k, v in res["criteria_3"].items()})
        return res
