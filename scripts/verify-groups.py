#!/usr/bin/env python3
"""Measure the vertical cross-section of the bridge between two toolbar controls."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

CASES = Path(__file__).resolve().parents[1] / "reference/groups/cases.csv"
DIAMETERS = (44, 44, 44, 60)
SPACINGS = (0, 16, 32, 32)
ACTIONS = [[1, 0], [1, 0], [1, 1]]


def read_rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=float)


def face_mask(pixels, bare, cx, cy, left, diameter, scale):
    # Project the midline color onto the local backdrop-to-face color difference.
    face = np.median(pixels[cy-9*scale:cy-7*scale, left-scale:left+scale], axis=(0, 1))
    delta = face - bare
    assert np.linalg.norm(delta) > 4, (face, bare)
    radius = (diameter // 2 + 2) * scale
    area = pixels[cy-radius:cy+radius, cx-90*scale:cx+90*scale]
    return ((area - bare) @ delta) / np.dot(delta, delta) > .45


def bridge(mask, scale):
    return np.count_nonzero(mask[:, mask.shape[1] // 2]) / scale


def stripe_response(directory):
    a, b = [read_rgb(directory / (name + ".png"))[:640] for name in ("striped-a", "striped-b")]
    y, x = np.ogrid[:a.shape[0], :a.shape[1]]
    sample = np.zeros(a.shape[:2], dtype=bool)
    for row, d in enumerate(DIAMETERS):
        cy = row * 160 + 80
        for side in (-1, 1):
            cx = 320 + side * (d + 8)
            sample |= ((x-cx)**2 + (y-cy)**2 < (.65*d)**2) & ((abs(x-cx) > 10) | (abs(y-cy) > 10))
            for frame in (a, b):
                assert frame[cy-2:cy+2, cx-6:cx+6].min() >= 245, (directory, row, side)
                if side == 1:
                    assert frame[cy-6:cy+6, cx-2:cx+2].min() >= 245, (directory, row)
    change = np.abs(a[sample] - b[sample]).mean()
    assert change > 2, (directory, change)
    return round(float(change), 2)


def mac(root, theme, cases):
    data = {}
    native_masks = {}
    overlaps = []
    for source in ("swiftui", "gpui"):
        directory = root / theme / source
        conditions = json.loads((directory / "conditions.json").read_text())
        if source == "swiftui":
            native = conditions
            assert native["dark"] == (theme == "dark") and native["key"] and native["scale"] == 2
            assert native["actions"] == ACTIONS
            assert not any(native[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        else:
            assert set(conditions) == {c["name"] + ".png" for c in cases}
            for c in conditions.values():
                assert c["applicationActive"] and c["keyWindow"]
                assert c["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
                assert all(c[k] == native[k] for k in ("os", "scale", "reduceMotion", "reduceTransparency", "increaseContrast"))
            with (directory / "actions.csv").open() as f:
                assert [list(map(int, row.values())) for row in csv.DictReader(f)] == ACTIONS
        heights = {}
        bg = read_rgb(directory / "backdrop.png")
        for case in cases:
            name, gap = case["name"], int(case["gap"])
            if name == "backdrop" or int(case["stripes"]):
                continue
            pixels = read_rgb(directory / (name + ".png"))
            masks = []
            for row, diameter in enumerate(DIAMETERS):
                cy = 80 + 160*row
                masks.append(face_mask(pixels, bg[cy, 320], 320, cy, 320-diameter-gap, diameter, 2))
            heights[name] = [bridge(m, 2) for m in masks]
            if source == "swiftui":
                native_masks[name] = masks
            else:
                for m, ref in zip(masks, native_masks[name]):
                    overlaps.append(np.logical_and(m, ref).sum() / np.logical_or(m, ref).sum())
        reverse = [("apart", "apart-again")] + [(f"approach-{gap}", f"separate-{gap}") for gap in range(4, 37, 4)]
        reversal_error = max(float(np.max(np.abs(np.subtract(heights[a], heights[b])))) for a, b in reverse)
        assert reversal_error <= 2 and max(heights["approach-20"]) <= 2
        assert heights["approach-8"][0] == 0 and abs(heights["approach-8"][2] - 24) <= 2
        data[source] = dict(bridge_height_pt=heights, reversal_max_pt=reversal_error,
                            stripe_interior_change_rgb=stripe_response(directory), click_counts=ACTIONS)
    diffs = [np.abs(np.subtract(h, data["gpui"]["bridge_height_pt"][name]))
             for name, h in data["swiftui"]["bridge_height_pt"].items()]
    data["max_error_pt_by_row"] = np.max(diffs, axis=0).tolist()
    assert max(data["max_error_pt_by_row"]) <= 3, data["max_error_pt_by_row"]
    data["minimum_silhouette_iou"] = round(float(min(overlaps)), 4)
    assert min(overlaps) >= .95, min(overlaps)
    return data


def filmstrip(root, theme):
    names = ["approach-20", "approach-16", "approach-12", "approach-8", "touching"]
    sheet = Image.new("RGB", (710, 170), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    for col, name in enumerate(names):
        x = 68 + col*128
        gap = name.split("-")[-1] if "-" in name else "0"
        pen.text((x + 48, 7), gap + " pt", fill="#202321")
        for i, source in enumerate(("swiftui", "gpui")):
            y = 27 + i*69
            if col == 0:
                pen.text((8, y+23), "SwiftUI" if i == 0 else "GPUI", fill="#202321")
            with Image.open(root/theme/source/(name+".png")) as im:
                piece = im.crop((196, 344, 444, 456)).resize((124, 56), Image.Resampling.LANCZOS)
                sheet.paste(piece, (x, y))
    sheet.save(root/(theme + ".png"))


def linux(root, theme):
    output = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            key = f"{backend}-{scale}"
            directory = root / key
            log = (directory / "vulkan.txt").read_text()
            device = next(line.split("=", 1)[1].strip() for line in log.splitlines() if "deviceName" in line)
            samples = {}
            for name, gap in (("joined", 8), ("apart", 32), ("restored", 8)):
                a = read_rgb(directory/(name+".png"))
                h, w, _ = a.shape
                cy, cx = h//2, w//2
                roi = a[cy-24*scale:cy+24*scale, cx-70*scale:cx+70*scale]
                ys, xs = np.where(roi.min(axis=2) > 244)
                assert ys.size and abs(np.median(ys) + .5 - 24*scale) <= 1
                xs = xs - 70*scale + cx
                left, right = [float(np.median(part) + .5) for part in (xs[xs < cx], xs[xs >= cx])]
                separation = (right-left)/scale
                assert abs(separation - (44+gap)) <= .5
                bare = a[cy, cx-75*scale]
                face = a[cy-8*scale, round(left)] - bare
                assert (face.mean() < 25 if theme == "dark" else face.mean() > 35), (theme, face)
                height = bridge(face_mask(a, bare, cx, cy, round(left), 44, scale), scale)
                assert abs(height - (24 if gap == 8 else 0)) <= 2, (key, name, height)
                samples[name] = dict(centers_apart_pt=separation, bridge_height_pt=height)
                if name == "joined":
                    initial = roi.copy()
                elif name == "restored":
                    assert np.array_equal(initial, roi), key
            output[key] = dict(device=device, samples=samples)
    return {theme: output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=["light", "dark"])
    args = parser.parse_args()
    if args.linux:
        report = linux(args.root, args.linux)
    else:
        with CASES.open() as f:
            cases = list(csv.DictReader(f))
        report = dict(diameter_pt=DIAMETERS, container_spacing_pt=SPACINGS)
        for theme in ("light", "dark"):
            report[theme] = mac(args.root, theme, cases)
            filmstrip(args.root, theme)
            print(theme, "maximum bridge error (pt) by row:", report[theme]["max_error_pt_by_row"])
    (args.root / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
