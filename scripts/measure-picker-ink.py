#!/usr/bin/env python3
"""Check the three labels through an unselected drag in each appearance.

Read encoded RGB in an equal 38 × 16 pt box per label. The 1st and 99th
percentiles estimate the solid letter interior and the surrounding field.
Report the fraction of resting contrast while the finger covers that label.
"""
import argparse
from pathlib import Path

from PIL import Image


EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
# File size in pixels, backing scale, horizontal centers and vertical midpoint.
GEOMETRY = {
    "AppKit": ((520, 88), 2, (50, 130, 210), 22),
    "iPhone": ((1206, 2622), 3, (105, 201, 297), 440.5),
    "Web": ((576, 88), 2, (48, 144, 240), 22),
}


def samples(path, source):
    size, scale, centers, mid = GEOMETRY[source]
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != size:
            raise ValueError(f"Expected {source} PNG at {size}: {path}")
        pixels = image.convert("RGB").load()
        for center in centers:
            left, top, right, bottom = (round(v * scale) for v in (center-19, mid-8, center+19, mid+8))
            values = sorted(sum(pixels[x, y]) / 3 for x in range(left, right) for y in range(top, bottom))
            yield tuple(round(values[round(p * (len(values)-1))]) for p in (.01, .5, .99))


def measure(folder, theme, target, source="AppKit"):
    def same(a, b):
        return all(abs(x-y) <= 2 for x, y in zip(a, b, strict=True))

    rest, near, far, released = (list(samples(folder / f"{theme}-{stage}.png", source))
                                 for stage in ("rest", "near", "far", "released"))
    for i, pressed, other, label in [(0, near, far, "Near"), (2, far, near, "Far")]:
        quiet = rest[i]
        down = pressed[i]
        if not same(quiet, other[i]) or not same(rest[1], pressed[1]) or abs(down[1] - quiet[1]) > 2:
            raise ValueError((theme, label, "track, untouched label or selection moved"))
        if quiet[2] - quiet[0] < 100:
            raise ValueError((theme, label, "resting label missing"))
        ratio = (down[2] - down[0]) / (quiet[2] - quiet[0])
        if abs(ratio - target) > .03:
            raise ValueError((theme, label, "unexpected ink ratio", ratio, target))
        print(f"{source} {theme} {label}   rest {quiet}   pressed {down}   fraction {ratio:.3f}")
    # SwiftUI's white selection is only 17 code values above the light
    # track. Keep the higher minimum for the desktop accent fill.
    separation = 40 if source == "AppKit" else 10
    if (abs(rest[0][1] - rest[1][1]) < separation or abs(released[2][1] - rest[1][1]) > 2
            or abs(released[1][1] - rest[0][1]) > 2):
        raise ValueError((theme, "selection did not transfer from Mid to Far"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, help="Alternate AppKit crop directory")
    parser.add_argument("--compare", action="store_true", help="Also check the iPhone and Chromium captures")
    args = parser.parse_args()
    sources = {"AppKit": args.folder or EVIDENCE / "interaction/touch/macos/scroll-picker"}
    if args.compare:
        for name in ("iPhone", "Web"):
            sources[name] = EVIDENCE / "web/scroll-origins/labels" / name
    for name, folder in sources.items():
        measure(folder, "Light", .20, name)
        measure(folder, "Dark", .41, name)
