#!/usr/bin/env python3
"""Measure corner inheritance, contour membership, drawing order and clipping."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/paths"
STATES = ("standard", "offset", "reversed", "restored")


def read(path, scale, metal=False):
    with Image.open(path) as im:
        assert im.width == 560*scale and im.height in (360*scale, (360+int(metal))*scale), path
        rgb = im.convert("RGB")
        if "icc_profile" in im.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(im.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(rgb, profile, ImageCms.createProfile("sRGB"))
        image = np.array(rgb, dtype=np.int16)[:360*scale]
    # Preserve sharp edges on the reference grid. Keep narrow strokes and corners intact.
    return image if scale == 2 else image.repeat(2, axis=0).repeat(2, axis=1)


def labels(tile, theme):
    bg = 41 if theme == "dark" else 240
    colors = ([bg]*3, [38, 115, 255], [31, 204, 128], [255, 64, 64])
    return np.argmin([np.abs(tile-color).sum(axis=2) for color in colors], axis=0)


def panel_masks(image, theme, state):
    parts = {}
    inset = dict(standard=8, offset=18, reversed=24, restored=8)[state]
    for name, x in (("relative", 24), ("concentric", 200), ("nested", 376)):
        upper = labels(image[80:336, 2*x:2*(x+160)], theme)
        parts[name+"-outer"] = upper != 0
        parts[name] = upper >= 2
        rows, cols = np.nonzero(parts[name])
        assert (rows.min(), cols.min(), rows.max(), cols.max()) == (
            inset*2, inset*2, 255-inset*2, 319-inset*2), (name, state, "inset")
        if name == "nested":
            parts["nearest"] = upper == 3
            margin = inset+(14 if state == "offset" else 6)
            assert np.nonzero(parts["nearest"])[0].min() == 2*margin
        else:
            # When the inset consumes the radius both corners must square off.
            assert bool(upper[2*inset+1, 2*inset+1] == 2) == (state == "reversed")

    # The circular and continuous profiles have nearly identical areas.
    # A whole-panel overlap alone could pass if both used the same curve.
    difference = np.count_nonzero(parts["relative"] ^ parts["concentric"])
    assert difference == 0 if state == "reversed" else difference > 100, (state, difference)

    return parts


def masks(image, theme, state):
    parts = panel_masks(image, theme, state)
    for name, x, color in (("winding", 24, 1), ("even", 200, 2)):
        lower = labels(image[384:656, 2*x:2*(x+160)], theme)
        parts[name] = lower == color
        assert bool(parts[name][136, 160]) == (name == "winding" and state != "reversed")
    drawing = labels(image[384:656, 752:1072], theme)
    assert drawing[2*58, 2*88] == (1 if state == "reversed" else 2), (state, "layer order")
    for name, color in (("back", 1), ("front", 2), ("stroke", 3)):
        parts[name] = drawing == color
    rows, cols = np.nonzero(parts["back"] | parts["front"])
    assert rows.min() >= 44 and rows.max() < 224 and cols.min() >= 44 and cols.max() < 276
    assert parts["stroke"][:, :40].any() and parts["stroke"][:, 280:].any(), "clip escaped scope"
    return parts


def expected_hits():
    result = []
    for state in STATES:
        for name in ("winding", "even"):
            center = name == "winding" and state != "reversed"
            result.extend(name+("-inside" if hit else "-outside") for hit in (False, True, center, True))
    return result


def inspect(folder, scale, theme, metal=False):
    hits = (folder/"hits.txt").read_text().splitlines()
    assert hits == expected_hits(), (folder, hits)
    states = {}
    for state in STATES:
        image = read(folder/(state+".png"), scale, metal)
        assert abs(image[80:652, 20]-(41 if theme == "dark" else 240)).max() <= 3
        states[state] = masks(image, theme, state)
        if state == "standard":
            start = image
        if state == "restored":
            delta = int(abs(start-image)[64:680].max())
            assert delta <= (5 if folder.name == "swiftui" else 0), (folder, delta)
    return states, hits


def grid_limit(ref):
    # Any 1x mask selects whole 2×2 blocks on the reference grid. At fixed
    # selected area, including the fullest blocks maximizes intersection.
    blocks = ref.reshape(ref.shape[0]//2, 2, ref.shape[1]//2, 2).sum(axis=(1, 3))
    return max(float(blocks[blocks >= n].sum() /
                     (ref.sum()+(4-blocks[blocks >= n]).sum())) for n in range(1, 5))


def compare(native, trial, scale):
    assert native[1] == trial[1]
    states = {}
    for state in STATES:
        overlap = {}
        for key, ref in native[0][state].items():
            got = trial[0][state][key]
            ratio = np.count_nonzero(ref & got) / np.count_nonzero(ref | got)
            if key == "stroke":
                ceiling = grid_limit(ref) if scale == 1 else 1.
                assert ratio >= ceiling-(.006 if scale == 1 else .035), (state, key, ratio, ceiling)
                overlap["stroke_grid_limit"] = round(ceiling, 6)
            else:
                assert ratio >= (.987 if scale == 1 else .994), (state, key, ratio)
            overlap[key] = round(float(ratio), 6)
        states[state] = overlap

    def minimum(keys):
        return min(run[key] for run in states.values() for key in keys)
    score = dict(corners=minimum(["relative", "concentric", "nested", "nearest",
                 "relative-outer", "concentric-outer", "nested-outer"]),
                 paths=minimum(["winding", "even"]), layers=minimum(["front", "back"]),
                 stroke=minimum(["stroke"]), stroke_grid_limit=minimum(["stroke_grid_limit"]), probes=len(trial[1]))
    return dict(states=states, hits=trial[1], score=score)


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in STATES:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    native = inspect(folder/"swiftui", 2, theme)
    gpui = inspect(folder/"gpui", 2, theme, True)
    return dict(os=conditions["os"], **compare(native, gpui, 2))


def linux(root, theme, reference=REFERENCE):
    native = inspect(reference/theme/"swiftui", 2, theme)
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, **compare(native, run, scale))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--web", nargs=2, metavar=("THEME", "SCALE"))
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.web:
        theme, factor = args.web
        native = inspect(REFERENCE/theme/"swiftui", 2, theme)
        trial = inspect(args.root, int(factor), theme)
        print(json.dumps(compare(native, trial, int(factor))))
        raise SystemExit
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Vector overlap", label, row["score"])
