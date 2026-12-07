"""Top-movers data: Binance Vision monthly 1h klines and fundingRate files for the frozen universe (movers/universe.json).

Download: the plan written at registration (data/movers/plan.json, from the bucket listing) into new folders
data/raw/movers_k1h and data/raw/movers_funding, each zip checked against its .CHECKSUM (lmap.download.fetch_one),
never extracted.
Load: zips read in memory; `load(last_day)` reads only monthly files up to that day's month and drops every row
after last_day 23:59:59 UTC, so a train run never holds test-period data. Row h of every array is the 1h bar that
starts at t0 + h hours (UTC); column j is panel.symbols[j]. A bar with no trades counts as missing (NaN).
"""
from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import DATA, RAW, ROOT, load_config
from ..load import KLINE_COLS, MAX_CSV_BYTES, _ms, read_zip_csv

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
GRID_START = "2020-11-01"
K_DIR, F_DIR = "movers_k1h", "movers_funding"
PLAN = DATA / "movers" / "plan.json"
UNIVERSE = ROOT / "movers" / "universe.json"


def ms(ts: str) -> int:
    return int(pd.Timestamp(ts, tz="UTC").value // 10**6)


@dataclass
class Panel:
    t0: int                    # ms of row 0
    symbols: list              # column order (sorted names)
    O: np.ndarray              # (hours, symbols) 1h open, high, low, close, quote volume; NaN = no bar / no trades
    H: np.ndarray
    L: np.ndarray
    C: np.ndarray
    QV: np.ndarray
    f_t: list                  # per symbol: funding settlement times (ms, minute-rounded), sorted
    f_rate: list               # per symbol: settled rates
    qa: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return self.O.shape[0]

    def index(self, ts: str) -> int:
        return int((ms(ts) - self.t0) // HOUR_MS)

    def time(self, h: int) -> int:
        return self.t0 + int(h) * HOUR_MS


# ---------------------------------------------------------------------------------------------- download
SAFE_SYMBOL = re.compile(r"[A-Za-z0-9]+")


def local_symbol(sym: str) -> str:
    """The symbol as written in local file names. Five universe symbols have Chinese names (e.g. 币安人生USDT, listed
    from Oct 2025); the shared downloader writes ASCII names only, so these are stored as u_<hex of the UTF-8 name>.
    "_" never occurs in a universe symbol, so the two forms can't collide."""
    return sym if SAFE_SYMBOL.fullmatch(sym) else "u_" + sym.encode("utf-8").hex()


def local_path(folder: str, key: str):
    """Where a plan key is stored (None for a key that doesn't fit data/.../<SYM>/.../<SYM>-...zip)."""
    sym = key.split("/")[5]                  # data/futures/um/monthly/{klines,fundingRate}/<SYM>/...
    fname = key.rsplit("/", 1)[1]
    if not fname.startswith(sym + "-"):
        return None
    fname = local_symbol(sym) + fname[len(sym):]
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.zip", fname):
        return None
    return RAW / folder / fname


def missing_plan_files() -> list:
    """Plan keys with no verified file on disk (zip plus its .ok marker). The test refuses to score unless this is
    empty, because load() silently leaves out a universe symbol without files."""
    out = []
    for folder, key, _ in json.loads(PLAN.read_text(encoding="utf-8")):
        dest = local_path(folder, key)
        if dest is None or not (dest.exists() and dest.with_suffix(".zip.ok").exists()):
            out.append(key)
    return out


def _fetch(base: str, folder: str, key: str) -> tuple[str, str]:
    """lmap.download.fetch_one for ASCII symbols. Otherwise the same steps (CHECKSUM, SHA-256, .ok marker) with the
    URL percent-encoded and the file stored under local_symbol's name."""
    from ..download import _get, _sha256, fetch_one

    if SAFE_SYMBOL.fullmatch(key.split("/")[5]):
        return fetch_one(base, folder, key)
    dest = local_path(folder, key)
    if dest is None:
        return key, "bad-name"
    ok_marker = dest.with_suffix(".zip.ok")
    if dest.exists() and ok_marker.exists():
        return key, "skip"
    url = f"{base}/{urllib.parse.quote(key)}"
    expected = _get(url + ".CHECKSUM").decode("ascii", "replace").split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return key, "bad-checksum-file"
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(_get(url))
    if _sha256(tmp) != expected:
        tmp.unlink()
        return key, "sha-mismatch"
    tmp.replace(dest)
    ok_marker.write_text(expected)
    return key, "ok"


def download() -> dict:
    """Fetch every zip of the registered plan; verified files are skipped, so a rerun resumes."""
    cfg = load_config()
    items = json.loads(PLAN.read_text(encoding="utf-8"))
    for folder in {f for f, _, _ in items}:
        (RAW / folder).mkdir(parents=True, exist_ok=True)
    print(f"{len(items)} zips, {sum(s for _, _, s in items) / 1e6:.1f} MB in the plan", flush=True)
    counts, failures = {}, []
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=cfg["data"]["max_parallel"]) as ex:
        futs = [ex.submit(_fetch, cfg["data"]["download_url"], f, k) for f, k, _ in items]
        for i, fu in enumerate(as_completed(futs), 1):
            try:
                key, status = fu.result()
            except Exception as e:
                key, status = "?", f"error:{type(e).__name__}"
            counts[status.split(":")[0]] = counts.get(status.split(":")[0], 0) + 1
            if status not in ("ok", "skip"):
                failures.append((key, status))
            if i % 1000 == 0:
                print(f"  {i}/{len(items)} {counts} {time.time() - t_start:.0f} s", flush=True)
    man = {"items": len(items), "bytes": sum(s for _, _, s in items), "counts": counts, "failures": failures,
           "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (RAW / "movers_manifest.json").write_text(json.dumps(man, indent=1))
    print("done", counts, f"failures={len(failures)}", flush=True)
    return man


# ---------------------------------------------------------------------------------------------- load
def _month(p) -> str:
    m = re.search(r"-(\d{4}-\d\d)\.zip$", p.name)
    return m.group(1) if m else ""


def _files(folder: str, symbol: str, kind: str, last_month: str) -> list:
    out, name = [], local_symbol(symbol)
    for p in sorted((RAW / folder).glob(f"{name}-{kind}-*.zip")):
        mo = _month(p)
        # the glob for "ETH" must not pick up "ETHFI": the name is symbol-kind-YYYY-MM.zip exactly
        if mo and p.name == f"{name}-{kind}-{mo}.zip" and mo <= last_month:
            out.append(p)
    return out


def read_funding_zip(path) -> pd.DataFrame:
    """calc_time (ms) and rate from a Vision fundingRate zip, with or without a header row."""
    with zipfile.ZipFile(path) as z:
        members = z.namelist()
        if len(members) != 1 or not members[0].endswith(".csv"):
            raise ValueError(f"{path.name}: unexpected members {members}")
        if z.getinfo(members[0]).file_size > MAX_CSV_BYTES:
            raise ValueError(f"{path.name}: CSV too large")
        raw = z.read(members[0])
    has_header = not raw[:64].lstrip()[:1].isdigit()
    df = pd.read_csv(io.BytesIO(raw), header=0 if has_header else None)
    if has_header:
        t, r = df["calc_time"], df["last_funding_rate"]
    else:
        t, r = df.iloc[:, 0], df.iloc[:, -1]
    return pd.DataFrame({"t": _ms(t), "rate": r.astype(float)})


def universe_symbols() -> list:
    return sorted(json.loads(UNIVERSE.read_text(encoding="utf-8"))["symbols"])


def _load_symbol(sym: str, last_month: str, t0: int, end_ms: int):
    frames = [read_zip_csv(p, KLINE_COLS) for p in _files(K_DIR, sym, "1h", last_month)]
    qa = {"files": len(frames)}
    if not frames:
        return sym, None, None, qa
    df = pd.concat(frames, ignore_index=True)
    df["open_time"] = _ms(df["open_time"])
    qa["rows"] = int(len(df))
    qa["off_grid"] = int((df["open_time"] % HOUR_MS != 0).sum())
    df = df[(df["open_time"] % HOUR_MS == 0) & (df["open_time"] >= t0) & (df["open_time"] <= end_ms)]
    qa["duplicates"] = int(df["open_time"].duplicated().sum())
    df = df.drop_duplicates("open_time", keep="last")
    zero = df["count"].astype(float) <= 0
    qa["zero_trade_rows"] = int(zero.sum())
    df = df[~zero]
    idx = ((df["open_time"].to_numpy(np.int64) - t0) // HOUR_MS).astype(np.int64)
    cols = {c: df[c].astype(float).to_numpy() for c in ("open", "high", "low", "close", "quote_volume")}
    ff = [read_funding_zip(p) for p in _files(F_DIR, sym, "fundingRate", last_month)]
    qa["funding_files"] = len(ff)
    if ff:
        fu = pd.concat(ff, ignore_index=True)
        fu["t"] = (fu["t"] + 30_000) // 60_000 * 60_000
        fu = fu.drop_duplicates("t", keep="last").sort_values("t")
        fu = fu[(fu["t"] >= t0) & (fu["t"] <= end_ms)]
        fund = (fu["t"].to_numpy(np.int64), fu["rate"].to_numpy(float))
    else:
        fund = (np.zeros(0, np.int64), np.zeros(0))
    qa["funding_rows"] = int(fund[0].size)
    return sym, (idx, cols), fund, qa


def load(last_day: str, symbols: list | None = None, workers: int = 4) -> Panel:
    """1h bars from GRID_START 00:00 through last_day 23:00 UTC (bar starts), funding settled up to last_day 23:59:59."""
    last_month = last_day[:7]
    t0 = ms(GRID_START)
    end_ms = ms(last_day) + DAY_MS - 1
    n = (end_ms - t0) // HOUR_MS + 1
    syms = symbols if symbols is not None else universe_symbols()
    loaded = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for sym, bars, fund, qa in ex.map(lambda s: _load_symbol(s, last_month, t0, end_ms), syms):
            if bars is not None:
                loaded[sym] = (bars, fund, qa)
    keep = sorted(loaded)
    S = len(keep)
    arr = {c: np.full((n, S), np.nan) for c in ("open", "high", "low", "close", "quote_volume")}
    f_t, f_rate, per_sym = [], [], {}
    for j, sym in enumerate(keep):
        (idx, cols), fund, qa = loaded[sym]
        for c in arr:
            arr[c][idx, j] = cols[c]
        f_t.append(fund[0])
        f_rate.append(fund[1])
        per_sym[sym] = qa
    C = arr["close"]
    lr = np.abs(np.diff(np.log(C), axis=0))
    qa = {"grid": [GRID_START, last_day], "hours": int(n), "symbols_requested": len(syms), "symbols_with_files": S,
          "bars": int(np.isfinite(C).sum()),
          "zero_trade_rows": int(sum(q.get("zero_trade_rows", 0) for q in per_sym.values())),
          "off_grid_rows": int(sum(q.get("off_grid", 0) for q in per_sym.values())),
          "duplicate_rows": int(sum(q.get("duplicates", 0) for q in per_sym.values())),
          "funding_rows": int(sum(q.get("funding_rows", 0) for q in per_sym.values())),
          "symbols_without_funding": sorted(s for s, q in per_sym.items() if q.get("funding_rows", 0) == 0),
          "hourly_abs_log_return_over_1": int(np.nansum(lr > 1.0)),
          "last_bar_ms": int(t0 + (np.where(np.isfinite(C).any(axis=1))[0].max()) * HOUR_MS) if S else None}
    return Panel(t0, keep, arr["open"], arr["high"], arr["low"], C, arr["quote_volume"], f_t, f_rate, qa)
