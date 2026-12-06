"""Shared registration and masks for button scroll and settling recordings."""
from pathlib import Path

import numpy as np
from PIL import Image

Y, X = np.mgrid[-39.5:40, -111.5:112]
CENTER = (abs(X) < 56) & (abs(Y) < 10)
SIDE = (abs(abs(X)-92) < 2.1) & (abs(Y) < 10)


def mae(diff):
    return round(float(np.mean(abs(diff))), 3)


def still(path):
    # Store the same window-local crop as the stream for offline checks.
    tile = path.with_suffix(".crop.png")
    if path.exists():
        with Image.open(path) as im:
            assert im.width == 720 and im.height in (680, 682)
            im.convert("RGB").crop((428, 424, 652, 504)).save(tile)
    with Image.open(tile) as im:
        assert im.size == (224, 80)
        return np.array(im, dtype=np.int16)


def masks(path, theme):
    enabled, disabled = [still(path/(s+".png")) for s in ("enabled", "disabled")]
    blank = (enabled == disabled).all(-1)
    color = np.median(disabled[CENTER & blank], axis=0)
    depth = ((disabled-color)*(1 if theme == "dark" else -1)).mean(-1)
    # Strongest change between the two states can select half-covered glyph
    # edges when enabled text clips to black. Use the flat disabled face instead.
    ink = CENTER & (depth >= .96*depth[CENTER].max())
    assert 200 < ink.sum() < 750 and np.min(abs(enabled-disabled)[ink].mean(-1)) > 20, path
    offset = float(depth[ink].mean())
    assert abs(offset-(51 if theme == "dark" else 76.5)) < 10, (path, offset)
    return ink, blank, round(offset, 2)


def signature(images):
    # Outside the entire capsule, even at its widest point. Normalize
    # brightness independently to allow for the Mac display color profile.
    rows = images[:, [1, 3, 5, 7, 73, 75, 77, 79]].reshape(len(images), -1, 3)
    edges = images[:, ::3, [1, 3, 5, 7, 215, 217, 219, 221]].reshape(len(images), -1, 3)
    values = np.concatenate((rows, edges), axis=1).mean(-1)
    values -= values.mean(axis=1, keepdims=True)
    norm = np.linalg.norm(values, axis=1, keepdims=True)
    assert np.all(norm > 1)
    return values/norm


def reference(photo):
    x, y = (294, 242) if photo in ("coffee", "rocket") else (214, 212)
    with Image.open(Path(__file__).resolve().parents[1]/"reference/groups"/(photo+".png")) as im:
        src = np.asarray(im.convert("RGB").resize((2*im.width, 2*im.height), Image.Resampling.BILINEAR))
    count = 385 if photo == "stripes" else 49
    return signature(np.stack([src[2*y:2*y+80, 2*(x+i):2*(x+i)+224] for i in range(count)]))


def positions_for(images, expected, path):
    scores = signature(images) @ expected.T
    best = np.sort(scores, axis=1)[:, -2:]
    assert best[:, 1].min() > .99 and np.diff(best).min() > .004, (path, "ambiguous photo")
    return scores.argmax(1), float(best[:, 1].min())
