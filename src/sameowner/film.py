"""The scenes of the video that the demo page does not have: the question, the tables, the task, what helped, the limits.

Everything is filled in from the built demo page and the picture of the linked tables, so the figures cannot drift.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

COLUMNS, STEP, SIDE = 146, 8, 5.6  # the field of squares, one per home
SEED = 4

# The demo page in the video: larger houses and labels, and its title replaced by a small heading.
DEMO_STYLE = """
.record main { padding: 12px 32px; }
.record h1 { font-size: 20px; font-weight: 600; letter-spacing: 0; color: var(--accent); margin-bottom: 8px; }
.record .stage { min-height: 624px; padding: 12px 24px; }
.record .steps { margin-bottom: 8px; }
.record .steps button { font-size: 18px; }
.record .say { font-size: 25px; line-height: 1.32; min-height: 2.7em; }
.record .street, .record .owner, .record .ranks { zoom: 1.2; }
.record .street { min-height: 0; }
.record .lot .tag { height: 77px; }
.record.result .all h2 { font-size: 36px; }
.record.result .all p { font-size: 24px; }
.record.result .bar { font-size: 24px; grid-template-columns: 400px 1fr; }
.record.result .bar .full span { font-size: 24px; }
"""


def squares(cells: np.ndarray) -> str:
    return "".join(f"M{c % COLUMNS * STEP} {c // COLUMNS * STEP}h{SIDE}v{SIDE}h-{SIDE}z" for c in cells)


def build(demo: Path, tables_picture: Path, link: str) -> str:
    """The page with the extra scenes. `demo` is the built demo page."""
    total = json.loads(re.search(r"const DATA = (\{.*?\});\n", demo.read_text()).group(1))["totals"]
    fined = np.random.default_rng(SEED).choice(total["homes"], total["fined"], replace=False)
    picture = re.sub(r'viewBox="[^"]*"', 'viewBox="12 88 776 360"', tables_picture.read_text())
    values = {
        "HOMES": f"{total['homes']:,}",
        "FINED": str(total["fined"]),
        "FLAGGED": str(total["flagged"]),
        "FALSE_ALARMS": str(total["flagged"] - total["flagged_fined"]),
        "MISSED": str(total["fined"] - total["flagged_fined"]),
        "ALL_SQUARES": squares(np.arange(total["homes"])),
        "FINED_SQUARES": squares(np.sort(fined)),
        "FIELD": f"0 0 {COLUMNS * STEP} {-(-total['homes'] // COLUMNS) * STEP}",
        "TABLES": picture,
        "LINK": link,
    }
    html = (Path(__file__).parent / "film.html").read_text()
    for name, value in values.items():
        html = html.replace("{{" + name + "}}", value)
    if "{{" in html:
        raise ValueError("A placeholder of film.html was not filled")
    return html
