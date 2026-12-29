#!/usr/bin/env python3
"""Compare desktop shape coverage and moving striped backdrops to SwiftUI contours."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/desktop-shape-masks"
REF = ROOT / "evidence/verification/glass-shape-masks"
RGB = runpy.run_path(str(ROOT / "scripts/studio_capture.py"))["rgb"]
HOSTS = ("mac", "mac-dark", "windows", "linux")
SHAPES = ("ellipse", "uneven", "concentric")
CELL = 160
STEPS = 16


def cells(image, scale):
    """Split horizontal rows without resizing. One 160 pt square per shape."""
    side = CELL * scale
    assert image.ndim == 2 and image.shape[1] == 3 * side and image.shape[0] % side == 0
    return image.reshape(-1, side, 3, side).transpose(0, 2, 1, 3)


def reference_pixels(scale):
    metadata = json.loads((REF / "samples.json").read_text())
    layouts = metadata["samples"]
    assert metadata["os"].startswith("Version 27.")
    assert len(layouts) == STEPS and layouts[0] == layouts[-1]
    assert [s["width"] for s in layouts[8:15]] == list(range(96, 124, 4))
    with Image.open(REF / f"swiftui-{scale}.png") as image:
        assert image.size == (480 * scale, STEPS * CELL * scale)
        return cells(np.asarray(image.convert("L")), scale)


def reference(scale):
    return reference_pixels(scale) >= 128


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


def coverage_error(actual, native, target, scale):
    # The total absolute coverage difference is an area, expressed in pixels.
    # Divide by the grid perimeter (all horizontal and vertical crossings),
    # then by display scale, for a mean equivalent strip width in points.
    # Include the entire raster, including all half-covered pixels.
    perimeter = sum(np.count_nonzero(np.diff(target, axis=axis), axis=(-1, -2))
                    for axis in (-1, -2))
    assert np.all(perimeter > 0)
    return abs(actual - native).sum(axis=(-1, -2), dtype=np.float64) / (perimeter * scale)


def matrix(values):
    return values.round(6).tolist()


def contours(frames, target, scale, mode, hits=None, *, native=None, dark_separator=False):
    """Grade geometry independently of the selected lens's flat-field brightness."""
    assert mode in ("masks", "opaque", "hits")
    assert frames.shape == target.shape
    # The macOS dark title separator covers exactly one scanline of every
    # captured page. Verify that line separately. Keep it in all mask tests.
    separator = dark_separator and np.all(frames[::4, :, 0] == 18) and np.all(frames[-1, :, 0] == 0)
    first_line = int(separator)
    assert np.array_equal(frames[0, :, first_line:], frames[-1, :, first_line:]), (mode, "return frame")
    n = 80 * scale
    center = frames[:, :, n-2*scale:n+2*scale, n-2*scale:n+2*scale]
    white = np.median(center, axis=(2, 3), keepdims=True)
    assert np.all(white >= 32), (mode, "missing face")
    observed = frames >= white * 0.5
    assert np.array_equal(observed[0], observed[-1]), (mode, "return mask")
    overlap = iou(observed, target)
    # Test the changed region alone. A static or lagging corner can otherwise
    # borrow most of its score from a large rectangle common to both states.
    changes = iou(observed[9:15] ^ observed[8:14], target[9:15] ^ target[8:14])
    floor = .99 if mode == "opaque" else .995
    if native is None:
        native = target.astype(np.float32)
    actual = np.minimum(1., frames.astype(np.float32) / white.astype(np.float32))
    residual = coverage_error(actual, native, target, scale)

    # Retain the unmodified threshold scores. In a 4-sample render exactly
    # two covered samples map to 128. Resolve the uncertainty symmetrically:
    # remove a pixel from the binary decision only if BOTH coverage levels
    # round to 2/4. A solid pixel against a half-filled pixel still fails.
    tied = (abs(actual - .5) < .125) & (abs(native - .5) < .125)
    assert tied.mean(axis=(2, 3)).max() <= .01, (mode, "too many ties")
    decisive = iou(observed & ~tied, target & ~tied)
    valid = ~(tied[8:14] | tied[9:15])
    motion = iou((observed[9:15] ^ observed[8:14]) & valid,
                 (target[9:15] ^ target[8:14]) & valid)
    for row, col in np.argwhere(decisive < floor):
        raise AssertionError((mode, "overlap", int(row), SHAPES[col], float(decisive[row, col])))
    for step, col in np.argwhere(motion < .90):
        raise AssertionError((mode, "transition", int(step + 8), SHAPES[col], float(motion[step, col])))
    if mode != "hits":
        assert np.all(residual <= .125), (mode, "fractional coverage", residual.max(axis=0))
    # All accepted differences must be confined to the edge band. Never
    # forgive missing interior pixels, or distant leaks on the backdrop.
    inside = erode(target, 2 * scale)
    outside = erode(~target, 2 * scale)
    assert not np.any(inside & ~observed), (mode, "missing interior")
    assert not np.any(outside & observed), (mode, "leaked coverage")
    assert not np.any((observed ^ target) & (erode(target, 1) | erode(~target, 1))), (mode, "distant edge")
    band = ~(inside | outside)
    edge_errors = (observed ^ target).sum(axis=(-1, -2)) / band.sum(axis=(-1, -2))
    result = {
        "comparisons": int(overlap.size),
        "minimumOverlap": scores(overlap.min(axis=0)),
        "overlapByRow": matrix(overlap),
        "minimumDecisiveOverlap": scores(decisive.min(axis=0)),
        "maximumTiedPixels": scores(tied.sum(axis=(2, 3)).max(axis=0)),
        "lowestRow": {name: int(k) for name, k in zip(SHAPES, overlap.argmin(axis=0), strict=True)},
        "maxEdgeErrorFraction": scores(edge_errors.max(axis=0)),
        "transitions": int(changes.size),
        "minimumTransitionOverlap": scores(changes.min(axis=0)),
        "transitionOverlapByStep": matrix(changes),
        "minimumDecisiveTransition": scores(motion.min(axis=0)),
        "restored": True,
        "separatorLines": first_line,
    }
    if mode != "hits":
        result["maximumCoverageErrorPt"] = scores(residual.max(axis=0))
    if hits is not None:
        # Independently compare the submitted pixels with the shared Rust hit
        # predicate. A shape must not create invisible targets around the rim.
        match = iou(observed, hits)
        reliable = iou(observed & ~tied, hits & ~tied)
        assert reliable.min() >= floor, (mode, "hit registration", reliable.min(axis=0))
        result["minimumHitRegistration"] = scores(match.min(axis=0))
        result["hitRegistrationByRow"] = matrix(match)
        result["minimumDecisiveHitRegistration"] = scores(reliable.min(axis=0))
    return result


