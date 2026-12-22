"""Turn the monthly CMS files into linked tables where every row is dated by the first file that shows it.

`until` hides every file published after a date. The leak check rebuilds with it and compares.

Dating rule: public_date is the date of the first monthly archive containing the fact. For facts
already present in the oldest archive we only know "that day or earlier", so their delay is left empty.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import duckdb
import pandas as pd

# An owner is someone holding a share of the home. Directors, managers, lenders and the
# "additional disclosable parties" CMS added in 2026 are not owners.
OWNER_ROLES = {
    "5% OR GREATER DIRECT OWNERSHIP INTEREST": "direct",
    "5% OR GREATER INDIRECT OWNERSHIP INTEREST": "indirect",
    "PARTNERSHIP INTEREST": "partner",
    "GENERAL PARTNERSHIP INTEREST": "partner",
    "LIMITED PARTNERSHIP INTEREST": "partner",
}
# Four archives of 2023 carry a date up to 18 days earlier than the files inside them. Use the end of the month instead.
DATE_FIXES = {
    "2023-01-02": "2023-01-31",
    "2023-03-02": "2023-03-31",
    "2023-09-02": "2023-09-30",
    "2023-10-02": "2023-10-31",
}

# From the May 2026 edition CMS publishes answers to a new ownership form: 23% of owner links vanish overnight and
# others move to new categories. Later lists cannot be compared with earlier ones, so this is the last one used.
LAST_COMPARABLE_OWNER_LIST = "2026-04-29"

# Weekly fines for missing Covid reports. CMS does not publish the problem behind them, but they are recognisable:
# dated on a Monday (Tuesday after a holiday) with no inspection problem on that day, in this period only.
COVID_FINES = ("2020-06-01", "2024-03-31")


def connect(history: Path, until: str | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET memory_limit='3GB'; SET threads=4; SET preserve_insertion_order=false")
    fixes = " ".join(f"WHEN DATE '{a}' THEN DATE '{b}'" for a, b in DATE_FIXES.items())
    cut = f"WHERE snapshot_date <= DATE '{until}'" if until else ""
    for table in ["provider_info", "penalties", "ownership", "citations"]:
        glob = (history / "harmonized" / table / "*.parquet").as_posix().replace("'", "''")
        con.execute(f"""CREATE VIEW {table} AS SELECT * FROM (
            SELECT * REPLACE (CASE snapshot_date {fixes} ELSE snapshot_date END AS snapshot_date)
            FROM read_parquet('{glob}', union_by_name=true)) {cut}""")
    con.execute("CREATE TABLE first_file AS SELECT min(snapshot_date) AS d FROM penalties")
    return con


def homes(con) -> pd.DataFrame:
    return con.execute("""
        SELECT ccn AS home_id, min(snapshot_date) AS first_public,
               arg_min(state, snapshot_date) AS state,
               arg_min(split_part(ownership_type, ' - ', 1), snapshot_date) AS profit_type
        FROM provider_info GROUP BY ccn ORDER BY ccn""").df()


RATINGS = """
    any_value(overall_rating) AS overall_stars, any_value(health_inspection_rating) AS inspection_stars,
    any_value(staffing_rating) AS staffing_stars, any_value(qm_rating) AS quality_stars,
    any_value(certified_beds) AS beds, any_value(avg_residents_per_day) AS residents,
    any_value(reported_total_nurse_hprd) AS nurse_hours, any_value(reported_rn_hprd) AS rn_hours,
    any_value(total_nurse_turnover_pct) AS nurse_turnover"""
RATING_COLUMNS = [
    "overall_stars",
    "inspection_stars",
    "staffing_stars",
    "quality_stars",
    "beds",
    "residents",
    "nurse_hours",
    "rn_hours",
    "nurse_turnover",
]


def home_quarters(con) -> pd.DataFrame:
    """One row per home and quarter, from the first archive of that quarter."""
    return con.execute(f"""
        WITH picked AS (SELECT min(snapshot_date) AS d FROM provider_info GROUP BY date_trunc('quarter', snapshot_date))
        SELECT ccn AS home_id, snapshot_date AS public_date, {RATINGS}
        FROM provider_info WHERE snapshot_date IN (SELECT d FROM picked)
        GROUP BY ALL ORDER BY home_id, public_date""").df()


def home_months(con) -> pd.DataFrame:
    """The same columns from every monthly archive, keeping a row only when something changed. Gives the latest value."""
    return con.execute(f"""
        WITH m AS (SELECT ccn AS home_id, snapshot_date AS public_date, {RATINGS} FROM provider_info GROUP BY ALL)
        SELECT * FROM m WINDOW w AS (PARTITION BY home_id ORDER BY public_date)
        QUALIFY row_number() OVER w = 1 OR {" OR ".join(f"{c} IS DISTINCT FROM lag({c}) OVER w" for c in RATING_COLUMNS)}
        ORDER BY home_id, public_date""").df()


def inspection_problems(con) -> pd.DataFrame:
    """One row per problem found. Severity is the letter A-L as first published, turned into 1-12."""
    return con.execute("""
        WITH p AS (
            SELECT ccn AS home_id, survey_date, tag_prefix, tag_number, min(snapshot_date) AS public_date,
                   arg_min(scope_severity, (snapshot_date, scope_severity)) AS letter,
                   arg_min(coalesce(is_complaint, false)::INT, (snapshot_date, scope_severity)) AS is_complaint
            FROM citations WHERE survey_date IS NOT NULL GROUP BY ALL)
        SELECT home_id, public_date, ascii(upper(letter)) - 64 AS severity, is_complaint,
               CASE WHEN public_date > (SELECT d FROM first_file) THEN public_date - survey_date END AS days_to_public,
               survey_date AS inspected_date
        FROM p ORDER BY home_id, public_date, survey_date, tag_prefix, tag_number""").df()


def fines(con) -> pd.DataFrame:
    """One row per penalty, counted once even when CMS later revises the amount.

    CMS publishes no stable key before 2024, so a penalty is "the k-th penalty of this type for this home and
    inspection date". It becomes public in the first archive that lists at least k of them. A changed amount
    does not raise the count, so it is not a new fine. The amount kept is the first one published.

    A further penalty for an inspection that already had one of the same type in public is dropped. In November 2025
    CMS split about 700 old fines in two, most with the same total, up to three years late: not news about a home.
    """
    rows = con.execute("""
        SELECT ccn, penalty_date, penalty_type, snapshot_date, list(coalesce(fine_amount, 0) ORDER BY fine_amount DESC) AS amounts
        FROM penalties WHERE penalty_date IS NOT NULL AND penalty_type IS NOT NULL
        GROUP BY ALL ORDER BY ccn, penalty_date, penalty_type, snapshot_date""").fetchall()
    first_file = con.execute("SELECT d FROM first_file").fetchone()[0]
    out, key, known, seen = [], None, 0, set()
    for ccn, penalty_date, kind, day, amounts in rows:
        if (ccn, penalty_date, kind) != key:
            key, known, seen = (ccn, penalty_date, kind), 0, Counter()
        extra = len(amounts) - known
        if extra > 0:
            fresh = list((Counter(amounts) - seen).elements())
            pool = sorted(fresh, reverse=True) + sorted(amounts, reverse=True)
            for k in range(extra):
                out.append(
                    (
                        ccn,
                        day,
                        pool[k] if kind == "Fine" else None,
                        int(kind == "Fine"),
                        (day - penalty_date).days if day > first_file else None,
                        penalty_date,
                        known + k + 1,
                    )
                )
            known = len(amounts)
        seen |= Counter(amounts)
    df = pd.DataFrame(
        out, columns=["home_id", "public_date", "amount", "is_fine", "days_to_public", "inspected_date", "k"]
    )
    df["public_date"], df["inspected_date"] = (
        pd.to_datetime(df.public_date),
        pd.to_datetime(df.inspected_date),
    )
    first = df.groupby(["home_id", "inspected_date", "is_fine"]).public_date.transform("min")
    df = df[df.public_date == first].copy()
    inspected = con.execute("""
        SELECT ccn AS home_id, survey_date AS inspected_date, min(snapshot_date) AS problem_public
        FROM citations WHERE survey_date IS NOT NULL GROUP BY ALL""").df()
    df = df.merge(inspected, how="left", on=["home_id", "inspected_date"])
    unexplained = ~(df.problem_public <= df.public_date)
    df["is_covid_reporting"] = (
        (df.is_fine == 1)
        & unexplained
        & df.inspected_date.dt.dayofweek.isin([0, 1])
        & df.inspected_date.between(*COVID_FINES)
    ).astype(int)
    df = df.sort_values(["public_date", "home_id", "inspected_date", "is_fine", "k"], ignore_index=True).drop(
        columns="problem_public"
    )
    df.insert(0, "fine_id", range(1, len(df) + 1))
    return df


def owner_tables(con) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """owners, owner_links, the current owners at each archive, and the private id-to-name table."""
    roles = ", ".join(f"('{k}', '{v}')" for k, v in OWNER_ROLES.items())
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE holding AS
        SELECT o.ccn AS home_id, o.snapshot_date, (upper(o.owner_type) LIKE 'ORG%')::INT AS is_company,
               trim(regexp_replace(regexp_replace(replace(upper(o.owner_name), '&', ' AND '), '[.,''"]', '', 'g'), '\\s+', ' ', 'g')) AS name,
               max(TRY_CAST(replace(o.ownership_percentage_raw, '%', '') AS DOUBLE)) AS percent,
               max((r.kind = 'direct')::INT) AS is_direct
        FROM ownership o JOIN (VALUES {roles}) r(role, kind) ON upper(trim(o.role)) = r.role
        WHERE o.owner_name IS NOT NULL AND o.owner_name NOT ILIKE '%not available%'
          AND o.snapshot_date <= DATE '{LAST_COMPARABLE_OWNER_LIST}'
        GROUP BY ALL""")
    names = con.execute("""
        SELECT row_number() OVER (ORDER BY min(snapshot_date), name, is_company) AS owner_id, name, is_company,
               min(snapshot_date) AS first_public
        FROM holding GROUP BY name, is_company ORDER BY 1""").df()
    con.register("names_df", names)
    con.execute("CREATE OR REPLACE TEMP TABLE names AS SELECT * FROM names_df")
    con.execute("""CREATE OR REPLACE TEMP TABLE held AS
        SELECT h.home_id, n.owner_id, h.snapshot_date, h.percent, h.is_direct FROM holding h JOIN names n USING (name, is_company)""")
    links = con.execute("""
        SELECT home_id, owner_id, min(snapshot_date) AS public_date, arg_min(coalesce(percent, -1), snapshot_date) AS percent,
               arg_min(is_direct, snapshot_date) AS is_direct
        FROM held GROUP BY ALL ORDER BY home_id, public_date, owner_id""").df()
    links["percent"] = links.percent.where(links.percent >= 0)
    current = con.execute("SELECT home_id, owner_id, snapshot_date FROM held").df()
    return names[["owner_id", "is_company", "first_public"]].copy(), links, current, names


