#!/usr/bin/env python3
"""Compare the horizontal Web stepper with the iPhone and iPad SwiftUI fixtures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/stepper"


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=float)


def geometry(image, scale):
    """Face size and color, divider color and half-contrast bounds relative to center."""
    y, x = np.array(image.shape[:2]) // 2
    face = image[y, x - 6 * scale]
    foreground = abs(image[:, :, 0] - image[0, 0, 0]) > 7
    size = (foreground[y].sum() / scale, foreground[:, x + 6 * scale].sum() / scale)
    contrast = abs((image - face).mean(axis=2))
    bounds = []
    for left, right in [(-37, -12), (-2, 2), (12, 37)]:
        patch = contrast[y-13*scale:y+13*scale, x+left*scale:x+right*scale]
        rows, cols = np.nonzero(patch > patch.max() / 2)
        bounds.append([left + (cols.min()+cols.max()+1)/(2*scale),
                       -13 + (rows.min()+rows.max()+1)/(2*scale),
                       (np.ptp(cols)+1)/scale, (np.ptp(rows)+1)/scale])
    return size, face, image[y, x], np.array(bounds)


def symbol_error(image, target):
    # Fixed 17 × 17 pt crops at 2×, retaining all registration and color errors.
    def crops(frame):
        y, x = np.array(frame.shape[:2]) // 2
        return np.stack([frame[y-17:y+17, cx-17:cx+17] for cx in (x-47, x+47)])
    return abs(crops(image) - crops(target)).mean()


def check_strokes(folder, rest):
    y, x = np.array(rest.shape[:2]) // 2
    # At 2× the minus has four rows of ink. Its first column is rounded.
    tip = abs(rest[y-2:y+2, x-60, 0] - rest[y, x-12, 0])
    assert min(tip[1:3]) > max(tip[0], tip[3]) + 60, folder
    for state in ("rest", "limit"):
        image = rest if state == "rest" else pixels(folder / "limit.png")
        center = image[y-10:y+11, x+47, 0]
        # The vertical stroke stays continuous through the intersection.
        assert np.ptp(center) <= 2, (folder, state, center)
        contrast = abs(center.mean() - rest[y, x-12, 0])
        if state == "rest":
            assert contrast > 225, folder
        else:
            assert 90 <= contrast <= 100, folder


def check_input(path):
    trace = json.loads(path.read_text())
    left, right = trace["boxes"]
    assert all(b["width"] >= 44 and b["height"] >= 44 for b in (left, right)), path
    assert left["x"] + left["width"] == right["x"] and left["y"] == right["y"], path
    expected = {
        "rest": 10, "increment": 12, "decrement": 10, "focus": 10, "space": 8, "enter": 10,
        "down": 12, "limit": 20, "release": 20, "blocked-high": 20, "touch": 18,
        "blocked-low": 0, "before-disable": 12, "disabled": 12, "recovery": 12,
    }
    assert list(trace["states"]) == list(expected), path
    for key, value in expected.items():
        state = trace["states"][key]
        assert state["value"] == value, (path, key)
        disabled = [True, True] if key == "disabled" else [value == 0, value == 20]
        assert state["disabled"] == disabled, (path, key)
        assert state["held"] == ("plus" if key in ("down", "before-disable") else ""), (path, key)
        if key in ("focus", "space", "blocked-low"):
            assert state["focus"] == "minus", (path, key)
        if key in ("enter", "down", "limit", "release", "blocked-high", "before-disable"):
            assert state["focus"] == "plus", (path, key)
        changes = []
        if key == "limit":
            changes = [14, 16, 18, 20]
        elif key in ("increment", "decrement", "space", "enter", "down", "touch",
                     "before-disable", "recovery"):
            changes = [value]
        assert state["events"] == [[event, v] for v in changes for event in ("input", "change")], (path, key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-dir", type=Path, default=ROOT / "web",
                        help="Replay output from site/scripts/test-stepper-parity.mjs")
    web_dir = parser.parse_args().web_dir
    errors = []
    native = json.loads((ROOT / "mobile/results.json").read_text())
    for theme in ("light", "dark"):
        references = []
        for model in ("iPhone", "iPad"):
            test = native[model][theme]
            assert test["stepper"]["bounds"][2:] == [93, 32]
            assert [test["stepper"]["value"], test["afterIncrement"], test["afterDecrement"]] == ["10", "12", "10"]
            for action in ("increment", "decrement"):
                assert test[action]["enabled"] and test[action]["hittable"]
                assert test[action]["bounds"][2:] == [46.5, 32]
            reference = geometry(pixels(ROOT / f"mobile/{model}-{theme}.png"), test["scale"])
            assert reference[0] == (93, 32) and list(reference[3][1, 2:]) == [1, 24]
            references.append(reference)

        tablet = pixels(ROOT / f"mobile/iPad-{theme}.png")
        for engine in ("chromium", "firefox", "webkit"):
            folder = web_dir / engine / theme
            check_input(folder / "trace.json")
            rest = pixels(folder / "rest.png")
            size, face, divider, bounds = geometry(rest, 2)
            old = pixels(ROOT / "web" / engine / theme / "before.png")
            before = geometry(old, 2)[3]
            check_strokes(folder, rest)
            errors.append((symbol_error(old, tablet), symbol_error(rest, tablet)))
            assert errors[-1][1] < errors[-1][0] and errors[-1][1] <= 13, folder
            for target, fill, line, symbols in references:
                assert size == target and np.array_equal(face, fill), folder
                assert abs(divider-line).max() <= 2, folder
                assert (abs(bounds-symbols) <= [.5, .5, 1, 1]).all(), (folder, bounds)
                assert bounds[1, 3] == symbols[1, 3] > before[1, 3], folder
                assert abs(bounds-symbols).mean() < abs(before-symbols).mean(), folder
            # The ring extends above the 32 pt face only after keyboard traversal.
            top = len(rest)//2 - 32
            def ring(state):
                delta = abs(pixels(folder / f"{state}.png") - rest)[:top]
                return (delta.max(axis=2) > 20).sum(), delta.sum()

            count, ink = ring("focus")
            assert count > 100 and ring("down")[0] == 0, folder
            # Same ring moves to the other half, even when aria-disabled at 20.
            assert .98 <= ring("limit")[1] / ink <= 1.02, folder
    old, current = np.mean(errors, axis=0)
    print(f"Web symbol crops vs iPad, RGB mean absolute error {old:.2f} → {current:.2f} out of 255")
    print("Web Stepper passed 12 native comparisons and 90 input states across three engines.")


if __name__ == "__main__":
    main()
