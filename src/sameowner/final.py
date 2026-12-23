"""The final comparison: one date, scored once, with everything fixed in advance (see "Fixed before the final test" in docs/appendix.md).

  python -m sameowner.final --rehearse     same steps on an earlier date
  python -m sameowner.final --final-test   the real one; refuses to run twice or on uncommitted code

LightGBM keeps the settings chosen on June 2025, averaged over 5 seeds. TabPFN-Rel keeps the hosted recipe untouched,
averaged over 3 seeds. Both learn from the same homes, dates and labels.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import pandas as pd

from . import flat
from .backtest import column, rivals

VARIANTS = [("all tables", True), ("no owners", True), ("no other homes", True)]
SEEDS = 3
RESULTS = Path("results")
# In the rehearsal every date moves so that no training label needs a file published after the scored day.
SCHEDULE = {
    flat.TEST: [*flat.TRAIN, flat.VALIDATION],
    flat.VALIDATION: ["2022-12-06", "2023-06-04", "2023-12-01", "2024-05-29", "2024-11-25", "2025-05-24"],
}


def run(day: str, tables: Path, out: Path) -> pd.DataFrame:
    if out.exists():
        raise SystemExit(f"{out} exists: this date was already scored")
    from .relational import predict_final

    df = rivals(day, SCHEDULE[day], tables, allow_test=day == flat.TEST)
    names = [column(*v) for v in VARIANTS]
    predictions = predict_final(day, SCHEDULE[day], VARIANTS, SEEDS, tables).set_axis(
        ["home_id", *names], axis=1
    )
    df = df.merge(predictions, how="left", on="home_id", validate="1:1")
    if df[names].isna().any().any():
        raise ValueError(f"Homes without a prediction: {df[names].isna().sum().to_dict()}")
    out.parent.mkdir(parents=True, exist_ok=True)
    df.round(6).to_csv(out, index=False)
    return df


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rehearse", action="store_true")
    mode.add_argument("--final-test", action="store_true")
    parser.add_argument("--tables", type=Path, default=Path("data/tables"))
    args = parser.parse_args()
    if args.rehearse:
        run(flat.VALIDATION, args.tables, Path("data/rehearsal.csv.gz"))
        return 0
    if subprocess.run(
        ["git", "status", "--porcelain"], capture_output=True, text=True, check=True
    ).stdout.strip():
        raise SystemExit(
            "Commit everything first: the final test must be tied to one exact version of the code"
        )
    run(flat.TEST, args.tables, RESULTS / "test_predictions.csv.gz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
