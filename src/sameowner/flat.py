"""The spreadsheet rival's table: one row per home and date, with hand-made columns.

Everything is computed from rows public on or before the date. Column prefixes name the group:
  own_    the home's own ratings, inspections and fines
  state_  how often homes in the same state were fined lately
  owner_  the other homes of the same owners
  chain_  the other homes of the same CMS chain

Three views of a good record: `clean` means no fine or payment denial in public for inspections of the past three years;
`quiet`, the main group, also means no serious problem (severity G or worse) found in the past year, since those often
announce a fine; `spotless` means no serious problem in the past three years.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .build import RATING_COLUMNS

TRAIN = ["2022-12-14", "2023-06-12", "2023-12-09", "2024-06-06", "2024-12-03", "2025-06-01"]  # 180 days apart
VALIDATION = "2025-11-28"
TEST = "2026-06-05"
WINDOW_DAYS = 180
GROUPS = ["own_", "state_", "owner_", "chain_"]
KEYS = ["home_id", "date", "new_fine", "clean", "quiet", "spotless"]


def connect(tables: Path | dict[str, pd.DataFrame]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET memory_limit='2GB'; SET threads=4")
    if isinstance(tables, dict):
        for name, df in tables.items():
            con.register(name, df)
        return con
    for p in sorted(tables.glob("[a-z]*.parquet")):
        con.read_parquet(p.as_posix()).create_view(p.stem)
    return con


def _sisters(con, group: str, key: str, months: str) -> str:
    """Summary of the other homes sharing an owner (or chain), as of the date.

    Averages of decimals are taken in a fixed order: summed in parallel, their last digit changes from run to run,
    which is enough to change a tree.
    """
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE members AS SELECT DISTINCT home_id, {key} AS g FROM {months}
        WHERE public_date = (SELECT max(public_date) FROM {months} WHERE public_date <= (SELECT t FROM day));
        CREATE OR REPLACE TEMP TABLE pairs AS SELECT a.home_id, b.home_id AS sister, count(*) AS shared
        FROM members a JOIN members b ON a.g = b.g AND a.home_id <> b.home_id GROUP BY ALL""")
    return f"""
        SELECT p.home_id, count(*) AS {group}homes, max(shared) AS {group}max_shared,
               count(DISTINCT s.state) AS {group}states,
               sum((s.fines_1y > 0)::INT) AS {group}fined_1y, avg((s.fines_1y > 0)::INT) AS {group}share_fined_1y,
               avg((s.fines_180d > 0)::INT) AS {group}share_fined_180d,
               avg((s.fines_1y > 0)::INT) FILTER (s.state = me.state) AS {group}share_fined_1y_same_state,
               avg((s.fines_1y > 0)::INT) FILTER (s.state <> me.state) AS {group}share_fined_1y_other_states,
               sum((s.fines_1y > 0)::INT * shared) / sum(shared) AS {group}share_fined_1y_weighted,
               avg(s.fines_3y) AS {group}mean_fines_3y, avg(s.amount_1y) AS {group}mean_amount_1y, max(s.amount_1y) AS {group}max_amount_1y,
               avg(least(s.days_since_fine, 1500)) AS {group}mean_days_since_fine, min(s.days_since_fine) AS {group}days_since_last_fine,
               avg((s.pending_severe > 0)::INT) AS {group}share_pending_severe, avg(s.severe_1y) AS {group}mean_severe_1y,
               avg(s.overall_stars) AS {group}mean_stars, avg(s.inspection_stars) AS {group}mean_inspection_stars,
               avg(s.nurse_hours ORDER BY s.nurse_hours) AS {group}mean_nurse_hours, avg(s.nurse_turnover ORDER BY s.nurse_turnover) AS {group}mean_turnover,
               avg((s.fines_1y > 0)::INT - s.state_rate ORDER BY (s.fines_1y > 0)::INT - s.state_rate) AS {group}excess_fined_1y
        FROM pairs p JOIN record s ON s.home_id = p.sister JOIN record me ON me.home_id = p.home_id GROUP BY p.home_id"""


