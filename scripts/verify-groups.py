#!/usr/bin/env python3
"""Measure the cross-section of the bridge between adjacent toolbar controls."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from toolbar_metrics import bridge, face_mask

CASES = Path(__file__).resolve().parents[1] / "reference/groups/cases.csv"
DIAMETERS = (44, 44, 44, 60)
LAYOUTS = ((44, 44, 44), (36, 60, 44), (60, 36, 52), (52, 40, 64))
SPACINGS = (0, 16, 32, 32)
ACTIONS = [[1, 0], [1, 0], [1, 1]]


def read_rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=float)


def specimen(path):
    # The three-button fixture leaves window chrome in the side margins.
    pixels = read_rgb(path)
    center = pixels.shape[1] // 2
    return pixels[:640, center-320:center+320]


def lane(sizes, gap, scale):
    """Centers and edge-gap midpoints relative to the host center, in device pixels."""
    edge = -(sum(sizes) + gap * (len(sizes)-1)) / 2
    centers, joins = [], []
    for d in sizes:
        centers.append(round((edge + d/2)*scale))
        joins.append(round((edge + d + gap/2)*scale))
        edge += d + gap
    return centers, joins[:-1]


def stripe_response(directory, layouts, vertical):
    a, b = [specimen(directory / (name + ".png")) for name in ("striped-a", "striped-b")]
    y, x = np.ogrid[:a.shape[0], :a.shape[1]]
    sample = np.zeros(a.shape[:2], dtype=bool)
    for row, sizes in enumerate(layouts):
        centers, _ = lane(sizes, 8, 2)
        for index, (offset, d) in enumerate(zip(centers, sizes)):
            cx, cy = 320 + offset, row * 160 + 80
            if vertical:
                cx, cy = cy, cx
            sample |= ((x-cx)**2 + (y-cy)**2 < (.65*d)**2) & ((abs(x-cx) > 10) | (abs(y-cy) > 10))
            for frame in (a, b):
                assert frame[cy-2:cy+2, cx-6:cx+6].min() >= 245, (directory, row, index)
                if index:
                    assert frame[cy-6:cy+6, cx-2:cx+2].min() >= 245, (directory, row)
    change = np.abs(a[sample] - b[sample]).mean()
    assert change > 2, (directory, change)
    return round(float(change), 2)


def outline(face, pixels, bare, cy):
    # A shaded side can return to backdrop brightness before the dark outer rim.
    # Include the rim, then fill only across the toolbar, never along its gaps.
    h, w = (n // 2 for n in face.shape)
    cx = pixels.shape[1] // 2
    crop = pixels[cy-h:cy+h, cx-w:cx+w]
    edge = face | (np.max(np.abs(crop - bare), axis=2) >= 15)
    return np.maximum.accumulate(edge, axis=0) & np.maximum.accumulate(edge[::-1], axis=0)[::-1]


def iou(a, b):
    return np.logical_and(a, b).sum() / np.logical_or(a, b).sum()


def mac(root, theme, cases, trio, mixed, vertical):
    layouts = LAYOUTS if mixed else [(d,) * (3 if trio else 2) for d in DIAMETERS]

    def aligned(path):
        frame = specimen(path)
        return frame.swapaxes(0, 1) if vertical else frame

    actions = [[1, 0, 0], [1, 0, 0], [1, 1, 0], [1, 1, 0], [1, 1, 1]] if trio else ACTIONS
    data = {}
    native_masks = {}
    overlaps = []
    faces = []
    for source in ("swiftui", "gpui"):
        directory = root / theme / source
        conditions = json.loads((directory / "conditions.json").read_text())
        if source == "swiftui":
            native = conditions
            assert native["dark"] == (theme == "dark") and native["key"] and native["scale"] == 2
            assert native["actions"] == actions
            assert not any(native[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        else:
            assert set(conditions) == {c["name"] + ".png" for c in cases}
            for c in conditions.values():
                assert c["applicationActive"] and c["keyWindow"]
                assert c["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
                assert all(c[k] == native[k] for k in ("os", "scale", "reduceMotion", "reduceTransparency", "increaseContrast"))
            with (directory / "actions.csv").open() as f:
                assert [list(map(int, row.values())) for row in csv.DictReader(f)] == actions
        heights = {}
        bg = aligned(directory / "backdrop.png")
        for case in cases:
            name, gap = case["name"], int(case["gap"])
            if name == "backdrop" or int(case["stripes"]):
                continue
            pixels = aligned(directory / (name + ".png"))
            masks = []
            heights[name] = []
            for row, sizes in enumerate(layouts):
                cy = 80 + 160*row
                centers, offsets = lane(sizes, gap, 2)
                mask = face_mask(pixels, bg[cy, 320], 320, cy, 320 + centers[0], max(sizes), 2, 148 if trio else 90)
                silhouette = outline(mask, pixels, bg[cy, 320], cy) if mixed else mask
                masks.append((mask, silhouette))
                heights[name].extend(bridge(mask, 2, offset) for offset in offsets)
            if source == "swiftui":
                native_masks[name] = masks
            else:
                for (face, shape), (ref_face, ref_shape) in zip(masks, native_masks[name]):
                    faces.append(iou(face, ref_face))
                    overlaps.append(iou(shape, ref_shape))
        reverse = [("apart", "apart-again")] + [(f"approach-{gap}", f"separate-{gap}") for gap in range(4, 37, 4)]
        reversal_error = max(float(np.max(np.abs(np.subtract(heights[a], heights[b])))) for a, b in reverse)
        assert reversal_error <= 2 and max(heights["approach-20"]) <= 2
        joins = 2 if trio else 1
        if mixed:
            assert min(heights["approach-8"]) >= 20, heights["approach-8"]
        else:
            assert max(heights["approach-8"][:joins]) == 0
            assert all(abs(h - 24) <= 2 for h in heights["approach-8"][2*joins:3*joins])
        data[source] = dict(bridge_height_pt=heights, reversal_max_pt=reversal_error,
                            stripe_interior_change_rgb=stripe_response(directory, layouts, vertical), click_counts=actions)
    diffs = [np.abs(np.subtract(h, data["gpui"]["bridge_height_pt"][name]))
             for name, h in data["swiftui"]["bridge_height_pt"].items()]
    data["max_error_pt_by_row"] = np.max(diffs, axis=0).reshape(4, -1).max(axis=1).tolist()
    assert max(data["max_error_pt_by_row"]) <= 3, data["max_error_pt_by_row"]
    if mixed:
        data["minimum_face_iou"] = round(float(min(faces)), 4)
    data["minimum_silhouette_iou"] = round(float(min(overlaps)), 4)
    assert min(overlaps) >= .95, min(overlaps)
    return data


def filmstrip(root, theme, trio, mixed, vertical):
    names = ["approach-20", "approach-16", "approach-12", "approach-8", "touching"]
    if vertical:
        sheet = Image.new("RGB", (70 + 5*100, 450), "#faf9f6")
        pen = ImageDraw.Draw(sheet)
        for col, name in enumerate(names):
            x = 68 + col*100
            gap = name.split("-")[-1] if "-" in name else "0"
            pen.text((x + 33, 7), gap + " pt", fill="#202321")
            for i, source in enumerate(("swiftui", "gpui")):
                y = 27 + i*210
                if col == 0:
                    pen.text((8, y+92), "SwiftUI" if i == 0 else "GPUI", fill="#202321")
                with Image.open(root/theme/source/(name+".png")) as im:
                    center = im.width//2 - 80
                    piece = im.crop((center-80, 120, center+80, 520))
                    sheet.paste(piece.resize((80, 200), Image.Resampling.LANCZOS), (x+10, y))
        sheet.save(root/(theme + ".png"))
        return
    step = 202 if trio else 128
    sheet = Image.new("RGB", (70 + 5*step, 170), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    for col, name in enumerate(names):
        x = 68 + col*step
        gap = name.split("-")[-1] if "-" in name else "0"
        pen.text((x + step//2 - 16, 7), gap + " pt", fill="#202321")
        for i, source in enumerate(("swiftui", "gpui")):
            y = 27 + i*69
            if col == 0:
                pen.text((8, y+23), "SwiftUI" if i == 0 else "GPUI", fill="#202321")
            with Image.open(root/theme/source/(name+".png")) as im:
                half = step - 4
                center = im.width // 2
                cy, radius = (240, 66) if mixed else (400, 56)
                piece = im.crop((center-half, cy-radius, center+half, cy+radius)).resize((half, radius), Image.Resampling.LANCZOS)
                sheet.paste(piece, (x, y))
    sheet.save(root/(theme + ".png"))


def linux(root, theme, trio, mixed, vertical):
    output = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            key = f"{backend}-{scale}"
            directory = root / key
            log = (directory / "vulkan.txt").read_text()
            device = next(line.split("=", 1)[1].strip() for line in log.splitlines() if "deviceName" in line)
            samples = {}
            stages = [("joined", 8), ("apart", 32), ("restored", 8)]
            if trio:
                stages.extend([("before-reset", 32), ("reset", 8)])
            for name, gap in stages:
                a = read_rgb(directory/(name+".png"))
                if vertical:
                    a = a.swapaxes(0, 1)
                h, w, _ = a.shape
                cy, cx = h//2, w//2
                half = (110 if trio else 70)*scale
                extent = (32 if mixed else 24)*scale
                roi = a[cy-extent:cy+extent, cx-half:cx+half]
                ys, xs = np.where(roi.min(axis=2) > 244)
                assert ys.size and abs(np.median(ys) + .5 - extent) <= 1
                xs = xs - half + cx
                if mixed:
                    centers, offsets = lane(LAYOUTS[1], gap, scale)
                    # The three icons cover 32, 64 and 48 square points.
                    measured = []
                    for offset, area in zip(centers, (32, 64, 48)):
                        icon = xs[np.abs(xs-cx-offset) <= 5*scale]
                        assert len(icon) == area*scale*scale, (key, name, offset, len(icon))
                        measured.append(float(np.median(icon) + .5))
                        assert abs(measured[-1] - cx - offset) <= 1
                    left = measured[0]
                    separation = (np.diff(measured)/scale).tolist()
                else:
                    if trio:
                        center = np.abs(xs-cx) < 8*scale
                        assert center.sum() == 64*scale*scale
                        xs = xs[~center]
                    left, right = [float(np.median(part) + .5) for part in (xs[xs < cx], xs[xs >= cx])]
                    separation = (right-left)/scale/(2 if trio else 1)
                    assert abs(separation - (44+gap)) <= .5
                    offsets = (-round(separation*scale/2), round(separation*scale/2)) if trio else (0,)
                bare = a[cy, cx-120*scale]
                face = a[cy-8*scale, round(left)] - bare
                assert (face.mean() < 25 if theme == "dark" else face.mean() > 35), (theme, face)
                mask = face_mask(a, bare, cx, cy, round(left), 60 if mixed else 44, scale, 110)
                heights = [bridge(mask, scale, offset) for offset in offsets]
                tolerance = 3 if mixed and gap == 8 else 2
                assert all(abs(h - (24 if gap == 8 else 0)) <= tolerance for h in heights), (key, name, heights)
                samples[name] = dict(centers_apart_pt=separation, bridge_height_pt=heights if trio else heights[0])
                if name == "joined":
                    initial = roi.copy()
                elif name in ("restored", "reset"):
                    assert np.array_equal(initial, roi), key
            output[key] = dict(device=device, samples=samples)
    return {theme: output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=["light", "dark"])
    mode = parser.add_mutually_exclusive_group()
    for option in ("--three", "--vertical", "--mixed"):
        mode.add_argument(option, action="store_true")
    args = parser.parse_args()
    mixed = args.mixed or args.vertical
    trio = args.three or mixed
    if args.linux:
        report = linux(args.root, args.linux, trio, mixed, args.vertical)
    else:
        with CASES.open() as f:
            cases = list(csv.DictReader(f))
        report = dict(diameter_pt=DIAMETERS, container_spacing_pt=SPACINGS)
        if mixed:
            report = dict(diameter_pt=LAYOUTS, container_spacing_pt=[32]*4,
                          axis="vertical" if args.vertical else "horizontal")
        if args.vertical:
            report["bridge_order"] = "top then bottom for each column, left to right"
        elif trio:
            report["bridge_order"] = "left then right for each row, top to bottom"
        for theme in ("light", "dark"):
            report[theme] = mac(args.root, theme, cases, trio, mixed, args.vertical)
            filmstrip(args.root, theme, trio, mixed, args.vertical)
            print(theme, "maximum bridge error (pt) by row:", report[theme]["max_error_pt_by_row"])
    (args.root / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
