"""Record the demo page: a silent animation for the README, and a captioned video that also shows the tables and the task.

Drives the real pages in Chrome, one still at a time, so the timing does not depend on the machine. The pages' own
sentences are the captions. Needs `pip install -e ".[demo]"` and Google Chrome.
"""

from __future__ import annotations

import argparse
import io
import subprocess
from collections.abc import Iterator
from pathlib import Path

import imageio_ffmpeg
from PIL import Image
from playwright.sync_api import Page, sync_playwright

from . import film

LINK = "github.com/ilyas-elm/tabpfn-rel-nursing-home-fines"
RIGHT, WRONG = "245493", "676360"  # a ranking that was right, then one that was wrong
# (home, step, seconds) is a step of the demo; (name, seconds) is another scene, "result" being the demo's own.
ANIMATION = [
    *[(RIGHT, step, seconds) for step, seconds in enumerate([5.0, 5.0, 6.0, 4.5])],
    *[(WRONG, step, seconds) for step, seconds in enumerate([4.0, 5.5, 5.0, 4.5])],
    ("result", 8.5),
]
VIDEO = [
    ("question", 9.5),
    ("tables", 10.0),
    ("task", 7.0),
    *[(RIGHT, step, seconds) for step, seconds in enumerate([3.5, 4.0, 5.0, 4.0])],
    *[(WRONG, step, seconds) for step, seconds in enumerate([3.0, 3.5, 3.5, 3.5])],
    ("result", 8.0),
    ("helped", 7.0),
    ("end", 8.0),
]
HEADINGS = {RIGHT: "First example", WRONG: "Second example", "result": "The result"}  # in the video only
# Jumps to a moment, and says whether anything moves around it: if not, the last still can stay on screen.
SEEK = """([t, frame]) => {
  let moves = false;
  for (const a of document.getAnimations()) {
    const { delay, endTime } = a.effect.getComputedTiming();
    moves ||= t >= delay - frame && t <= endTime + frame;
    a.currentTime = t;
  }
  return moves;
}"""
LONGEST = "Math.max(0, ...document.getAnimations().map(a => a.effect.getComputedTiming().endTime))"


def still(page: Page) -> Image.Image:
    return Image.open(io.BytesIO(page.screenshot())).convert("RGB")


def frames(demo: Page, extra: Page | None, scenes: list, frame: int) -> Iterator[tuple[Image.Image, int]]:
    """Stills with their time on screen in milliseconds, in steps of `frame`."""
    for *scene, seconds in scenes:
        page = demo
        if len(scene) == 2:
            page.evaluate(
                "([id, k]) => { document.body.classList.remove('result'); show(id, k, true) }", scene
            )
        elif scene == ["result"]:
            page.evaluate("document.body.classList.add('result')")
        else:
            page = extra
            page.evaluate("name => { document.body.dataset.scene = name }", scene[0])
        if extra and page is demo:
            page.evaluate("text => { document.querySelector('h1').textContent = text }", HEADINGS[scene[0]])
        page.evaluate("document.getAnimations().forEach(a => a.pause())")
        length = round(seconds * 1000 / frame)
        moving = min(length, -(-page.evaluate(LONGEST) // frame))
        image, shown = None, 0
        for i in range(int(moving)):
            if page.evaluate(SEEK, [i * frame, frame]) or image is None:
                if image is not None:
                    yield image, shown * frame
                image, shown = still(page), 0
            shown += 1
        if image is not None:
            yield image, shown * frame
        page.evaluate("document.getAnimations().forEach(a => a.finish())")
        if length > moving:
            yield still(page), int(length - moving) * frame


def animation(demo: Page, out: Path) -> float:
    shots = list(frames(demo, None, ANIMATION, 80))
    # One palette for the whole film, taken from the stills that stay longest, so that colours do not flicker.
    key = [image for image, ms in shots if ms > 1000]
    width, height = key[0].size
    sheet = Image.new("RGB", (width, height * len(key)))
    for i, image in enumerate(key):
        sheet.paste(image, (0, i * height))
    palette = sheet.quantize(128, method=Image.Quantize.MEDIANCUT)
    images = [image.quantize(palette=palette, dither=Image.Dither.NONE) for image, _ in shots]
    times = [ms for _, ms in shots]
    images[0].save(out, save_all=True, append_images=images[1:], duration=times, loop=0, optimize=False)
    return sum(times) / 1000


def video(demo: Page, extra: Page, out: Path, fps: int = 25) -> float:
    """H.264 in an MP4, which every browser plays."""
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
    ]
    command += [
        "-s",
        "1920x1080",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
    ]
    command += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    encoder, total = subprocess.Popen(command, stdin=subprocess.PIPE), 0
    for image, ms in frames(demo, extra, VIDEO, 1000 // fps):
        raw = (
            image if image.size == (1920, 1080) else image.resize((1920, 1080), Image.Resampling.LANCZOS)
        ).tobytes()
        for _ in range(ms * fps // 1000):
            encoder.stdin.write(raw)
        total += ms
    encoder.stdin.close()
    if encoder.wait():
        raise RuntimeError("The video could not be encoded")
    return total / 1000


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("what", nargs="*", choices=["animation", "video"], default=["animation", "video"])
    parser.add_argument("--docs", type=Path, default=Path("docs"))
    args = parser.parse_args()
    demo_page = args.docs / "index.html"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        if "animation" in args.what:
            page = browser.new_page(viewport={"width": 1000, "height": 684}, color_scheme="light")
            page.goto(f"{demo_page.resolve().as_uri()}?record")
            seconds, out = animation(page, args.docs / "demo.gif"), args.docs / "demo.gif"
            print(f"{out}: {seconds:.0f} seconds, {out.stat().st_size / 1e6:.1f} MB")
        if "video" in args.what:
            screen = {"viewport": {"width": 1216, "height": 684}, "device_scale_factor": 1920 / 1216}
            page, extra = (browser.new_page(**screen, color_scheme="light") for _ in range(2))
            page.goto(f"{demo_page.resolve().as_uri()}?record")
            page.add_style_tag(content=film.DEMO_STYLE)
            extra.set_content(film.build(demo_page, args.docs / "linked-tables.svg", LINK))
            out = args.docs / "video.mp4"
            print(f"{out}: {video(page, extra, out):.0f} seconds, {out.stat().st_size / 1e6:.1f} MB")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
