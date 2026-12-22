"""Prove that no row knows the future.

For each cut-off date, rebuild every table as if later archives did not exist, then compare with the full
build. Every row dated on or before the cut-off must be identical, values and identifiers included. The
hand-made columns of the spreadsheet rival, computed from both builds, must be identical too.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from . import flat
from .build import build

CUTS = [*flat.TRAIN, flat.VALIDATION, flat.TEST]


def date_column(df: pd.DataFrame) -> str:
    return "public_date" if "public_date" in df.columns else "first_public"


def differences(full: dict[str, pd.DataFrame], past: dict[str, pd.DataFrame], cut: str) -> dict[str, str]:
    """Table name -> what differs, for tables where the past does not match."""
    bad = {}
    if set(full) != set(past):
        return {"tables": f"different sets: {sorted(set(full) ^ set(past))}"}
    for name, table in full.items():
        day = date_column(table)
        a = table[table[day] <= cut].reset_index(drop=True)
        b = past[name].reset_index(drop=True)
        late = int((b[day] > cut).sum())
        if late:
            bad[name] = f"{late} rows dated after the cut-off in the truncated build"
        elif len(a) != len(b):
            bad[name] = f"{len(a)} rows in the full build, {len(b)} without the later files"
        else:
            try:
                pd.testing.assert_frame_equal(a, b, check_dtype=False, check_exact=True)
            except AssertionError as exc:
                bad[name] = " ".join(str(exc).split())[:300]
    return bad


def feature_differences(
    full: dict[str, pd.DataFrame], past: dict[str, pd.DataFrame], cut: str
) -> dict[str, str]:
    """The label is left out: it is the future, and the truncated build cannot know it."""
    views = {
        "hand-made columns": lambda con: flat.features(con, cut, allow_test=True).drop(columns="new_fine"),
        "official stars": lambda con: flat.stars(con, cut).sort_values("home_id", ignore_index=True),
        "latest values": lambda con: flat.latest_values(con, cut).sort_values("home_id", ignore_index=True),
    }
    bad = {}
    for name, view in views.items():
        a, b = (view(flat.connect(t)) for t in (full, past))
        try:
            pd.testing.assert_frame_equal(a, b, check_dtype=False, check_categorical=False, rtol=1e-9)
        except AssertionError as exc:
            bad[name] = " ".join(str(exc).split())[:300]
    return bad


def check(history: Path, cuts: list[str], builder: Callable = build) -> dict[str, dict[str, str]]:
    full = builder(history)
    result = {}
    for cut in cuts:
        past = builder(history, cut)
        result[cut] = differences(full, past, cut)
        if "home_quarters" in past and (full["home_quarters"].public_date <= cut).any():
            result[cut] |= feature_differences(full, past, cut)
        rows = {k: len(v) for k, v in past.items() if not k.startswith("_")}
        print(
            f"{cut}: {'OK' if not result[cut] else result[cut]}  rows compared: {sum(rows.values()):,} {rows}",
            flush=True,
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path("data/history"))
    parser.add_argument("--cuts", nargs="+", default=CUTS)
    args = parser.parse_args()
    return 1 if any(check(args.history, args.cuts).values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
