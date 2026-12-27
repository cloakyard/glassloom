#!/usr/bin/env python3
"""Regrade the four AppKit direct-touch picker crops in each appearance.

Read encoded RGB in an equal 38 × 16 pt box per label. The 1st and 99th
percentiles estimate the solid letter interior and the surrounding field.
Report the fraction of resting contrast while the finger covers that label.
"""
import argparse
from pathlib import Path

from PIL import Image


def samples(path):
    with Image.open(path) as image:
        if image.size != (520, 88):
            raise ValueError(f"Expected a 260 × 44 pt crop at 2×: {path}")
        pixels = image.convert("RGB").load()
        for center in (100, 260, 420):
            values = sorted(sum(pixels[x, y]) / 3 for x in range(center-38, center+38)
                            for y in range(28, 60))
            yield tuple(round(values[round(p * (len(values)-1))]) for p in (.01, .5, .99))


def measure(folder, theme, target):
    def same(a, b):
        return all(abs(x-y) <= 2 for x, y in zip(a, b, strict=True))

    rest, near, far, released = (list(samples(folder / f"{theme}-{stage}.png"))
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
        print(f"{theme} {label}   rest {quiet}   pressed {down}   fraction {ratio:.3f}")
    if (abs(rest[0][1] - rest[1][1]) < 40 or abs(released[2][1] - rest[1][1]) > 2
            or abs(released[1][1] - rest[0][1]) > 2):
        raise ValueError((theme, "selection did not transfer from Mid to Far"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[1] / "evidence/interaction/touch/macos/scroll-picker")
    args = parser.parse_args()
    measure(args.folder, "Light", .20)
    measure(args.folder, "Dark", .41)
