"""`python -I -X utf8 -m lmap.crowd power|train|test|replicate`: the pre-registered crowded-funding backtest (paper only).

power:     real train funding places the trades, random-walk prices give every return (crowd/power.json).
train:     loads data through 2024-12-31 only; writes crowd/results_train.json (code checks, no tuning), with the
           shuffled-train check (5m / 1h returns permuted, funding and metrics kept).
test:      the one scoring of 2025-01-01..2026-10-31. Refuses until the pass bar is agreed in [amendments], or with
           uncommitted crowd code, or if a test scoring is already logged. Appends to out/crowd_test_runs.jsonl.
replicate: B1..B6 unchanged on ETHUSDT or SOLUSDT ([crowd.replication]), scored once per symbol, logged.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import tomllib

import numpy as np

from ..config import OUT, RAW, ROOT
from ..daytrade.data import load
from ..patterns.engine import Flat
from . import btc, xs
from .metrics import Metrics, read as read_metrics
from .score import verdict

PREREG = ROOT / "crowd" / "preregistration.toml"
TEST_LOG = OUT / "crowd_test_runs.jsonl"
TEST_YEARS = ["2025", "2026"]
WATCHED = ["src/lmap/crowd", "crowd/preregistration.toml", "tests/test_crowd.py"]
TRAIN_END = "2024-12-31"


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def _jdefault(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    raise TypeError(type(o))


def _clean(o):
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _prereg() -> dict:
    return tomllib.loads(PREREG.read_text(encoding="utf-8"))


def _periods(pr: dict) -> dict:
    return {k: tuple(v) for k, v in pr["crowd"]["periods"].items() if k in ("train", "test")}


def load_symbol(sym: str, last_day: str):
    """The day-trade loader pointed at data/alt/<SYM>/raw (as lmap.patterns does for its replication)."""
    from ..daytrade import data as dd
    if sym == "BTCUSDT":
        return load(last_day)
    saved = dd.RAW
    dd.RAW = ROOT / "data" / "alt" / sym / "raw"
    try:
        return load(last_day)
    finally:
        dd.RAW = saved


def metrics_folder(sym: str):
    return RAW / "metrics" if sym == "BTCUSDT" else ROOT / "data" / "alt" / sym / "raw" / "metrics"


def load_single(sym: str, last_day: str) -> tuple[Flat, Metrics]:
    f = Flat.from_market(load_symbol(sym, last_day))
    snaps, mqa = read_metrics(metrics_folder(sym), last_day)
    return f, Metrics(snaps, mqa)


def load_xs(last_day: str):
    from ..movers.data import load as load_panel
    from ..trendml.data import build
    p = load_panel(last_day)
    return build(p)


def _strip(res: dict) -> dict:
    return {k: v for k, v in res.items() if k != "trade_list"}


def _table(res: dict) -> str:
    f = lambda v: "n/a" if v is None or not np.isfinite(v) else f"{v:.1f}"
    lines = ["| Variant | Trades | Net bp (interval) | Rule - timing twin bp (interval) | Gross bp | Funding bp | Max DD % |",
             "|---|---|---|---|---|---|---|"]
    for k, x in res.items():
        ci, ct = x["ci_net_bp"], x["ci_rule_minus_twin_time_bp"]
        lines.append(f"| {k} | {x['trades']} | {f(x['mean_net_bp'])} ({f(ci[0])}, {f(ci[1])}) | "
                     f"{f(x['mean_rule_minus_twin_time_bp'])} ({f(ct[0])}, {f(ct[1])}) | {f(x['mean_gross_bp'])} | "
                     f"{f(x['mean_funding_bp'])} | {100 * x['max_drawdown_frac']:.1f} |")
    return "\n".join(lines)


def _score_single(f: Flat, met: Metrics, period, reps=None) -> dict:
    return btc.score_all(f, met, period, reps=reps, log=lambda s: print(s, flush=True))


def _score_xs(st, period, p_prices=None, reps=None) -> dict:
    out, cache = {}, {}
    for n in xs.X_VARIANTS:
        t0 = time.time()
        out[n] = xs.score_variant(st, n, period, p_prices=p_prices, reps=reps, cache=cache)
        print(f"  {n}: {out[n]['trades']} trades, {time.time() - t0:.0f} s", flush=True)
    return out


# ------------------------------------------------------------------------------------------- commands
def run_power() -> int:
    """[crowd.power]: real train funding places the trades, random walks give the returns."""
    from .synthetic import power_btc, power_xs
    import pandas as pd
    pr = _prereg()
    pw = pr["crowd"]["power"]
    f, met = load_single("BTCUSDT", TRAIN_END)
    end = pd.Timestamp(TRAIN_END)
    window = ((end - pd.Timedelta(days=int(pw["test_like_days"]) - 1)).strftime("%Y-%m-%d"), TRAIN_END)
    train = _periods(pr)["train"]
    res = {"run_utc": _now(), "git_head": _git("rev-parse", "--short", "HEAD"), "window": window,
           "vol_daily": pw["btc_vol_daily"], "data_qa": f.qa, "metrics_qa": met.qa}
    print("BTC power on", window, flush=True)
    res["btc"] = power_btc(f, met, window, float(pw["btc_vol_daily"]))
    print("BTC trade counts on the whole train period", flush=True)
    res["btc_train_counts"] = {}
    pb = btc.period_bars(f, train)
    for n, (stat, hold_h, confirm) in btc.B_VARIANTS.items():
        ev, cnt = btc.events(f, met, stat, confirm)
        tr, sk = btc.make_trades(f, ev, hold_h, pb)
        res["btc_train_counts"][n] = {"trades": len(tr), **cnt, **sk}
    print("cross-section", flush=True)
    st = load_xs(TRAIN_END)
    res["xs"] = {}
    for n, (stat_name, hold_h, _) in xs.X_VARIANTS.items():
        days = xs.period_days(st, window, hold_h)
        tpd = [tuple(len(v) for v in xs.picks(st, int(d), getattr(st, stat_name))) for d in days]
        res["xs"][n] = power_xs(tpd, hold_h, vol_daily=float(pw["xs_vol_daily"]), rho=float(pw["xs_rho"]))
        days_tr = xs.period_days(st, train, hold_h)
        res["xs"][n]["train_trades"] = int(sum(sum(len(v) for v in xs.picks(st, int(d), getattr(st, stat_name)))
                                               for d in days_tr))
    (ROOT / "crowd" / "power.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print(json.dumps(_clean({k: res[k] for k in ("btc", "btc_train_counts", "xs")}), indent=1, default=_jdefault))
    return 0


def run_train() -> int:
    pr = _prereg()
    period = _periods(pr)["train"]
    f, met = load_single("BTCUSDT", period[1])
    print("data:", f.qa, met.qa, flush=True)
    res = {"run_utc": _now(), "git_head": _git("rev-parse", "--short", "HEAD"),
           "dirty": _git("status", "--porcelain", "--", *WATCHED).splitlines(), "period": period,
           "data_qa": f.qa, "metrics_qa": met.qa}
    print("single-symbol variants:", flush=True)
    res["variants"] = _score_single(f, met, period)
    print("shuffled train (5m returns permuted):", flush=True)
    res["shuffled_train"] = {k: _strip(v) for k, v in _score_single(btc.shuffled(f), met, period).items()}
    print("cross-section:", flush=True)
    st = load_xs(period[1])
    res["xs_data_qa"] = st.p.qa
    res["variants"].update(_score_xs(st, period))
    print("shuffled train (1h returns permuted per coin):", flush=True)
    res["shuffled_train"].update(_score_xs(st, period, p_prices=xs.shuffled_panel(st.p)))
    (ROOT / "crowd" / "results_train.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    print("TRAIN\n" + _table(res["variants"]))
    print("SHUFFLED TRAIN\n" + _table(res["shuffled_train"]))
    return 0


def _logged(symbol: str) -> list:
    if not TEST_LOG.exists():
        return []
    rows = [json.loads(x) for x in TEST_LOG.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r.get("symbol", "BTCUSDT") == symbol and r.get("event") == "finished"]


def _refuse(pr: dict, symbol: str) -> str | None:
    if not pr.get("amendments", {}).get("pass_bar_agreed"):
        return "the pass bar isn't agreed yet ([amendments] pass_bar_agreed in crowd/preregistration.toml)"
    dirty = _git("status", "--porcelain", "--", *WATCHED).splitlines()
    if dirty:
        return f"uncommitted crowd code or pre-registration: {dirty}"
    if _logged(symbol):
        return f"{symbol} was already scored ({TEST_LOG.name})"
    return None


def _dd_limit(pr: dict):
    am = pr.get("amendments", {})
    if am.get("pass_bar_drawdown_scored", True) is False:
        return None
    return float(am.get("pass_bar_drawdown_limit", 0.20))


def run_test(note: str) -> int:
    pr = _prereg()
    why = _refuse(pr, "BTCUSDT")
    if why:
        print("Refusing:", why)
        return 2
    periods = _periods(pr)
    dd_limit = _dd_limit(pr)
    started = {"utc": _now(), "event": "started", "symbol": "BTCUSDT", "git_head": _git("rev-parse", "--short", "HEAD"),
               "note": note}
    OUT.mkdir(exist_ok=True)
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(started) + "\n")
    f, met = load_single("BTCUSDT", periods["test"][1])
    print("data:", f.qa, met.qa, flush=True)
    print("train:", flush=True)
    train = _score_single(f, met, periods["train"])
    print("test:", flush=True)
    test = _score_single(f, met, periods["test"])
    st = load_xs(periods["test"][1])
    print("cross-section train:", flush=True)
    train.update(_score_xs(st, periods["train"]))
    print("cross-section test:", flush=True)
    test.update(_score_xs(st, periods["test"]))
    verdicts = {k: verdict(test[k], train[k], dd_limit, TEST_YEARS) for k in test}
    tr_file = ROOT / "crowd" / "results_train.json"
    same = None
    if tr_file.exists():
        old = json.loads(tr_file.read_text(encoding="utf-8"))["variants"]
        same = {k: (old.get(k, {}).get("trades") == train[k]["trades"]
                    and abs((old.get(k, {}).get("mean_net_bp") or 0) - (train[k]["mean_net_bp"] or 0)) < 1e-9)
                for k in train}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": f.qa,
           "metrics_qa": met.qa, "xs_data_qa": st.p.qa, "train_matches_train_only_run": same,
           "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "crowd" / "results_test.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(_clean({"utc": _now(), "event": "finished", "symbol": "BTCUSDT", "git_head": started["git_head"],
                                    "verdicts": {k: v["verdict"] for k, v in verdicts.items()},
                                    "test_trades": {k: test[k]["trades"] for k in test},
                                    "test_mean_net_bp": {k: test[k]["mean_net_bp"] for k in test}}),
                            default=_jdefault) + "\n")
    print("TEST\n" + _table(test))
    print({k: v["verdict"] for k, v in verdicts.items()})
    return 0


def run_replicate(sym: str, note: str, check_only: bool) -> int:
    pr = _prereg()
    if sym not in pr["crowd"]["replication"]["symbols"]:
        print(f"Refusing: {sym} isn't a pre-registered replication symbol.")
        return 2
    periods = _periods(pr)
    if check_only:
        f, met = load_single(sym, periods["train"][1])
        print("data:", f.qa, met.qa)
        return 0
    why = _refuse(pr, sym)
    if why:
        print("Refusing:", why)
        return 2
    dd_limit = _dd_limit(pr)
    started = {"utc": _now(), "event": "started", "symbol": sym, "study": "replication",
               "git_head": _git("rev-parse", "--short", "HEAD"), "note": note}
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(started) + "\n")
    f, met = load_single(sym, periods["test"][1])
    print("data:", f.qa, met.qa, flush=True)
    train = _score_single(f, met, periods["train"])
    test = _score_single(f, met, periods["test"])
    verdicts = {k: verdict(test[k], train[k], dd_limit, TEST_YEARS) for k in test}
    res = {**started, "event": "finished", "periods": periods, "drawdown_limit": dd_limit, "data_qa": f.qa,
           "metrics_qa": met.qa, "train": train, "test": test, "verdicts": verdicts}
    (ROOT / "crowd" / f"replication_{sym}.json").write_text(json.dumps(_clean(res), indent=1, default=_jdefault), encoding="utf-8")
    with open(TEST_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(_clean({"utc": _now(), "event": "finished", "symbol": sym, "study": "replication",
                                    "git_head": started["git_head"], "verdicts": {k: v["verdict"] for k, v in verdicts.items()},
                                    "test_trades": {k: test[k]["trades"] for k in test},
                                    "test_mean_net_bp": {k: test[k]["mean_net_bp"] for k in test}}),
                            default=_jdefault) + "\n")
    print(f"TEST {sym}\n" + _table(test))
    print({k: v["verdict"] for k, v in verdicts.items()})
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmap.crowd")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("power", help="power check: real train funding places trades, random walks give returns")
    sub.add_parser("train", help="train period only (data through 2024-12-31), plus the shuffled-train check")
    t = sub.add_parser("test", help="the one held-out scoring; logged in out/crowd_test_runs.jsonl")
    t.add_argument("--note", default="")
    r = sub.add_parser("replicate", help="ETH/SOL replication of B1..B6, scored once per symbol, logged")
    r.add_argument("--symbol", required=True)
    r.add_argument("--note", default="")
    r.add_argument("--check-data", action="store_true", help="load train data and print counts only")
    a = p.parse_args(argv)
    if a.cmd == "power":
        return run_power()
    if a.cmd == "train":
        return run_train()
    if a.cmd == "replicate":
        return run_replicate(a.symbol, a.note, a.check_data)
    return run_test(a.note)


if __name__ == "__main__":
    sys.exit(main())
