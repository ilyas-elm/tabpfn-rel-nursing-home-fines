from __future__ import annotations

import pandas as pd
from conftest import DAYS

from sameowner.build import build
from sameowner.leakcheck import check


def test_a_revised_amount_is_not_a_new_fine(history):
    f = build(history)["fines"]
    a = f[f.home_id == "A"]
    assert list(a.public_date.astype(str)) == ["2024-01-31", "2024-02-29", "2024-04-25"]
    assert list(a.amount) == [
        1000.0,
        5000.0,
        2000.0,
    ]  # first published amount; neither the revision nor the later split


def test_delay_is_empty_for_facts_already_in_the_oldest_file(history):
    a = build(history)["fines"].query("home_id == 'A'")
    assert pd.isna(a.days_to_public.iloc[0]) and a.days_to_public.iloc[1] == 181


def test_covid_reporting_fines_are_kept_apart(history):
    t = build(history)
    assert list(t["covid_fines"].home_id) == ["B"]  # a Monday, no problem published
    assert set(t["fines"].home_id) == {"A"}


def test_owner_names_match_across_punctuation_and_fake_owners_are_dropped(history):
    t = build(history)
    names = set(t["_owner_names"].name)
    assert names == {"ACME CARE LLC", "NEW OWNER INC", "AARDVARK INC"}  # no lender, no "not available"
    acme = t["_owner_names"].set_index("name").owner_id["ACME CARE LLC"]
    links = t["owner_links"]
    assert set(links[links.owner_id == acme].home_id) == {"A", "B"}


def test_a_fine_goes_to_the_owner_on_the_day_it_became_public(history):
    t = build(history)
    names = t["_owner_names"].set_index("owner_id").name
    got = [(names[r.owner_id], r.home_id, r.amount) for r in t["owner_fines"].itertuples()]
    assert ("ACME CARE LLC", "A", 5000.0) in got
    assert ("NEW OWNER INC", "A", 2000.0) in got and ("ACME CARE LLC", "A", 2000.0) not in got


def test_severity_is_the_first_one_published(history):
    p = build(history)["inspection_problems"].query("home_id == 'A'")
    assert list(p.severity) == [7, 10]


def test_no_row_changes_when_later_files_are_hidden(history):
    assert not any(check(history, DAYS[:-1] + ["2024-03-15"]).values())


def test_the_check_catches_a_leak(history):
    """A 'last seen' date and an owner number that depends on later files must both be reported."""

    def last_seen(path, until=None):
        t = build(path, until)
        t["homes"] = t["homes"].assign(last_seen=t["home_quarters"].public_date.max())
        return t

    def renumbered(path, until=None):
        t = build(path, until)
        order = t["_owner_names"].sort_values("name").owner_id.tolist()
        t["owners"] = t["owners"].assign(
            owner_id=t["owners"].owner_id.map({o: i for i, o in enumerate(order)})
        )
        return t

    assert "homes" in check(history, ["2024-03-15"], last_seen)["2024-03-15"]
    assert "owners" in check(history, ["2024-04-26"], renumbered)["2024-04-26"]
