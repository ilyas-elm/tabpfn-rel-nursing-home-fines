"""The README and its companion pages must keep saying what the saved results say, and link to things that exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from sameowner import film, pictures

ROOT = Path(__file__).parents[1]
PAGES = [ROOT / "README.md", ROOT / "docs" / "appendix.md", ROOT / "docs" / "tutorial.md"]
TEST = pictures.read(ROOT / "results" / "test_predictions.csv.gz")


def anchors(page: Path) -> set[str]:
    titles = re.findall(
        r"^#+ (.+)$", re.sub(r"```.*?```", "", page.read_text(), flags=re.DOTALL), re.MULTILINE
    )
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_every_link_inside_the_project_works(page):
    for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
        if link.startswith("http"):
            continue
        path, _, anchor = link.partition("#")
        target = page.parent / path if path else page
        assert target.exists(), link
        assert not anchor or anchor in anchors(target), link


def test_the_result_picture_shows_the_saved_results():
    found = pictures.found(TEST)
    assert (ROOT / "docs" / "result.svg").read_text() == pictures.result(
        len(TEST), int(TEST.new_fine.sum()), found
    )
    readme = (ROOT / "README.md").read_text()
    stars, lightgbm, ours = (found[c] for c in pictures.RANKINGS)
    assert f"our ranking finds {ours} of the {int(TEST.new_fine.sum())}. The stars find {stars}." in readme
    assert f"it found {lightgbm} homes" in readme


def test_the_lines_of_the_first_picture_are_as_wide_as_the_score_lost():
    lost = pictures.score_lost(pictures.read(ROOT / "results" / "backtest_predictions.csv.gz"))
    picture = (ROOT / "docs" / "linked-tables.svg").read_text()
    for name in ["inspections", "ratings", "fines", "owners"]:
        assert f'stroke-width="{lost[name] * pictures.PIXELS:.1f}"' in picture
    assert lost["chains"] * pictures.PIXELS < 0.5 and picture.count("stroke-dasharray") == 1


def test_the_video_scenes_use_the_saved_results():
    page = film.build(ROOT / "docs" / "index.html", ROOT / "docs" / "linked-tables.svg", "the address")
    flagged_right = pictures.found(TEST)[pictures.FULL]
    fined = int(TEST.new_fine.sum())
    assert f"{len(TEST):,} US nursing homes" in page and f"{fined} of them" in page
    assert f"{fined - flagged_right} of the {fined} homes later fined were not flagged" in page
    assert page.count(film.squares(range(len(TEST)))) == 1  # one square per home
    assert (ROOT / "docs" / "video.mp4").stat().st_size > 1e6