def chain_tables(con) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """CMS's own chains ("affiliated entities"), the fallback for owners."""
    current = con.execute("""SELECT ccn AS home_id, chain_id, snapshot_date FROM provider_info
                             WHERE chain_id IS NOT NULL GROUP BY ALL""").df()
    links = current.groupby(["home_id", "chain_id"], as_index=False).snapshot_date.min()
    links = links.rename(columns={"snapshot_date": "public_date"}).sort_values(
        ["home_id", "public_date", "chain_id"], ignore_index=True
    )
    chains = (
        links.groupby("chain_id", as_index=False)
        .public_date.min()
        .rename(columns={"public_date": "first_public"})
    )
    return chains, links, current


def copy_fines(fines: pd.DataFrame, current: pd.DataFrame, group: str) -> pd.DataFrame:
    """Give each penalty to the groups its home belonged to in the latest list published by the penalty's public date.

    TabPFN-Rel follows at most four links, and home -> owner -> other home -> fine is longer than that.
    """
    days = pd.Series(sorted(current.snapshot_date.unique()))
    where = days.searchsorted(fines.public_date, side="right") - 1
    f = fines.assign(snapshot_date=[days[i] if i >= 0 else pd.NaT for i in where])
    out = f.merge(current, on=["home_id", "snapshot_date"])
    return out[[group, "public_date", "amount", "is_fine", "home_id", "fine_id"]].sort_values(
        [group, "public_date", "fine_id"], ignore_index=True
    )


