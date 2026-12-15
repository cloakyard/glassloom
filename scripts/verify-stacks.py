#!/usr/bin/env python3
"""Measure SwiftUI, GPUI and browser layout masks in logical points."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/stacks"
STATES = ("wide", "compact", "restored")
# Regions isolate each stack. None is a target child frame.
REGIONS = {
    "spacers": (8, 30, 360, 72), "aligned": (8, 72, 360, 128),
    "separated": (8, 128, 360, 190), "column": (370, 30, 510, 190),
    "layers": (180, 220, 340, 320),
}


def read(path, scale, metal=False):
    with Image.open(path) as im:
        assert im.width == 520*scale and im.height in (352*scale, (352+int(metal))*scale), path
        return np.asarray(im.convert("RGB"), dtype=np.int16)[:352*scale]


def geometry(image, scale, theme):
    background = 41 if theme == "dark" else 240
    assert np.max(abs(image[40*scale, 10*scale]-background)) <= 2
    boxes = {}
    for name, (x, y, right, bottom) in REGIONS.items():
        r, g, b = image[y*scale:bottom*scale, x*scale:right*scale].transpose(2, 0, 1)
        masks = {"coral": (r > 200) & (g < 110) & (b < 110),
                 "mint": (g > 170) & (r < 130) & (b < 160),
                 "blue": (b > 215) & (r < 90) & (g < 150)}
        for color, mask in masks.items():
            if color == "mint" and name == "separated":
                assert not mask.any()
                continue
            yy, xx = np.nonzero(mask)
            assert len(xx), (name, color)
            box = [x+xx.min()/scale, y+yy.min()/scale, x+(xx.max()+1)/scale, y+(yy.max()+1)/scale]
            boxes[name+"-"+color] = dict(bounds=list(map(float, box)), area=len(xx)/(scale*scale))
    assert boxes["layers-coral"]["area"] == (80-44)*32
    assert boxes["layers-blue"]["area"] == 44*72-20*20
    assert boxes["layers-mint"]["area"] == 20*20
    row = sorted(boxes["spacers-"+color]["bounds"] for color in ("coral", "mint", "blue"))
    gaps = [row[i+1][0]-row[i][2]-16 for i in range(2)]  # two 8 pt gaps flank each spacer
    rules = {}
    for name, x, y, vertical in (("row", 184, 158, True), ("column", 420, 153, False),
                                 ("glass", 90, 270, False)):
        axis = image[y*scale] if vertical else image[:, x*scale]
        center = x if vertical else y
        profile = axis[(center-5)*scale:(center+5)*scale]
        contrast = (profile-profile[0]).mean(axis=1) * (1 if theme == "dark" else -1)
        ids = np.flatnonzero(contrast > 6)
        assert len(ids) == scale and ids[-1]-ids[0]+1 == scale, (name, contrast)
        rules[name] = dict(center_pt=float(center-5+(ids[0]+ids[-1]+1)/(2*scale)),
                           thickness_pt=len(ids)/scale, contrast=round(float(contrast[ids].mean()), 2))
    # A separator painted directly on the backdrop cannot pass for a glass layer.
    assert abs(image[260*scale, 90*scale]-image[204*scale, 90*scale]).max() >= 12
    return dict(tiles=boxes, spacers_pt=gaps, dividers=rules)


def inspect(folder, scale, theme, metal=False, hits=None):
    if hits is None:
        hits = (folder/"hits.txt").read_text().splitlines()
    assert hits == ["mint", "blue", "coral", "mint"], (folder, hits)
    states = {}
    for name in STATES:
        image = read(folder/(name+".png"), scale, metal)
        states[name] = geometry(image, scale, theme)
        if name == "wide":
            wide = image
        if name == "restored":
            # Ignore window chrome. GPUI must restore the measured area exactly.
            maximum = int(abs(wide-image)[30*scale:332*scale].max())
            assert maximum <= (3 if folder.name == "swiftui" else 0), (folder, maximum)
    assert states["wide"]["tiles"] == states["restored"]["tiles"]
    assert states["wide"]["spacers_pt"] == [92, 92]
    assert states["compact"]["spacers_pt"] == [24, 12]
    assert states["compact"]["tiles"]["spacers-blue"]["bounds"][0] == 24
    return dict(states=states, hits=hits, restoration_max_rgb=maximum)


def compare(native, trial, scale, *, css_snap=False):
    edge = rule = contrast = 0
    for state in STATES:
        ref, got = [record["states"][state] for record in (native, trial)]
        for name, tile in ref["tiles"].items():
            other = got["tiles"][name]
            assert tile["area"] == other["area"], (state, name, tile, other)
            edge = max(edge, max(abs(a-b) for a, b in zip(tile["bounds"], other["bounds"])))
        for name, line in ref["dividers"].items():
            other = got["dividers"][name]
            rule = max(rule, abs(line["center_pt"]-other["center_pt"]))
            contrast = max(contrast, abs(line["contrast"]-other["contrast"]))
    # Chromium can snap painted edges to CSS pixels even at 2×. The Web
    # replay checks the fractional DOM coordinates separately before capture.
    assert max(edge, rule) <= (0.5 if scale == 1 or css_snap else 0), (edge, rule)
    assert contrast <= 4, contrast
    return dict(max_edge_error_pt=edge, max_divider_error_pt=rule,
                max_contrast_error=round(contrast, 2), restored=trial["restoration_max_rgb"] == 0)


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
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui, 2))


def linux(root, theme, reference=REFERENCE):
    native = mac(reference, theme)["swiftui"]
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, score=compare(native, run, scale), **run)
    return report


def windows(folder, theme):
    reference = REFERENCE/theme/"swiftui"
    native = inspect(reference, 2, theme)
    rows = json.loads((folder/"observations.json").read_text())["states"]
    assert [r["state"] for r in rows] == list(STATES) and len({r["window"] for r in rows}) == 1
    assert all(r["size"] == [520, 352] and r["dpi"] == 96 and r["windows"] == 1
               and r["translation_px"] == [0, 0] for r in rows)
    clicks = json.loads((folder/"clicks.json").read_text())
    assert [c["point"] for c in clicks] == [[x, 270] for x in (260, 244, 228, 214, 260)]
    for click, count in zip(clicks, (1, 2, 3, 3, 4), strict=True):
        assert click["hits"] == native["hits"][:count], click
    hits = [line.removeprefix("stack hit ") for line in (folder/"app.log").read_text().splitlines()
            if line.startswith("stack hit ")]
    trial = inspect(folder, 1, theme, hits=hits)
    frames = {s: hashlib.sha256((folder/(s+".png")).read_bytes()).hexdigest() for s in STATES}
    return dict(appearance=theme, score=compare(native, trial, 1), clicks=clicks, **trial, windows_frames=frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", choices=("light", "dark"))
    mode.add_argument("--windows", choices=("light", "dark"))
    mode.add_argument("--web", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.web:
        native = inspect(REFERENCE/args.web/"swiftui", 2, args.web)
        trial = inspect(args.root, 2, args.web)
        score = compare(native, trial, 2, css_snap=True)
        print(json.dumps(dict(score=score, hits=trial["hits"], dividers=trial["states"]["wide"]["dividers"],
                              spacers_pt={s: row["spacers_pt"] for s, row in trial["states"].items()})))
        raise SystemExit
    if args.windows:
        report = windows(args.root, args.windows)
    elif args.linux:
        report = linux(args.root, args.linux)
    else:
        report = {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in ({args.windows: report} if args.windows else report).items():
        print("Stack layout", label, row["score"])