def features(con, day: str, *, allow_test: bool = False) -> pd.DataFrame:
    if day >= TEST and not allow_test:
        raise PermissionError(f"{day} is the final test date; it is scored once, by the final run")
    con.execute(f"CREATE OR REPLACE TEMP TABLE day AS SELECT DATE '{day}' AS t")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE eligible AS
        SELECT h.home_id, h.state, h.profit_type, h.first_public,
               EXISTS (SELECT 1 FROM fines f WHERE f.home_id = h.home_id AND is_fine = 1
                       AND f.public_date > t AND f.public_date <= t + INTERVAL {WINDOW_DAYS} DAY)::INT AS new_fine,
               (NOT EXISTS (SELECT 1 FROM fines f WHERE f.home_id = h.home_id
                            AND f.public_date <= t AND f.inspected_date > t - INTERVAL 3 YEAR))::INT AS clean,
               (NOT EXISTS (SELECT 1 FROM inspection_problems i WHERE i.home_id = h.home_id AND i.severity >= 7
                            AND i.public_date <= t AND i.inspected_date > t - INTERVAL 3 YEAR))::INT AS no_serious,
               (NOT EXISTS (SELECT 1 FROM inspection_problems i WHERE i.home_id = h.home_id AND i.severity >= 7
                            AND i.public_date <= t AND i.inspected_date > t - INTERVAL 1 YEAR))::INT AS no_serious_1y
        FROM homes h, day WHERE h.first_public <= t AND EXISTS (
            SELECT 1 FROM home_quarters q WHERE q.home_id = h.home_id AND q.public_date > t - INTERVAL 200 DAY AND q.public_date <= t)""")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE record AS
        WITH q AS (SELECT q.* FROM home_months q, day WHERE public_date <= t),
        latest AS (SELECT * FROM q QUALIFY row_number() OVER (PARTITION BY home_id ORDER BY public_date DESC) = 1),
        yearago AS (SELECT q.* FROM q, day WHERE public_date <= t - INTERVAL 300 DAY
                    QUALIFY row_number() OVER (PARTITION BY home_id ORDER BY public_date DESC) = 1),
        f AS (SELECT home_id,
                count(*) FILTER (is_fine = 1 AND public_date > t - INTERVAL 180 DAY) AS fines_180d,
                count(*) FILTER (is_fine = 1 AND public_date > t - INTERVAL 1 YEAR) AS fines_1y,
                count(*) FILTER (is_fine = 1 AND inspected_date > t - INTERVAL 3 YEAR) AS fines_3y,
                count(*) FILTER (is_fine = 0 AND inspected_date > t - INTERVAL 3 YEAR) AS denials_3y,
                sum(amount) FILTER (is_fine = 1 AND public_date > t - INTERVAL 1 YEAR) AS amount_1y,
                sum(amount) FILTER (is_fine = 1 AND inspected_date > t - INTERVAL 3 YEAR) AS amount_3y,
                max(amount) FILTER (is_fine = 1) AS max_amount,
                date_diff('day', max(public_date) FILTER (is_fine = 1), any_value(t)) AS days_since_fine,
                date_diff('day', max(inspected_date) FILTER (is_fine = 1), any_value(t)) AS days_since_fined_inspection
              FROM fines, day WHERE public_date <= t GROUP BY home_id),
        c AS (SELECT home_id, count(*) AS covid_fines FROM covid_fines, day WHERE public_date <= t GROUP BY home_id),
        ip AS (SELECT i.*, t, NOT EXISTS (SELECT 1 FROM fines f WHERE f.home_id = i.home_id AND f.is_fine = 1
                                          AND f.inspected_date = i.inspected_date AND f.public_date <= t) AS unfined
               FROM inspection_problems i, day WHERE i.public_date <= t),
        p AS (SELECT home_id,
                count(*) FILTER (inspected_date > t - INTERVAL 1 YEAR) AS problems_1y,
                count(*) FILTER (inspected_date > t - INTERVAL 3 YEAR) AS problems_3y,
                count(*) FILTER (inspected_date > t - INTERVAL 1 YEAR AND is_complaint = 1) AS complaint_problems_1y,
                count(*) FILTER (inspected_date > t - INTERVAL 1 YEAR AND severity >= 7) AS severe_1y,
                count(*) FILTER (inspected_date > t - INTERVAL 3 YEAR AND severity >= 7) AS severe_3y,
                count(*) FILTER (inspected_date > t - INTERVAL 1 YEAR AND severity >= 10) AS jeopardy_1y,
                max(severity) FILTER (inspected_date > t - INTERVAL 1 YEAR) AS max_severity_1y,
                max(severity) FILTER (inspected_date > t - INTERVAL 3 YEAR) AS max_severity_3y,
                count(*) FILTER (inspected_date > t - INTERVAL 270 DAY AND severity >= 7 AND unfined) AS pending_severe,
                max(severity) FILTER (inspected_date > t - INTERVAL 270 DAY AND unfined) AS pending_max_severity,
                date_diff('day', max(inspected_date) FILTER (severity >= 7 AND unfined), any_value(t)) AS pending_severe_age,
                count(DISTINCT inspected_date) FILTER (inspected_date > t - INTERVAL 1 YEAR) AS inspections_with_problems_1y,
                date_diff('day', max(inspected_date), any_value(t)) AS days_since_problem,
                date_diff('day', max(inspected_date) FILTER (is_complaint = 0), any_value(t)) AS days_since_standard_problem
              FROM ip GROUP BY home_id)
        SELECT e.home_id, e.state, e.profit_type, date_diff('day', e.first_public, t) AS days_listed,
               l.overall_stars, l.inspection_stars, l.staffing_stars, l.quality_stars, l.beds, l.residents,
               l.residents / nullif(l.beds, 0) AS occupancy, l.nurse_hours, l.rn_hours, l.nurse_turnover,
               l.overall_stars - y.overall_stars AS stars_change, l.nurse_hours - y.nurse_hours AS nurse_hours_change,
               l.nurse_turnover - y.nurse_turnover AS turnover_change,
               coalesce(fines_180d, 0) AS fines_180d, coalesce(fines_1y, 0) AS fines_1y, coalesce(fines_3y, 0) AS fines_3y,
               coalesce(denials_3y, 0) AS denials_3y, coalesce(amount_1y, 0) AS amount_1y, coalesce(amount_3y, 0) AS amount_3y,
               max_amount, days_since_fine, days_since_fined_inspection, coalesce(covid_fines, 0) AS covid_fines,
               p.* EXCLUDE (home_id, pending_severe, severe_1y), coalesce(pending_severe, 0) AS pending_severe,
               coalesce(severe_1y, 0) AS severe_1y,
               avg((coalesce(fines_1y, 0) > 0)::INT) OVER (PARTITION BY e.state) AS state_rate,
               avg((coalesce(fines_180d, 0) > 0)::INT) OVER (PARTITION BY e.state) AS state_rate_180d,
               avg(coalesce(severe_1y, 0)) OVER (PARTITION BY e.state) AS state_severe_1y,
               avg((coalesce(pending_severe, 0) > 0)::INT) OVER (PARTITION BY e.state) AS state_pending
        FROM eligible e CROSS JOIN day JOIN latest l USING (home_id) LEFT JOIN yearago y USING (home_id)
        LEFT JOIN f USING (home_id) LEFT JOIN c USING (home_id) LEFT JOIN p USING (home_id)""")
    df = con.execute(
        "SELECT e.new_fine, e.clean, e.clean * e.no_serious_1y AS quiet, e.clean * e.no_serious AS spotless, r.* FROM eligible e JOIN record r USING (home_id) ORDER BY home_id"
    ).df()
    own = [c for c in df.columns if c not in KEYS and not c.startswith("state_")]
    df = df.rename(columns={c: f"own_{c}" for c in own if c != "state"} | {"state": "state_name"})
    df.insert(1, "date", pd.Timestamp(day))
    for group, key, months in [
        ("owner_", "owner_id", "owner_months"),
        ("chain_", "chain_id", "chain_months"),
    ]:
        df = df.merge(con.execute(_sisters(con, group, key, months)).df(), how="left", on="home_id")
        df[f"{group}homes"] = df[f"{group}homes"].fillna(0)
    owners = con.execute("""
        SELECT home_id, count(DISTINCT m.owner_id) AS owner_count, avg(o.is_company) AS owner_company_share,
               date_diff('day', max(l.public_date), any_value(t)) AS owner_newest_link_days
        FROM owner_months m JOIN owners o USING (owner_id) JOIN owner_links l USING (home_id, owner_id), day
        WHERE m.public_date = (SELECT max(public_date) FROM owner_months WHERE public_date <= t) GROUP BY home_id""").df()
    df = df.merge(owners, how="left", on="home_id")
    for c in ["state_name", "own_profit_type"]:
        df[c] = df[c].astype("category")
    return df


