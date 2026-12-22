"""Download the monthly CMS nursing-home archives, keeping only the four files we use.

The parsing (three generations of column names, encodings) comes from the MIT-licensed
careratings-open-data tool. It does not cover inspection problems, so that file is
declared here in the same format and goes through the same code.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
from tcr_open_data import history as tcr

SINCE = "2022-01-01"
UNTIL = "2026-12-02"  # fixed, so that a rebuild next month gives the same tables
TABLES = ["provider_info", "penalties", "ownership", "citations"]

# CMS sometimes re-issues a month as "NH_Penalties_Sep2026_2.csv". The tool's own patterns skip those files
# without an error, so all four are declared here with an optional number at the end.
_MONTH = r"(_[A-Za-z]{3}\d{4})?(_\d+)?\.csv$"
tcr.MEMBER_PATTERNS.update(
    {
        "provider_info": [r"(^|/)ProviderInfo_Download\.csv$", r"NH_ProviderInfo" + _MONTH],
        "penalties": [r"(^|/)Penalties_Download\.csv$", r"NH_Penalties" + _MONTH],
        "ownership": [r"(^|/)Ownership_Download\.csv$", r"NH_Ownership" + _MONTH],
        "citations": [
            r"(^|/)HealthDeficiencies_Download\.csv$",
            r"NH_Health(Citations|Deficiencies)" + _MONTH,
        ],
    }
)
# Archives CMS published with only some of the files. Any other gap is an error.
KNOWN_ABSENT = {("2026-08-06", t) for t in ["penalties", "ownership", "citations"]}
tcr.TABLE_COLUMNS["citations"] = {
    "ccn": ("string", ["PROVNUM", "Federal Provider Number", "CMS Certification Number (CCN)"]),
    "survey_date": ("date", ["survey_date_output", "Survey Date"]),
    "survey_type": ("string", ["SurveyType", "Survey Type"]),
    "tag_prefix": ("string", ["defpref", "Deficiency Prefix"]),
    "tag_number": ("string", ["tag", "Deficiency Tag Number"]),
    "scope_severity": ("string", ["scope", "Scope Severity Code"]),
    "is_standard": ("boolean", ["standard", "Standard Deficiency"]),
    "is_complaint": ("boolean", ["complaint", "Complaint Deficiency"]),
    "is_infection_control": ("boolean", ["Infection Control Inspection Deficiency"]),
    "processing_date": ("date", ["filedate", "Processing Date"]),
}


def fetch_one(snapshot: tcr.Snapshot, out: Path, tables: list[str]) -> list[dict]:
    con = duckdb.connect()
    con.execute("SET memory_limit='1GB'; SET threads=2")
    try:
        return tcr.process_snapshot(snapshot, out, tables, con)
    except Exception as exc:  # noqa: BLE001 - reported at the end, and the run then fails
        return [
            {
                "snapshot_date": snapshot.date,
                "table": t,
                "rows": 0,
                "member": None,
                "error": f"{type(exc).__name__}: {exc}"[:300],
            }
            for t in tables
        ]
    finally:
        con.close()


def is_gap(row: dict) -> bool:
    return bool(row.get("error")) or (
        row["member"] is None and (row["snapshot_date"], row["table"]) not in KNOWN_ABSENT
    )


def fetch(out: Path, since: str = SINCE, until: str = UNTIL, workers: int = 4) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    done = {k: v for k, v in tcr.load_coverage(out).items() if not is_gap(v)}
    todo = []
    for s in tcr.list_snapshots():
        if s.date < since or s.date > until:
            continue
        missing = [t for t in TABLES if (s.date, t) not in done]
        if missing:
            todo.append((s, missing))
    with ThreadPoolExecutor(workers) as pool:
        for rows in pool.map(lambda job: fetch_one(job[0], out, job[1]), todo):
            for row in rows:
                done[(row["snapshot_date"], row["table"])] = row
            print(
                rows[0]["snapshot_date"], {r["table"]: r.get("error") or r["rows"] for r in rows}, flush=True
            )
            tcr.write_coverage(out, done)
    return tcr.write_coverage(out, done)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("data/history"))
    parser.add_argument("--since", default=SINCE)
    parser.add_argument("--until", default=UNTIL)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    rows = fetch(args.out, args.since, args.until, args.workers)
    gaps = [
        [r["snapshot_date"], r["table"], r.get("error") or "no matching file in the archive"]
        for r in rows
        if is_gap(r)
    ]
    print(
        json.dumps(
            {"archives": len({r["snapshot_date"] for r in rows}), "files": len(rows), "gaps": gaps}, indent=1
        )
    )
    return 1 if gaps else 0


if __name__ == "__main__":
    raise SystemExit(main())
