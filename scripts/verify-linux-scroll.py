#!/usr/bin/env python3
"""Grade independent samples of a running GPUI window on X11 and Wayland."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

OFFSETS = np.r_[1:49, 47:-1:-1]


def register(atlas, scale, pattern):
    # Use only the exposed top and bottom strips, outside the 28 pt button.
    s = scale
    assert pattern in ("astronaut", "stripes")
    with Image.open(Path(__file__).resolve().parents[1]/"reference/groups"/(pattern+".png")) as im:
        photo = np.asarray(im.convert("RGB").resize((im.width*s, im.height*s), Image.Resampling.BILINEAR))
    expected = np.stack([photo[212*s:252*s, (214+x)*s:(326+x)*s] for x in range(49)])

    def signature(a):
        strip = np.concatenate([a[:, :3*s], a[:, -3*s:]], axis=1).reshape(len(a), -1).astype(float)
        strip -= strip.mean(1, keepdims=True)
        return strip / np.linalg.norm(strip, axis=1, keepdims=True)

    scores = signature(atlas) @ signature(expected).T
    best = np.sort(scores, axis=1)[:, -2:]
    assert best[:, 1].min() > .99 and np.diff(best).min() > .004, (best[:, 1].min(), np.diff(best).min())
    return scores.argmax(1), round(float(best[:, 1].min()), 5)


def read(path, theme, backend, scale):
    info = json.loads((path/"scroll.json").read_text())
    assert info["appearance"] == theme and info["backend"] == backend and info["scale"] == scale
    assert info["actions"] == 0 and info["clickable"] == info["focused"] == []
    offsets, commands = np.array(info["events_us"]).T
    assert np.array_equal(offsets, OFFSETS)
    assert np.all(np.diff(commands) >= 30000) and commands[48]-commands[47] >= 115000
    start, end, indices = np.array(info["samples_ms"]).T
    assert np.all(start < end) and np.all(start[1:] >= end[:-1])
    with Image.open(path/"scroll.png") as im:
        assert im.mode == "RGB" and im.width == 112*scale
        atlas = np.asarray(im).reshape(-1, 40*scale, 112*scale, 3)
    assert np.array_equal(np.unique(indices), np.arange(len(atlas)))
    frames = indices.astype(int)
    pattern = info.get("pattern", "astronaut")
    positions, correlation = register(atlas, scale, pattern)
    travel = positions[frames]
    assert travel[0] == travel[-1] == 0 and travel.max() == 48
    assert np.array_equal(atlas[frames[0]], atlas[frames[-1]])
    changed = np.flatnonzero(np.diff(travel))+1
    steps = np.where(changed <= travel.argmax(), travel[changed], 96-travel[changed])
    assert np.all(np.diff(steps) > 0) and len(steps) >= 80, (path, steps)
    center = atlas[:, 15*scale:25*scale, 27*scale:85*scale].astype(int)
    rest = center[frames[0]]
    # This patch in the starting photo separates the two appearances at
    # both scales. A stale portal setting must not count as a second theme.
    threshold = 150 if pattern == "stripes" else 90
    assert (np.median(rest.mean(-1)) > threshold) == (theme == "light"), path
    assert np.mean(abs(rest-center[frames[travel.argmax()]])) > 5
    # A repeated position on the way back must produce the same entire crop.
    tiles = {}
    for index, position in enumerate(positions):
        if position in tiles:
            assert np.array_equal(tiles[position], atlas[index]), (path, position)
        tiles[position] = atlas[index]
    driver = next(line.split("=", 1)[1].strip() for line in (path/"vulkan.txt").read_text().splitlines()
                  if "deviceName" in line)
    stats = dict(samples=len(frames), observed=len(steps), missing=np.setdiff1d(np.arange(1, 97), steps).tolist(),
                 min_correlation=correlation, adapter=driver,
                 median_command_ms=round(float(np.median(np.diff(commands))/1000), 2),
                 median_sample_ms=round(float(np.median(np.diff(start))), 2))
    if pattern == "stripes":
        stats["pattern"] = pattern
    return {int(step): tiles[int(OFFSETS[step-1])] for step in steps}, stats


def verify(root, theme):
    report = {}
    for scale in (1, 2):
        data, runs = {}, {}
        for backend in ("x11", "wayland"):
            data[backend], runs[backend] = read(root/f"{backend}-{scale}", theme, backend, scale)
        shared = data["x11"].keys() & data["wayland"].keys()
        assert len(shared) >= 70
        for step in shared:
            assert np.array_equal(data["x11"][step], data["wayland"][step]), (scale, step)
        report[str(scale)] = dict(matched=len(shared), runs=runs)
    return dict(appearance=theme, scales=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", required=True, choices=("light", "dark"))
    args = parser.parse_args()
    report = verify(args.root, args.linux)
    (args.root/"results.json").write_text(json.dumps(report, indent=2)+"\n")
    print("Linux button motion checks passed", args.root)
