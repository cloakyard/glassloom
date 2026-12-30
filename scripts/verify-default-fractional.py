#!/usr/bin/env python3
"""Regrade the signed RGB response of moving default lenses against SwiftUI."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

MOTION = runpy.run_path(str(Path(__file__).with_name("verify-default-motion.py")))
ROOT = MOTION["PROOF"]
HERE = ROOT / "fractional"
STEPS = [*range(9), *range(7, -9, -1), *range(-7, 1)]
AXES = {"x": (1, 0), "y": (0, 1), "xy": (1, 1)}
SOURCES = {"apple": "apple", "metal": "metal", "windows": "windows/first/sweep",
           "ungated": "windows/second/sweep"}
THEMES = ("light", "dark")


def digest(pixels):
    return hashlib.sha256(pixels.tobytes()).hexdigest()


def tag(index):
    return [64, 16 + 6 * index, 192]


def timing(trace, theme, ungated):
    assert trace["theme"] == theme and trace["arch"] == "ARM64" and trace["dpi"] == 96
    assert trace.get("ungated", False) is ungated and trace["windows"].startswith("10.")
    assert len(bytes.fromhex(trace["binary"])) == 32 and len(trace["steps"]) == len(STEPS)
    previous, elapsed, retries = 0, [], []
    for i, entry in enumerate(trace["steps"]):
        sent, reads = entry["sent"], entry["reads"]
        assert len(bytes.fromhex(entry["digest"])) == 32 and reads
        assert previous <= sent
        previous = sent
        for j, (before, flushed, end, rgb) in enumerate(reads):
            assert previous <= before <= flushed <= end
            previous = end
            last = j == len(reads) - 1
            assert (i or last) and rgb == tag(i if last else i - 1), (theme, i, j, rgb)
        previous = entry["settled"]
        assert math.isfinite(previous) and previous - end >= 80
        if i:  # Step zero was already visible before the timer started.
            elapsed.append(end - sent)
            retries.append(len(reads) - 1)
    return dict(commands=len(elapsed), stale_first_reads=sum(x > 0 for x in retries),
                stale_reads=sum(retries), median_ms=round(float(np.median(elapsed)), 3),
                p95_ms=round(float(np.percentile(elapsed, 95)), 3))


def conditions(data, theme, apple, *, axes=AXES):
    assert data["quarterSteps"] == STEPS and data["axes"] == list(axes)
    assert data["keyWindow"] and data["scale"] == 2 and data["settleMs"] == 400
    assert data["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    if apple:
        assert data["input"] == "scripted" and data["warmupQuarterSteps"] == STEPS[:17]
    else:
        assert data["active"] and data["key"] and data["input"] == "scripted right arrow"


def tiles(image, scale):
    return np.concatenate([image[120*scale:224*scale, (x-60)*scale:(x+60)*scale]
                           for x in (100, 260, 420)], axis=1)


def baseline(theme):
    path = ROOT / "windows-arm" / f"shapes-{theme}" / "clipped/step-2.png"
    return MOTION["SHAPES"]["read"](path, 1)[::2, ::2]


def capture(folder, source, theme, *, horizontal=False):
    win = source in ("windows", "ungated")
    scale = 1 if win else 2
    info = json.loads((folder / ("trace.json" if win else "conditions.json")).read_text())
    checks = []
    fixed = None
    for i in range(len(STEPS)):
        image = MOTION["SHAPES"]["read"](folder / f"step-{i}.png", scale)
        if win:
            image = image[::2, ::2]
            assert digest(image.astype(np.uint8)) == info["steps"][i]["digest"]
        if source != "apple":
            assert np.max(abs(image[244*scale, 12*scale] - tag(i))) <= (0 if win else 2)
            image[240*scale:252*scale, 8*scale:20*scale] = 0
        if win and i == 0 and not horizontal:
            original = baseline(theme)
            original[240:252, 8:20] = 0
            assert np.array_equal(image[:344], original[:344])
        checks.append(tiles(image, scale).astype(np.uint8))
        for x in (100, 260, 420):
            image[120*scale:224*scale, (x-60)*scale:(x+60)*scale] = 0
        # Exclude the desktop behind rounded lower OS window corners.
        outside = digest(image[:344*scale] if win else image)
        if i == 0:
            fixed = outside
        assert fixed == outside, (folder, i, "non-lens pixels changed")
    return info, checks


def pack(raw, folder):
    folder.mkdir(parents=True)
    records = {}
    for theme in THEMES:
        records[theme] = {}
        for source, relative in SOURCES.items():
            meta, frames = capture(raw / relative / theme, source, theme)
            order = [digest(frame) for frame in frames]
            records[theme][source] = dict(metadata=meta, order=order)
            if source == "ungated":
                assert order == records[theme]["windows"]["order"]
                continue
            # Store one lossless tile row per distinct pose, in order of first appearance.
            rows = dict(zip(order, frames, strict=True))
            Image.fromarray(np.concatenate(list(rows.values()))).save(folder / f"{theme}-{source}.png")
    (folder / "capture.json").write_text(json.dumps(records, indent=1) + "\n")


def horizontal_boundary(data):
    # Check both sides of all three lenses. A stale executable may silently
    # ignore the flag even when the trace records it.
    pairs = [([44]*3, [178]*3), ([146, 50, 116], [226, 157, 45]), ([31, 92, 117], [233, 223, 207])]
    for i, pair in enumerate(pairs):
        for column in (240*i+2, 240*i+237):
            assert abs(data[:, 103:105, column] - pair).max() <= 3, ("wrong boundary", i, column)


def read(folder, source, theme, order, *, horizontal=False):
    win = source == "windows"
    scale = 1 if win else 2
    keys = list(dict.fromkeys(order))
    assert len(order) == len(STEPS) and len(keys) == (9 if source == "apple" else 17)
    with Image.open(folder / f"{theme}-{source}.png") as image:
        assert image.mode == "RGB" and image.size == (360*scale, 104*scale*len(keys))
        frames = dict(zip(keys, np.split(np.asarray(image), len(keys)), strict=True))
    assert all(digest(frame) == key for key, frame in frames.items())
    data = np.stack([frames[key] for key in order]).astype(np.int16)
    if win:
        if not horizontal:
            assert np.array_equal(data[0], tiles(baseline(theme), 1))
        data = data.repeat(2, axis=1).repeat(2, axis=2)
    if horizontal:
        horizontal_boundary(data)
    return dict(zip(AXES, np.split(data, 3, axis=2), strict=True))


def trajectory(frames, axis, apple, *, horizontal=False):
    poses = {}
    for step, frame in zip(STEPS, frames, strict=True):
        # On this 2× SwiftUI reference, half-pixel ties round toward +infinity.
        pose = (step + 1) // 2 if apple else step
        key = digest(frame)
        previous = poses.setdefault(pose, key)
        assert previous == key, (axis, step, "did not return")
    assert len(set(poses.values())) == len(poses), (axis, "reused frame")
    # Align the two extremes in all eight directions and at rest. Exclude
    # the fixed, split-color background boundary, which must never translate.
    # Ignore a band of ±8 pt across the color boundary, on the appropriate axis.
    region = (np.s_[np.r_[8:88, 120:200], 8:-8] if horizontal
              else np.s_[8:-8, np.r_[8:104, 136:232]])
    target = frames[8][region]
    costs = {}
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            moved = np.roll(frames[24], (8*dy, 8*dx), axis=(0, 1))
            costs[dx, dy] = int(abs(moved[region] - target).sum())
    intended = costs.pop(AXES[axis])
    assert intended < min(costs.values()), (axis, "wrong translation")
    return len(poses)


def response(actual, native, stride):
    a = np.diff(actual[::stride], axis=0)
    b = np.diff(native[::stride], axis=0)
    # Score every requested phase, even when SwiftUI rounds two positions
    # to the same pixel. A stationary reference has no individual gain.
    score = MOTION["response"]
    pooled = score(a.reshape(-1, 3), b.reshape(-1, 3))
    moving = [score(x.reshape(-1, 3), y.reshape(-1, 3))
              for x, y in zip(a, b, strict=True) if y.any()]
    return dict(**pooled, transitions=len(a), reference_moves=len(moving),
                beats_frozen_count=sum(m["beats_frozen"] for m in moving),
                closer_count=sum(m["closer_to_swiftui"] for m in moving),
                worst_moving_rmse=max(m["relative_rmse"] for m in moving))


def check(folder):
    records = json.loads((folder / "capture.json").read_text())
    results = {}
    for theme in THEMES:
        item = records[theme]
        assert set(item) == set(SOURCES)
        times = {}
        for source in ("windows", "ungated"):
            assert item[source]["order"] == item["windows"]["order"]
            info = item[source]["metadata"]
            for key in ("binary", "windows"):
                assert info[key] == records["light"]["windows"]["metadata"][key]
            times[source] = timing(info, theme, source == "ungated")
        for source in ("apple", "metal"):
            info = item[source]["metadata"]
            conditions(info, theme, source == "apple")
            assert info["os"] == records["light"]["apple"]["metadata"]["os"]
        images = {k: read(folder, k, theme, item[k]["order"]) for k in ("apple", "metal", "windows")}
        counts = {k: [trajectory(v[axis], axis, k == "apple") for axis in AXES] for k, v in images.items()}
        scores = {}
        for source in ("metal", "windows"):
            scores[source] = {}
            for axis in AXES:
                actual, ref = images[source][axis], images["apple"][axis]
                scores[source][axis] = {str(step): response(actual, ref, step) for step in (1, 2, 4)}
        results[theme] = dict(distinct=counts, first_observation=times, quarter_point_strides=scores)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="Root of Mac and Windows captures")
    parser.add_argument("--folder", type=Path, default=HERE)
    if not __debug__:
        parser.error("Run without Python optimization so the evidence checks are enabled.")
    args = parser.parse_args()
    if args.pack and args.folder.exists():
        parser.error("--pack requires a new --folder for the regraded captures.")
    if args.pack:
        pack(args.pack, args.folder)
    results = check(args.folder)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(path.read_text())
    for theme, result in results.items():
        print(theme, result["distinct"], result["first_observation"])
        for source, axes in result["quarter_point_strides"].items():
            for axis, scores in axes.items():
                print(source, axis, "RMSE vs frozen for ¼, ½, 1 pt",
                      [s["relative_rmse"] for s in scores.values()])


if __name__ == "__main__":
    main()
