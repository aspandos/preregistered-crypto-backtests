"""ETHUSDT and SOLUSDT runs of the three historical BTC studies (alt/preregistration.toml).

Every study runs BTC's own code unchanged. This package only points that code at per-symbol folders and passes the
per-symbol settings the pre-registration allows (start dates, price-grid bounds, the map's shorter train period):

  data/alt/<SYMBOL>/raw     Binance Vision zips (SHA-256 checked, never extracted)
  data/alt/<SYMBOL>/cache   bars.npz, funding.npz, h1_*.csv, h2_*.csv
  out/alt/<SYMBOL>/         working outputs, as out/ is for BTC (gitignored)
  alt/<SYMBOL>/             committed results; alt/test_runs.jsonl logs every held-out scoring

`patched(symbol)` swaps the path constants and the config/pre-registration loaders inside the study modules, checks
that no module-level path still points at a BTC output, and restores everything on exit. config.toml, the BTC
pre-registrations and every BTC output stay untouched; `btc_snapshot()` lets a run prove that afterwards.
"""
from __future__ import annotations

import copy
import importlib
import inspect
import json
import re
import subprocess
import sys
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

from ..config import DATA, OUT, ROOT, load_config, load_prereg

SYMBOLS = ("ETHUSDT", "SOLUSDT")
ALT_DIR = ROOT / "alt"
ALT_PREREG = ALT_DIR / "preregistration.toml"
LOG = ALT_DIR / "test_runs.jsonl"
FIRST_MONTH = {"ETHUSDT": "2020-01", "SOLUSDT": "2020-09"}   # first Vision perp month (bucket listing, 28 Nov 2026)
END_MONTH, END_DAY = "2026-10", "2026-10-31"
MAX_DOWNLOAD_BYTES = 500_000_000                              # the stop line agreed for this study

# BTC files that a run must never write (live data folders are excluded: the live processes write there).
PROTECTED = [ROOT / "out", ROOT / "report", ROOT / "daytrade", ROOT / "carry", DATA / "cache", DATA / "raw"]
ALLOWED_INPUTS = {("lmap.carry", "PREREG_PATH"), ("lmap.carry.backtest", "PREREG_PATH"),   # read-only (BTC's carry
                  ("lmap.carry", "CARRY_DATA")}                                            # definitions); live-only
MODULES = ["lmap.download", "lmap.load", "lmap.build", "lmap.evaluate", "lmap.synthetic", "lmap.validity",
           "lmap.daytrade.data", "lmap.daytrade.engine", "lmap.daytrade.rules", "lmap.daytrade.score",
           "lmap.carry", "lmap.carry.book", "lmap.carry.data", "lmap.carry.backtest"]


def paths(sym: str) -> dict[str, Path]:
    return {"raw": DATA / "alt" / sym / "raw", "cache": DATA / "alt" / sym / "cache", "out": OUT / "alt" / sym,
            "results": ALT_DIR / sym}


def alt_prereg() -> dict:
    with open(ALT_PREREG, "rb") as f:
        return tomllib.load(f)


def map_prereg(sym: str) -> dict:
    """BTC's preregistration.toml with the map study's per-symbol periods (alt/preregistration.toml [map_study])."""
    a = alt_prereg()["map_study"]
    pre = copy.deepcopy(load_prereg())
    pre["periods"]["burn_in"] = list(a["burn_in"])
    pre["periods"]["train"] = list(a["train"])
    pre["periods"]["test"] = list(a["test"])
    return pre


def map_config(sym: str) -> dict:
    """BTC's config.toml with the symbol, the data range and the price grid of alt/preregistration.toml."""
    a = alt_prereg()["map_study"]
    cfg = copy.deepcopy(load_config())
    cfg["data"]["symbol"] = sym
    cfg["data"]["metrics_start"] = a["oi_start"]
    cfg["data"]["klines_start_month"] = FIRST_MONTH[sym]
    cfg["data"]["end_date"] = END_DAY
    lo, hi = a["price_grid"][sym]
    cfg["map"]["price_min"], cfg["map"]["price_max"] = float(lo), float(hi)
    return cfg


