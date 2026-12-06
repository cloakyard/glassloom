#!/usr/bin/env python3
"""Measure the cross-section of the bridge between adjacent toolbar controls."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import LAYOUTS, bridge, face_mask, lane, read_rgb, specimen

CASES = Path(__file__).resolve().parents[1] / "reference/groups/cases.csv"
DIAMETERS = (44, 44, 44, 60)
SPACINGS = (0, 16, 32, 32)


def stripe_response(directory, layouts, vertical, gaps):
    a, b = [specimen(directory / (name + ".png")) for name in ("striped-a", "striped-b")]
    y, x = np.ogrid[:a.shape[0], :a.shape[1]]
    sample = np.zeros(a.shape[:2], dtype=bool)
    for row, sizes in enumerate(layouts):
        centers, _ = lane(sizes, gaps, 2)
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


def mac(root, theme, cases, trio, mixed, vertical, uneven):
    layouts = LAYOUTS if mixed else [(d,) * (3 if trio else 2) for d in DIAMETERS]

    def aligned(path):
        frame = specimen(path)
        return frame.swapaxes(0, 1) if vertical else frame

    layout = "uneven" if uneven else "mixed" if mixed else "trio" if trio else "pair"
    tools = ("Decrease", "Reset", "Increase") if trio else ("Decrease", "Increase")
    with CASES.with_name("pointers.csv").open() as f:
        probes = [p for p in csv.DictReader(f) if p["layout"] == layout]
    actions = []
    counts = [0]*len(tools)
    for probe in probes:
        if probe["action"] != "-":
            counts[tools.index(probe["action"])] += 1
        actions.append(counts.copy())
    assert actions
    data = {}
    native_masks = {}
    overlaps = []
    profiles = []
    faces = []
    for source in ("swiftui", "gpui"):
        directory = root / theme / source
        conditions = json.loads((directory / "conditions.json").read_text())
        if source == "swiftui":
            native = conditions
            assert native["dark"] == (theme == "dark") and native["key"] and native["scale"] == 2
            assert native["actions"] == actions, native["actions"]
            assert not any(native[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        else:
            assert set(conditions) == {c["name"] + ".png" for c in cases}
            for c in conditions.values():
                assert c["applicationActive"] and c["keyWindow"]
                assert c["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
                assert all(c[k] == native[k] for k in ("os", "scale", "reduceMotion", "reduceTransparency", "increaseContrast"))
            with (directory / "actions.csv").open() as f:
                actual = [list(map(int, row.values())) for row in csv.DictReader(f)]
                assert actual == actions, actual
        heights = {}
        bg = aligned(directory / "backdrop.png")
        for case in cases:
            name, gap = case["name"], int(case["gap"])
            if name == "backdrop" or int(case["stripes"]):
                continue
            if uneven:
                gap = (gap, int(case["second_gap"]))
            pixels = aligned(directory / (name + ".png"))
            masks = []
            heights[name] = []
            for row, sizes in enumerate(layouts):
                cy = 80 + 160*row
                centers, offsets = lane(sizes, gap, 2)
                mask = face_mask(pixels, bg[cy, 320], 320, cy, 320 + centers[0], max(sizes), 2, 148 if trio else 90)
                silhouette = outline(mask, pixels, bg[cy, 320], cy) if mixed else mask
                if uneven:
                    for center in centers:
                        # Verify the glyph itself did not move with the wrong edge.
                        patch = pixels[cy-10:cy+10, 320+center-10:320+center+10]
                        y, x = np.where(patch.min(axis=2) >= 245)
                        assert len(x) and max(abs(x.mean()-9.5), abs(y.mean()-9.5)) <= .5, (directory, name, row)
                    for offset in offsets:
                        at = mask.shape[1]//2 + offset
                        if source == "gpui":
                            ref = native_masks[name][row][0]
                            diff = mask[:, at-24:at+24].sum(0) - ref[:, at-24:at+24].sum(0)
                            profiles.extend(abs(diff)/2)
                masks.append((mask, silhouette))
                heights[name].extend(bridge(mask, 2, offset) for offset in offsets)
            if source == "swiftui":
                native_masks[name] = masks
            else:
                for (face, shape), (ref_face, ref_shape) in zip(masks, native_masks[name]):
                    faces.append(iou(face, ref_face))
                    overlaps.append(iou(shape, ref_shape))
        reverse = [("apart", "apart-again")]
        if not uneven:
            reverse.extend((f"approach-{gap}", f"separate-{gap}") for gap in range(4, 37, 4))
        reversal_error = max(float(np.max(np.abs(np.subtract(heights[a], heights[b])))) for a, b in reverse)
        assert reversal_error <= 2
        if uneven:
            assert max(heights["apart"]) == 0
            for name, side in (("first-join", 0), ("second-join", 1)):
                assert min(heights[name][side::2]) >= 20 and max(heights[name][1-side::2]) == 0
            assert min(heights["both-overlap"]) >= 30
        else:
            assert max(heights["approach-20"]) <= 2
            joins = 2 if trio else 1
            if mixed:
                assert min(heights["approach-8"]) >= 20, heights["approach-8"]
            else:
                assert max(heights["approach-8"][:joins]) == 0
                assert all(abs(h - 24) <= 2 for h in heights["approach-8"][2*joins:3*joins])
        shift = stripe_response(directory, layouts, vertical, (8, -8) if uneven else 8)
        data[source] = dict(bridge_height_pt=heights, reversal_max_pt=reversal_error,
                            stripe_interior_change_rgb=shift, click_counts=actions)
    if uneven:
        data["profile_mae_pt"] = round(float(np.mean(profiles)), 3)
        data["cross_sections"] = len(profiles)
        assert data["profile_mae_pt"] < .6, data["profile_mae_pt"]
    diffs = [np.abs(np.subtract(h, data["gpui"]["bridge_height_pt"][name]))
             for name, h in data["swiftui"]["bridge_height_pt"].items()]
    data["max_error_pt_by_row"] = np.max(diffs, axis=0).reshape(4, -1).max(axis=1).tolist()
    assert max(data["max_error_pt_by_row"]) <= 3, data["max_error_pt_by_row"]
    if mixed:
        data["minimum_face_iou"] = round(float(min(faces)), 4)
    data["minimum_silhouette_iou"] = round(float(min(overlaps)), 4)
    assert min(overlaps) >= .95, min(overlaps)
    return data


def gap_sheet(root, theme, vertical):
    # All crops are from the same 36/60/44 pt trio, at the original screen orientation.
    stages = [("first-join", "8 / 32"), ("hit-first", "-8 / 8"), ("both-overlap", "-8 / -8"),
              ("hit-last", "8 / -8"), ("second-join", "32 / 8")]
    width, height = (144, 384) if vertical else (384, 144)
    cols, rows = (5, 2) if vertical else (2, 5)
    sheet = Image.new("RGB", (112 + cols*(width+8), 40 + rows*(height+8)), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=18)
    for i, (name, label) in enumerate(stages):
        for j, source in enumerate(("swiftui", "gpui")):
            platform = ("SwiftUI", "GPUI")[j]
            col, row = (i, j) if vertical else (j, i)
            x, y = 112 + col*(width+8), 40 + row*(height+8)
            if row == 0:
                pen.text((x+width//2, 20), label if vertical else platform, font=font, fill="#202321", anchor="mm")
            if col == 0:
                pen.text((8, y+height//2), platform if vertical else label, font=font, fill="#202321", anchor="lm")
            with Image.open(root/theme/source/(name+".png")) as im:
                cx, cy = (im.width//2-80, 320) if vertical else (im.width//2, 240)
                sheet.paste(im.crop((cx-width//2,cy-height//2,cx+width//2,cy+height//2)), (x,y))
    sheet.save(root/(theme + ".png"))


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


def linux(root, theme, trio, mixed, vertical, uneven):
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
                    gaps = ([-8, 8] if gap == 8 else [16, -16]) if uneven else gap
                    centers, offsets = lane(LAYOUTS[1], gaps, scale)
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
                if uneven:
                    if gap == 8:
                        assert heights[0] >= 32 and 20 <= heights[1] <= 29, (key, name, heights)
                    else:
                        assert heights[0] <= 4 and heights[1] >= 36, (key, name, heights)
                else:
                    assert all(abs(h - (24 if gap == 8 else 0)) <= tolerance for h in heights), (key, name, heights)
                samples[name] = dict(centers_apart_pt=separation, bridge_height_pt=heights if trio else heights[0])
                if uneven:
                    samples[name]["edge_gaps_pt"] = gaps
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
    for option in ("--three", "--vertical", "--mixed", "--uneven", "--uneven-vertical"):
        mode.add_argument(option, action="store_true")
    args = parser.parse_args()
    uneven = args.uneven or args.uneven_vertical
    vertical = args.vertical or args.uneven_vertical
    mixed = args.mixed or vertical or uneven
    trio = args.three or mixed
    if args.linux:
        report = linux(args.root, args.linux, trio, mixed, vertical, uneven)
    else:
        case_file = CASES.with_name("gaps.csv") if uneven else CASES
        with case_file.open() as f:
            cases = list(csv.DictReader(f))
        report = dict(diameter_pt=DIAMETERS, container_spacing_pt=SPACINGS)
        if mixed:
            report = dict(diameter_pt=LAYOUTS, container_spacing_pt=[32]*4,
                          axis="vertical" if vertical else "horizontal")
        if uneven:
            report["edge_gaps_pt"] = {c["name"]: [int(c["gap"]), int(c["second_gap"])] for c in cases}
        if vertical:
            report["bridge_order"] = "top then bottom for each column, left to right"
        elif trio:
            report["bridge_order"] = "left then right for each row, top to bottom"
        for theme in ("light", "dark"):
            report[theme] = mac(args.root, theme, cases, trio, mixed, vertical, uneven)
            if uneven:
                gap_sheet(args.root, theme, vertical)
            else:
                filmstrip(args.root, theme, trio, mixed, vertical)
            print(theme, "maximum bridge error (pt) by row:", report[theme]["max_error_pt_by_row"])
    (args.root / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
