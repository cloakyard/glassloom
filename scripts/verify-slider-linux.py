#!/usr/bin/env python3
"""Verify the public slider through the AT-SPI value and the painted thumb."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
from PIL import Image


def silhouette(path, name, scale):
    with Image.open(path/f"{name}.png") as image:
        assert image.size == (360*scale, 200*scale)
        pixels = np.asarray(image.convert("RGB"), dtype=int)
    # A horizontal cut above the ticks and inside the focus ring isolates the lens.
    row = pixels[86*scale, 52*scale:308*scale]
    background = np.median(row[:8*scale], axis=0)
    xs = np.where(np.max(np.abs(row-background), axis=1) > 15)[0]
    assert len(xs), (path, name)
    center = 52 + float(xs[0]+xs[-1]+1)/(2*scale)
    width = float(xs[-1]+1-xs[0])/scale
    # Wayland can composite a hand cursor from y=90 down. Inspect only the upper half.
    white = int((pixels[78*scale:90*scale].min(axis=-1) >= 245).sum())/scale**2
    return center, width, white


def measure(path, name, scale, value):
    center, width, white = silhouette(path, name, scale)
    assert abs(center-(55+2.5*value)) <= 1, (path, name, center)
    return center, width, white


def motion(path, scale):
    trace = json.loads((path/"motion.json").read_text())
    result = {}
    for event, direction, value in zip(trace["samples"], ["left", "right"], [20, 60], strict=True):
        assert event["direction"] == direction and event["value"] == value
        moves = event["moves"]
        assert len(moves) == 10 and moves[-1] == 0 and np.all((np.diff(moves) > 0) & (np.diff(moves) < 60))
        widths = []
        last = 0
        for i, ((start, end), target) in enumerate(zip(event["shots"], [32, 60, 155, 205, 440], strict=True)):
            assert last <= start < end and target - 1 <= start <= target + 60, (path, start, end)
            last = end
            _, width, white = measure(path, f"{direction}-{i}", scale, value)
            assert white < 10
            widths.append(width)
        held = widths[-1]
        assert 24 <= held <= 27 and max(widths[:2]) >= held + 1, (path, "missing stretch", widths)
        assert min(widths[2:4]) <= held - 1, (path, "missing recoil", widths)
        result[direction] = dict(value=value, width_pt=widths, capture_intervals_ms=event["shots"])
    _, width, white = measure(path, "settled", scale, 60)
    assert trace["value"] == 60 and 15 <= width <= 20 and white >= 80
    return dict(drags=result, released_width_pt=width)


def pointer_steps(path, backend, scale):
    trace = json.loads((path/"pointer.json").read_text())
    assert trace["backend"] == backend and trace["scale"] == scale
    expected = [("press", 75), ("reverse", 30), ("past-right", 100), ("past-left", 0),
                ("return", 35), ("escape", 35), ("late-move", 35), ("late-up", 35),
                ("repress", 80), ("outside", 60), ("release", 60), ("idle-move", 60)]
    assert [(e["event"], e["value"]) for e in trace["events"]] == expected
    assert all(e["focused"] for e in trace["events"])
    frames = {}
    for name, value in expected:
        if name not in ("press", "return", "escape", "late-up", "release", "idle-move"):
            continue
        center, width, white = measure(path, name, scale, value)
        if name in ("press", "return"):
            assert 22 <= width <= 27 and white < 10, (path, name, width, white)
        else:
            assert 15 <= width <= 20 and white >= 80, (path, name, width, white)
        frames[name] = dict(center_x_pt=center, width_at_cut_pt=width, upper_white_area_pt2=white)
    return dict(events=trace["events"], frames=frames)


def verify(root, appearance):
    result = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            adapter = next(line.split("=", 1)[1].strip() for line in (path/"vulkan.txt").read_text().splitlines()
                           if "deviceName" in line)
            steps = {}
            for name, expected in (("initial", 50), ("snapped", 75), ("minimum", 0),
                                   ("step", 5), ("maximum", 100), ("back", 95)):
                state = json.loads((path/f"{name}.json").read_text())
                assert state["limits"] == [0, 100, 5] and state["value"] == expected
                assert state["role"] == "slider" and state["label"] == "Glass strength"
                if name not in ("initial", "snapped"):
                    assert state["focused"], (path, name, state)
                with Image.open(path/f"{name}.png") as image:
                    assert image.width == 360*scale
                    pixels = np.asarray(image.convert("RGB"))
                # The thumb is the only white object on the middle band.
                band = pixels[78*scale:105*scale]
                ys, xs = np.where(np.min(band, axis=2) >= 245)
                assert len(xs) >= 150*scale**2, (path, name)
                x = float(xs.min()+xs.max()+1)/(2*scale)
                assert abs(x-(55+expected*2.5)) <= 1, (path, name, x)
                steps[name] = dict(value=expected, focused=state["focused"], center_x_pt=x)
            result[path.name] = dict(adapter=adapter, steps=steps, pointer=pointer_steps(path, backend, scale),
                                     motion=motion(path, scale))
    return dict(appearance=appearance, role="slider", limits=[0, 100], step=5, requested=73, runs=result)


def compare_pixels(root, control):
    """Compare resting states only. Motion is graded on each run's own clock."""
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            for name in ("initial", "snapped", "minimum", "step", "maximum", "back", "settled"):
                path = Path(f"{backend}-{scale}") / f"{name}.png"
                with Image.open(root / path) as actual, Image.open(control / path) as expected:
                    if actual.size != (360 * scale, 200 * scale) or not np.array_equal(
                            np.asarray(actual.convert("RGB")), np.asarray(expected.convert("RGB"))):
                        raise ValueError(f"Packaged slider differs from the preview at {root / path}")
    print("Matched all 28 resting slider images against the pinned preview")


def stable_results(report):
    """Compare two independently graded runs without equating their clocks."""
    stable = deepcopy(report)
    for run in stable["runs"].values():
        for drag in run["motion"]["drags"].values():
            del drag["capture_intervals_ms"]
            # motion() checks the stretch and recoil against each run's hold.
            drag["width_pt"] = drag["width_pt"][-1:]
        for phase in ("press", "return"):
            # pointer_steps() already checks held width and white area.
            del run["pointer"]["frames"][phase]["width_at_cut_pt"]
    return stable


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("appearance", choices=["light", "dark"])
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--compare-installed", type=Path, help="Reference report for a fresh installation")
    parser.add_argument("--compare-pixels", type=Path, help="Same-appearance preview window captures")
    args = parser.parse_args()
    report = verify(args.root, args.appearance)
    if args.compare_pixels:
        compare_pixels(args.root, args.compare_pixels)
    if args.compare_installed:
        expected = json.loads(args.compare_installed.read_text())
        assert stable_results(report) == stable_results(expected), "Installed slider behavior changed"
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    print("Verified slider range, AT-SPI set, keyboard focus, drag interruption, stretch, recoil and outside release in four Linux windows")
