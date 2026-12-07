"""Score H1 and H2 as pre-registered.

Out-of-sample rule: predictions for quarter [Q, Q') come from models fitted only on samples whose
outcome had resolved before Q (H1: first-touch bar closed before Q; H2: tau + 24h <= Q), counting
from the start of the train period. `--period train` uses the first train year as the initial fit
and scores 2022-01 .. 2024-12 quarter by quarter; `--period test` refits at every test quarter.
The primary H1 statistic needs no fitting: it compares hits with the distance-only b/(a+b).
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import time

import numpy as np
import pandas as pd

from .config import CACHE, OUT, ROOT, assumption_sets, load_config, load_prereg
from .build import ms

SEED = 20261127
H4 = 4 * 3_600_000
DAY = 86_400_000


# ------------------------------------------------------------------ statistics helpers

def logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_logit(X: np.ndarray, y: np.ndarray, iters: int = 100) -> np.ndarray:
    """Logistic regression by Newton steps (tiny ridge for stability)."""
    beta = np.zeros(X.shape[1])
    for _ in range(iters):
        z = np.clip(X @ beta, -30, 30)
        pr = 1 / (1 + np.exp(-z))
        g = X.T @ (y - pr)
        H = (X * (pr * (1 - pr))[:, None]).T @ X + 1e-8 * np.eye(X.shape[1])
        step = np.linalg.solve(H, g)
        beta += step
        if np.max(np.abs(step)) < 1e-10:
            break
    return beta


def predict_logit(X: np.ndarray, beta: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))


def fit_ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(X, y, rcond=None)[0]


def quarter_starts(lo_ms: int, hi_ms: int) -> list[int]:
    """Calendar quarter starts Q with lo <= Q < hi."""
    q = pd.Timestamp(lo_ms, unit="ms", tz="UTC")
    q = pd.Timestamp(year=q.year, month=3 * ((q.month - 1) // 3) + 1, day=1, tz="UTC")
    out = []
    while int(q.value // 1_000_000) < hi_ms:
        if int(q.value // 1_000_000) >= lo_ms:
            out.append(int(q.value // 1_000_000))
        q = q + pd.DateOffset(months=3)
    return out


def training_mask(tau: np.ndarray, t_res: np.ndarray, usable: np.ndarray, fit_start: int, Q: int) -> np.ndarray:
    """Samples a model fitted at quarter start Q may learn from: outcome known before Q."""
    return usable & (tau >= fit_start) & (t_res < Q)


def oos_predict(X: dict[str, np.ndarray], y: np.ndarray, tau: np.ndarray, t_res: np.ndarray, usable: np.ndarray,
                fit_start: int, qs: list[int], hi: int, fit, predict) -> tuple[dict[str, np.ndarray], list[dict]]:
    """Expanding-window predictions: quarter [Q, Q') is predicted by models fitted on training_mask(Q)."""
    pred = {k: np.full(len(y), np.nan) for k in X}
    coefs = []
    for i, Q in enumerate(qs):
        Qn = qs[i + 1] if i + 1 < len(qs) else hi
        tr = training_mask(tau, t_res, usable, fit_start, Q)
        tg = usable & (tau >= Q) & (tau < Qn)
        row = {"quarter": str(pd.Timestamp(Q, unit="ms").date()), "n_fit": int(tr.sum()), "n_pred": int(tg.sum())}
        for k, Xk in X.items():
            beta = fit(Xk[tr], y[tr])
            pred[k][tg] = predict(Xk[tg], beta)
            row[k] = [round(float(b), 5) for b in beta]
        coefs.append(row)
    return pred, coefs


def block_bootstrap(slot: np.ndarray, n_slots: int, values: dict[str, np.ndarray], stat, block: int,
                    reps: int, seed: int = SEED) -> tuple[float, float, float]:
    """Moving-block bootstrap over a regular time grid of sample slots (some slots empty).

    Each replicate glues ceil(n/block) randomly started blocks of `block` consecutive slots,
    the last one cut to length, and evaluates stat() on the summed values.
    """
    sums = {k: np.bincount(slot, weights=v, minlength=n_slots) for k, v in values.items()}
    point = stat({k: s.sum() for k, s in sums.items()})
    block = min(block, n_slots)
    cs = {k: np.concatenate([[0.0], np.cumsum(s)]) for k, s in sums.items()}
    n_full, rem = divmod(n_slots, block)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n_slots - block + 1, size=(reps, n_full))
    last = rng.integers(0, n_slots - rem + 1, size=reps) if rem else None
    tot = {}
    for k, c in cs.items():
        t = (c[starts + block] - c[starts]).sum(1)
        if rem:
            t = t + c[last + rem] - c[last]
        tot[k] = t
    with np.errstate(divide="ignore", invalid="ignore"):
        boot = np.asarray(stat(tot), dtype=float)
    boot = boot[np.isfinite(boot)]
    if not len(boot) or not np.isfinite(point):      # no samples at all (e.g. a set with no cluster pairs)
        return float(point), float("nan"), float("nan")
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(point), float(lo), float(hi)


