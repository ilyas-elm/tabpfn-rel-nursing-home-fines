"""Small made-up archives in the same shape as the fetched CMS files."""

from __future__ import annotations

import pandas as pd
import pytest
from tcr_open_data.history import TABLE_COLUMNS

from sameowner import fetch  # noqa: F401 - declares the inspection file's columns

DAYS = ["2024-01-31", "2024-02-29", "2024-03-28", "2024-04-25", "2024-05-29"]
DIRECT = "5% OR GREATER DIRECT OWNERSHIP INTEREST"


def write(root, table, day, rows):
    df = pd.DataFrame(rows, columns=list(TABLE_COLUMNS[table]))
    df.insert(0, "snapshot_date", pd.Timestamp(day).date())
    for c in df.columns:
        if c.endswith("_date"):
            df[c] = pd.to_datetime(df[c]).dt.date
    kinds = {k: v[0] for k, v in TABLE_COLUMNS[table].items()}
    for c, kind in kinds.items():
        df[c] = df[c].astype(
            {"string": "string", "number": "Float64", "integer": "Int64", "boolean": "boolean"}.get(
                kind, "object"
            )
        )
    path = root / "harmonized" / table / f"{day}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)


def home(ccn, **more):
    return {
        "ccn": ccn,
        "state": "TX",
        "ownership_type": "For profit - LLC",
        "overall_rating": 3,
        "certified_beds": 100,
        "chain_id": "7",
        **more,
    }


def fine(ccn, date, amount):
    return {"ccn": ccn, "penalty_date": date, "penalty_type": "Fine", "fine_amount": amount}


def owner(ccn, name, role=DIRECT, kind="Organization", pct="50%"):
    return {"ccn": ccn, "role": role, "owner_type": kind, "owner_name": name, "ownership_percentage_raw": pct}


def problem(ccn, date, tag="0689", letter="G"):
    return {
        "ccn": ccn,
        "survey_date": date,
        "tag_prefix": "F",
        "tag_number": tag,
        "scope_severity": letter,
        "is_complaint": False,
    }


@pytest.fixture
def history(tmp_path):
    first = [fine("A", "2023-05-01", 1000.0)]
    penalties = [
        first,
        first + [fine("A", "2023-09-01", 5000.0)],
        first + [fine("A", "2023-09-01", 3250.0)],  # amount revised: same fine
        first
        + [
            fine("A", "2023-09-01", 3250.0),
            fine("A", "2023-09-01", 900.0),
            fine("A", "2023-10-05", 2000.0),
        ],  # the same inspection's fine split in two, and a real new one
        [
            fine("A", "2023-09-01", 3250.0),
            fine("A", "2023-10-05", 2000.0),
            fine("B", "2023-12-04", 4545.0),
        ],  # one ages out, a Covid fine arrives
    ]
    owners = [
        [owner("A", "Acme Care, LLC"), owner("C", "Ownership Data Not Available", pct=None)],
        [owner("A", "ACME CARE LLC"), owner("B", "Acme Care LLC", pct="NO PERCENTAGE PROVIDED")],
        [
            owner("A", "ACME CARE LLC"),
            owner("B", "ACME CARE LLC"),
            owner("B", "Some Bank", role="5% OR GREATER MORTGAGE INTEREST"),
        ],
        [owner("B", "ACME CARE LLC"), owner("A", "New Owner Inc")],  # A is sold
        [owner("B", "ACME CARE LLC"), owner("A", "New Owner Inc"), owner("C", "Aardvark Inc")],
    ]
    problems = [
        [problem("A", "2023-05-01")],
        [problem("A", "2023-05-01"), problem("A", "2023-09-01", letter="J")],
        [problem("A", "2023-05-01"), problem("A", "2023-09-01", letter="G")],  # severity lowered later
        [problem("A", "2023-05-01"), problem("A", "2023-09-01", letter="G")],
        [problem("A", "2023-09-01", letter="G")],
    ]
    for i, day in enumerate(DAYS):
        homes = [home("A", overall_rating=5 - i), home("B"), home("C", chain_id=None)]
        write(tmp_path, "provider_info", day, homes + ([home("D")] if i >= 3 else []))
        write(tmp_path, "penalties", day, penalties[i])
        write(tmp_path, "ownership", day, owners[i])
        write(tmp_path, "citations", day, problems[i])
    return tmp_path
