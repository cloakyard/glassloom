#!/usr/bin/env python3
"""Compare the resting cap on a white Settings panel at 1× and 2×."""
import json
from pathlib import Path
from statistics import mean

from PIL import Image, ImageChops, ImageStat


ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction"


def profile(path, scale, top):
    with Image.open(path) as image:
        if image.size != (440 * scale, (218 + top) * scale):
            raise ValueError(f"Unexpected Settings window size in {path.name}")
        # Centered 50% thumb. Avoid the ticks and rail by reading a six
        # point strip just above and below the white 20 × 16 point cap.
        # The SwiftUI label and picker also shift the rail within the
        # panel. Align at the blue track, independently of the title bar.
        rgb = image.convert("RGB")
        rows = [y for y in range((top + 145) * scale, (top + 185) * scale)
                if rgb.getpixel((110 * scale, y))[0] < 80 and rgb.getpixel((110 * scale, y))[2] > 235]
        if not rows or rows != list(range(rows[0], rows[0] + 6 * scale)):
            raise ValueError(f"Could not locate rail in {path.name}")
        center = rows[0] // scale + 3

        def sample(y):
            box = (217, center + y, 223, center + y + 1)
            strip = image.crop(tuple(v * scale for v in box)).convert("RGB")
            return mean(ImageStat.Stat(strip).mean)

        return [sample(y) for y in (*range(-9, -17, -1), *range(8, 16))]


def check_pair(wayland, xwayland, limit):
    with Image.open(ROOT / "ubuntu-arm" / wayland) as first, Image.open(ROOT / "ubuntu-arm" / xwayland) as second:
        if first.size != (440, 218) or first.size != second.size:
            raise ValueError(f"Unexpected Settings window size for {xwayland}")
        diff = ImageChops.difference(first.convert("RGB"), second.convert("RGB"))
        highest = max(channel[1] for channel in diff.getextrema())
        red, green, blue = diff.split()
        largest = ImageChops.lighter(red, ImageChops.lighter(green, blue))
        changed = sum(largest.histogram()[1:])
        if highest > 1 or changed > limit:
            raise ValueError(f"{xwayland} has {changed} differences up to {highest}/255")
        return dict(changedPixels=changed, largestChannelDifference=highest)


def main():
    reference = profile(ROOT / "library-settings/light/swiftui/opened.png", 2, 32)
    scores = {}
    for label in ("before", "after"):
        values = profile(ROOT / f"ubuntu-arm/thumb-{label}.png", 1, 0)
        scores[label] = round(mean(abs(a - b) for a, b in zip(reference, values)), 3)
    if scores["after"] >= scores["before"]:
        raise SystemExit(f"Resting cap no closer to SwiftUI — {scores}")
    print(json.dumps(dict(meanAbsoluteErrorRGB255=scores, strips=len(reference),
                          opened=check_pair("thumb-after.png", "x-settings.png", 21),
                          edited=check_pair("settings-new.png", "x-settings-new.png", 0))))


if __name__ == "__main__":
    main()
