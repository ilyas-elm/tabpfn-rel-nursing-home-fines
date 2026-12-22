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
        out |= {
            f"{name}_auroc": auroc(y[m], p[m]),
            f"{name}_ap": average_precision(y[m], p[m]),
            f"{name}_top10": lift_top(y[m], p[m]),
        }
    return out


def weighted_auroc(y: np.ndarray, order: np.ndarray, ranks: np.ndarray, w: np.ndarray) -> float:
    """AUROC with row weights; ties count half. `order` and `ranks` come from `presort`."""
    y, w = y[order], w[order]
    negatives = np.bincount(ranks, w * (1 - y))
    below = np.cumsum(negatives) - negatives
    hits = w * y
    return float(
        (hits * (below[ranks] + 0.5 * negatives[ranks])).sum() / (hits.sum() * (w.sum() - hits.sum()))
    )


def presort(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    order = np.argsort(p, kind="stable")
    return order, np.unique(p[order], return_inverse=True)[1]


def weighted_caught(
    y: np.ndarray, order: np.ndarray, ranks: np.ndarray, w: np.ndarray, share: float = 0.1
) -> float:
    """Fined homes among the `share` ranked highest. Homes tied at the cut count for their average."""
    y, w = y[order], w[order]
    homes = np.concatenate([[0], np.cumsum(np.bincount(ranks, w)[::-1])])
    fined = np.concatenate([[0], np.cumsum(np.bincount(ranks, w * y)[::-1])])
    return float(np.interp(round(share * len(y)) / len(y) * homes[-1], homes, fined))


def compare(
    df: pd.DataFrame, models: list[str], pairs: list[tuple[str, str]], draws: int = 1000, seed: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """AUROC (mean over dates) and fined homes caught in the riskiest 10% (sum over dates), per model and per pair.

    Pairs (a, b) give b minus a with a 95% interval. It resamples whole owners, across all dates at once, because homes
    of one owner are not independent and the same homes come back at every date.
    """
    df = df.reset_index(drop=True)
    owner = pd.factorize(df.owner_group)[0]
    n = owner.max() + 1
    dates = []
    for i in df.groupby("date").indices.values():
        part = df.iloc[i]
        dates.append(
            (part.new_fine.to_numpy(float), [presort(part[m].to_numpy(float)) for m in models], owner[i])
        )

    def scores(weights: np.ndarray) -> np.ndarray:
        auc = np.mean(
            [[weighted_auroc(y, *s, weights[g]) for s in sorted_] for y, sorted_, g in dates], axis=0
        )
        caught = np.sum(
            [[weighted_caught(y, *s, weights[g]) for s in sorted_] for y, sorted_, g in dates], axis=0
        )
        return np.stack([auc, caught])

    point = scores(np.ones(n))
    rng = np.random.default_rng(seed)
    draw = np.array([scores(rng.multinomial(n, np.full(n, 1 / n)).astype(float)) for _ in range(draws)])
    levels = pd.DataFrame({"model": models, "score": point[0], "caught": point[1]})
    rows = []
    for a, b in pairs:
        i, j = models.index(a), models.index(b)
        low, high = np.quantile(draw[:, :, j] - draw[:, :, i], [0.025, 0.975], axis=0)
        gain = point[:, j] - point[:, i]
        rows.append(
            {
                "a": a,
                "b": b,
                "score_gain": gain[0],
                "score_low": low[0],
                "score_high": high[0],
                "caught_gain": gain[1],
                "caught_low": low[1],
                "caught_high": high[1],
            }
        )
    return levels, pd.DataFrame(rows)