def verdict(lo: float, hi: float) -> str:
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return "no samples"
    return "beats baseline" if lo > 0 else ("worse than baseline" if hi < 0 else "no evidence")


# ------------------------------------------------------------------ H1

def h1_designs(df: pd.DataFrame) -> dict[str, np.ndarray]:
    x1 = logit(df["p0_up"].to_numpy(float))
    one = np.ones(len(df))
    mr = np.log(df["mass_up"].to_numpy(float) / df["mass_down"].to_numpy(float))
    return {"empirical": np.column_stack([one, x1]), "map": np.column_stack([one, x1, mr])}


def eval_h1(h1: pd.DataFrame, pre: dict, lo: int, hi: int, first_q: int, fit_start: int) -> dict:
    """lo/hi: decision-time range of the scored period; first_q: first quarter with OOS predictions."""
    P = pre["h1"]
    d = h1[(h1["tau"] >= fit_start)].reset_index(drop=True)
    tau = d["tau"].to_numpy(np.int64)
    in_p = (tau >= lo) & (tau < hi)
    status = d["status"].to_numpy(object)
    outcome = d["outcome"].fillna("").to_numpy(object)
    counts = pd.Series(status[in_p]).value_counts().to_dict()           # sample / no_pair / ...
    counts.update(pd.Series(outcome[in_p & (status == "sample")]).value_counts().to_dict())
    counts["decision_times"] = int(in_p.sum())
    res = outcome == "resolved"
    mu, md = d["mass_up"].to_numpy(float), d["mass_down"].to_numpy(float)
    equal = res & (mu == md)
    counts["equal_mass_excluded"] = int((equal & in_p).sum())
    res = res & ~equal
    y = d["y_up_first"].to_numpy(float)
    p0 = d["p0_up"].to_numpy(float)
    larger_up = mu > md
    hit = np.where(larger_up, y, 1 - y)
    p0_larger = np.where(larger_up, p0, 1 - p0)

    # Primary: excess hit rate of the larger cluster over b/(a+b), on every resolved sample in the period.
    sel = res & in_p
    n_slots = int((hi - lo) // H4)
    slot = ((tau[sel] - lo) // H4).astype(np.int64)
    exc = hit[sel] - p0_larger[sel]
    block = P["bootstrap_block_days"] * 24 // P["sample_every_hours"]
    pt, ci_lo, ci_hi = block_bootstrap(slot, n_slots, {"x": exc, "n": np.ones(len(exc))},
                                       lambda s: s["x"] / s["n"], block, P["bootstrap_reps"])
    n = int(sel.sum())
    out = {"n_resolved": n, "counts": {k: int(v) for k, v in counts.items()},
           "hit_rate_larger": float(hit[sel].mean()) if n else float("nan"),
           "mean_p0_larger": float(p0_larger[sel].mean()) if n else float("nan"),
           "share_larger_is_up": float(larger_up[sel].mean()) if n else float("nan"),
           "excess_hit_rate": {"point": pt, "lo": ci_lo, "hi": ci_hi, "verdict": verdict(ci_lo, ci_hi)},
           "power": power_h1(n, pt, float(p0_larger[sel].mean()) if n else 0.5)}

    # Secondary: quarterly expanding refits of the empirical baseline and the map model.
    t_res = d["t_res"].to_numpy(float)
    X = h1_designs(d)
    usable = res & np.isfinite(X["map"]).all(1)
    pred, coefs = oos_predict(X, y, tau, t_res, usable, fit_start, quarter_starts(first_q, hi), hi,
                              fit_logit, predict_logit)
    ok = usable & in_p & np.isfinite(pred["map"]) & np.isfinite(pred["empirical"])
    bm = (pred["map"][ok] - y[ok]) ** 2
    be = (pred["empirical"][ok] - y[ok]) ** 2
    bt = (p0[ok] - y[ok]) ** 2
    slot2 = ((tau[ok] - lo) // H4).astype(np.int64)
    b_pt, b_lo, b_hi = block_bootstrap(slot2, n_slots, {"bm": bm, "be": be}, lambda s: 1 - s["bm"] / s["be"],
                                       block, P["bootstrap_reps"])
    out["brier"] = {"n": int(ok.sum()), "theory": float(bt.mean()), "empirical": float(be.mean()),
                    "map": float(bm.mean()),
                    "skill_map_vs_empirical": {"point": b_pt, "lo": b_lo, "hi": b_hi, "verdict": verdict(b_lo, b_hi)}}
    out["coefficients"] = coefs

    # Calibration: (1) the distance baseline for the larger side, (2) the map model's P(up first).
    out["calibration_theory"] = calib(p0_larger[sel], hit[sel])
    out["calibration_map"] = calib(pred["map"][ok], y[ok])
    return out


MIN_N_FOR_INTERVAL = 30


def power_h1(n: int, effect: float, p0: float) -> dict:
    """Owner's scoring rule 4 (27 Nov 2026, after registration): a result below the sample count needed
    to detect the observed effect (80% power, two-sided 5%) is inconclusive. Added floor: fewer than
    30 resolved samples is always inconclusive, because a block bootstrap on so few says little.
    The floor is Claude's, not the owner's, and was written (a6e50b7, 22:06 UTC 27 Nov) after the crashed first
    test scoring had printed three sets' test results; docs/map-method.md "Too few samples" and the report say so."""
    z = 1.959964 + 0.841621
    sd = math.sqrt(max(p0 * (1 - p0), 1e-9))
    need_obs = math.ceil((z * sd / abs(effect)) ** 2) if np.isfinite(effect) and effect != 0 else None
    need_5pp = math.ceil((z * sd / 0.05) ** 2)
    inconclusive = n < MIN_N_FOR_INTERVAL or need_obs is None or n < need_obs
    return {"n": n, "needed_for_observed_effect": need_obs, "needed_for_5pp": need_5pp, "inconclusive": inconclusive}


def calib(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    if len(p) < bins * 5:
        return []
    edges = np.unique(np.quantile(p, np.linspace(0, 1, bins + 1)))
    k = np.clip(np.searchsorted(edges, p, "right") - 1, 0, len(edges) - 2)
    out = []
    for j in range(len(edges) - 1):
        m = k == j
        if m.sum():
            ym = float(y[m].mean())
            se = math.sqrt(max(ym * (1 - ym), 1e-9) / m.sum())
            out.append({"pred": float(p[m].mean()), "obs": ym, "n": int(m.sum()), "se": se})
    return out


# ------------------------------------------------------------------ H2

CONTROLS = ["c_range24", "c_rv7d", "c_abs_funding", "c_sign_funding", "c_oi_ratio", "c_weekend"]
FRAC_FLOOR = 1e-6


def h2_designs(df: pd.DataFrame, feature: str = "frac2") -> dict[str, np.ndarray]:
    one = np.ones(len(df))
    c = np.column_stack([
        one,
        df["c_range24"].to_numpy(float),                  # ln(range past 24h) = ln(high/low), like the target
        np.log(df["c_rv7d"].to_numpy(float)),
        df["c_abs_funding"].to_numpy(float),
        df["c_sign_funding"].to_numpy(float),
        np.log(df["c_oi_ratio"].to_numpy(float)),
        df["c_weekend"].to_numpy(float),
    ])
    m = np.log(np.maximum(df[feature].to_numpy(float), FRAC_FLOOR))
    return {"controls": c, "map": np.column_stack([c, m])}


def eval_h2(h2: pd.DataFrame, pre: dict, lo: int, hi: int, first_q: int, fit_start: int,
            feature: str = "frac2") -> dict:
    P = pre["h2"]
    d = h2[h2["tau"] >= fit_start].reset_index(drop=True)
    tau = d["tau"].to_numpy(np.int64)
    y = d["y_range24"].to_numpy(float)            # target: ln(high/low) over the next 24h
    X = h2_designs(d, feature)
    usable = np.isfinite(y) & np.isfinite(X["map"]).all(1)
    t_res = d["t_res"].to_numpy(float)
    pred, coefs = oos_predict(X, y, tau, t_res, usable, fit_start, quarter_starts(first_q, hi), hi,
                              fit_ols, lambda A, beta: A @ beta)
    in_p = (tau >= lo) & (tau < hi)
    ok = usable & in_p & np.isfinite(pred["map"])
    em = (pred["map"][ok] - y[ok]) ** 2
    ec = (pred["controls"][ok] - y[ok]) ** 2
    n_slots = int((hi - lo) // DAY)
    slot = ((tau[ok] - lo) // DAY).astype(np.int64)
    pt, ci_lo, ci_hi = block_bootstrap(slot, n_slots, {"em": em, "ec": ec}, lambda s: 1 - s["em"] / s["ec"],
                                       P["bootstrap_block_days"], P["bootstrap_reps"])
    floored = int((d[feature].to_numpy(float)[in_p] < FRAC_FLOOR).sum())
    return {"n": int(ok.sum()), "n_in_period": int(in_p.sum()), "dropped_missing": int((in_p & ~usable).sum()),
            "feature_floored": floored, "mse_controls": float(ec.mean()), "mse_map": float(em.mean()),
            "oos_mse_reduction": {"point": pt, "lo": ci_lo, "hi": ci_hi, "verdict": verdict(ci_lo, ci_hi)},
            "map_coef_by_quarter": [r["map"][-1] for r in coefs], "coefficients": coefs}


# ------------------------------------------------------------------ periods and the run

def period_bounds(pre: dict, period: str) -> tuple[int, int, int, int]:
    """(lo, hi, first_q, fit_start) in ms."""
    fit_start = ms(pre["periods"]["train"][0])
    if period == "train":
        lo, hi = fit_start, ms(pre["periods"]["train"][1], end_of_day=True)
        first_q = quarter_starts(fit_start + 365 * DAY, hi)[0]
        return lo, hi, first_q, fit_start
    if period == "test":
        lo, hi = ms(pre["periods"]["test"][0]), ms(pre["periods"]["test"][1], end_of_day=True)
        return lo, hi, lo, fit_start
    raise ValueError(period)


def evaluate_set(h1: pd.DataFrame, h2: pd.DataFrame, pre: dict, period: str) -> dict:
    lo, hi, first_q, fit_start = period_bounds(pre, period)
    return {"h1": eval_h1(h1, pre, lo, hi, first_q, fit_start),
            "h2": eval_h2(h2, pre, lo, hi, first_q, fit_start, "frac2"),
            "h2_alt_1pct": eval_h2(h2, pre, lo, hi, first_q, fit_start, "frac1")}


def summarise(sets: dict, default: str) -> dict:
    out = {}
    for key, path in (("h1", ("h1", "excess_hit_rate")), ("h1_brier", ("h1", "brier", "skill_map_vs_empirical")),
                      ("h2", ("h2", "oos_mse_reduction")), ("h2_alt_1pct", ("h2_alt_1pct", "oos_mse_reduction"))):
        def get(s):
            r = sets[s]
            for p in path:
                r = r[p]
            return r
        verdicts = {s: get(s)["verdict"] for s in sets}
        d = get(default)
        out[key] = {"default": d, "n_sets": len(sets),
                    "n_beats": sum(v == "beats baseline" for v in verdicts.values()),
                    "n_agree_with_default": sum(v == d["verdict"] for v in verdicts.values()),
                    "verdicts": verdicts,
                    "supported": all(v == "beats baseline" for v in verdicts.values())}
        if key == "h1":
            out[key]["n_inconclusive"] = sum(sets[s]["h1"]["power"]["inconclusive"] for s in sets)
    return out


def git_state() -> dict:
    def g(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            return ""
    try:
        st = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, capture_output=True,
                            text=True, timeout=20).stdout
    except Exception:
        st = ""
    # modified tracked files, plus untracked code or settings that could change a result
    dirty = [ln[3:] for ln in st.splitlines() if len(ln) > 3 and
             (not ln.startswith("??") or ln[3:].startswith(("src/", "tests/")) or ln[3:].endswith(".toml"))]
    return {"commit": g("rev-parse", "--short", "HEAD"), "dirty": bool(dirty), "dirty_files": dirty}


def run(period: str = "train", cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    pre = load_prereg()
    names = [s["name"] for s in assumption_sets(cfg)]
    sets = {}
    OUT.mkdir(exist_ok=True)
    if period == "test":   # logged before scoring, so an attempt that crashes is on record too
        note = os.environ.get("LMAP_TEST_NOTE", "").strip()   # why this scoring happens (required for a rerun)
        with open(OUT / "test_runs.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": "started",
                                 **git_state(), **({"note": note} if note else {})}) + "\n")
    for n in names:
        h1 = pd.read_csv(CACHE / f"h1_{n}.csv")
        h2 = pd.read_csv(CACHE / f"h2_{n}.csv")
        sets[n] = evaluate_set(h1, h2, pre, period)
        e1, e2 = sets[n]["h1"]["excess_hit_rate"], sets[n]["h2"]["oos_mse_reduction"]
        print(f"{period} {n:16s} H1 excess {e1['point']:+.4f} [{e1['lo']:+.4f}, {e1['hi']:+.4f}] "
              f"n={sets[n]['h1']['n_resolved']}  H2 MSE red {e2['point']:+.4f} [{e2['lo']:+.4f}, {e2['hi']:+.4f}] "
              f"n={sets[n]['h2']['n']}", flush=True)
    res = {"period": period, "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "git": git_state(), "sets": sets, "summary": summarise(sets, names[0])}
    OUT.mkdir(exist_ok=True)
    (OUT / f"eval_{period}.json").write_text(json.dumps(res, indent=1))
    if period == "test":
        with open(OUT / "test_runs.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"utc": res["created_utc"], "event": "finished", **res["git"]}) + "\n")
    return res
