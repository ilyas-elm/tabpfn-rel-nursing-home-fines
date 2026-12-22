from __future__ import annotations

import pandas as pd
import pytest

from sameowner import flat, score
from sameowner.build import build


def test_the_final_test_date_is_locked(history):
    con = flat.connect(build(history))
    with pytest.raises(PermissionError):
        flat.features(con, flat.TEST)


def test_sister_homes_are_read_as_of_the_date(history):
    con = flat.connect(build(history))
    before = flat.features(con, "2024-03-30").set_index("home_id")
    after = flat.features(con, "2024-04-30").set_index("home_id")
    assert (
        before.owner_homes["B"] == 1 and before.owner_share_fined_1y["B"] == 1.0
    )  # A, same owner, was fined
    assert after.owner_homes["B"] == 0 and pd.isna(after.owner_share_fined_1y["B"])  # A was sold


def test_clean_and_spotless(history):
    x = flat.features(flat.connect(build(history)), "2024-03-30").set_index("home_id")
    assert (x.clean["A"], x.clean["B"], x.spotless["A"], x.spotless["B"]) == (0, 1, 0, 1)


def test_main_group_ignores_serious_problems_older_than_a_year(history):
    tables = build(history)
    found = (
        tables["inspection_problems"]
        .iloc[[0, 0]]
        .assign(
            home_id=["B", "C"],
            severity=7,
            public_date=pd.Timestamp("2024-01-31"),
            inspected_date=[pd.Timestamp("2023-12-01"), pd.Timestamp("2022-12-01")],
        )
    )
    tables["inspection_problems"] = pd.concat([tables["inspection_problems"], found])
    x = flat.features(flat.connect(tables), "2024-03-30").set_index("home_id")
    assert (x.quiet["B"], x.quiet["C"]) == (0, 1)
    assert (x.clean["B"], x.spotless["B"], x.clean["C"], x.spotless["C"]) == (1, 0, 1, 0)
    assert x.quiet["A"] == 0


def test_latest_values_come_from_the_newest_public_file(history):
    con = flat.connect(build(history))
    for day, stars in [("2024-02-28", 5), ("2024-03-01", 4), ("2024-03-30", 3)]:
        assert flat.latest_values(con, day).set_index("home_id").latest_rating_overall_stars["A"] == stars
        assert flat.stars(con, day).set_index("home_id").overall_stars["A"] == -stars
    latest = flat.latest_values(con, "2024-03-30").set_index("home_id")
    assert (
        latest.latest_fine_days_inspected["A"]
        == (pd.Timestamp("2024-03-30") - pd.Timestamp("2023-09-01")).days
    )
    assert pd.isna(latest.latest_fine_amount["B"])


def test_auroc_counts_ties_as_half():
    y, p = pd.Series([1, 0, 1, 0]).to_numpy(), pd.Series([0.9, 0.1, 0.5, 0.5]).to_numpy()
    assert score.auroc(y, p) == pytest.approx(0.875)
