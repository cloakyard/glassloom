#!/usr/bin/env python3
"""Check paired panel and menu crops from the Textures workbench on X11."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HELPERS = runpy.run_path(str(Path(__file__).with_name("verify-menu-textures.py")))
mae, rgb, require, source = (HELPERS[k] for k in ("mae", "rgb", "require", "source"))
SCENES = HELPERS["SCENES"][:-1]
CONTROLS = ("frost", "refraction", "shadow", "edited", "compare")
NAMES = ([f"{bg}-{state}" for bg in SCENES for state in HELPERS["STATES"]]
         + ["return"] + [f"{key}-{state}" for key in CONTROLS for state in ("closed", "open")]
         + ["coffee-muted-closed", "coffee-muted-open", "coffee-reset"])


def collect(folder, theme, scale, path):
    crops = []
    for name in NAMES:
        image = rgb(folder/f"{theme}-{name}.png")
        require(image.shape == (658*scale, 930*scale, 3), f"{name} workbench size")
        # Centering a fractional vertical gap rounds differently at 2×.
        top = 289 if scale == 1 else 579
        crops.append(image[top:top+240*scale, 24*scale:524*scale])
    Image.fromarray(np.vstack(crops).astype("uint8")).save(path, lossless=True)


def grade(path, theme, scale):
    atlas = rgb(path)
    require(atlas.shape == (len(NAMES)*240*scale, 500*scale, 3), f"{path} atlas size")
    frames = dict(zip(NAMES, np.vsplit(atlas, len(NAMES)), strict=True))

    def region(name, x0, y0, x1, y1):
        return frames[name][y0*scale:y1*scale, x0*scale:x1*scale]

    def delta(a, b):
        return {key: mae(region(a, left, 62, right, 227), region(b, left, 62, right, 227))
                for key, left, right in (("sample", 41, 198), ("menu", 301, 465),
                                         ("shadow", 466, 485))}

    def same(a, b):
        require(np.array_equal(frames[a], frames[b]), f"{path} {a} differs from {b}")

    scenes = {}
    for scene in SCENES:
        closed, opened = scene+"-closed", scene+"-open"
        same(closed, scene+"-dismiss")
        background = region(closed, 260, 60, 500, 240)
        anchor = mae(background, source(scene, theme, scale))
        require(anchor < 1, f"{path} wrong {scene} source")
        opening = delta(opened, closed)
        require(opening["sample"] == 0 and opening["menu"] > 8, f"{path} {scene} opening")
        # Compare a clear strip of the panel in each rendering. Linux uses
        # a wider menu to fit the system font than the 157 pt bare sample.
        face = mae(region(opened, 157, 75, 170, 186), region(opened, 417, 75, 430, 186))
        require(face < 4, f"{path} {scene} material mismatch")
        scenes[scene] = dict(source=anchor, face=face, opening=opening["menu"])
    same("return", "stripes-closed")
    same("compare-closed", "stripes-closed")
    same("compare-open", "stripes-open")
    same("coffee-reset", "coffee-open")
    effects = {}
    for key, threshold in (("frost", 10), ("refraction", 0.5), ("coffee-muted", 20),
                           ("shadow", 5), ("edited", 10)):
        baseline = "coffee" if key == "coffee-muted" else "stripes"
        movement = delta(key+"-open", baseline+"-open")
        require(min(movement["sample"], movement["menu"]) > threshold, f"{path} {key} inactive")
        if key in ("shadow", "edited"):
            require(movement["shadow"] > 3, f"{path} shadow unchanged")
        else:
            require(movement["shadow"] == 0, f"{path} {key} changed shadow")
        require(delta(key+"-closed", baseline+"-closed")["menu"] == 0,
                f"{path} {key} changed closed backdrop")
        require(delta(key+"-closed", key+"-open")["sample"] == 0, f"{path} {key} sample moved")
        effects[key] = movement
    return dict(scenes=scenes, effects=effects)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-recorded", action="store_true")
    mode.add_argument("--capture", type=Path, help="directories 1 and 2 with the X11 frames")
    args = parser.parse_args()
    results = {}
    for scale in (1, 2):
        for theme in ("light", "dark"):
            key = f"{theme}-{scale}"
            path = args.root/f"{key}.webp"
            if args.capture:
                collect(args.capture/str(scale), theme, scale, path)
            results[key] = grade(path, theme, scale)
            print(key, len(NAMES), "paired views passed")
    record = args.root/"results.json"
    if args.capture:
        record.write_text(json.dumps(results, indent=2)+"\n")
    else:
        require(json.loads(record.read_text()) == results, f"{record} changed")
