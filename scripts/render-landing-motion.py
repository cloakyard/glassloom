#!/usr/bin/env python3
"""Render the landing page's interactive spacing study using the Orbit landscape."""

from functools import lru_cache
from math import cos, pi, sin
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "artwork/film"))
from glass_replay import lens_parameters
from horizon import H, W, Stage


DEST = ROOT / "site/src/assets"
COLS, ROWS = 5, 7
WIDTH, HEIGHT = 768, 432


INK = "#081f27"


def put(im, pic, x, y):
    im.alpha_composite(pic, (round(x - pic.width / 2), round(y - pic.height / 2)))


@lru_cache(96)
def glyph(name, size, fill):
    u = 4
    side = size * u
    icon = Image.new("RGBA", (side, side))
    d = ImageDraw.Draw(icon)
    k = side / 100

    def coords(points):
        return [round(v * k) for v in points]

    if name == "moon":
        d.ellipse(coords([7, 7, 94, 94]), fill)
        d.ellipse(coords([36, -10, 104, 65]), (0, 0, 0, 0))
    elif name == "sun":
        d.ellipse(coords([26, 26, 74, 74]), fill)
        for angle in range(8):
            a = angle * pi / 4
            d.line(coords([50 + r * f(a) for r in (33, 47) for f in (cos, sin)]), fill, max(1, round(6 * k)))
    else:
        raise ValueError(name)
    small = icon.resize((size, size), Image.Resampling.LANCZOS)
    with_shadow = Image.new("RGBA", (size + 24, size + 24))
    mask = Image.new("L", with_shadow.size)
    mask.paste(small.getchannel("A"), (12, 15))
    with_shadow.paste((9, 3, 31, 86), (0, 0, *mask.size), mask.filter(ImageFilter.GaussianBlur(4)))
    with_shadow.alpha_composite(small, (12, 12))
    return with_shadow


def icon(im, x, y, name, size, color):
    put(im, glyph(name, round(size), color), x, y)


def render():
    stage = Stage()
    # Reuse one sunset so moving the slider changes only the gap between lenses.
    sky = stage.render(15, 0, focus=(0.577, 0.459), zoom=1.25)
    atlas = Image.new("RGB", (COLS * WIDTH, ROWS * HEIGHT))
    for i in range(COLS * ROWS):
        gap = 2 + i
        scale = 8
        group = lens_parameters(W, H / 2, 0.05, dark=False, scale=scale,
                                group=(2, gap, 32), group_shadow=0.7)
        frame = stage.render(15, 0, [group], source=sky)
        distance = scale * (44 + gap) / 2
        icon(frame, W / 2 - distance, H / 2, "sun", 124, INK)
        icon(frame, W / 2 + distance, H / 2, "moon", 115, INK)
        tile = frame.crop((320, 180, 1600, 900)).resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
        atlas.paste(tile, (i % COLS * WIDTH, i // COLS * HEIGHT))
        if gap == 10:
            tile.save(DEST / "glass-bridge.webp", quality=93)
    atlas.save(DEST / "glass-spacing.webp", quality=90, method=5)


if __name__ == "__main__":
    render()
