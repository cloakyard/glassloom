#!/usr/bin/env python3
"""Compare the outer stroke and inner highlight against one matched SwiftUI reference."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import LAYOUTS, read_rgb, rim_samples, specimen

BASE = Path(__file__).resolve().parents[1] / "evidence/interaction"
MODES = {"mixed": "contours/mixed", "vertical": "contours/vertical",
         "uneven": "gaps/horizontal", "uneven-vertical": "gaps/vertical"}


def grade(before, current, vertical, name, gaps):
    # Compare both renderers to the same native pixels, in the display's color space.
    paths = [folder / (name + ".png") for folder in
             (current / "swiftui", before / "gpui", current / "gpui")]
    with Image.open(paths[0]) as im:
        profile = im.info["icc_profile"]
    for path in paths[1:]:
        with Image.open(path) as im:
            assert im.info["icc_profile"] == profile, path
    frames = [specimen(path) for path in paths]
    if vertical:
        frames = [f.swapaxes(0, 1) for f in frames]
    errors, depths = [], []
    for row, sizes in enumerate(LAYOUTS):
        for y, x, depth in rim_samples(sizes, gaps, outer_only=name != "apart"):
            native, old, new = (f[80+160*row+y, 320+x] for f in frames)
            errors.append(np.stack((abs(old-native), abs(new-native)), axis=1))
            depths.append(depth)
    errors, depth = np.concatenate(errors), np.concatenate(depths)
    scores = {}
    for region, mask in (("outside", depth < 0), ("inside", depth >= 0), ("rim", depth >= -1)):
        a, b = errors[mask].mean(axis=(0, 2))
        scores[region] = dict(pixels=int(mask.sum()), before=round(float(a), 3), after=round(float(b), 3))
    return scores


def comparison(root, theme):
    # Two backgrounds and the exact same crop for each renderer. Preserve the display profile.
    sheet = Image.new("RGB", (1120, 372), "#faf9f6")
    draw = ImageDraw.Draw(sheet)
    mobile = Image.new("RGB", (336, 608), "#faf9f6")
    mobile_draw = ImageDraw.Draw(mobile)
    font = ImageFont.load_default(size=24)
    mobile_font = ImageFont.load_default(size=18)
    current = root / "mixed" / theme
    for col, (label, folder) in enumerate((("SwiftUI", current/"swiftui"),
                                          ("GPUI before", BASE/"contours/mixed"/theme/"gpui"),
                                          ("GPUI after", current/"gpui"))):
        x = 8 + 372*col
        draw.text((x+180, 26), label, fill="#202321", font=font, anchor="mm")
        mobile_draw.text((168, 24+200*col), label, fill="#202321", font=mobile_font, anchor="mm")
        with Image.open(folder/"approach-8.png") as im:
            for index, cy in enumerate((240, 560)):
                cx = im.width//2
                sheet.paste(im.crop((cx-180, cy-76, cx+180, cy+76)), (x, 52+160*index))
                # Keep the exposed left edge and the first join at native resolution.
                mobile.paste(im.crop((cx-180, cy-76, cx-24, cy+76)), (8+164*index, 48+200*col))
            profile = im.info["icc_profile"]
    sheet.save(root/(theme+".png"), icc_profile=profile)
    mobile.save(root/(theme+"-detail.png"), icc_profile=profile)


def linux_edges(folder, vertical):
    """Sample just beyond the GPUI bounds in real compositor frames."""
    scores = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            case = f"{backend}-{scale}"
            frame = read_rgb(folder/case/"joined.png")
            cy, cx = np.array(frame.shape[:2]) // 2
            # The left edge is the first button in a row and the middle button in a column.
            x = cx - (30 if vertical else 78)*scale
            y = cy - (4 if vertical else 0)*scale
            bare = frame[y, x-4*scale]
            assert np.array_equal(frame[y, x-scale-1], bare), case
            drop = float((bare-frame[y, x-1]).mean())
            assert 20 < drop < 70, (case, drop)
            scores[case] = round(drop, 3)
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="parent of the four verified toolbar captures")
    parser.add_argument("--linux", action="store_true", help="check compositor frames under MODE/linux/THEME")
    args = parser.parse_args()
    root = args.root
    report = {}
    for mode, path in MODES.items():
        uneven = mode.startswith("uneven")
        cases = {"both-overlap": (-8, -8), "hit-first": (-8, 8), "hit-last": (8, -8)} if uneven else {
            "apart": 48, "approach-8": 8, "touching": 0}
        cases.update(dict.fromkeys(("striped-a", "striped-b"), (8, -8) if uneven else 8))
        report[mode] = {}
        for theme in ("light", "dark"):
            results = {name: grade(BASE/path/theme, root/mode/theme, mode.endswith("vertical"), name, gaps)
                       for name, gaps in cases.items()}
            report[mode][theme] = results
            for name, scores in results.items():
                rim = scores["rim"]
                print(mode, theme, name, rim["before"], "->", rim["after"])
                # The stripe scores also include displacement error. Report both shifts
                # separately so improvements on solid backgrounds cannot hide regressions.
                if not name.startswith("striped"):
                    assert rim["after"] < rim["before"], (mode, theme, name, scores)
                if name == "apart":
                    assert all(s["after"] < s["before"] for s in scores.values()), scores
            if args.linux and not uneven:
                results["linux_side_drop_rgb"] = linux_edges(root/mode/"linux"/theme, mode == "vertical")
    for theme in ("light", "dark"):
        comparison(root, theme)
    (root / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
