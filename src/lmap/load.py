"""Parse the Binance Vision zips (read in memory, never extracted) into one 5-minute frame.

Output: data/cache/bars.npz and data/cache/funding.npz, plus out/qa.json (data quality).

Every column in row t describes the bar [t, t+5m) and is known when that bar closes at t+5m:
  open high low close volume quote_volume taker_buy_volume   traded 5m klines
  vwap = quote_volume / volume, tbs = taker_buy_volume / volume
  mark_high mark_low mark_close                              mark-price 5m klines
  oi_end = open-interest snapshot (BTC) at t+5m, the bar's close
The OI snapshot with create_time T is the open interest at T (REST openInterestHist uses the
same convention), so the OI change during bar t is oi_end[t] - oi_end[t-1].
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .config import CACHE, OUT, RAW, load_config, load_prereg

BAR = pd.Timedelta(minutes=5)
BAR_MS = 300_000
KLINE_COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume",
              "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore"]
MAX_CSV_BYTES = 64 * 1024 * 1024  # a 5m monthly kline CSV is ~1 MB; anything huge is not ours


def read_zip_csv(path: Path, names: list[str] | None = None) -> pd.DataFrame:
    """Read the single CSV inside a Vision zip. Handles files with and without a header row."""
    with zipfile.ZipFile(path) as z:
        members = z.namelist()
        if len(members) != 1 or not members[0].endswith(".csv"):
            raise ValueError(f"{path.name}: unexpected members {members}")
        info = z.getinfo(members[0])
        if info.file_size > MAX_CSV_BYTES:
            raise ValueError(f"{path.name}: CSV too large ({info.file_size} bytes)")
        raw = z.read(members[0])
    first = raw[:64].lstrip()
    has_header = not first[:1].isdigit()
    if names is None:
        return pd.read_csv(io.BytesIO(raw))
    df = pd.read_csv(io.BytesIO(raw), header=0 if has_header else None)
    df = df.iloc[:, : len(names)]
    df.columns = names
    return df


def _ms(x: pd.Series) -> pd.Series:
    """Epoch timestamps to ms (Vision moved some datasets to microseconds in 2025)."""
    x = x.astype("int64")
    return x.where(x < 10**14, x // 1000)


def read_klines(folder: Path) -> tuple[pd.DataFrame, dict]:
    frames = [read_zip_csv(p, KLINE_COLS) for p in sorted(folder.glob("*.zip"))]
    df = pd.concat(frames, ignore_index=True)
    df["open_time"] = _ms(df["open_time"])
    n = len(df)
    df = df.drop_duplicates("open_time", keep="last").sort_values("open_time")
    off_grid = int((df["open_time"] % BAR_MS != 0).sum())
    df = df[df["open_time"] % BAR_MS == 0]
    return df.set_index("open_time"), {"files": len(frames), "rows": n, "duplicates": n - len(df) - off_grid,
                                         "off_grid": off_grid}


def read_metrics(folder: Path) -> tuple[pd.Series, dict]:
    frames, files_rows, first_not_midnight = [], [], 0
    for p in sorted(folder.glob("*.zip")):
        d = read_zip_csv(p)
        t = pd.to_datetime(d["create_time"], format="%Y-%m-%d %H:%M:%S", utc=True)
        day = pd.Timestamp(p.stem.split("-metrics-")[1], tz="UTC")
        if len(t) and t.min() != day:
            first_not_midnight += 1
        frames.append(pd.DataFrame({"t": t, "oi": d["sum_open_interest"].astype(float)}))
        files_rows.append(len(d))
    df = pd.concat(frames, ignore_index=True)
    n = len(df)
    ms = (df["t"] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)   # unit-proof
    off_grid = int((ms % BAR_MS != 0).sum())
    df = df.assign(ms=ms)[ms % BAR_MS == 0]
    # Duplicate snapshots: identical copies are dropped; copies that disagree are counted.
    g = df.groupby("ms")["oi"]
    conflicting = int((g.nunique() > 1).sum())
    oi = g.last().sort_index()
    oi = oi[oi > 0]
    qa = {"files": len(files_rows), "rows": n, "off_grid": off_grid, "unique_snapshots": len(oi),
          "conflicting_duplicates": conflicting, "duplicate_rows": n - off_grid - len(oi),
          "files_first_row_not_midnight": first_not_midnight,
          "rows_per_file": pd.Series(files_rows).describe().round(1).to_dict()}
    return oi, qa


def read_funding(folder: Path) -> tuple[pd.DataFrame, dict]:
    frames = []
    for p in sorted(folder.glob("*.zip")):
        d = read_zip_csv(p, ["calc_time", "funding_interval_hours", "last_funding_rate"])
        frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df["calc_time"] = _ms(df["calc_time"])
    df = df.drop_duplicates("calc_time").sort_values("calc_time")
    return df[["calc_time", "last_funding_rate"]], {"files": len(frames), "rows": len(df)}


def assemble(kl: pd.DataFrame, mk: pd.DataFrame, oi: pd.Series, start_ms: int, end_ms: int) -> pd.DataFrame:
    """Regular 5m grid [start, end). Missing bars stay NaN; nothing is filled from the future."""
    grid = np.arange(start_ms, end_ms, BAR_MS, dtype=np.int64)
    f = pd.DataFrame(index=pd.Index(grid, name="t"))
    for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume"]:
        f[c] = kl[c].astype(float).reindex(grid)
    vol = f["volume"]
    f["vwap"] = np.where(vol > 0, f["quote_volume"] / vol.where(vol > 0), f["close"])
    f["tbs"] = np.where(vol > 0, f["taker_buy_volume"] / vol.where(vol > 0), 0.5)
    f["mark_high"] = mk["high"].astype(float).reindex(grid)
    f["mark_low"] = mk["low"].astype(float).reindex(grid)
    f["mark_close"] = mk["close"].astype(float).reindex(grid)
    # oi_end of bar t is the snapshot at t+5m.
    f["oi_end"] = oi.reindex(grid + BAR_MS).to_numpy()
    return f


def save_frame(f: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, t=f.index.to_numpy(np.int64), **{c: f[c].to_numpy(float) for c in f.columns})


def load_frame(path: Path | None = None) -> pd.DataFrame:
    with np.load(path or CACHE / "bars.npz", allow_pickle=False) as z:
        cols = {k: z[k] for k in z.files if k != "t"}
        return pd.DataFrame(cols, index=pd.Index(z["t"], name="t"))


def load_funding(path: Path | None = None) -> pd.DataFrame:
    with np.load(path or CACHE / "funding.npz", allow_pickle=False) as z:
        return pd.DataFrame({"calc_time": z["calc_time"], "rate": z["rate"]})


def qa_frame(f: pd.DataFrame, train: tuple[str, str]) -> dict:
    t = pd.to_datetime(f.index, unit="ms", utc=True)
    day = t.floor("D")
    per_day = pd.DataFrame({"kl": f["close"].notna().to_numpy(), "mk": f["mark_high"].notna().to_numpy(),
                            "oi": f["oi_end"].notna().to_numpy()}, index=day).groupby(level=0).sum()
    full = {c: int((per_day[c] == 288).sum()) for c in per_day}
    short_days = {c: [str(d.date()) + f" ({int(v)})" for d, v in per_day[c][per_day[c] < 288].items()][:40]
                  for c in per_day}

    def gaps(mask: np.ndarray) -> dict:
        miss = ~mask
        if not miss.any():
            return {"missing_bars": 0, "runs": 0, "longest_bars": 0, "longest_at": None}
        d = np.diff(np.concatenate([[0], miss.astype(np.int8), [0]]))
        starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        lens = ends - starts
        k = int(lens.argmax())
        return {"missing_bars": int(miss.sum()), "runs": len(lens), "longest_bars": int(lens[k]),
                "longest_at": str(t[starts[k]])}

    # OI alignment check, on the train period only: if oi_end[t] - oi_end[t-1] is the change during
    # bar t, |dOI| should line up best with bar t's own volume (lag 0), not with t-1 or t+1.
    tr = (t >= pd.Timestamp(train[0], tz="UTC")) & (t < pd.Timestamp(train[1], tz="UTC") + pd.Timedelta(days=1))
    d_oi = f["oi_end"].diff().abs()[tr]
    vol = f["volume"][tr]
    def spearman(a: pd.Series, b: pd.Series) -> float:
        x = pd.concat([a, b], axis=1).dropna().rank()
        return float(np.corrcoef(x.iloc[:, 0], x.iloc[:, 1])[0, 1]) if len(x) > 10 else float("nan")

    lag_corr = {str(k): round(spearman(d_oi, vol.shift(k)), 4) for k in (-2, -1, 0, 1, 2)}
    mark_dev = ((f["mark_close"] / f["close"] - 1).abs()).describe(percentiles=[0.5, 0.99, 0.999]).to_dict()
    return {
        "bars": len(f), "first_bar_utc": str(t[0]), "last_bar_utc": str(t[-1]), "days": len(per_day),
        "days_with_288": full, "days_short_first40": short_days,
        "gaps": {"klines": gaps(f["close"].notna().to_numpy()), "mark": gaps(f["mark_high"].notna().to_numpy()),
                 "oi": gaps(f["oi_end"].notna().to_numpy())},
        "oi_alignment_spearman_absdOI_vs_volume_by_lag": lag_corr,
        "oi_alignment_note": "lag k correlates |oi_end[t]-oi_end[t-1]| with volume of bar t-k; the peak should be at 0",
        "mark_vs_traded_close_absdev": {k: float(v) for k, v in mark_dev.items()},
        "zero_volume_bars": int((f["volume"] == 0).sum()),
    }


def run(cfg: dict | None = None) -> pd.DataFrame:
    cfg = cfg or load_config()
    pre = load_prereg()
    kl, qa_kl = read_klines(RAW / "klines_5m")
    mk, qa_mk = read_klines(RAW / "mark_5m")
    oi, qa_oi = read_metrics(RAW / "metrics")
    fu, qa_fu = read_funding(RAW / "funding")
    start = int(pd.Timestamp(cfg["data"]["metrics_start"], tz="UTC").value // 1_000_000)
    end = int((pd.Timestamp(cfg["data"]["end_date"], tz="UTC") + pd.Timedelta(days=1)).value // 1_000_000)
    # Keep one month of price before the first OI snapshot (for 7-day volatility at the first samples).
    start_px = start - 31 * 86_400_000
    f = assemble(kl, mk, oi, max(start_px, int(kl.index.min())), end)
    save_frame(f, CACHE / "bars.npz")
    np.savez(CACHE / "funding.npz", calc_time=fu["calc_time"].to_numpy(np.int64),
             rate=fu["last_funding_rate"].to_numpy(float))
    qa = {"klines": qa_kl, "mark": qa_mk, "metrics": qa_oi, "funding": qa_fu,
          "frame": qa_frame(f[f.index >= start], tuple(pre["periods"]["train"]))}
    OUT.mkdir(exist_ok=True)
    (OUT / "qa.json").write_text(json.dumps(qa, indent=1, default=str))
    fr = qa["frame"]
    print(f"bars {fr['bars']} from {fr['first_bar_utc']} to {fr['last_bar_utc']}; "
          f"days with 288 rows: {fr['days_with_288']} of {fr['days']}")
    print("gaps:", json.dumps(fr["gaps"]))
    print("metrics:", {k: v for k, v in qa_oi.items() if k != "rows_per_file"})
    print("OI alignment (Spearman |dOI| vs volume by lag):", fr["oi_alignment_spearman_absdOI_vs_volume_by_lag"])
    return f
