#!/usr/bin/env python3
"""Grade automatic corner inheritance against independent SwiftUI silhouettes."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

SCRIPTS = Path(__file__).resolve().parent
STUDY = SCRIPTS.parent / "evidence/verification/inherited-corners"
SHAPES = runpy.run_path(str(SCRIPTS / "verify-desktop-shape-masks.py"))
HOSTS = ("mac", "mac-dark", "windows", "linux")
COLUMNS = ("outer", "nested", "rtl")
DELTAS = (0, 4, 12, 22, 28, 24, 16, 8, 4, 0, 0, 0)
MOVES = 9


def reference(scale):
    directory = STUDY / "swiftui"
    metadata = json.loads((directory / "samples.json").read_text())
    assert metadata["os"].startswith("Version 27.")
    assert metadata["appearances"] == ["light", "dark"]
    assert metadata["samples"] == [
        {"delta": d, "inner": 48 - d} if 1 <= i <= 8 else {"delta": d}
        for i, d in enumerate(DELTAS)
    ]
    with Image.open(directory / f"swiftui-{scale}.png") as image:
        assert image.size == (480 * scale, 160 * scale * len(DELTAS))
        samples = SHAPES["cells"](np.asarray(image.convert("L")), scale)
    for i in (9, 10, 11):
        assert np.array_equal(samples[0], samples[i]), "SwiftUI return"
    assert np.array_equal(samples[1], samples[8]), "SwiftUI reversal return"
    return samples


def scores(array):
    return dict(zip(COLUMNS, array.round(6).tolist(), strict=True))


def verify_steps(actual, native, valid):
    # Compare only the changing pixels. The central rectangle otherwise
    # dominates IoU and can hide a corner that never updated.
    def changes(mask):
        return mask[:MOVES] ^ mask[1 : MOVES + 1]

    def signed_area_delta(field):
        area = field[: MOVES + 1].sum(axis=(-2, -1), dtype=np.float64)
        return np.diff(area, axis=0)

    measured = changes(actual >= 0.5)
    expected = changes(native >= 0.5)
    reliable = valid[:MOVES] & valid[1 : MOVES + 1]
    raw = SHAPES["iou"](measured, expected)
    motion = SHAPES["iou"](measured & reliable, expected & reliable)
    ratio = signed_area_delta(actual) / signed_area_delta(native)
    assert np.all(abs(ratio - 1) <= 0.1), ("signed area change", ratio)
    assert np.all(motion >= 0.9), ("changed region", motion)
    return {
        "changes": int(raw.size),
        "minimumChangeOverlap": scores(raw.min(axis=0)),
        "minimumDecisiveChangeOverlap": scores(motion.min(axis=0)),
        "changeOverlapByStep": raw.round(6).tolist(),
        "signedAreaRatioByStep": ratio.round(6).tolist(),
    }


def contours(samples, native_pixels, scale, *, live, dark):
    assert samples.shape == native_pixels.shape
    for index in (9, 10, 11):
        assert np.array_equal(samples[index], samples[0]), ("restoration", index)
    assert np.array_equal(samples[1], samples[8]), "reversal return"

    # Reject a solid stand-in in the live row. The same Frosted flat-field
    # calibration is used in the desktop shape mask study.
    n = 80 * scale
    centers = samples[
        :, :, n - 2 * scale : n + 2 * scale, n - 2 * scale : n + 2 * scale
    ]
    white = (105 if dark else 244) if live else 255
    assert np.all(abs(centers.astype(np.int16) - white) <= 2), ("center level", white)
    actual = np.minimum(1.0, samples / np.median(centers, axis=(-2, -1), keepdims=True))
    native = native_pixels / 255
    target = native >= 0.5
    observed = actual >= 0.5
    outside_band = SHAPES["erode"](target, 1) | SHAPES["erode"](~target, 1)
    assert not np.any(outside_band & (target ^ observed)), "difference beyond one pixel"
    # Keep the raw result. A pixel can be omitted from the decisive binary
    # comparison only when both images round to exactly two of four samples.
    tied = (abs(actual - 0.5) < 0.125) & (abs(native - 0.5) < 0.125)
    assert np.all(tied.mean(axis=(-1, -2)) <= 0.01), "too many ties"
    raw = SHAPES["iou"](observed, target)
    decisive = SHAPES["iou"](observed & ~tied, target & ~tied)
    assert np.all(decisive >= (0.995 if live else 0.99)), ("decisive overlap", decisive)
    error = SHAPES["coverage_error"](actual, native, target, scale)
    assert np.all(error <= 0.125), ("fractional coverage", error)
    return {
        "masks": int(raw.size),
        "minimumOverlap": scores(raw.min(axis=0)),
        "minimumDecisiveOverlap": scores(decisive.min(axis=0)),
        "maximumCoverageErrorPt": scores(error.max(axis=0)),
        "overlapByStep": raw.round(6).tolist(),
        **verify_steps(actual, native, ~tied),
    }


def grade(folder, host):
    meta = json.loads((folder / "host.json").read_text(encoding="utf-8-sig"))
    scale = meta["scale"]
    assert type(scale) is int and scale == (2 if host.startswith("mac") else 1)
    assert meta["os"].strip()
    dark = host == "mac-dark"
    if host.startswith("mac"):
        assert meta["appearance"] == ("dark" if dark else "light")

    def read(stem):
        frame = SHAPES["RGB"](folder / f"{stem}.png")
        assert frame.shape == (384 * scale, 480 * scale, 3), (stem, frame.shape)
        # Buttons below the drawing area have their own focus and input checks.
        board = frame[: 320 * scale]
        assert np.ptp(board, axis=-1).max() == 0, (stem, "color leak")
        return board[:, :, 1]

    images = np.stack([read(f"frame{i}") for i in range(len(DELTAS))])
    assert np.array_equal(images[0], read("restore")), "return frame"
    native = reference(scale)
    top, bottom = np.split(images, 2, axis=1)

    def cells(row):
        return SHAPES["cells"](row.reshape(-1, 480 * scale), scale)

    return {
        "host": meta,
        "solid": contours(cells(top), native, scale, live=False, dark=dark),
        "live": contours(cells(bottom), native, scale, live=True, dark=dark),
        "restored": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=STUDY)
    parser.add_argument("--host", choices=HOSTS)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so evidence checks are active")
    hosts = [args.host] if args.host else HOSTS
    results = {name: grade(args.captures / name, name) for name in hosts}
    if args.check_recorded:
        recorded = json.loads((STUDY / "results.json").read_text())
        assert set(recorded) == set(HOSTS)
        for name in hosts:
            assert results[name] == recorded[name], name
    print(json.dumps(results, indent=2, ensure_ascii=False))
