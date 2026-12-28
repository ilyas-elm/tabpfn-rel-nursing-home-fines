"""Why the owner barely helped: is the clue false, or does the home's own record already contain it?

Compares, on the five earlier dates, quiet homes whose owner had many of its other homes fined in the past year with
those whose owner had none. Done after the final test, to explain it. Needs the tables (`make data`).

  python -m sameowner.owner_clue
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from . import flat, pictures

MANY = 0.30  # share of the owner's other homes fined in the past year
STEPS = 20  # homes are compared inside twenty steps of risk
OWN_RECORD = {
    "same risk on their own record, by TabPFN-Rel": "tabpfn_no_other_homes_latest",
    "same risk on their own record, by LightGBM": "lightgbm_own",
}


def usual_rate(homes: pd.DataFrame, by: list[pd.Series]) -> np.ndarray:
    """How often homes of the same kind had a new fine."""
    return homes.new_fine.groupby(by).transform("mean").to_numpy(float)


def gap(
    fined: np.ndarray, usual: np.ndarray, many: np.ndarray, none: np.ndarray, weight: np.ndarray
) -> float:
    """How many times more often a new fine followed for `many` than for `none`, beyond what is usual for such homes."""
    a, b = ((weight * fined)[g].sum() / (weight * usual)[g].sum() for g in (many, none))
    return a / b


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tables", type=Path, default=Path("data/tables"))
    parser.add_argument("--results", type=Path, default=Path("results/backtest_predictions.csv.gz"))
    parser.add_argument("--draws", type=int, default=1000)
    args = parser.parse_args()
    homes = pictures.read(args.results)
    con = flat.connect(args.tables)
    shares = pd.concat(
        flat.features(con, day)[["home_id", "owner_share_fined_1y"]].assign(date=day)
        for day in homes.date.unique()
    )
    homes = homes.merge(shares, how="left", on=["home_id", "date"], validate="1:1")

    usual = {
        "any homes": np.ones(len(homes)),
        "same state, same date": usual_rate(homes, [homes.date, homes.state]),
    }
    for name, column in OWN_RECORD.items():
        step = homes.groupby("date")[column].transform(
            lambda p: pd.qcut(p, STEPS, labels=False, duplicates="drop")
        )
        usual[name] = usual_rate(homes, [homes.date, step])

    fined, share = homes.new_fine.to_numpy(float), homes.owner_share_fined_1y
    many, none = (share > MANY).to_numpy(), (share == 0).to_numpy()
    print(
        f"{len(homes):,} quiet homes on five earlier dates (a home counts once per date); no other home known for {(homes.owner_homes == 0).mean():.0%}"
    )
    for name, group in [(f"over {MANY:.0%} of the owner's other homes fined", many), ("none fined", none)]:
        print(
            f"  {name}: {group.sum():,} homes, {fined[group].sum():.0f} new fines, {fined[group].mean():.1%}"
        )
    # Homes of one owner are not independent: whole owners are resampled.
    owner = pd.factorize(homes.owner_group)[0]
    n, rng = owner.max() + 1, np.random.default_rng(0)
    draws = [rng.multinomial(n, np.full(n, 1 / n))[owner].astype(float) for _ in range(args.draws)]
    print("How many times more often a new fine followed, comparing:")
    for name, expected in usual.items():
        low, high = np.quantile([gap(fined, expected, many, none, w) for w in draws], [0.025, 0.975])
        print(
            f"  {name}: {gap(fined, expected, many, none, np.ones(len(homes))):.2f} ({low:.2f} to {high:.2f})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
