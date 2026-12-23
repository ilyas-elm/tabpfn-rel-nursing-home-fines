from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd

from sameowner import demo

ROOT = Path(__file__).parents[1]
PAGE = (ROOT / "docs" / "index.html").read_text()
DATA = json.loads(re.search(r"const DATA = (\{.*?\});\n", PAGE).group(1))


def test_the_page_shows_the_saved_results():
    test = pd.read_csv(
        ROOT / "results" / "test_predictions.csv.gz",
        dtype={"home_id": str},
        keep_default_na=False,
        na_values=[""],
    )
    assert DATA["totals"] == demo.totals(test)
    fined = test.set_index("home_id").new_fine
    for home in DATA["examples"]:
        assert bool(home["later"]) == bool(fined[home["id"]])


def test_every_outcome_is_shown_equally():
    outcomes = Counter((home["flags"]["with"], bool(home["later"])) for home in DATA["examples"])
    assert set(outcomes.values()) == {demo.EACH} and len(outcomes) == 4


def test_the_page_is_built_from_the_template_and_loads_nothing_else():
    template = (ROOT / "src" / "sameowner" / "demo.html").read_text()
    before, after = template.split("/*DATA*/null")
    assert PAGE.startswith(before) and PAGE.endswith(after)
    assert not re.search(r"<(script|img|link|iframe)[^>]+(src|href)=|@import|url\(|fetch\(", PAGE)
