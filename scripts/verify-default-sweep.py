#!/usr/bin/env python3
"""Verify a live Web default shape sweep against native change and settled Web pixels."""
import argparse
from functools import cache
from itertools import combinations
import json
from pathlib import Path
import re
import runpy
import sys

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-default-motion.py")))
motion = runpy.run_path(str(Path(__file__).with_name("verify-shape-motion.py")))
ROOT, PROOF = study["ROOT"], study["PROOF"]
ROWS = [12, 64, 138, 154, 172, 190, 205, 288]
OFFSETS = list(range(-40, 41, 5)) + list(range(35, -41, -5))
SPLITS = [((44,)*3, (178,)*3), ((146, 50, 116), (226, 157, 45)), ((31, 92, 117), (233, 223, 207))]


def read(path, scale):
    with Image.open(path) as image:
        assert image.size == (520*scale, len(ROWS)*len(OFFSETS)), path
        assert image.convert("RGBA").getchannel("A").getextrema() == (255, 255)
        pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    return pixels.reshape(len(OFFSETS), len(ROWS), -1, 3).repeat(2//scale, axis=2)


def check_trace(trace, engine, theme, scale):
    assert (trace["name"], trace["theme"], trace["scale"]) == (engine, theme, scale)
    assert trace["version"] and trace["renderer"].startswith(("WebGPU", "WebGL 2"))
    assert trace["tab"] in ("Tab", "Alt+Tab") and trace["focus"] == '- slider "Move color boundary": "-40"'
    assert trace["rows"] == ROWS and [trace["width"], trace["height"]] == [520*scale, 352*scale]
    samples = trace["samples"]
    assert [s["offset"] for s in samples] == OFFSETS
    times = np.asarray([s["ms"] for s in samples])
    assert np.isfinite(times).all() and np.all(np.diff(times) > 0)
    hashes = [s["sha256"] for s in samples]
    assert all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes)
    assert len(set(hashes)) == 17 and hashes == hashes[::-1], "different pixels on return"


def backdrop(frames):
    assert np.array_equal(frames, frames[::-1]), "sweep did not reverse exactly"
    assert (frames[:, -1] == frames[0, -1]).all(), "stationary lens changed"
    for i, offset in enumerate(OFFSETS):
        for x, colors in zip((200, 520, 840), SPLITS, strict=True):
            strip = frames[i, 0, x-144:x+144]
            edge = 144 + 2*offset
            assert abs(strip[:edge] - colors[0]).max() <= 3 and abs(strip[edge:] - colors[1]).max() <= 3, (
                "incorrect backdrop", offset, x)


def anchors(folder, scale, metal=False):
    read_shape = study["SHAPES"]["read"]
    return np.stack([read_shape(folder/f"shift-{i}.png", scale, metal)[np.array(ROWS)*2]
                     for i in range(5)])


@cache
def native_sweeps(theme):
    folder = ROOT/"motion/mac"/theme/"swiftui"
    timeline = json.loads((folder/"timeline.json").read_text())
    motion["grade"](folder, theme, "swiftui")
    raw = motion["frames"](folder, timeline)
    assert motion["phase_from_backdrop"](raw).tolist() == motion["ANCHORS"] + motion["SWEEP"]*2
    return [raw[i:i+9, motion["ROWS"].index(344)] for i in (5, 13)]


def grade(folder, engine, theme, scale):
    stem = f"{engine}-{theme}-{scale}"
    trace = json.loads((folder/(stem+".json")).read_text())
    check_trace(trace, engine, theme, scale)
    frames = read(folder/(stem+".png"), scale)
    backdrop(frames)
    native = ROOT/theme/"swiftui"
    reference = anchors(native, 2)
    stable = anchors(PROOF/"response/web"/engine/f"{theme}-{scale}", scale)
    errors = abs(frames[:17:4] - stable)
    assert errors.max() <= 1, (stem, "departed from settled anchors")
    result = {"settled_peak":int(errors.max()), "settled_mean":round(float(errors.mean()), 5)}
    gains, residuals, steps = [], [], []
    for name, (region, interior) in zip(study["COLORS"], study["interiors"](native), strict=True):
        subset = [ROWS.index(y) for y in (154, 172, 190)]
        mask = interior[np.array([154, 172, 190])*2 - region[0].start]
        a = frames[:, subset, region[1]][:, mask]
        b = reference[:, subset, region[1]][:, mask]
        delta = np.diff(a.astype(float), axis=0)
        direction = b[-1].astype(float) - b[0]
        advance = (delta*direction).sum(axis=(1,2)) / (direction*direction).sum()
        assert np.all(advance[:16] > 0) and np.all(advance[16:] < 0), (stem, name, "stalled or reversed")
        steps.extend(advance[:16])
        for act, exp in zip(np.diff(a[:17:4], axis=0), np.diff(b, axis=0), strict=True):
            response = study["response"](act, exp)
            assert response["beats_frozen"] and response["closer_to_swiftui"], (stem, name)
            gains.append(response["gain"])
            residuals.append(response["relative_rmse"])
    result.update(min_gain=min(gains), max_relative_rmse=max(residuals), min_step=round(float(min(steps)), 6))
    center = frames[::4, ROWS.index(172)]
    measures = [study["response"](a, b)
                for sweep in native_sweeps(theme) for x in (200, 520, 840)
                for a, b in zip(np.diff(center[:, x-65:x+66], axis=0),
                                np.diff(sweep[:, x-65:x+66], axis=0), strict=True)]
    assert all(m["beats_frozen"] and m["closer_to_swiftui"] for m in measures), stem
    result.update(motion_min_gain=min(m["gain"] for m in measures),
                  motion_max_relative_rmse=max(m["relative_rmse"] for m in measures))
    return result


def grade_all(folder):
    env = json.loads((folder/"environment.json").read_text())
    assert env["os"] and any("/shapes.astro" in k for k in env["sha256"])
    engines = ("chromium", "firefox", "webkit")
    results = {f"{engine}-{theme}-{scale}": grade(folder, engine, theme, scale)
               for engine in engines for theme in ("light", "dark") for scale in (1, 2)}
    worst = 0.0
    for theme in ("light", "dark"):
        for scale in (1, 2):
            frames = [read(folder / f"{e}-{theme}-{scale}.png", scale) for e in engines]
            for a, b in combinations(frames, 2):
                worst = max(worst, float(abs(a-b).mean(axis=(1, 2, 3)).max()))
    assert worst < 1, "renderer disagreement exceeds one RGB level on average"
    return {"max_frame_pair_mae": round(worst, 6), "runs": results}


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so all comparisons execute")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=PROOF/"continuous")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = grade_all(args.folder)
    if args.check_recorded:
        assert report == json.loads((args.folder/"results.json").read_text())
    print(json.dumps(report, indent=2))