def containment(folder, scale):
    with Image.open(folder / f"contains-{scale}.png") as image:
        assert image.mode == "L" and image.size == (480 * scale, STEPS * CELL * scale)
        frames = cells(np.asarray(image), scale)
    assert np.all((frames == 0) | (frames == 255)), "nonbinary hit field"
    return frames


def grade_hits(folder):
    by_scale = {}
    for scale in (1, 2):
        target = reference(scale)
        frames = containment(folder, scale)
        result = contours(frames, target, scale, "hits")
        result["points"] = frames.size
        result["disagreements"] = int(np.count_nonzero((frames == 255) ^ target))
        by_scale[str(scale)] = result
    return by_scale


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
    # A dimmed rectangle could track the stripes too. Check the footprint
    # against each native silhouette, using the uncovered row as a control.
    visible = []
    for frame in (first, shifted):
        visible.append(iou(abs(frame[:3].astype(np.int16) - frame[3]) > 4, target[0]))
    footprint = np.minimum(*visible)
    assert np.all(footprint >= .90), ("stripe footprint", footprint)
    return {name: {"interior": scores(face[i]), "innerRim": scores(edge[i]), "footprint": scores(footprint[i])}
            for i, name in enumerate(("clear", "regular", "frosted"))}


def grade(folder, *, hits_folder=None):
    host = json.loads((folder / "host.json").read_text(encoding="utf-8-sig"))
    scale = host["scale"]
    assert type(scale) is int and scale in (1, 2)
    assert isinstance(host["os"], str) and host["os"].strip()
    native = reference_pixels(scale)
    target = native >= 128

    def read(stem):
        rgb = RGB(folder / f"{stem}.png")
        assert rgb.shape in ((640 * scale, 480 * scale, 3), (704 * scale, 480 * scale, 3)), (stem, rgb.shape)
        # Some drivers capture the keyboard controls below the shape board.
        gray = np.asarray(Image.fromarray(rgb[:640 * scale]).convert("L"))
        return cells(gray, scale)

    hits = None if hits_folder is None else containment(hits_folder, scale) == 255
    result = {"host": host}
    for mode in ("masks", "opaque"):
        pages = np.concatenate([read(f"{mode}{page}") for page in range(4)])
        result[mode] = contours(pages, target, scale, mode, hits, native=native.astype(np.float32)/255, dark_separator=(
            "macOS" in host["os"] and host.get("appearance") == "dark" and scale == 2))
    result["response"] = response(read("stripes0"), read("stripes8"), target, scale)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=ARCHIVE)
    parser.add_argument("--host", choices=(*HOSTS, "hits"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so evidence checks are active")
    names = [args.host] if args.host else ("hits", *HOSTS)
    hits = args.captures / "hits"
    result = {}
    for name in names:
        if name == "hits":
            result[name] = grade_hits(hits)
        else:
            result[name] = grade(args.captures / name, hits_folder=hits if hits.exists() else None)
    if args.check_recorded:
        recorded = json.loads((ARCHIVE / "results.json").read_text())
        for name in names:
            assert result[name] == recorded[name], name
    print(json.dumps(result, indent=2, ensure_ascii=False))
