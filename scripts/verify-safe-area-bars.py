#!/usr/bin/env python3
"""Check the shared 720 x 400 desktop scroll bars app through 23 states."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evidence/verification/safe-area"
BARS = runpy.run_path(str(ROOT / "scripts/verify-scroll-bars.py"))
STEPS = [line.split(":")[0] for line in (ROOT / "ports/safe_area.steps").read_text().splitlines()]


def reference_shifts():
    """Transfer physical shifts from SwiftUI, whose viewport and items are smaller."""
    shifts = {}
    for direction in ("ltr", "rtl"):
        path = STUDY / "swiftui" / f"{direction}.json"
        native = json.loads(path.read_text())
        frames = {state["step"]: state["frames"] for state in native["states"]}
        before, after = frames["middle"], frames["expanded"]
        assert [after[k][2] - before[k][2] for k in ("hStart", "hEnd")] == [32, 24]
        shifts[direction] = ((after["h8"][0] - after["hpane"][0]) -
                             (before["h8"][0] - before["hpane"][0]))
    return shifts


def states(folder, system):
    if system == "linux":
        tree = json.loads((folder / "tree.json").read_text())
        assert [row["step"] for row in tree] == STEPS
        for row in tree:
            BARS["check_access"](row["step"], row["controls"], 0)
            assert sorted(control["role"] for control in row["controls"]) == ["button", "button"]
    else:
        rows = json.loads((folder / "observations.json").read_text())["states"]
        assert [row["state"] for row in rows] == STEPS
        for row in rows:
            assert row["title"] == "Color samples" and row["windows"] == 1
            assert row["size"] == [720, 400] and row["dpi"] == 96
        assert len({row["window"] for row in rows}) == 1
    for step in STEPS:
        yield step, BARS["rgb"](folder / (step + ".png"))


def measure_button(frame, x, step, name):
    # Compare a narrow strip of the upper rim with the background 4 px
    # above. Both samples avoid labels and the swatches have no vertical
    # gradient. This stays independent of the font and adaptive ink.
    region = frame[179:189, x-45:x+45].astype(int)
    edge = np.max(abs(region[4:] - region[:-4]), axis=(0, 2))
    xs = np.flatnonzero(edge > 4)
    assert len(xs) >= 28 and np.diff(xs).max() <= 2, (step, name, xs)
    center = (xs[0] + xs[-1] + 1) / 2 + x - 45
    assert abs(center - x) <= 2, (step, name, center, x)
    return abs(center - x), xs[-1] - xs[0] + 1


def compare(folder, system, theme):
    """Read the exposed swatches and locate both pinned controls."""
    shifts = reference_shifts()
    assert len(STEPS) == len(set(STEPS)) == 23
    pixels = 0
    centers = {}
    errors = []
    for step, frame in states(folder, system):
        assert frame.shape == (400, 720, 3), (step, frame.shape)
        if step == "start":
            # First vertical row, immediately below the 56 pt palette.
            assert np.max(abs(frame[72, 150] - BARS["PALETTE"][0])) <= 3
            base = 30 if theme == "dark" else 255
            assert np.max(abs(frame[10, 30].astype(int) - base)) <= 3, (folder, theme)
            continue
        rtl = step.startswith("rtl")
        phase = step.removeprefix("rtl-")
        wide = phase in ("wide", "expanded", "center", "end", "eager-wide")
        leading, trailing = (128, 120) if wide else (96, 96)
        left, right = (trailing, leading) if rtl else (leading, trailing)
        widths = {}
        for name, x in (("Details", leading // 2), ("Top", 720 - trailing // 2)):
            error, widths[name] = measure_button(frame, 720 - x if rtl else x, step, name)
            errors.append(error)
        # A mirrored row with unswapped controls has the same two centers.
        assert widths["Details"] > widths["Top"], (step, widths)
        if phase in ("middle", "expanded", "center"):
            index = 16
            target = (left + 720 - right - 120) // 2
            if phase == "expanded":
                target = 300 + shifts["rtl" if rtl else "ltr"]
        elif phase in ("end", "contract"):
            index = 47
            target = left if rtl else 720 - right - 120
        else:
            index = 0
            target = 720 - right - 120 if rtl else left
        x = np.arange(left, 720 - right)
        indices = index + (-1 if rtl else 1) * ((x - target) // 120)
        assert indices.min() >= 0 and indices.max() <= 47
        expected = BARS["PALETTE"][indices % 6]
        for y in (70, 310):
            actual = frame[y, x].astype(int)
            bad = np.max(abs(actual - expected), axis=1) > 3
            assert not bad.any(), (folder, step, y, x[bad][:8], actual[bad][:1], expected[bad][:1])
            pixels += len(x)
        if index == 16:
            centers[step] = target
    return dict(states=len(STEPS), sampledPixels=pixels, buttonCenters=len(errors),
                maxCenterError=float(max(errors)), item16Left=centers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", choices=("linux", "windows"))
    parser.add_argument("root", type=Path, nargs="?", help="capture directory with light/ and dark/")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O")
    for theme in ("light", "dark"):
        folder = (args.root or STUDY / args.system) / theme
        print(theme, json.dumps(compare(folder, args.system, theme)))
