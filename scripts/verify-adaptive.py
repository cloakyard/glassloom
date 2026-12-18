#!/usr/bin/env python3
"""Compare visible alternatives, nested coordinates, pixel rules and hit order."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT/"evidence/interaction/adaptive"
STATES = {name: tuple(map(int, args)) for name, *args in
          (line.split() for line in (ROOT/"reference/interaction/adaptive.steps").read_text().splitlines())}
# Width, height, then both. Keep the oracle independent from the Rust selection loop.
CHOICES = dict(roomy="www", exact="www", narrow="mwm", short="wmm",
               compact="mmm", below="sss", fallback="sss", restored="www")
TILES = dict(w=("wide", 240, 52), m=("medium", 144, 32), s=("small", 72, 20))
REGIONS = dict(width=(0, 30, 584, 110, 292, 66), height=(0, 110, 292, 202, 152, 156),
               both=(292, 110, 584, 202, 432, 156))


def box(mask, scale):
    yy, xx = np.nonzero(mask)
    assert len(xx), "Missing rectangle"
    w, h = xx.max()-xx.min()+1, yy.max()-yy.min()+1
    assert w*h == len(xx), "Gap or extra pixels"
    return [float(v)/scale for v in (xx.min(), yy.min(), w, h)]


def geometry(image, scale, name, theme):
    background = 41 if theme == "dark" else 240
    assert np.max(abs(image[40*scale, 10*scale]-background)) <= 2
    r, g, b = image.transpose(2, 0, 1)
    masks = dict(s=(r > 200) & (g < 110) & (b < 110),
                 m=(g > 170) & (r < 130) & (b < 160),
                 w=(b > 215) & (r < 90) & (g < 150))
    tiles, hits = {}, []
    for (axis, (x, y, right, bottom, cx, cy)), key in zip(REGIONS.items(), CHOICES[name]):
        label, width, height = TILES[key]
        for color, mask in masks.items():
            area = mask[y*scale:bottom*scale, x*scale:right*scale]
            if color != key:
                assert not area.any(), (name, axis, "visible rejected child")
                continue
            a, b0, w, h = box(area, scale)
            actual = [x+a, y+b0, w, h]
            assert [w, h] == [width, height], (name, axis, actual)
            assert max(abs(x+a+w/2-cx), abs(y+b0+h/2-cy)) <= (0.5 if scale == 1 else 0)
            tiles[axis] = actual
            hits.append(axis+"-"+label)
    if CHOICES[name][0] == "w":
        hits.append("width-wide")

    _, _, dx, dy, width = STATES[name]
    x, y = 32+dx, 208+dy
    bars = {}
    for space, mask, expected in (
        ("local", masks["m"], [x+12, y+12, width/2, 12]),
        ("ancestor", masks["s"], [x+dy, y+32, dx, 12]),
        ("window", masks["w"], [x+y/4, y+52, x, 12]),
        ("rule", (r > 250) & (g > 250) & (b > 250), [x+12, y+84, width-24, 1/scale]),
    ):
        actual = box(mask[202*scale:346*scale], scale)
        actual[1] += 202
        assert actual == expected, (name, space, actual, expected)
        bars[space] = actual
    return dict(tiles=tiles, bars=bars), hits


def inspect(folder, scale, theme, metal=False):
    states, expected = {}, []
    for name in STATES:
        with Image.open(folder/(name+".png")) as im:
            assert im.width == 584*scale and im.height in (364*scale, (364+int(metal))*scale), im.size
            image = np.asarray(im.convert("RGB"), dtype=np.int16)[:364*scale]
        states[name], taps = geometry(image, scale, name, theme)
        expected.extend(taps)
        if name == "roomy":
            first = image
        if name == "restored":
            maximum = int(abs(first-image)[30*scale:346*scale].max())
            assert maximum <= (3 if folder.name == "swiftui" else 0), (folder, maximum)
    hits = (folder/"hits.txt").read_text().splitlines()
    assert hits == expected, (folder, hits)
    return dict(states=states, hits=hits, restoration_max_rgb=maximum)


def compare(native, trial, scale):
    assert native["hits"] == trial["hits"]
    edge = 0
    for name in STATES:
        ref, got = [record["states"][name] for record in (native, trial)]
        for group in ("tiles", "bars"):
            for key, coords in ref[group].items():
                measured = got[group][key]
                if key == "rule":
                    assert coords[3]*2 == measured[3]*scale == 1
                    coords = coords[:3]
                edge = max(edge, max(abs(a-b) for a, b in zip(coords, measured)))
    assert edge <= (0.5 if scale == 1 else 0), edge
    return dict(max_edge_error_pt=edge, rule_pixels=1, hits=len(trial["hits"]),
                restored=trial["restoration_max_rgb"] == 0)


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.web:
        scores = {}
        for theme in ("light", "dark"):
            native = inspect(REFERENCE/theme/"swiftui", 2, theme)
            for scale in (1, 2):
                key = f"{theme}-{scale}"
                scores[key] = compare(native, inspect(args.root/key, scale, theme), scale)
        print(json.dumps(scores))
        raise SystemExit
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Adaptive layout", label, row["score"])
