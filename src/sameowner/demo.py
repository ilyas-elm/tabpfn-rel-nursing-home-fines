"""Build the demo page: one HTML file with real examples from the final test, and nothing loaded from elsewhere.

No home and no owner is named: many homes carry a person's name. Examples are not hand-picked. They are drawn with a fixed
seed, three for each outcome (flagged or not, fined or not), among quiet homes whose largest owner is a company with 4 to
14 other homes, at least one of them fined in the past year.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import flat, score

RANKINGS = {
    "stars": "stars",
    "without": "tabpfn_no_owners_latest",
    "with": "tabpfn_all_tables_latest",
    "lightgbm": "lightgbm_all_latest",
}
OTHER_HOMES = (4, 14)
EACH = 3
SEED = 4  # Advent of TabPFN-4


def positions(quiet: pd.DataFrame) -> pd.DataFrame:
    """Share of the state's quiet homes ranked riskier, per ranking. Below 0.1 means flagged."""
    by_state = quiet.groupby("state")
    size = by_state.home_id.transform("size")
    return pd.DataFrame({k: (by_state[c].rank(ascending=False) - 0.5) / size for k, c in RANKINGS.items()})


def fines(con, start: str, end: str) -> pd.DataFrame:
    """Fines first made public after `start` and up to `end`, per home."""
    return con.execute(f"""
        SELECT home_id, count(*)::INT AS count, sum(amount)::BIGINT AS amount, min(public_date) AS first, max(public_date) AS last
        FROM fines WHERE is_fine = 1 AND public_date > DATE '{start}' AND public_date <= DATE '{end}' GROUP BY home_id""").df()


def describe(row, dates: str) -> dict | None:
    if pd.isna(row["count"]):
        return None
    return {"count": int(row["count"]), "amount": int(row.amount), "date": f"{row[dates]:%Y-%m-%d}"}


def examples(con, quiet: pd.DataFrame, day: str) -> list[dict]:
    year_ago = f"{pd.Timestamp(day) - pd.DateOffset(years=1):%Y-%m-%d}"
    window_end = f"{pd.Timestamp(day) + pd.Timedelta(days=flat.WINDOW_DAYS):%Y-%m-%d}"
    held = con.execute(f"""
        SELECT home_id, owner_id, count(*) OVER (PARTITION BY owner_id) - 1 AS others FROM owner_months
        WHERE public_date = (SELECT max(public_date) FROM owner_months WHERE public_date <= DATE '{day}')""").df()
    companies = con.execute("SELECT owner_id FROM owners WHERE is_company = 1").df().owner_id
    largest = held.sort_values(["others", "owner_id"]).groupby("home_id").tail(1)
    homes = con.execute(f"""
        SELECT m.home_id, h.state, m.beds::INT AS beds, m.inspection_stars::INT AS stars FROM home_months m JOIN homes h USING (home_id)
        WHERE m.public_date <= DATE '{day}'
        QUALIFY row_number() OVER (PARTITION BY m.home_id ORDER BY m.public_date DESC) = 1""").df()
    before = homes.merge(fines(con, year_ago, day), how="left", on="home_id").set_index("home_id")
    after = homes.merge(fines(con, day, window_end), how="left", on="home_id").set_index("home_id")

    pool = quiet.merge(largest, on="home_id")
    pool = pool[pool.owner_id.isin(companies) & pool.others.between(*OTHER_HOMES)]
    fined = held[held.home_id.isin(before.index[before["count"].notna()])]
    pool = pool[pool.owner_id.isin(fined.owner_id) & pool.home_id.isin(before.index[before.stars.notna()])]
    pool = pool.sample(frac=1, random_state=SEED).drop_duplicates("owner_id")
    chosen = pool.groupby([pool["with"] < 0.1, "new_fine"]).head(EACH).sample(frac=1, random_state=SEED)

    out = []
    for home in chosen.itertuples():
        others = []
        for other in sorted(
            set(held.home_id[held.owner_id == home.owner_id]) & set(before.index) - {home.home_id}
        ):
            row = before.loc[other]
            others.append(
                {"id": other, "state": row.state, "beds": int(row.beds), "fined": describe(row, "last")}
            )
        own = before.loc[home.home_id]
        out.append(
            {
                "id": home.home_id,
                "state": home.state,
                "beds": int(own.beds),
                "stars": int(own.stars),
                "riskier": {k: round(100 * (1 - chosen.loc[home.Index, k])) for k in RANKINGS},
                "flags": {k: bool(chosen.loc[home.Index, k] < 0.1) for k in RANKINGS},
                "later": describe(after.loc[home.home_id], "first"),
                "others": others,
            }
        )
    return out


def totals(test: pd.DataFrame) -> dict:
    quiet = test[test.quiet == 1]
    state = np.unique(quiet.state, return_inverse=True)[1]
    y = quiet.new_fine.to_numpy(float)
    caught = {
        k: score.weighted_caught(y, *score.rank_within(quiet[c].to_numpy(float), state), np.ones(len(y)))
        for k, c in RANKINGS.items()
    }
    flagged = positions(quiet)["with"] < 0.1
    return {
        "homes": len(quiet),
        "fined": int(y.sum()),
        "caught": {k: round(v) for k, v in caught.items()},
        "flagged": int(flagged.sum()),
        "flagged_fined": int((flagged & (quiet.new_fine == 1)).sum()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tables", type=Path, default=Path("data/tables"))
    parser.add_argument("--out", type=Path, default=Path("docs/index.html"))
    args = parser.parse_args()
    test = pd.read_csv(
        "results/test_predictions.csv.gz", dtype={"home_id": str}, keep_default_na=False, na_values=[""]
    )
    quiet = test[test.quiet == 1].reset_index(drop=True)
    quiet = quiet[["home_id", "state", "new_fine"]].join(positions(quiet))
    data = {
        "day": flat.TEST,
        "examples": examples(flat.connect(args.tables), quiet, flat.TEST),
        "totals": totals(test),
    }
    page = Path(__file__).with_name("demo.html").read_text()
    args.out.parent.mkdir(exist_ok=True)
    args.out.write_text(page.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))))
    print(f"{args.out}: {len(data['examples'])} examples")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
