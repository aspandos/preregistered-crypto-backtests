"""A small histogram gradient-boosted regression tree model in numpy ([trendml.ml]).

scikit-learn isn't in .venv and installing anything needs the owner's yes, so this is written for the study:
squared loss; each tree is grown level by level to max_depth on a row subsample drawn without replacement; split
candidates are the bin edges (quantiles of the fit sample); a missing value has a bin of its own that always goes
right; a split needs min_leaf rows on each side; leaf values are the mean residual, shrunk by the learning rate.
Deterministic for a given seed and row order.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Tree:
    feat: np.ndarray           # split feature per node, -1 for a leaf
    thr: np.ndarray            # rows with bin <= thr go left
    left: np.ndarray
    right: np.ndarray
    value: np.ndarray          # mean residual (leaves)
    gain: np.ndarray           # split gain (internal nodes)


@dataclass
class GBT:
    max_depth: int = 3
    n_trees: int = 100
    learning_rate: float = 0.05
    subsample: float = 0.5
    min_leaf: int = 500
    n_bins: int = 32
    seed: int = 0
    edges: list = field(default_factory=list)
    trees: list = field(default_factory=list)
    base: float = 0.0
    fit_pred_sd: float = float("nan")
    n_fit: int = 0

    def _bin(self, X: np.ndarray) -> np.ndarray:
        B = np.empty(X.shape, np.int64)
        for j in range(X.shape[1]):
            x = X[:, j]
            b = np.searchsorted(self.edges[j], x, side="right")
            b[~np.isfinite(x)] = self.n_bins
            B[:, j] = b
        return B

    def fit(self, X: np.ndarray, y: np.ndarray) -> "GBT":
        X, y = np.asarray(X, float), np.asarray(y, float)
        if not np.isfinite(y).all():
            raise ValueError("y must be finite")
        n = y.size
        qs = np.linspace(0.0, 1.0, self.n_bins + 1)[1:-1]
        self.edges = []
        for j in range(X.shape[1]):
            x = X[:, j][np.isfinite(X[:, j])]
            self.edges.append(np.unique(np.quantile(x, qs)) if x.size else np.zeros(0))
        B = self._bin(X)
        self.base = float(y.mean())
        F = np.full(n, self.base)
        rng = np.random.default_rng(self.seed)
        m = int(round(self.subsample * n))
        self.trees = []
        for _ in range(self.n_trees):
            rows = np.sort(rng.choice(n, size=m, replace=False)) if m < n else np.arange(n)
            tree = self._grow(B[rows], y[rows] - F[rows])
            self.trees.append(tree)
            F += self.learning_rate * self._apply(tree, B)
        self.fit_pred_sd = float(np.std(F))
        self.n_fit = n
        return self

    def _grow(self, B: np.ndarray, r: np.ndarray) -> Tree:
        NB = self.n_bins + 1
        n, d = B.shape
        node = np.zeros(n, np.int64)
        feat, thr, left, right, gain = [-1], [0], [-1], [-1], [0.0]
        active = [0]
        for _ in range(self.max_depth):
            if not active:
                break
            A = len(active)
            loc = np.full(len(feat), -1, np.int64)
            loc[active] = np.arange(A)
            rl = loc[node]
            sel = rl >= 0
            rl, rr, Bs = rl[sel], r[sel], B[sel]
            s_tot = np.bincount(rl, weights=rr, minlength=A)
            n_tot = np.bincount(rl, minlength=A).astype(float)
            parent = s_tot ** 2 / np.maximum(n_tot, 1.0)
            best_g = np.zeros(A)
            best_f = np.full(A, -1, np.int64)
            best_b = np.zeros(A, np.int64)
            for j in range(d):
                idx = rl * NB + Bs[:, j]
                s = np.bincount(idx, weights=rr, minlength=A * NB).reshape(A, NB)
                c = np.bincount(idx, minlength=A * NB).reshape(A, NB).astype(float)
                # thresholds b = 0 .. n_bins - 2: left = value bins <= b; the missing bin (n_bins) stays right
                sl = np.cumsum(s[:, :self.n_bins], axis=1)[:, :-1]
                cl = np.cumsum(c[:, :self.n_bins], axis=1)[:, :-1]
                sr, cr = s_tot[:, None] - sl, n_tot[:, None] - cl
                ok = (cl >= self.min_leaf) & (cr >= self.min_leaf)
                g = np.where(ok, sl ** 2 / np.maximum(cl, 1.0) + sr ** 2 / np.maximum(cr, 1.0) - parent[:, None], -np.inf)
                b = g.argmax(axis=1)
                gb = g[np.arange(A), b]
                better = gb > best_g + 1e-12
                best_g[better], best_f[better], best_b[better] = gb[better], j, b[better]
            new_active = []
            for a, gid in enumerate(active):
                if best_f[a] < 0:
                    continue
                f, b = int(best_f[a]), int(best_b[a])
                L, R = len(feat), len(feat) + 1
                feat[gid], thr[gid], left[gid], right[gid], gain[gid] = f, b, L, R, float(best_g[a])
                feat += [-1, -1]
                thr += [0, 0]
                left += [-1, -1]
                right += [-1, -1]
                gain += [0.0, 0.0]
                in_node = node == gid
                go_left = B[:, f] <= b
                node[in_node & go_left] = L
                node[in_node & ~go_left] = R
                new_active += [L, R]
            active = new_active
        K = len(feat)
        cnt = np.bincount(node, minlength=K)
        value = np.bincount(node, weights=r, minlength=K) / np.maximum(cnt, 1)
        return Tree(np.array(feat), np.array(thr), np.array(left), np.array(right), value, np.array(gain))

    def _apply(self, t: Tree, B: np.ndarray) -> np.ndarray:
        n = B.shape[0]
        node = np.zeros(n, np.int64)
        rows = np.arange(n)
        for _ in range(self.max_depth):
            f = t.feat[node]
            split = f >= 0
            if not split.any():
                break
            go_left = B[rows, np.maximum(f, 0)] <= t.thr[node]
            node = np.where(split, np.where(go_left, t.left[node], t.right[node]), node)
        return t.value[node]

    def predict(self, X: np.ndarray) -> np.ndarray:
        B = self._bin(np.asarray(X, float))
        out = np.full(B.shape[0], self.base)
        for t in self.trees:
            out += self.learning_rate * self._apply(t, B)
        return out

    def importances(self, names: list) -> dict:
        tot = np.zeros(len(names))
        for t in self.trees:
            for f, g in zip(t.feat, t.gain):
                if f >= 0:
                    tot[f] += g
        s = tot.sum()
        return {n: float(v / s) if s > 0 else 0.0 for n, v in zip(names, tot)}
