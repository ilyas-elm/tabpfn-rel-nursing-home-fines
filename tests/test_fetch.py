from __future__ import annotations

import pytest
from tcr_open_data.history import select_member

from sameowner.fetch import is_gap


@pytest.mark.parametrize(
    "name",
    [
        "NH_Penalties_Jun2023.csv",
        "g6vv-u9sr_2026-09-30_NH_Penalties_Sep2026_2.csv",
        "nursing-homes_2026-07-29/g6vv-u9sr_2026-07-01_NH_Penalties_Jul2026.csv",
    ],
)
def test_every_file_name_cms_has_used_is_found(name):
    assert select_member(["__MACOSX/._" + name, name, "NH_PenaltiesSummary_Jun2023.csv"], "penalties") == name


def test_a_missing_file_is_an_error_unless_cms_never_published_it():
    assert is_gap({"snapshot_date": "2026-10-08", "table": "penalties", "member": None})
    assert not is_gap({"snapshot_date": "2026-08-06", "table": "penalties", "member": None})
