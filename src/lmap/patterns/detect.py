"""Lo, Mamaysky and Wang (2000) pattern detection on rolling windows (patterns/preregistration.toml).

A window is the L + D = 38 closes of timeframe bars j-37 .. j. Within it, a Nadaraya-Watson Gaussian kernel
regression of price on the bar index (bandwidth H_BW bars, fixed) gives m(t) and its derivative m'(t) at
t = 0..37. A smoothed maximum sits at t where sign m'(t) = +1 and sign m'(t+1) = -1 (a minimum: -1, +1); the
extremum used is the highest (lowest) actual close in [t-1, t+1]. Patterns are read from the extrema whose
actual date is <= L - 1 = 34, and the extremum that completes a pattern must sit exactly at 34 (LMW: "day
t + l - 1"); the last D = 3 bars are the detection lag. The decision is taken at the close of bar j (window
index 37) and uses no later price.
"""
from __future__ import annotations

import numpy as np

L = 35
D = 3
W = L + D
H_BW = 1.5                 # kernel bandwidth in bars (fixed in the pre-registration; LMW's CV rule degenerates here)
LAST = L - 1               # window index of the completing extremum
DEC = W - 1                # window index of the decision bar
TOL_15 = 0.015             # LMW: HS shoulders/troughs and double tops within 1.5% of their average
TOL_075 = 0.0075           # LMW: rectangle tops and bottoms within 0.75% of their average
DT_GAP = 22                # LMW: double-top dates more than 22 bars apart

FAMILIES = ("HS", "DT", "TRI", "RECT")


def _kernel_derivative_matrix(h: float = H_BW, n: int = W) -> np.ndarray:
    """A with m'(t) = A[t] @ p for the Nadaraya-Watson estimator m(x) = sum K(x-s) p_s / sum K(x-s)."""
    t = np.arange(n, dtype=float)
    z = t[:, None] - t[None, :]
    k = np.exp(-0.5 * (z / h) ** 2)
    dk = -z / h**2 * k
    s0 = k.sum(axis=1, keepdims=True)
    s1 = dk.sum(axis=1, keepdims=True)
    return (dk * s0 - k * s1) / s0**2


def _kernel_matrix(h: float = H_BW, n: int = W) -> np.ndarray:
    t = np.arange(n, dtype=float)
    k = np.exp(-0.5 * ((t[:, None] - t[None, :]) / h) ** 2)
    return k / k.sum(axis=1, keepdims=True)


A_DERIV = _kernel_derivative_matrix()
A_SMOOTH = _kernel_matrix()


def extrema(p: np.ndarray, deriv: np.ndarray | None = None) -> list[tuple[int, float, int]]:
    """(actual date in the window, actual close, +1 max / -1 min) in time order, alternating by construction.

    A zero derivative (flat closes) follows LMW: compare the sign before the zero run with the first
    non-zero sign after it; the smoothed extremum is then the first zero.
    """
    g = A_DERIV @ p if deriv is None else deriv
    sg = np.sign(g)
    n = p.size
    out: list[tuple[int, float, int]] = []
    i = 0
    while i < n - 1:
        a = sg[i]
        if a == 0:
            i += 1
            continue
        j = i + 1
        while j < n and sg[j] == 0:
            j += 1
        if j == n:
            break
        if sg[j] == -a:
            t = i if j == i + 1 else i + 1
            lo, hi = max(t - 1, 0), min(t + 1, n - 1)
            seg = p[lo:hi + 1]
            if a > 0:
                k = lo + int(np.argmax(seg))
                out.append((k, float(p[k]), 1))
            else:
                k = lo + int(np.argmin(seg))
                out.append((k, float(p[k]), -1))
        i = j
    return out


def _within(xs, tol: float) -> bool:
    m = float(np.mean(xs))
    return all(abs(x - m) <= tol * m for x in xs)


