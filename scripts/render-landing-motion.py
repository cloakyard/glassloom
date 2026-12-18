#!/usr/bin/env python3
"""Render the landing page's interactive spacing study using the Orbit landscape."""

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "artwork/film"))
from glass_replay import lens_parameters
from horizon import H, W, Stage
from player import INK, icon

DEST = ROOT / "site/src/assets"
COLS, ROWS = 5, 7
WIDTH, HEIGHT = 768, 432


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
