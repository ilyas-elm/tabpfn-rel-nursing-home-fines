"""Predictions on the five earlier dates, used for every choice made before the final test.

python -m sameowner.backtest rivals                       official stars and LightGBM, no account needed
python -m sameowner.backtest tabpfn "all tables" --latest TabPFN-Rel, needs a Prior Labs token
python -m sameowner.backtest save                         gathers everything in results/backtest_predictions.csv.gz
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import flat, rival
from .relational import CUTS

DAYS = [*flat.TRAIN[2:], flat.VALIDATION]
SEEDS = 2
KEPT = ["home_id", "date", "state", "new_fine", "clean", "quiet", "spotless", "owner_homes"]
LIGHTGBM = {
    "own record": "lightgbm_own",
    "+ owner's homes": "lightgbm_owners",
    "+ both": "lightgbm_all",
    "+ latest": "lightgbm_all_latest",
}


def column(variant: str, latest: bool) -> str:
    return f"tabpfn_{variant.replace(' ', '_')}{'_latest' if latest else ''}"


def rivals(day: str, train_days: list[str], tables: Path, *, allow_test: bool = False) -> pd.DataFrame:
    """The official stars and LightGBM for one day, with the groups and the owner used for intervals."""
    con = flat.connect(tables)
    parts = [flat.features(con, d) for d in train_days] + [flat.features(con, day, allow_test=allow_test)]
    # LightGBM also gets the latest values given to TabPFN-Rel, so that neither side has a column the other lacks.
    parts = [
        part.merge(flat.latest_values(con, d), how="left", on="home_id", validate="1:1")
        for part, d in zip(parts, [*train_days, day], strict=True)
    ]
    df = pd.concat(parts, ignore_index=True)
    for c in ["state_name", "own_profit_type"]:
        df[c] = df[c].astype("category")
    train, test = df[df.date < day], df[df.date == day]
    out = test.assign(state=test.state_name.astype(str), date=day)[KEPT].reset_index(drop=True)
    out = out.merge(
        flat.stars(con, day)[["home_id", "stars", "overall_stars"]], how="left", on="home_id", validate="1:1"
    )
    for name, label in LIGHTGBM.items():
        out[label] = rival.fit_predict(
            train, test, flat.columns(df, rival.SETS[name]), rival.candidates(1)[0], seeds=5
        )
    out = out.merge(flat.owner_groups(con, day), how="left", on="home_id", validate="1:1")
    if out[["stars", *LIGHTGBM.values()]].isna().any().any():
        raise ValueError("Some homes have no prediction")
    return out.assign(owner_group=out.owner_group.fillna(out.home_id))


def save(folder: Path, out: Path) -> pd.DataFrame:
    """Gathers every variant that was run on all dates, and names the unfinished ones."""
    files = {
        column(v, latest): [folder / f"{column(v, latest)}_{seed}_{{day}}.parquet" for seed in range(SEEDS)]
        for latest in (False, True)
        for v in CUTS
    }
    found = {
        name: [Path(str(f).format(day=day)).exists() for f in fs for day in DAYS]
        for name, fs in files.items()
    }
    for name, exists in found.items():
        if any(exists) and not all(exists):
            print(f"left out, unfinished: {name}")
    parts = []
    for day in DAYS:
        df = pd.read_parquet(folder / f"rivals_{day}.parquet")
        for name, exists in found.items():
            if all(exists):
                runs = [
                    pd.read_parquet(str(f).format(day=day)).set_index("home_id").prediction
                    for f in files[name]
                ]
                df[name] = df.home_id.map(pd.concat(runs, axis=1).mean(axis=1))
        parts.append(df)
    df = pd.concat(parts, ignore_index=True)
    if df.isna().any().any():
        raise ValueError(f"Missing predictions: {df.isna().sum()[lambda s: s > 0].to_dict()}")
    df["owner_group"] = df.home_id.map(
        df.groupby("home_id").owner_group.last()
    )  # one owner per home: the latest known
    out.parent.mkdir(exist_ok=True)
    df.round(5).to_csv(out, index=False)
    return df


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("step", choices=["rivals", "tabpfn", "save"])
    parser.add_argument("variant", nargs="?", default="all tables", choices=list(CUTS))
    parser.add_argument("--latest", action="store_true", help="add each home's latest public values")
    parser.add_argument("--days", nargs="+", default=DAYS, choices=DAYS)
    parser.add_argument("--tables", type=Path, default=Path("data/tables"))
    parser.add_argument("--folder", type=Path, default=Path("data/pred"))
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.step == "save":
        save(args.folder, Path("results/backtest_predictions.csv.gz"))
        return 0
    for day in args.days:
        if args.step == "rivals":
            train_days = [d for d in flat.TRAIN if d < day]
            rivals(day, train_days, args.tables).to_parquet(
                args.folder / f"rivals_{day}.parquet", index=False
            )
            print(f"rivals {day}", flush=True)
            continue
        from .relational import predict_earlier

        for seed in range(SEEDS):
            path = args.folder / f"{column(args.variant, args.latest)}_{seed}_{day}.parquet"
            if not path.exists():
                predict_earlier(day, args.variant, args.latest, seed, args.tables).to_parquet(
                    path, index=False
                )
            print(f"{path.stem}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
