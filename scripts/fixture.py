"""Locate the specimen in a captured window independently of its titlebar layout."""
import numpy as np


def center_y(bare, glass):
    h, w = bare.shape[:2]
    scale = w / 700
    start = round(h - 260 * scale)
    stop = round(h - 168 * scale)
    strip = np.s_[start:stop, round(300 * scale):round(400 * scale), :3]
    changed = np.abs(glass[strip].astype(float) - bare[strip].astype(float)).max(axis=2) > 6
    rows = np.flatnonzero(changed.mean(axis=1) > .35)
    if len(rows) < 65 * scale:
        raise ValueError("could not locate the 76 pt glass specimen")
    return start + (int(rows[0]) + int(rows[-1]) + 1) / 2


STRENGTHS = range(0, 101, 5)
ATLAS_COLUMNS = 7


def strength_crop(width, cy):
    """The 400 × 221 pt showcase view centered on the native capsule."""
    scale = width / 700
    return tuple(round(v) for v in (
        width / 2 - 200 * scale, cy - 110.5 * scale,
        width / 2 + 200 * scale, cy + 110.5 * scale,
    ))


def tile_position(index, width, height):
    return (index % ATLAS_COLUMNS * width, index // ATLAS_COLUMNS * height)
