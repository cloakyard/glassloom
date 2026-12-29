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


CURRENT = chart["ARCHIVE"].parents[1] / "verification/material-contrast"


def desktop_error(theme, states):
    # These patches are centered in uniform bands far from blur edges.
    # Compare each density to the same unrounded Metal chart. The archive
    # grader also checks every guest and both browser backends against it.
    desktop = CURRENT / "mac" / theme
    return max(int(abs(swatches(states[s])[:, 0] -
                       swatches(rgb(desktop / f"{s}.png"))[:, 0]).max())
               for s in ("normal", "shift", "tint", "gray", "tone", "sharp"))


def increased(theme, states):
    solid = states["contrast"]
    # Chromium at 2x can round a single antialiased corner pixel by one
    # code value after repainting the background. Keep interiors exact.
    delta = abs(solid.astype(np.int16) - states["contrast-return"]).max(2)
    y, x = np.nonzero(delta)
    scale = len(solid) // 480
    dx = abs((x + .5) / scale - 320)
    dy = abs((y + .5) / scale % 96 - 48)
    corner = (dx >= 288) & (dx < 304) & (dy >= 24) & (dy < 40)
    assert delta.max() <= 1 and len(x) <= 5 and corner.all(), (theme, "contrast restoration")
    ratio = minimum_contrast(solid)
    assert ratio >= 7, (theme, "increased contrast", ratio)
    expected = swatches(rgb(CURRENT / "swiftui" / f"{theme}-contrast-normal.png"))
    keys = ["contrast", "contrast-shift"]
    if "developer" in states:
        keys.extend(("developer", "developer-shift"))
        assert np.array_equal(states["developer-reset"], states["normal"]), (theme, "override restoration")
    for key in keys:
        frame = states[key]
        assert abs(swatches(frame) - expected).max() <= 1 and not chart["stripe_contrast"](frame).any()
        for y, (face, _, _) in zip(chart["ROWS"], expected):
            for x in (136, 260, 340, 460, 584):
                assert abs(sample(frame, x, y) - face).max() <= 1, (theme, key, x, y)
    return ratio


def grade(root, scale, live, images=None):
    frames = {theme: {} for theme in chart["THEMES"]}
    if images is None:
        images = {p.stem: p.name for p in sorted(root.glob("*.png"))}
    cache = {}
    for step, file in images.items():
        path = root / file
        theme, state = step.split("-", 1)
        if path not in cache:
            cache[path] = rgb(path)
        frame = cache[path]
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
            error = desktop_error(theme, states)
            assert error <= 3, (theme, "live vs Metal green/coral", error)
            result["metalMaxPatchChannelError"] = error
        else:
            samples = swatches(normal)
            assert np.array_equal(samples, swatches(states["shift"]))
            error = int(abs(samples-chart["reference"](theme)).max())
            assert error <= 1 and not chart["stripe_contrast"](normal).any()
            result = dict(solidRGB=samples[:, :, 0].tolist(), swiftuiMaxChannelError=error)
        if "contrast" in states:
            result["increasedContrastMinRatio"] = increased(theme, states)
        report[theme] = dict(frames=len(states), **result)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("scale", type=int, choices=(1, 2))
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    print(json.dumps(grade(args.root, args.scale, args.live)))
