"""LightGBM on the hand-made flat table."""

from __future__ import annotations

import numpy as np
import pandas as pd

SETS = {
    "own record": ["own_", "state_"],
    "+ owner's homes": ["own_", "state_", "owner_"],
    "+ chain's homes": ["own_", "state_", "chain_"],
    "+ both": ["own_", "state_", "owner_", "chain_"],
    "+ latest": ["own_", "state_", "owner_", "chain_", "latest_"],
}
BASE = {
    "objective": "binary",
    "verbosity": -1,
    "num_threads": 4,
    "deterministic": True,
    "force_row_wise": True,
    "bagging_freq": 1,
}


def candidates(n: int, seed: int = 0) -> list[dict]:
    """Random settings; the first one is a sensible default."""
    rng = np.random.default_rng(seed)
    out = [
        {
            "num_leaves": 15,
            "learning_rate": 0.03,
            "rounds": 300,
            "min_data_in_leaf": 100,
            "feature_fraction": 0.5,
            "bagging_fraction": 0.8,
            "lambda_l2": 5.0,
        }
    ]
    while len(out) < n:
        out.append(
            {
                "num_leaves": int(rng.choice([4, 7, 15, 31, 63])),
                "learning_rate": float(rng.choice([0.015, 0.03, 0.06])),
                "rounds": int(rng.choice([150, 300, 500, 800])),
                "min_data_in_leaf": int(rng.choice([30, 100, 300, 600])),
                "feature_fraction": float(rng.choice([0.2, 0.35, 0.5, 0.8])),
                "bagging_fraction": float(rng.choice([0.6, 0.8, 1.0])),
                "lambda_l2": float(rng.choice([0.0, 5.0, 30.0])),
            }
        )
    return out


def fit_predict(
    train: pd.DataFrame, test: pd.DataFrame, cols: list[str], params: dict, seeds: int = 1
) -> np.ndarray:
    import lightgbm as lgb

    p = {**BASE, **params}
    rounds = p.pop("rounds")
    preds = []
    for seed in range(seeds):
        data = lgb.Dataset(train[cols], train.new_fine, free_raw_data=False)
        preds.append(lgb.train({**p, "seed": seed}, data, rounds).predict(test[cols]))
    return np.mean(preds, axis=0)
