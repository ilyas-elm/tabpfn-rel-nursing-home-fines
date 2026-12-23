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


def rank_within(p: np.ndarray, group: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Riskiest first inside each group. Homes with the same prediction share one step."""
    order = np.lexsort((-p, group))
    p, group = p[order], group[order]
    starts = np.concatenate([[True], (p[1:] != p[:-1]) | (group[1:] != group[:-1])])
    return order, np.cumsum(starts) - 1, group[starts]


def weighted_caught(
    y: np.ndarray, order: np.ndarray, steps: np.ndarray, group: np.ndarray, w: np.ndarray, share: float = 0.1
) -> float:
    """Homes later fined among the `share` ranked highest inside each group.

    A step that crosses the cut counts in part, so homes tied at the cut count for their average.
    """
    y, w = y[order], w[order]
    homes, fined = np.bincount(steps, w), np.bincount(steps, w * y)
    size = np.bincount(group, homes)
    before = np.cumsum(homes) - homes - (np.cumsum(size) - size)[group]
    inside = np.clip((share * size[group] - before) / np.where(homes > 0, homes, 1), 0, 1)
    return float((fined * inside).sum())


MEASURES = ["score", "in_state", "overall"]


def compare(
    df: pd.DataFrame, models: list[str], pairs: list[tuple[str, str]], draws: int = 1000, seed: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Three measures per model, and per pair (a, b) the gain of b over a with its 95% interval.

    score: AUROC, mean over dates. in_state: homes later fined among the 10% ranked riskiest inside each state, summed
    over dates; the main measure. overall: the same without regard to states.

    The interval resamples whole owners, across all dates at once, because homes of one owner are not independent and
    the same homes come back at every date.
    """
    df = df.reset_index(drop=True)
    owner = pd.factorize(df.owner_group)[0]
    n = owner.max() + 1
    dates = []
    for i in df.groupby("date").indices.values():
        part = df.iloc[i]
        state, together = np.unique(part.state, return_inverse=True)[1], np.zeros(len(part), dtype=int)
        ranks = []
        for m in models:
            p = part[m].to_numpy(float)
            ranks.append((presort(p), rank_within(p, state), rank_within(p, together)))
        dates.append((part.new_fine.to_numpy(float), ranks, owner[i], round(0.1 * len(part)) / len(part)))

    def measures(weights: np.ndarray) -> np.ndarray:
        by_date = [
            [
                (
                    weighted_auroc(y, *plain, weights[g]),
                    weighted_caught(y, *in_state, weights[g]),
                    weighted_caught(y, *overall, weights[g], tenth),
                )
                for plain, in_state, overall in ranks
            ]
            for y, ranks, g, tenth in dates
        ]
        total = np.sum(by_date, axis=0).T
        return np.stack([total[0] / len(dates), total[1], total[2]])

    point = measures(np.ones(n))
    rng = np.random.default_rng(seed)
    draw = np.array([measures(rng.multinomial(n, np.full(n, 1 / n)).astype(float)) for _ in range(draws)])
    levels = pd.DataFrame({"model": models} | dict(zip(MEASURES, point, strict=True)))
    rows = []
    for a, b in pairs:
        i, j = models.index(a), models.index(b)
        low, high = np.quantile(draw[:, :, j] - draw[:, :, i], [0.025, 0.975], axis=0)
        row = {"a": a, "b": b}
        for k, name in enumerate(MEASURES):
            row |= {name: point[k, j] - point[k, i], f"{name}_low": low[k], f"{name}_high": high[k]}
        rows.append(row)
    return levels, pd.DataFrame(rows)
