"""Record the demo page as a silent, captioned animation for the README.

Drives the real page in Chrome, one still at a time, so the timing does not depend on the machine. The page's own
sentences are the captions. Needs `pip install -e ".[demo]"` and Google Chrome.
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

SIZE = {"width": 1000, "height": 684}
FRAME = 80  # milliseconds
# Home, step, seconds on screen: one ranking that was right, then one that was wrong. The overall result closes.
SCENES = [
    ("245493", 0, 5.0),
    ("245493", 1, 5.0),
    ("245493", 2, 6.0),
    ("245493", 3, 4.5),
    ("676360", 0, 4.0),
    ("676360", 1, 5.5),
    ("676360", 2, 5.0),
    ("676360", 3, 4.5),
    (None, 0, 8.5),
]
FREEZE = "document.getAnimations().forEach(a => a.pause())"
SEEK = "t => document.getAnimations().forEach(a => { a.currentTime = t })"
LONGEST = "Math.max(0, ...document.getAnimations().map(a => a.effect.getComputedTiming().endTime))"


def still(page) -> Image.Image:
    return Image.open(io.BytesIO(page.screenshot())).convert("RGB")


def frames(page) -> list[tuple[Image.Image, int]]:
    """Stills with their time on screen in milliseconds: every frame while something moves, one while nothing does."""
    out = []
    for home, step, seconds in SCENES:
        if home is None:
            page.evaluate("document.body.classList.add('result')")
        else:
            page.evaluate("([id, k]) => show(id, k, true)", [home, step])
        page.evaluate(FREEZE)
        moving = min(page.evaluate(LONGEST), seconds * 1000)
        for t in range(0, int(moving), FRAME):
            page.evaluate(SEEK, t)
            out.append((still(page), FRAME))
        page.evaluate("document.getAnimations().forEach(a => a.finish())")
        out.append(
            (still(page), max(FRAME, round(seconds * 1000 - len(range(0, int(moving), FRAME)) * FRAME)))
        )
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--page", type=Path, default=Path("docs/index.html"))
    parser.add_argument("--out", type=Path, default=Path("docs/demo.gif"))
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport=SIZE, color_scheme="light")
        page.goto(f"{args.page.resolve().as_uri()}?record")
        shots = frames(page)
        browser.close()
    # One palette for the whole film, taken from the stills that stay longest, so that colours do not flicker.
    key = [image for image, ms in shots if ms > 1000]
    sheet = Image.new("RGB", (SIZE["width"], SIZE["height"] * len(key)))
    for i, image in enumerate(key):
        sheet.paste(image, (0, i * SIZE["height"]))
    palette = sheet.quantize(128, method=Image.Quantize.MEDIANCUT)
    images = [image.quantize(palette=palette, dither=Image.Dither.NONE) for image, _ in shots]
    times = [ms for _, ms in shots]
    images[0].save(args.out, save_all=True, append_images=images[1:], duration=times, loop=0, optimize=False)
    print(
        f"{args.out}: {sum(times) / 1000:.0f} seconds, {len(images)} stills, {args.out.stat().st_size / 1e6:.1f} MB"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
