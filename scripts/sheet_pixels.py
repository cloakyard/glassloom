"""Shared geometry and focus checks for settled sheet captures."""
import json

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_text())


def frame(path, name):
    with Image.open(path/(name+".png")) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def check(image, focus, dark, scale, stamp):
    h, w = image.shape[:2]
    assert w == 360*scale and h in (340*scale, 341*scale), stamp
    y = h//2 - 78*scale
    background = image[48*scale, 16*scale]
    if focus == 1:
        assert np.max(abs(image[100*scale:240*scale]-background)) < 4, stamp
        r, g, b = image[269*scale, w//2]
        assert b-r > 100 and b-g > 35, (stamp, "opener ring")
        return
    # Measure the cross-section through the center, away from rounded corners.
    def extent(line, offset):
        points = np.flatnonzero(abs(line-background).max(1) > 10) + offset
        return (points[0], points[-1]+1) if len(points) else None

    assert extent(image[h//2, 12*scale:-12*scale], 12*scale) == (36*scale, 324*scale), stamp
    assert extent(image[60*scale:260*scale, w//2], 60*scale) == (y, y+156*scale), stamp
    assert (image[h//2, 245*scale, 1] < 128) == dark, stamp
    for choice, x in ((2, 198), (3, 273)):
        r, g, b = image[y+108*scale:y+110*scale, (x-10)*scale:(x+10)*scale].mean((0, 1))
        assert (b-r > 60) == (choice == focus), (stamp, "focus ring", choice, r, g, b)
    return image[y:y+156*scale, 36*scale:324*scale]
