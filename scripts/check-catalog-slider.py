#!/usr/bin/env python3
"""Read endpoint geometry from unscaled bounded-slider XCTest attachments."""
import argparse
import json
from pathlib import Path

from PIL import Image

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/apple-27/catalog/0.3/limits"


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def span(line, center, threshold):
    """Contiguous white cap through the probe, with a darker boundary on both sides."""
    require(min(line[center]) >= threshold, "Missing cap")
    lo, hi = center, center + 1
    while lo > 0 and min(line[lo-1]) >= threshold:
        lo -= 1
    while hi < len(line) and min(line[hi]) >= threshold:
        hi += 1
    require(lo > 0 and hi < len(line), "No visible edge or shadow")
    return lo, hi


def measure(image, scale, light, upper):
    w, h = image.size
    mid = w // 2
    top = h // 2
    # The catalog centers a 280 pt field. Below its label the rail is the
    # only non-background run crossing the center of the screen.
    rgb = image.convert("RGB")
    background = (255 if light else 0,) * 3
    rail = [y for y in range(top, top + 80*scale)
            if max(abs(a-b) for a, b in zip(rgb.getpixel((mid, y)), background)) > 8]
    require(rail and len(rail) == rail[-1] - rail[0] + 1, "Missing or split rail")
    require(abs(len(rail) - 6*scale) <= 1, "Rail height")
    y = (rail[0] + rail[-1]) // 2
    color = rgb.getpixel((mid, y))
    if upper:
        expected = (0, 136 if light else 145, 255)
    else:
        expected = (230 if light else 25,) * 3
    require(color == expected, f"Unexpected center color {color}")
    # The thumb and light page are both white. The cast shadow separates them.
    white = 248 if light else 135
    x = round(mid + (121.5 if upper else -121.5) * scale)
    left, right = span([rgb.getpixel((col, y)) for col in range(w)], x, white)
    start, end = span([rgb.getpixel((x, row)) for row in range(h)], y, white)
    center = (left + right) / 2
    inset = 140 * scale + (mid - center if upper else center - mid)
    require(abs(inset - 18.5*scale) <= 1, "Endpoint center moved")
    require(abs(right - left - 37*scale) <= 2 and abs(end - start - 24*scale) <= 1, "Cap size")
    return dict(insetPt=inset/scale, widthPt=round((right-left)/scale, 3),
                heightPt=(end-start)/scale, railPx=len(rail), rgb=color)


def check(folder, platform):
    report = json.loads((folder / "interactions.json").read_text())
    for mode in ("light", "dark"):
        result = report["modes"][mode]
        require(result["matchingConditions"] and result["status"] == 0, "Unmatched run")
        for case in ("testGlassButton", "testBoundedSlider", "testContextMenu"):
            require(result["tests"][case] == "Passed", f"{platform} {mode} {case}")
        info = result["conditions"]["testBoundedSlider"]
        require(info["platform"] == platform and info["appearance"] == mode and info["page"] == "adjustment",
                "Wrong platform, appearance or page")
        scale = info["scale"]
        for name in ("Upper", "Lower"):
            path = folder / mode / f"testBoundedSlider {name} limit.png"
            with Image.open(path) as image:
                require(image.size == (info["width"]*scale, info["height"]*scale), "Resized capture")
                yield dict(platform=platform, appearance=mode, limit=name, scale=scale,
                           **measure(image, scale, mode == "light", name == "Upper"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone", type=Path, default=ARCHIVE/"iPhone")
    parser.add_argument("--tablet", type=Path, default=ARCHIVE/"iPad")
    args = parser.parse_args()
    print(json.dumps([*check(args.phone, "iOS"), *check(args.tablet, "iPadOS")], indent=2))
