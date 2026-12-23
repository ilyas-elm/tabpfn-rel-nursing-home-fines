"""Draw the two pictures of the README from the tables and the saved predictions.

docs/linked-tables.svg  what is linked to each home; a line is as wide as the score lost without that table
docs/result.svg         homes later fined that each ranking found on the final date
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

from . import score

FULL = "tabpfn_all_tables_latest"
REMOVED = {
    "inspections": "tabpfn_no_inspections_latest",
    "ratings": "tabpfn_no_quarterly_ratings_latest",
    "fines": "tabpfn_no_own_fines_latest",
    "owners": "tabpfn_no_owners_latest",
    "chains": "tabpfn_no_chains_latest",
}
RANKINGS = {
    "stars": "Official stars",
    "lightgbm_all_latest": "LightGBM, hand-made table",
    FULL: "TabPFN-Rel, linked tables",
}
INK, SOFT, LINE, PANEL, CARD = "#14273a", "#4b6074", "#c3d0db", "#f8fafc", "#e6edf3"
WALL, ROOF, LIGHT, DOOR, ACCENT, ZONE = "#54779a", "#34526f", "#ffe3a1", "#3e5f7f", "#1f5f99", "#cfdce8"
FINED, FINED_ROOF = "#c22f2f", "#861b1b"
PIXELS = 1000  # width of a line, in pixels, per point of score


def read(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"home_id": str, "owner_group": str}, keep_default_na=False, na_values=[""])
    return df[df.quiet == 1]


def score_lost(earlier: pd.DataFrame) -> dict[str, float]:
    levels, _ = score.compare(earlier, [FULL, *REMOVED.values()], [], draws=1)
    levels = levels.set_index("model").score
    return {name: levels[FULL] - levels[column] for name, column in REMOVED.items()}


def found(test: pd.DataFrame) -> dict[str, int]:
    levels, _ = score.compare(test, list(RANKINGS), [], draws=1)
    return levels.set_index("model").in_state.round().astype(int).to_dict()


def rows(tables: Path) -> dict[str, int]:
    names = {
        "inspections": "inspection_problems",
        "ratings": "home_quarters",
        "fines": "fines",
        "owners": "owners",
        "chains": "chains",
    }
    count = "SELECT count(*) FROM read_parquet('{}')"
    return {
        k: duckdb.sql(count.format((tables / f"{v}.parquet").as_posix().replace("'", "''"))).fetchall()[0][0]
        for k, v in names.items()
    }


def svg(width: int, height: int, title: str, parts: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{title}" '
        f"font-family=\"'Avenir Next', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif\" fill=\"{INK}\">\n"
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="10" fill="{PANEL}" stroke="{LINE}"/>\n'
        + "\n".join(parts)
        + "\n</svg>\n"
    )


def text(x: float, y: float, words: str, size: int = 17, **style) -> str:
    extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in style.items())
    return f'<text x="{x}" y="{y}" font-size="{size}"{extra}>{words}</text>'


def building(x: float, ground: float, scale: float, floors: int = 2, fined: bool = False) -> str:
    """The demo's building, 64 units wide, standing on `ground`."""
    top = 80 - (8 + 18 * floors + 6)
    wall, roof = (FINED, FINED_ROOF) if fined else (WALL, ROOF)
    out = f'<g transform="translate({x} {ground - 80 * scale}) scale({scale})">'
    out += f'<path fill="{roof}" d="M4 {top}L32 {top - 10}L60 {top}z"/><rect fill="{wall}" x="8" y="{top}" width="48" height="{80 - top}"/>'
    for floor in range(floors):
        for column in range(4):
            if floor < floors - 1 or column in (0, 3):
                out += f'<rect fill="{LIGHT}" x="{13 + column * 10.6:.1f}" y="{top + 5 + floor * 18}" width="6.4" height="8"/>'
    return out + f'<rect fill="{DOOR}" x="27" y="66" width="10" height="14"/></g>'


def thousands(n: int) -> str:
    return f"{round(n, -3):,}" if n >= 1000 else f"{round(n, -2):,}"