def build(history: Path, until: str | None = None) -> dict[str, pd.DataFrame]:
    con = connect(history, until)
    t = {
        "homes": homes(con),
        "home_quarters": home_quarters(con),
        "home_months": home_months(con),
        "inspection_problems": inspection_problems(con),
    }
    problems = t["inspection_problems"]
    # Severity G (7) and worse: a resident was harmed or in danger. A table of its own, because TabPFN-Rel summarises
    # whole tables and would otherwise mix these with hundreds of minor findings.
    t["serious_problems"] = problems[problems.severity >= 7].reset_index(drop=True)
    penalties = fines(con)
    covid = penalties.pop("is_covid_reporting") == 1
    t["fines"], t["covid_fines"] = (
        penalties[~covid].reset_index(drop=True),
        penalties[covid].reset_index(drop=True),
    )
    t["owners"], t["owner_links"], owners_now, names = owner_tables(con)
    t["chains"], t["chain_links"], chains_now = chain_tables(con)
    # Who owned what at each archive, so that "the owner's other homes" can be read as of any date.
    t["owner_months"] = owners_now.rename(columns={"snapshot_date": "public_date"}).sort_values(
        ["public_date", "home_id", "owner_id"], ignore_index=True
    )
    t["chain_months"] = chains_now.rename(columns={"snapshot_date": "public_date"}).sort_values(
        ["public_date", "home_id", "chain_id"], ignore_index=True
    )
    t["owner_fines"] = copy_fines(t["fines"], owners_now, "owner_id")
    t["chain_fines"] = copy_fines(t["fines"], chains_now, "chain_id")
    con.close()
    for df in t.values():
        for c in df.columns:
            if c.endswith("_date") or c == "first_public":
                df[c] = pd.to_datetime(df[c]).astype("datetime64[ns]")
    t["_owner_names"] = names
    return t


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path("data/history"))
    parser.add_argument("--out", type=Path, default=Path("data/tables"))
    parser.add_argument("--until")
    args = parser.parse_args()
    tables = build(args.history, args.until)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(args.out / f"{name}.parquet", index=False)
    print(json.dumps({k: len(v) for k, v in tables.items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
