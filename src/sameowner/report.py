"""Recompute every reported number from saved predictions. Needs no token and no CMS download."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import score

NAMES = {
    "stars": "official stars (inspection, then overall)",
    "overall_stars": "official overall stars alone",
    "lightgbm_own": "LightGBM, own record",
    "lightgbm_owners": "LightGBM, + owner's homes",
    "lightgbm_all": "LightGBM, + owner's and chain's homes",
    "lightgbm_all_latest": "LightGBM, + those and the same latest values",
}


def label(column: str) -> str:
    if column in NAMES:
        return NAMES[column]
    latest = column.endswith("_latest")
    return (
        "TabPFN-Rel, "
        + column.removeprefix("tabpfn_").removesuffix("_latest").replace("_", " ")
        + (" + latest values" if latest else "")
    )


def groups(df: pd.DataFrame) -> dict[str, pd.Series]:
    return {
        "MAIN GROUP: no fine in 3 years, no serious problem in 1 year": df.quiet == 1,
        "all homes": df.quiet >= 0,
        "no fine in 3 years": df.clean == 1,
        "no fine or serious problem in 3 years, owner has other homes": (df.spotless == 1)
        & (df.owner_homes > 0),
    }


def pairs(models: list[str]) -> list[tuple[str, str]]:
    """Pairs (a, b), reported as b minus a: every full model against the stars and LightGBM, and against each removal."""
    out = []
    for full in ["tabpfn_all_tables", "tabpfn_all_tables_latest"]:
        if full in models:
            tail = "_latest" if full.endswith("_latest") else ""
            out += [(m, full) for m in ["stars", "lightgbm_all", "lightgbm_all_latest"]]
            out += [
                (m, full) for m in models if m.startswith("tabpfn_no") and m.endswith("_latest") == bool(tail)
            ]
    out += [
        ("tabpfn_all_tables", "tabpfn_all_tables_latest"),
        ("lightgbm_all", "lightgbm_all_latest"),
        ("stars", "lightgbm_all"),
        ("lightgbm_own", "lightgbm_all"),
    ]
    return [p for p in dict.fromkeys(out) if set(p) <= set(models)]


MAIN = ("stars", "tabpfn_all_tables_latest")


def spread(gains: pd.DataFrame, name: str, form: str) -> pd.Series:
    low, high = (gains[f"{name}_{end}"].map(form.format) for end in ("low", "high"))
    return gains[name].map(form.format) + " (" + low + " to " + high + ")"


def report(path: Path, draws: int = 1000, only: str | None = None) -> str:
    df = pd.read_csv(path, dtype={"home_id": str, "owner_group": str}, keep_default_na=False, na_values=[""])
    models = [c for c in df.columns if c in NAMES or c.startswith("tabpfn_")]
    text = [
        f"{path.name}: {', '.join(sorted(df.date.unique()))}",
        (
            "score: chance that a home later fined is ranked above one that is not (0.5 is a coin flip)\n"
            "in state: homes later fined among the 10% ranked riskiest inside each state (the main measure)\n"
            "overall: homes later fined among the 10% ranked riskiest in the whole country"
        ),
    ]
    for name, mask in groups(df).items():
        if only and only not in name:
            continue
        part = df[mask]
        levels, gains = score.compare(part, models, pairs(models), draws)
        text.append(f"{name}: {len(part):,} rows, {int(part.new_fine.sum()):,} new fines")
        main = gains[(gains.a == MAIN[0]) & (gains.b == MAIN[1])]
        if name.startswith("MAIN") and len(main):
            verdict = "SUCCESS" if main.in_state_low.item() > 0 else "NOT A SUCCESS"
            gain = spread(main, "in_state", "{:+.0f}").item()
            text.append(
                f"Main comparison, TabPFN-Rel minus the official stars, inside each state: {gain}. {verdict}"
            )
        table = {"model": levels.model.map(label), "score": levels.score.map("{:.3f}".format)}
        table |= {k.replace("_", " "): levels[k].map("{:.0f}".format) for k in ("in_state", "overall")}
        text.append(pd.DataFrame(table).to_string(index=False))
        table = {
            "comparison, with 95% interval": gains.b.map(label) + "  minus  " + gains.a.map(label),
            "score": spread(gains, "score", "{:+.4f}"),
            "in state": spread(gains, "in_state", "{:+.0f}"),
            "overall": spread(gains, "overall", "{:+.0f}"),
        }
        text.append(pd.DataFrame(table).to_string(index=False))
    return "\n\n".join(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, default=sorted(Path("results").glob("*.csv.gz")))
    parser.add_argument("--group", help="only the groups whose name contains this")
    parser.add_argument("--draws", type=int, default=1000)
    args = parser.parse_args()
    for path in args.files:
        print(report(path, args.draws, args.group), end="\n\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
