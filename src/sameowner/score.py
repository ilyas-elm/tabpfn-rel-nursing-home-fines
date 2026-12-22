"""Measures shared by every model."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import rankdata


def auroc(y: np.ndarray, p: np.ndarray) -> float:
    """Chance that a home with a new fine is ranked above a home without one."""
    pos = y.sum()
    return (rankdata(p)[y == 1].sum() - pos * (pos + 1) / 2) / (pos * (len(y) - pos))


def average_precision(y: np.ndarray, p: np.ndarray) -> float:
    order = np.argsort(-p, kind="stable")
    hits = np.cumsum(y[order])
    return float((hits / np.arange(1, len(y) + 1))[y[order] == 1].mean())


def lift_top(y: np.ndarray, p: np.ndarray, share: float = 0.1) -> float:
    """How many times more fines in the top 10% than in a random 10%."""
    n = max(1, round(len(y) * share))
    return float(y[np.argsort(-p, kind="stable")[:n]].mean() / y.mean())


def table(y, p, clean) -> dict[str, float]:
    out = {}
    for name, m in [("all", np.ones(len(y), bool)), ("clean", clean == 1)]:
        out |= {f"{name}_auroc": auroc(y[m], p[m]), f"{name}_ap": average_precision(y[m], p[m]), f"{name}_top10": lift_top(y[m], p[m])}
    return out


def paired_interval(y, a, b, groups, measure=auroc, draws: int = 1000, seed: int = 0) -> tuple[float, float, float]:
    """measure(b) - measure(a) with a 95% interval, resampling whole owners rather than homes."""
    rng = np.random.default_rng(seed)
    codes = pd.factorize(pd.Series(groups))[0]
    rows = pd.Series(np.arange(len(y))).groupby(codes).agg(list).map(np.asarray).to_numpy()
    diffs = []
    for _ in range(draws):
        i = np.concatenate(rows[rng.integers(0, len(rows), len(rows))])
        diffs.append(measure(y[i], b[i]) - measure(y[i], a[i]))
    return (measure(y, b) - measure(y, a), *np.quantile(diffs, [0.025, 0.975]))
