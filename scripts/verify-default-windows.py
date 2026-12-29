#!/usr/bin/env python3
"""Grade Windows foreground default capsules and key reversals against the SwiftUI boards."""
import argparse
import json
import math
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
WINDOWS = runpy.run_path(str(HERE / "verify-windows-drawing.py"))
MOTION = runpy.run_path(str(HERE / "verify-default-motion.py"))
TURNS = runpy.run_path(str(HERE.parent / "ports/windows/default_shape.py"))["TURNS"]
PROOF = MOTION["PROOF"] / "windows-arm"


def inputs(rows):
    """Measure spacing of the key calls. Settled screenshots cannot measure display latency."""
    previous = -1
    gaps = {}
    for row, (name, keys, _, pause) in zip(rows, TURNS, strict=True):
        assert (row["state"], row["keys"]) == (name, keys), row
        times = row["times"]
        assert len(times) == len(keys), row
        for t in times:
            assert math.isfinite(t) and t > previous, row
            previous = t
        if len(times) > 1:
            gaps[name] = [round((b - a) * 1000, 3) for a, b in zip(times, times[1:])]
            assert min(gaps[name]) >= pause * 1000, row
    assert max(gaps["rapid"]) < 80 <= min(gaps["delayed"]), gaps
    return gaps


def turns(folder, regions, native):
    """Each settled turn must reproduce the whole C-key frame, including the clipping and stripe."""
    trial = folder / "turns"
    access = WINDOWS["check_window"]("shapes", trial, [t[0] for t in TURNS], [520, 352], require_access=True)
    gaps = inputs(json.loads((trial / "inputs.json").read_text()))
    read = MOTION["SHAPES"]["read"]
    previous, index = None, None
    scores = {}
    for name, _, step, _ in TURNS:
        frame = read(trial / f"{name}.png", 1)
        MOTION["SHAPES"]["check_backdrop"](frame, MOTION["OFFSETS"][step])
        assert np.array_equal(frame, read(folder / "clipped" / f"step-{step}.png", 1)), (folder, name, step)
        if previous is not None and index != step:
            lo, hi = sorted([index, step])
            sign = 1 if index < step else -1
            row = scores[name] = {}
            for color, (region, body), column in zip(MOTION["COLORS"], regions, native, strict=True):
                actual = (frame[region] - previous[region])[body]
                expected = sign * column[lo:hi].sum(axis=0)
                score = row[color] = MOTION["response"](actual, expected)
                assert score["beats_frozen"] and score["closer_to_swiftui"], (folder, name, color, score)
        previous, index = frame, step
    return dict(automation=access, gaps_ms=gaps, changes=scores)


def compact_rim(folder, theme, region):
    """Localize the rim error without changing how the full 2 pt band is graded."""
    shapes = MOTION["SHAPES"]
    read, root = shapes["read"], MOTION["ROOT"]
    reference = root / theme / "swiftui"
    mask = read(reference / "mask.png", 2)[region][:, :, 0] > 127
    rim = mask & ~shapes["erode"](mask)
    # One point is two samples on the SwiftUI grid. The mask has a wide margin.
    inner = mask.copy()
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            if dx*dx + dy*dy <= 4:
                inner &= np.roll(mask, (dy, dx), axis=(0, 1))
    current = read(folder / "curves.png", 1)[region]
    delta = current - read(reference / "curves.png", 2)[region]
    errors = {}
    total = abs(delta[rim]).sum()
    for name, band in (("outer_pt", rim & ~inner), ("inner_pt", rim & inner)):
        sample = delta[band]
        errors[name] = dict(pixels=len(sample), mae=round(float(abs(sample).mean()), 3),
                            signed_mean=round(float(sample.mean()), 3),
                            share=round(float(abs(sample).sum() / total), 5) if total else 0)
    changed = {}
    for name, archive in (("server", MOTION["PROOF"] / "windows" / f"shapes-{theme}"),
                          ("x11", root / "linux" / theme / "x11-1")):
        other = read(archive / "curves.png", 1)[region]
        changed[name] = int((current[rim] != other[rim]).any(axis=1).sum())
    return dict(bands=errors, changed_pixels=changed)


def verify(folder, theme):
    standard = WINDOWS["verify"]("shapes", folder, theme, fresh=True)
    # The ARM guest already meets both ellipse stroke targets. Do not inherit
    # the historical Windows Server exception for that separate shape.
    remaining = {"compact_gray/rim"} if theme == "dark" else set()
    assert standard["open_differences"].keys() <= remaining, standard["open_differences"]
    regions, expected, _ = MOTION["reference_frames"](MOTION["ROOT"], theme)
    motion = MOTION["board"](folder, 1, False, regions, expected)
    failures = list(MOTION["issues"]({theme: {"windows": motion}}))
    assert not failures, failures
    return dict(standard=standard, motion=motion, reversals=turns(folder, regions, expected),
                compact_gray=compact_rim(folder, theme, regions[0][0]))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run the grader with Python assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, default=PROOF)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--require-targets", action="store_true", help="also fail on known SwiftUI differences")
    args = parser.parse_args()
    for theme in ("light", "dark"):
        folder = args.capture / f"shapes-{theme}"
        report = verify(folder, theme)
        path = folder / "results.json"
        if args.check_recorded:
            assert report == json.loads(path.read_text()), path
        else:
            path.write_text(json.dumps(report, indent=2) + "\n")
        differences = report["standard"]["open_differences"]
        print(theme, "replayed", len(TURNS), "reversal poses, open differences", differences)
        if args.require_targets:
            assert not differences, differences