def vision_datasets(sym: str) -> dict[str, tuple[str, str, str]]:
    """(Vision prefix, first, last) per local dataset folder, as listed in alt/preregistration.toml [data]."""
    base, first = sym.removesuffix("USDT"), FIRST_MONTH[sym]
    oi = alt_prereg()["map_study"]["oi_start"]
    return {
        "metrics": (f"data/futures/um/daily/metrics/{sym}/", oi, END_DAY),
        "klines_5m": (f"data/futures/um/monthly/klines/{sym}/5m/", first, END_MONTH),
        "mark_5m": (f"data/futures/um/monthly/markPriceKlines/{sym}/5m/", first, END_MONTH),
        "funding": (f"data/futures/um/monthly/fundingRate/{sym}/", first, END_MONTH),
        "carry_spot_5m": (f"data/spot/monthly/klines/{sym}/5m/", first, END_MONTH),
        "liq_binance_cm": (f"data/futures/cm/daily/liquidationSnapshot/{base}USD_PERP/", "2023-06-25", "2024-10-14"),
    }


# ------------------------------------------------------------------ redirection and its guard

def _targets(sym: str) -> dict[str, dict]:
    p = paths(sym)
    cfg, pre = map_config(sym), map_prereg(sym)
    cfg_fn = lambda path=None: copy.deepcopy(cfg)    # noqa: E731
    pre_fn = lambda path=None: copy.deepcopy(pre)    # noqa: E731
    return {
        "lmap.download": {"RAW": p["raw"]},
        "lmap.load": {"RAW": p["raw"], "CACHE": p["cache"], "OUT": p["out"], "load_config": cfg_fn, "load_prereg": pre_fn},
        "lmap.build": {"CACHE": p["cache"], "load_config": cfg_fn, "load_prereg": pre_fn},
        "lmap.evaluate": {"CACHE": p["cache"], "OUT": p["out"], "load_config": cfg_fn, "load_prereg": pre_fn},
        "lmap.synthetic": {"OUT": p["out"], "load_config": cfg_fn, "load_prereg": pre_fn},
        # Tardis is not used here, so the private appendix (report/private/) is never written.
        "lmap.validity": {"RAW": p["raw"], "OUT": p["out"], "REPORT": p["out"] / "report", "load_config": cfg_fn,
                          "load_prereg": pre_fn, "write_private": lambda priv: None},
        "lmap.daytrade.data": {"RAW": p["raw"]},
        "lmap.carry.data": {"RAW": p["raw"], "REST_DIR": p["raw"] / "carry_rest_2019"},
        # backtest imports its own REST_DIR binding: left on BTC's, market_for() would see BTC's 2019 REST files.
        "lmap.carry.backtest": {"OUT": p["out"], "REST_DIR": p["raw"] / "carry_rest_2019",
                                "OUT_DIR": p["out"] / "carry", "RESULTS_DIR": p["results"],
                                "TEST_LOG": p["out"] / "carry_test_runs.jsonl"},
    }


def _paths_in(obj) -> list[Path]:
    if isinstance(obj, Path):
        return [obj]
    if isinstance(obj, (list, tuple)):
        return [x for o in obj for x in _paths_in(o)]
    return []


def btc_path_leaks(sym: str) -> list[str]:
    """Module-level paths (and function defaults) in the study modules that point at a BTC output."""
    p = paths(sym)
    allowed = [p["raw"], p["cache"], p["out"], p["results"], ALT_DIR]
    leaks = []
    for name in MODULES:
        mod = sys.modules.get(name)
        if mod is None:
            continue
        for attr, val in vars(mod).items():
            cands = _paths_in(val)
            if inspect.isfunction(val) and val.__module__ == name and val.__defaults__:
                cands += _paths_in(val.__defaults__)
            for path in cands:
                if (name, attr) in ALLOWED_INPUTS:
                    continue
                if any(path.is_relative_to(r) for r in PROTECTED) and not any(path.is_relative_to(a) for a in allowed):
                    leaks.append(f"{name}.{attr} -> {path}")
    return leaks


