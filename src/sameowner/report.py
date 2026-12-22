"""Recompute every reported number from saved predictions. Needs no token and no CMS download."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import score

MODELS = {
    "lightgbm_own": "LightGBM, own record",
    "lightgbm_owners": "LightGBM, + owner's homes",
    "tabpfn_rel_own": "TabPFN-Rel, no owner tables",
    "tabpfn_rel_owners_no_fines": "TabPFN-Rel, + owners without their fines",
    "tabpfn_rel_owners": "TabPFN-Rel, + owners and their fines",
}
PAIRS = [
    ("tabpfn_rel_own", "tabpfn_rel_owners"),
    ("tabpfn_rel_owners_no_fines", "tabpfn_rel_owners"),
    ("lightgbm_own", "lightgbm_owners"),
    ("lightgbm_owners", "tabpfn_rel_owners"),
]


def groups(df: pd.DataFrame) -> dict[str, pd.Series]:
    return {
        "all homes": df.clean >= 0,
        "clean: no fine in 3 years": df.clean == 1,
        "spotless: no serious problem either": df.spotless == 1,
        "spotless, owner has other homes": (df.spotless == 1) & (df.owner_homes > 0),
    }


def report(path: Path, draws: int = 1000) -> str:
    df = pd.read_csv(path, dtype={"home_id": str, "owner_group": str})
    levels, gains = [], []
    for name, mask in groups(df).items():
        part = df[mask].reset_index(drop=True)
        level, gain = score.compare(part, list(MODELS), PAIRS, draws)
        levels.append({"homes": name, "rows": len(part), "new fines": int(part.new_fine.sum())} | {MODELS[k]: f"{v:.3f}" for k, v in level.items()})
        gains += [{"homes": name, "comparison": f"{MODELS[b]} minus {MODELS[a]}", "gain": f"{g:+.4f}", "95% interval": f"{lo:+.4f} to {hi:+.4f}"}
                  for (a, b), (g, lo, hi) in gain.items()]
    return "\n\n".join([f"{path.name}: {', '.join(sorted(df.date.unique()))}", pd.DataFrame(levels).to_string(index=False), pd.DataFrame(gains).to_string(index=False)])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, default=sorted(Path("results").glob("*.csv.gz")))
    for path in parser.parse_args().files:
        print(report(path), end="\n\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