def _line(t1: int, y1: float, t2: int, y2: float, t: int) -> float:
    return y1 + (y2 - y1) * (t - t1) / (t2 - t1) if t2 != t1 else np.nan


def classify(p: np.ndarray, ex: list[tuple[int, float, int]]) -> dict[str, tuple[int, str]]:
    """Per family: (direction, pattern type) for this window, or absent if the family doesn't fire.

    HS family:   HS -> short, IHS -> long.
    DT family:   DTOP -> short, DBOT -> long.
    TRI family:  TTOP or TBOT, then a breakout of the decision close beyond the triangle's lines -> its direction.
    RECT family: RTOP or RBOT, then a breakout of the decision close beyond the highest top / lowest bottom.
    """
    out: dict[str, tuple[int, str]] = {}
    ex = [e for e in ex if e[0] <= LAST]
    if not ex or ex[-1][0] != LAST:
        return out
    close = float(p[DEC])

    # Double top / bottom: E1 any extremum of the same kind more than 22 bars before the completing one, which
    # must be the sup (inf) of all extrema after E1, with E1 and it within 1.5% of their average.
    last_t, last_p, last_k = ex[-1]
    for t1, p1, k1 in ex[:-1]:
        if k1 != last_k or last_t - t1 <= DT_GAP:
            continue
        after = [e[1] for e in ex if e[0] > t1]
        best = max(after) if k1 == 1 else min(after)
        if best == last_p and _within((p1, last_p), TOL_15):
            out["DT"] = (-1, "DTOP") if k1 == 1 else (1, "DBOT")
            break

    if len(ex) < 5:
        return out
    (t1, E1, k1), (t2, E2, _), (t3, E3, _), (t4, E4, _), (t5, E5, _) = ex[-5:]
    top = k1 == 1

    if top and E3 > E1 and E3 > E5 and _within((E1, E5), TOL_15) and _within((E2, E4), TOL_15):
        out["HS"] = (-1, "HS")
    elif not top and E3 < E1 and E3 < E5 and _within((E1, E5), TOL_15) and _within((E2, E4), TOL_15):
        out["HS"] = (1, "IHS")

    tri = None
    if top and E1 > E3 > E5 and E2 < E4:
        tri = "TTOP"
        upper, lower = _line(t3, E3, t5, E5, DEC), _line(t2, E2, t4, E4, DEC)
    elif not top and E1 < E3 < E5 and E2 > E4:
        tri = "TBOT"
        upper, lower = _line(t2, E2, t4, E4, DEC), _line(t3, E3, t5, E5, DEC)
    if tri:
        up, down = close > upper, close < lower
        if up != down:
            out["TRI"] = (1 if up else -1, tri)

    tops = [E1, E3, E5] if top else [E2, E4]
    bots = [E2, E4] if top else [E1, E3, E5]
    if _within(tops, TOL_075) and _within(bots, TOL_075) and min(tops) > max(bots):
        up, down = close > max(tops), close < min(bots)
        if up != down:
            out["RECT"] = (1 if up else -1, "RTOP" if top else "RBOT")
    return out


def signals(closes: np.ndarray) -> dict[str, list[tuple[int, int, str]]]:
    """For each family: (window-end bar j, direction, type) over a timeframe close series.

    Window j covers closes j-37 .. j. Windows with a missing close are skipped (counted under "skipped").
    """
    n = closes.size
    out: dict[str, list] = {f: [] for f in FAMILIES}
    out["skipped"] = []
    if n < W:
        return out
    win = np.lib.stride_tricks.sliding_window_view(closes, W)
    ok = np.isfinite(win).all(axis=1)
    der = np.where(ok[:, None], np.nan_to_num(win) @ A_DERIV.T, np.nan)
    for i in range(win.shape[0]):
        j = i + W - 1
        if not ok[i]:
            out["skipped"].append(j)
            continue
        p = win[i]
        for fam, (s, typ) in classify(p, extrema(p, der[i])).items():
            out[fam].append((j, s, typ))
    return out
