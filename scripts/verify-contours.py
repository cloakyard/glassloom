#!/usr/bin/env python3
"""Compare the whole join and material against the same SwiftUI frames, before and after."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import LAYOUTS, face_mask, lane, specimen

BASE = Path(__file__).resolve().parents[1] / "evidence/interaction/layouts"
GAPS = (0, 4, 8, 12, 16, 20)


def aligned(directory, name, vertical):
    frame = specimen(directory / (name + ".png"))
    return frame.swapaxes(0, 1) if vertical else frame


def profiles(directory, vertical):
    backdrop = aligned(directory, "backdrop", vertical)
    widths = []
    for gap in GAPS:
        name = f"approach-{gap}" if gap else "touching"
        frame = aligned(directory, name, vertical)
        for row, sizes in enumerate(LAYOUTS):
            cy = 80 + row*160
            centers, offsets = lane(sizes, gap, 2)
            face = face_mask(frame, backdrop[cy, 320], 320, cy, 320+centers[0], max(sizes), 2, 148)
            for offset in offsets:
                mid = face.shape[1] // 2 + offset
                # 48 adjacent cross-sections at 2x across a 24 pt strip around each edge gap.
                widths.append(face[:, mid-24:mid+24].sum(axis=0) / 2)
    return np.array(widths).reshape(len(GAPS), 8, 48)


def material(directory, vertical):
    # Use separated members to isolate shading from changes in join geometry.
    frame = aligned(directory, "apart", vertical)
    y, x = np.ogrid[:640, :640]
    sides = np.zeros((640, 640), dtype=bool)
    centers = sides.copy()
    for row, sizes in enumerate(LAYOUTS):
        for offset, radius in zip(lane(sizes, 48, 2)[0], sizes):
            dx, dy = x + .5 - (320+offset), y + .5 - (80+160*row)
            distance = np.hypot(dx, dy)
            # Side sectors in screen coordinates. Exclude the outer 2 pt and center icons.
            horizontal = abs(dy) if vertical else abs(dx)
            sides |= (horizontal > .85*distance) & (distance <= radius-4) & (distance >= radius-16)
            centers |= (distance > 12) & (distance < radius-16)
    return frame[sides], frame[centers]


def stripes(directory, vertical):
    # Same 65% interior and icon exclusion as the original shifted-stripe replay.
    y, x = np.ogrid[:640, :640]
    mask = np.zeros((640, 640), dtype=bool)
    for row, sizes in enumerate(LAYOUTS):
        cy = 80 + 160*row
        for offset, diameter in zip(lane(sizes, 8, 2)[0], sizes):
            dx, dy = x - (320+offset), y - cy
            mask |= (dx**2 + dy**2 < (.65*diameter)**2) & ((abs(dx) > 10) | (abs(dy) > 10))
    return np.stack([aligned(directory, name, vertical)[mask] for name in ("striped-a", "striped-b")])


def mae(diff):
    return round(float(np.mean(np.abs(diff))), 3)


def grade(before, current, vertical):
    reference = current / "swiftui"
    widths = profiles(reference, vertical)
    sides, centers = material(reference, vertical)
    shifted = stripes(reference, vertical)
    results = {}
    for label, directory in (("before", before / "gpui"), ("after", current / "gpui")):
        delta = profiles(directory, vertical) - widths
        side, center = material(directory, vertical)
        texture = stripes(directory, vertical)
        results[label] = dict(stripe_rgb_mae=mae(texture-shifted),
                              profile_mae_pt=mae(delta), per_gap_mae_pt=[mae(row) for row in delta],
                              side_rgb_mae=mae(side-sides), center_rgb_mae=mae(center-centers))
    return results


def comparison(root, theme):
    # Use the same crop from three lossless screen captures. Keep the real screen orientation.
    sheet = Image.new("RGB", (808, 516), "#faf9f6")
    font = ImageFont.load_default(size=18)
    draw = ImageDraw.Draw(sheet)
    for col, gap in enumerate((8, 0)):
        name = f"approach-{gap}.png" if gap else "touching.png"
        x = 116 + col*344
        draw.text((x+168, 18), f"{gap} pt gap", fill="#202321", font=font, anchor="mm")
        for row, (label, directory) in enumerate((
                ("SwiftUI", root / "mixed" / theme / "swiftui"),
                ("GPUI before", BASE / "mixed" / theme / "gpui"),
                ("GPUI after", root / "mixed" / theme / "gpui"))):
            y = 36 + row*160
            if col == 0:
                draw.text((6, y+76), label, fill="#202321", font=font, anchor="lm")
            with Image.open(directory / name) as im:
                cx = im.width//2
                sheet.paste(im.crop((cx-168, 164, cx+168, 316)), (x, y))
    sheet.save(root / (theme + ".png"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="parent containing verified mixed and vertical runs")
    root = parser.parse_args().root
    report = dict(gaps_pt=GAPS, cross_sections_per_join=48)
    for mode in ("mixed", "vertical"):
        report[mode] = {}
        for theme in ("light", "dark"):
            scores = grade(BASE / mode / theme, root / mode / theme, mode == "vertical")
            report[mode][theme] = scores
            print(mode, theme, scores)
            for key in ("profile_mae_pt", "side_rgb_mae", "center_rgb_mae", "stripe_rgb_mae"):
                assert scores["after"][key] < scores["before"][key], (mode, theme, key)
    for theme in ("light", "dark"):
        comparison(root, theme)
    (root / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
