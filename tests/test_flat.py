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
    assert before.owner_homes["B"] == 1 and before.owner_share_fined_1y["B"] == 1.0  # A, same owner, was fined
    assert after.owner_homes["B"] == 0 and pd.isna(after.owner_share_fined_1y["B"])  # A was sold


def test_clean_and_spotless(history):
    x = flat.features(flat.connect(build(history)), "2024-03-30").set_index("home_id")
    assert (x.clean["A"], x.clean["B"], x.spotless["A"], x.spotless["B"]) == (0, 1, 0, 1)


def test_auroc_counts_ties_as_half():
    y, p = pd.Series([1, 0, 1, 0]).to_numpy(), pd.Series([0.9, 0.1, 0.5, 0.5]).to_numpy()
    assert score.auroc(y, p) == pytest.approx(0.875)