def linked_tables(count: dict[str, int], lost: dict[str, float]) -> str:
    def card(x: float, y: float, height: float, title: str, detail: str) -> list[str]:
        out = [f'<rect x="{x}" y="{y}" width="236" height="{height}" rx="8" fill="{CARD}"/>']
        return [
            *out,
            text(x + 16, y + 30, title, 19, font_weight=700),
            text(x + 16, y + 54, detail, 16, fill=SOFT),
        ]

    def link(name: str, start: tuple, end: tuple) -> str:
        (x1, y1), (x2, y2), half = start, end, (start[0] + end[0]) / 2
        width = lost[name] * PIXELS
        look = f'stroke-width="{width:.1f}"' if width >= 0.5 else 'stroke-width="2" stroke-dasharray="2 7"'
        return f'<path class="link" fill="none" stroke="{ACCENT}" {look} d="M{x1} {y1}C{half} {y1} {half} {y2} {x2} {y2}"/>'

    def street(x: float, ground: float, fined: list[bool]) -> list[str]:
        out = [building(x + 48 * i, ground, 0.72, 1 + i % 2, f) for i, f in enumerate(fined)]
        return [*out, f'<rect x="{x}" y="{ground}" width="{48 * len(fined)}" height="4" fill="{INK}"/>']

    def group(name: str, link_path: str, *shapes: str) -> str:
        """One linked table: its line and its card, named so that the video can reveal them one by one."""
        return f'<g class="part" id="{name}">' + "".join([link_path, *shapes]) + "</g>"

    note = {"class": "note", "fill": SOFT}
    parts = [
        text(24, 40, "What is linked to each home", 22, **{"class": "note", "font_weight": 700}),
        text(24, 66, "The thicker the line, the more that record helped the ranking.", 17, **note),
        group(
            "inspections",
            link("inspections", (260, 142), (362, 262)),
            *card(24, 106, 72, "Its inspections", f"{thousands(count['inspections'])} problems found"),
        ),
        group(
            "ratings",
            link("ratings", (260, 252), (362, 286)),
            *card(
                24, 216, 72, "Its ratings and staffing", f"{thousands(count['ratings'])} quarterly records"
            ),
        ),
        group(
            "fines",
            link("fines", (260, 362), (362, 304)),
            *card(24, 326, 72, "Its own fines", f"{thousands(count['fines'])} penalties"),
        ),
        group(
            "owners",
            link("owners", (540, 180), (438, 270)),
            *card(540, 98, 160, "Its owners", f"about {thousands(count['owners'])} owners"),
            *street(556, 222, [True, False, True, False]),
            text(556, 246, "their other homes, their fines", 15, fill=SOFT),
        ),
        group(
            "chains",
            link("chains", (540, 352), (438, 300)),
            *card(540, 278, 160, "Its chain", f"about {thousands(count['chains'])} chains"),
            *street(556, 402, [False, True, False, False]),
            text(556, 426, "their other homes, their fines", 15, fill=SOFT),
        ),
        building(340, 316, 1.9, 2),
        f'<rect x="330" y="316" width="140" height="6" fill="{INK}"/>',
        text(400, 348, "One home", 19, font_weight=700, text_anchor="middle"),
        text(
            24,
            466,
            "Line width: score lost when the record is taken away, on five earlier dates.",
            15,
            **note,
        ),
        text(
            24,
            487,
            "Dotted: no loss. These homes have no recent fine, so their own fines say little.",
            15,
            **note,
        ),
    ]
    return svg(800, 508, "Records linked to each nursing home, and how much each one helped", parts)


def result(homes: int, fined: int, caught: dict[str, int]) -> str:
    bars = {"Picked at random": round(fined / 10)} | {name: caught[c] for c, name in RANKINGS.items()}
    left, full = 270, 440
    parts = [
        text(24, 40, f"{fined} quiet homes had a new fine. Who found them?", 22, font_weight=700),
        text(
            24,
            66,
            f"Each ranking flags one home in ten, out of {homes:,}. All of them miss most fined homes.",
            17,
            fill=SOFT,
        ),
    ]
    for i, (name, n) in enumerate(bars.items()):
        y, best = 92 + 44 * i, name == RANKINGS[FULL]
        width = full * n / 100
        parts += [
            text(24, y + 20, name, 17, font_weight=700 if best else 400),
            f'<path fill="{ACCENT if best else WALL if i else LINE}" d="M{left} {y}h{width - 4:.1f}q4 0 4 4v20q0 4 -4 4h-{width - 4:.1f}z"/>',
            text(round(left + width + 10, 1), y + 21, str(n), 19, font_weight=700),
        ]
    return svg(800, 284, f"Homes later fined found by each ranking, out of {fined}", parts)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tables", type=Path, default=Path("data/tables"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("docs"))
    args = parser.parse_args()
    lost = score_lost(read(args.results / "backtest_predictions.csv.gz"))
    test = read(args.results / "test_predictions.csv.gz")
    (args.out / "linked-tables.svg").write_text(linked_tables(rows(args.tables), lost))
    (args.out / "result.svg").write_text(result(len(test), int(test.new_fine.sum()), found(test)))
    print("score lost without:", {k: round(v, 4) for k, v in lost.items()}, "found:", found(test))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
