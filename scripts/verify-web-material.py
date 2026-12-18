"""Compare Web material screenshots with SwiftUI solids and the desktop blur replay."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

from studio_capture import rgb

chart = runpy.run_path(str(Path(__file__).with_name("verify-material.py")))
sample, swatches = chart["sample"], chart["swatches"]


def luminance(color):
    linear = color / 255
    return np.where(linear <= .04045, linear / 12.92, ((linear + .055) / 1.055) ** 2.4) @ [.2126, .7152, .0722]


def minimum_contrast(frame):
    ratios = []
    for y, (_, primary, secondary) in zip(chart["ROWS"], swatches(frame)):
        for x in (150, 240, 344, 452, 568):
            for ink in (primary, secondary):
                a, b = sorted([luminance(sample(frame, x, y)), luminance(ink)])
                ratios.append((b + .05) / (a + .05))
    return round(float(min(ratios)), 2)


def grade(root, scale, live):
    frames = {theme: {} for theme in chart["THEMES"]}
    for path in sorted(root.glob("*.png")):
        theme, state = path.stem.split("-", 1)
        frame = rgb(path)
        assert frame.shape == (480*scale, 640*scale, 3), (path.name, frame.shape)
        chart["check_backdrop"](frame, state.endswith("shift"))
        frames[theme][state] = frame
    report = {}
    for theme, states in frames.items():
        normal = states["normal"]
        for reset in ("visible", "restored", "contrast-reset"):
            assert np.array_equal(normal, states[reset]), (theme, reset)
        if live:
            other = frames["light" if theme == "dark" else "dark"]["normal"]
            result = chart["measure"](theme, states, other, False)
            assert np.array_equal(states["reduced"], states["opaque"])
            assert np.array_equal(states["reduced-shift"], states["opaque-shift"])
            assert np.array_equal(states["reduced-reset"], normal), (theme, "restore after reduced transparency")
            # Compare live samples against the same-scale software Vulkan run.
            # SwiftUI supplied solids only. Do not use it as a live blur reference.
            desktop = chart["ARCHIVE"] / "linux" / "x11" / str(scale)
            error = max(int(abs(swatches(states[s])[:, 0] -
                                swatches(rgb(desktop/f"{theme}-{s}.png"))[:, 0]).max())
                        for s in ("normal", "shift", "tint", "gray", "tone", "sharp"))
            assert error <= 3, (theme, "live vs Linux green/coral", error)
            result["linuxMaxPatchChannelError"] = error
        else:
            samples = swatches(normal)
            assert np.array_equal(samples, swatches(states["shift"]))
            error = int(abs(samples-chart["reference"](theme)).max())
            assert error <= 1 and not chart["stripe_contrast"](normal).any()
            result = dict(solidRGB=samples[:, :, 0].tolist(), swiftuiMaxChannelError=error)
        if "contrast" in states:
            ratio = minimum_contrast(states["contrast"])
            assert ratio >= 7, (theme, "increased contrast", ratio)
            result["increasedContrastMinRatio"] = ratio
        report[theme] = dict(frames=len(states), **result)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("scale", type=int, choices=(1, 2))
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    print(json.dumps(grade(args.root, args.scale, args.live)))
