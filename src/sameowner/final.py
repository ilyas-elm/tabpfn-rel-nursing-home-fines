"""The final comparison: five models, one date, frozen settings.

  python -m sameowner.final --rehearse     same steps on an earlier date
  python -m sameowner.final --final-test   the real one; refuses to run twice or on uncommitted code

Fixed in advance: LightGBM with default-like settings (chosen on June 2025) averaged over 5 seeds, TabPFN-Rel's
hosted recipe untouched and averaged over 3 seeds. Both train on the same homes, dates and labels.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import pandas as pd
import yaml

from . import flat, rival
from .relational import WITHOUT

RECIPE = "client-2026-12-01"
SEEDS = 3
RESULTS = Path("results")
# In the rehearsal every date moves so that no training label needs a file published after the scored day.
SCHEDULE = {
    flat.TEST: [*flat.TRAIN, flat.VALIDATION],
    flat.VALIDATION: ["2022-12-06", "2023-06-04", "2023-12-01", "2024-05-29", "2024-11-25", "2025-05-24"],
}


def lightgbm(con, day: str, train_days: list[str], is_final: bool) -> pd.DataFrame:
    frames = [flat.features(con, d) for d in train_days] + [flat.features(con, day, allow_test=is_final)]
    df = pd.concat(frames, ignore_index=True)
    for c in ["state_name", "own_profit_type"]:
        df[c] = df[c].astype("category")
    train, test = df[df.date < day], df[df.date == day]
    out = test[["home_id", "date", "new_fine", "clean", "spotless", "owner_homes"]].reset_index(drop=True)
    for name, label in [("own record", "lightgbm_own"), ("+ owner's homes", "lightgbm_owners")]:
        out[label] = rival.fit_predict(train, test, flat.columns(df, rival.SETS[name]), rival.candidates(1)[0], seeds=5)
    return out


def tabpfn_rel(variant: str, day: str, train_days: list[str], tables: Path, work: Path) -> pd.Series:
    from tabpfn_rel import PredictiveContext, PredictiveQuery, TabPFNRel

    folder = work / f"final_{day}" / variant.replace(" ", "_")
    folder.mkdir(parents=True, exist_ok=True)
    database = yaml.safe_load(Path("task/database.yaml").read_text())
    for name in WITHOUT[variant]:
        del database[name]
    task = yaml.safe_load(Path("task/task.yaml").read_text()) | {"val_timestamp": train_days[-1], "test_timestamp": day}
    (folder / "database.yaml").write_text(yaml.safe_dump(database, sort_keys=False))
    (folder / "task.yaml").write_text(yaml.safe_dump(task, sort_keys=False))
    context = PredictiveContext.from_yaml(folder / "task.yaml", data_dir=tables)
    used = {str(t)[:10] for s in ("train", "val") for t in context.task.get_table(s).df["timestamp"].unique()}
    if used != set(train_days):
        raise ValueError(f"TabPFN-Rel would train on {sorted(used)}, not on {train_days}")
    runs = []
    for seed in range(SEEDS):
        model = TabPFNRel(model=RECIPE).fit(context, n_trials=0, seed=seed, cache_dir=work / "cache")
        runs.append(model.predict(PredictiveQuery(entities="all", at_timestamp="test_timestamp")).set_index("home_id").iloc[:, -1])
    return pd.concat(runs, axis=1).mean(axis=1)


def run(day: str, tables: Path, out: Path) -> pd.DataFrame:
    if out.exists():
        raise SystemExit(f"{out} exists: this date was already scored")
    con = flat.connect(tables)
    df = lightgbm(con, day, SCHEDULE[day], is_final=day == flat.TEST)
    for variant, label in [
        ("without owners", "tabpfn_rel_own"),
        ("owners without fines", "tabpfn_rel_owners_no_fines"),
        ("with owners", "tabpfn_rel_owners"),
    ]:
        prediction = tabpfn_rel(variant, day, SCHEDULE[day], tables, Path("data/rel"))
        df[label] = df.home_id.map(prediction)
        if df[label].isna().any():
            raise ValueError(f"{int(df[label].isna().sum())} homes have no prediction from {label}")
    df = df.merge(flat.owner_groups(con, day), how="left", on="home_id")
    df["owner_group"] = df.owner_group.fillna(df.home_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.round(6).to_csv(out, index=False)
    return df


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rehearse", action="store_true")
    mode.add_argument("--final-test", action="store_true")
    parser.add_argument("--tables", type=Path, default=Path("data/tables"))
    args = parser.parse_args()
    if args.rehearse:
        run(flat.VALIDATION, args.tables, Path("data/rehearsal.csv.gz"))
        return 0
    if subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True).stdout.strip():
        raise SystemExit("Commit everything first: the final test must be tied to one exact version of the code")
    run(flat.TEST, args.tables, RESULTS / "test_predictions.csv.gz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