@contextmanager
def patched(sym: str):
    if sym not in SYMBOLS:
        raise ValueError(f"{sym}: alt/preregistration.toml covers {SYMBOLS} only")
    for name in MODULES:
        importlib.import_module(name)
    saved = []
    try:
        for name, attrs in _targets(sym).items():
            mod = sys.modules[name]
            for attr, val in attrs.items():
                if not hasattr(mod, attr):
                    raise AttributeError(f"{name}.{attr} doesn't exist: the redirection is out of date")
                saved.append((mod, attr, getattr(mod, attr)))
                setattr(mod, attr, val)
        leaks = btc_path_leaks(sym)
        if leaks:
            raise RuntimeError("paths still pointing at BTC outputs: " + "; ".join(leaks))
        for k in ("raw", "cache", "out", "results"):
            paths(sym)[k].mkdir(parents=True, exist_ok=True)
        (paths(sym)["out"] / "carry").mkdir(exist_ok=True)   # carry.backtest.score_all saves NAVs here (run() made it for BTC)
        yield paths(sym)
    finally:
        for mod, attr, val in reversed(saved):
            setattr(mod, attr, val)


def btc_snapshot() -> dict[str, tuple[int, int]]:
    """Size and mtime of every BTC output and cache file (alt folders excluded)."""
    snap = {}
    for root in PROTECTED:
        if not root.exists():
            continue
        for f in root.rglob("*"):
            if f.is_file() and not f.is_relative_to(OUT / "alt"):
                st = f.stat()
                snap[str(f.relative_to(ROOT))] = (st.st_size, st.st_mtime_ns)
    return snap


# New files count only under names that BTC's own modules write. Other sessions add files of their own to data/raw
# and out/ (e.g. the S1 history download), and those aren't this package's business.
BTC_OUTPUT_NAMES = re.compile(r"^(out[\\/](eval_|synthetic|qa\.json|validity|test_runs|daytrade_|carry_|carry[\\/]|extra_)"
                              r"|data[\\/]cache[\\/](bars\.npz|funding\.npz|h[12]_|build_info)"
                              r"|report[\\/]|daytrade[\\/]|carry[\\/])")
# BTC's own raw inputs (lmap download, carry, validity, extra). Other sessions' raw folders and logs are left out.
BTC_INPUT_NAMES = re.compile(r"^data[\\/]raw[\\/](manifest\.json|klines_5m|mark_5m|metrics|funding|carry_|liq_binance_cm"
                             r"|deribit_dvol|tardis_)")


def snapshot_diff(a: dict, b: dict) -> list[str]:
    """BTC study files that existed before and changed or vanished, plus new files with a BTC output name."""
    changed = {k for k in a if a[k] != b.get(k) and (BTC_OUTPUT_NAMES.match(k) or BTC_INPUT_NAMES.match(k))}
    new = {k for k in b.keys() - a.keys() if BTC_OUTPUT_NAMES.match(k)}
    return sorted(changed | new)


# ------------------------------------------------------------------ git state and the held-out log

def git_state() -> dict:
    """Like evaluate.git_state, except that this package's own outputs (results, the log) never count as dirty."""
    def run(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout
        except Exception:
            return ""
    st = run("status", "--porcelain", "--untracked-files=all")
    dirty = []
    for ln in st.splitlines():
        if len(ln) <= 3:
            continue
        f = ln[3:].strip('"')
        if f == "alt/test_runs.jsonl" or any(f.startswith(f"alt/{s}/") for s in SYMBOLS):
            continue
        if not ln.startswith("??") or f.startswith(("src/", "tests/")) or f.endswith(".toml"):
            dirty.append(f)
    return {"git_head": run("rev-parse", "--short", "HEAD").strip(), "dirty": bool(dirty), "dirty_files": dirty}


def log_event(sym: str, study: str, event: str, **extra) -> dict:
    rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, "symbol": sym, "study": study,
           **git_state(), **extra}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def logged_runs(sym: str, study: str) -> list[dict]:
    if not LOG.exists():
        return []
    rows = [json.loads(x) for x in LOG.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r.get("symbol") == sym and r.get("study") == study]
