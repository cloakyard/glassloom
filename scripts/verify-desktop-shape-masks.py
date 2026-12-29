#!/usr/bin/env python3
"""Compare desktop shape coverage and moving striped backdrops to SwiftUI contours."""

import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/desktop-shape-masks"
REF = ROOT / "evidence/verification/glass-shape-masks"
RGB = runpy.run_path(str(ROOT / "scripts/studio_capture.py"))["rgb"]
HOSTS = ("mac", "windows", "linux")
SHAPES = ("ellipse", "uneven", "concentric")
CELL = 160
STEPS = 16


def cells(image, scale):
    """Split horizontal rows without resizing. One 160 pt square per shape."""
    side = CELL * scale
    assert image.ndim == 2 and image.shape[1] == 3 * side and image.shape[0] % side == 0
    return image.reshape(-1, side, 3, side).transpose(0, 2, 1, 3)


def reference(scale):
    metadata = json.loads((REF / "samples.json").read_text())
    layouts = metadata["samples"]
    assert metadata["os"].startswith("Version 27.")
    assert len(layouts) == STEPS and layouts[0] == layouts[-1]
    assert [s["width"] for s in layouts[8:15]] == list(range(96, 124, 4))
    with Image.open(REF / f"swiftui-{scale}.png") as image:
        assert image.size == (480 * scale, STEPS * CELL * scale)
        return cells(np.asarray(image.convert("L")), scale) >= 128


def erode(mask, radius):
    """Return a square erosion, keeping separate cells independent."""
    for axis in (-2, -1):
        # All reference shapes have at least 4 pt clearance from the cell edge.
        result = mask.copy()
        for offset in range(1, radius + 1):
            result &= np.roll(mask, offset, axis=axis)
            result &= np.roll(mask, -offset, axis=axis)
        mask = result
    return mask


def iou(actual, expected):
    both = (actual & expected).sum(axis=(-1, -2))
    either = (actual | expected).sum(axis=(-1, -2))
    assert np.all(either > 0)
    return both / either


def scores(array):
    return {name: round(float(v), 6) for name, v in zip(SHAPES, array, strict=True)}


def contours(frames, target, scale, mode):
    """Grade geometry independently of the selected lens's flat-field brightness."""
    assert mode in ("masks", "opaque")
    assert frames.shape == target.shape
    assert np.array_equal(frames[0], frames[-1]), (mode, "return frame")
    n = 80 * scale
    center = frames[:, :, n-2*scale:n+2*scale, n-2*scale:n+2*scale]
    white = np.median(center, axis=(2, 3), keepdims=True)
    assert np.all(white >= 32), (mode, "missing face")
    observed = frames >= white * 0.5
    overlap = iou(observed, target)
    # Test the changed region alone. A static or lagging corner can otherwise
    # borrow most of its score from a large rectangle common to both states.
    changes = iou(observed[9:15] ^ observed[8:14], target[9:15] ^ target[8:14])
    floor = .995 if mode == "masks" else .99
    for row, col in np.argwhere(overlap < floor):
        raise AssertionError((mode, "overlap", int(row), SHAPES[col], float(overlap[row, col])))
    for step, col in np.argwhere(changes < .90):
        raise AssertionError((mode, "transition", int(step + 8), SHAPES[col], float(changes[step, col])))
    # All accepted differences must be confined to the edge band. Never
    # forgive missing interior pixels, or distant leaks on the backdrop.
    inside = erode(target, 2 * scale)
    outside = erode(~target, 2 * scale)
    assert not np.any(inside & ~observed), (mode, "missing interior")
    assert not np.any(outside & observed), (mode, "leaked coverage")
    band = ~(inside | outside)
    edge_errors = (observed ^ target).sum(axis=(-1, -2)) / band.sum(axis=(-1, -2))
    return {
        "comparisons": int(overlap.size),
        "minimumOverlap": scores(overlap.min(axis=0)),
        "lowestRow": {name: int(k) for name, k in zip(SHAPES, overlap.argmin(axis=0), strict=True)},
        "maxEdgeErrorFraction": scores(edge_errors.max(axis=0)),
        "transitions": int(changes.size),
        "minimumTransitionOverlap": scores(changes.min(axis=0)),
        "restored": True,
    }


def response(first, shifted, target, scale):
    """Measure the face response with an independent, uncovered stripe control."""
    for raw, shift in [(first[3], 0), (shifted[3], 8)]:
        expected = (np.arange(CELL * scale) - shift * scale) % (32 * scale) < 16 * scale
        assert np.all((raw >= 80) == expected), ("stripe phase", shift)
    diff = np.abs(shifted.astype(np.int16) - first)
    # Match the Web sample's center region. It lies inside all three shapes.
    face = diff[:3, :, 62*scale:98*scale, 48*scale:112*scale].mean(axis=(2, 3))
    assert np.all(face[0] > face[1]) and np.all(face[1] > face[2]) and np.all(face[2] > 1), (
        "glass response", face)
    rim = target[0] & ~erode(target[0], 2 * scale)
    edge = (diff[:3] * rim).sum(axis=(2, 3)) / rim.sum(axis=(1, 2))
    assert np.all(edge > 1), ("stale rim", edge)
    return {name: {"interior": scores(face[i]), "innerRim": scores(edge[i])}
            for i, name in enumerate(("clear", "regular", "frosted"))}


def grade(folder):
    host = json.loads((folder / "host.json").read_text(encoding="utf-8-sig"))
    scale = host["scale"]
    assert type(scale) is int and scale in (1, 2)
    assert isinstance(host["os"], str) and host["os"].strip()
    target = reference(scale)

    def read(stem):
        rgb = RGB(folder / f"{stem}.png")
        assert rgb.shape == (640 * scale, 480 * scale, 3), (stem, rgb.shape)
        gray = np.asarray(Image.fromarray(rgb).convert("L"))
        return cells(gray, scale)

    result = {"host": host}
    for mode in ("masks", "opaque"):
        pages = np.concatenate([read(f"{mode}{page}") for page in range(4)])
        result[mode] = contours(pages, target, scale, mode)
    result["response"] = response(read("stripes0"), read("stripes8"), target, scale)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=ARCHIVE)
    parser.add_argument("--host", choices=HOSTS)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    names = [args.host] if args.host else HOSTS
    result = {name: grade(args.captures / name) for name in names}
    if args.check_recorded:
        recorded = json.loads((ARCHIVE / "results.json").read_text())
        for name in names:
            assert result[name] == recorded[name], name
    print(json.dumps(result, indent=2, ensure_ascii=False))
