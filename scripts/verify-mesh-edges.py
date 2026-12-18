#!/usr/bin/env python3
"""Check mesh color across displays and repeatability at atlas tile boundaries."""
import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

PLAYBACK = runpy.run_path(str(Path(__file__).with_name("verify-daybreak.py")))
ROOT = PLAYBACK["ARCHIVE"]
BEFORE = ROOT / "before"
RUNS = ["mac", "windows", "linux/x11/1", "linux/x11/2", "linux/wayland/1", "linux/wayland/2"]


def compare(folder, run):
    scale = int(run[-1]) if run.startswith("linux") else 1
    y = 32 if run == "mac" else 0

    def sky(frame):
        with Image.open(folder / run / (frame + ".png")) as image:
            assert image.size == (704*scale, 484*scale+y)
            return np.asarray(image.convert("RGB"), dtype=np.int16)[y:y+304*scale]
    # Compare in the original encoding within one host. Neither ICC conversion
    # nor resampling should suppress one-code-value changes at a boundary.
    delta = abs(sky("noon") - sky("reverse")).max(axis=2)
    changed = delta > 12
    return dict(scale=scale, maxChannelDelta=int(delta.max()), changedPixels=int((delta > 0).sum()),
                over12=int(changed.sum()), awayFromRightEdge=int(changed[:, :-scale].sum()))


def mesh_colors(runs):
    """Compare one logical pixel at a time, including the outside columns."""
    baseline = "linux/x11/1"
    y, x = np.ogrid[:304, :704]
    motion = [(0.34, 0.58), (0.42, 0.47), (0.50, 0.36), (0.58, 0.47), (0.66, 0.58)]
    for (step, (sx, sy)), (u, v) in zip(PLAYBACK["SUN"].items(), motion, strict=True):
        # Only the glass, its shadow and the disk obscure the mesh.
        exposed = ((x - sx)**2 + (y - sy)**2 > 32**2) & ((x >= 188) | (y >= 86))
        reference = PLAYBACK["pixels"](ROOT / baseline / (step + ".png"), 1)[:304]
        for name, run in runs.items():
            scale = run["after"]["scale"]
            image = PLAYBACK["pixels"](ROOT / name / (step + ".png"), scale, mac=name == "mac")
            logical = image[:304*scale].reshape(304, scale, 704, scale, 3).mean(axis=(1, 3))
            # The central golden vertex moves independently of the sun.
            vertex = logical[round(304*v), round(704*u)]
            assert abs(vertex - [255, 218, 140]).max() <= 3, (name, step, vertex)
            delta = abs(reference - logical).max(axis=2)[exposed]
            assert delta.max() <= 3, (name, step, delta.max())
            run.setdefault("skyVsX11At1x", {})[step] = dict(
                mean=round(float(delta.mean()), 3), maximum=float(delta.max()),
                vertexRGB=vertex.tolist(), pixels=int(delta.size))


def verify(run):
    before, after = compare(BEFORE, run), compare(ROOT, run)
    assert before["awayFromRightEdge"] == 0
    assert before["over12"] == (0 if run == "windows" else 304*before["scale"]**2)
    assert after["changedPixels"] == 0, (run, after)
    return dict(before=before, after=after)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    results = {run: verify(run) for run in RUNS}
    mesh_colors(results)
    summary = BEFORE / "results.json"
    if args.write:
        summary.write_text(json.dumps(results, indent=2) + "\n")
    else:
        assert json.loads(summary.read_text()) == results
    for name in RUNS:
        row = results[name]
        print(name, row["before"]["changedPixels"], "->", row["after"]["changedPixels"],
              "max color difference", max(r["maximum"] for r in row["skyVsX11At1x"].values()))