def stars(con, day: str) -> pd.DataFrame:
    """The official ratings used as a ranking, riskiest first: fewest inspection stars, ties split by overall stars.

    CMS withholds the stars of a few homes, often its worst ones; their last known stars are used. A home never rated
    sits in the middle.
    """
    return con.execute(f"""
        WITH s AS (SELECT home_id, arg_max(inspection_stars, public_date) FILTER (inspection_stars IS NOT NULL) AS inspection,
                          arg_max(overall_stars, public_date) FILTER (overall_stars IS NOT NULL) AS overall
                   FROM home_months WHERE public_date <= DATE '{day}' GROUP BY home_id)
        SELECT home_id, -(coalesce(inspection, 3) * 10 + coalesce(overall, 3)) AS stars, -coalesce(overall, 3) AS overall_stars,
               (inspection IS NULL)::INT AS never_rated FROM s""").df()


def latest_values(con, day: str) -> pd.DataFrame:
    """The last public row of each table linked straight to the home. Column prefixes name the table."""
    return con.execute(f"""
        WITH t AS (SELECT DATE '{day}' AS t),
        r AS (SELECT m.* FROM home_months m, t WHERE public_date <= t
              QUALIFY row_number() OVER (PARTITION BY home_id ORDER BY public_date DESC) = 1),
        f AS (SELECT f.*, t FROM fines f, t WHERE public_date <= t
              QUALIFY row_number() OVER (PARTITION BY home_id ORDER BY public_date DESC, inspected_date DESC, fine_id DESC) = 1),
        i AS (SELECT home_id, inspected_date, any_value(t) AS t, max(severity) AS worst, count(*) AS problems,
                     max(is_complaint) AS complaint FROM inspection_problems, t WHERE public_date <= t GROUP BY home_id, inspected_date
              QUALIFY row_number() OVER (PARTITION BY home_id ORDER BY inspected_date DESC) = 1),
        s AS (SELECT home_id, inspected_date, any_value(t) AS t, max(severity) AS worst FROM serious_problems, t
              WHERE public_date <= t GROUP BY home_id, inspected_date
              QUALIFY row_number() OVER (PARTITION BY home_id ORDER BY inspected_date DESC) = 1)
        SELECT home_id, {", ".join(f"r.{c} AS latest_rating_{c}" for c in RATING_COLUMNS)},
               f.amount AS latest_fine_amount, f.is_fine AS latest_fine_is_fine,
               date_diff('day', f.public_date, f.t) AS latest_fine_days_public,
               date_diff('day', f.inspected_date, f.t) AS latest_fine_days_inspected,
               i.worst AS latest_inspection_worst, i.problems AS latest_inspection_problems, i.complaint AS latest_inspection_complaint,
               date_diff('day', i.inspected_date, i.t) AS latest_inspection_days,
               s.worst AS latest_serious_severity, date_diff('day', s.inspected_date, s.t) AS latest_serious_days
        FROM r LEFT JOIN f USING (home_id) LEFT JOIN i USING (home_id) LEFT JOIN s USING (home_id)""").df()


def owner_groups(con, day: str) -> pd.DataFrame:
    """The largest owner of each home as of the date; homes with no known owner stand alone. Used for intervals."""
    return con.execute(f"""
        WITH m AS (SELECT home_id, owner_id FROM owner_months
                   WHERE public_date = (SELECT max(public_date) FROM owner_months WHERE public_date <= DATE '{day}')),
        size AS (SELECT owner_id, count(*) AS n FROM m GROUP BY 1)
        SELECT home_id, 'o' || arg_max(owner_id, (n, owner_id)) AS owner_group FROM m JOIN size USING (owner_id) GROUP BY 1""").df()


def columns(df: pd.DataFrame, groups: list[str]) -> list[str]:
    return [c for c in df.columns if c not in KEYS and c.startswith(tuple(groups))]
