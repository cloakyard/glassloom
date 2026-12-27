#!/usr/bin/env python3
"""Measure the Close mark from iPhone simulator frames or verify the retained samples."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image


COUNT, COLUMNS = 28, 4
WIDTH, HEIGHT = 186, 129  # x 340–402 pt, from 2 pt above the rim to 41 pt below it
BASE = 470 * 3


def rim(image):
    # At least eleven bright pixels on the glass arc. Restrict the scan
    # to the right edge so the field cannot be mistaken for Close.
    rows = np.flatnonzero((image[:, :150] > 93).sum(axis=1) > 10)
    if not len(rows):
        raise ValueError("Missing Close rim")
    return int(rows[0])


def capture(movie, start):
    filters = rf"select=between(n\,{start}\,{start+COUNT-1}),crop=1206:1212:0:{BASE},format=gray,showinfo"
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-i", movie, "-vf", filters,
                          "-frames:v", str(COUNT), "-fps_mode", "passthrough",
                          "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True, check=True)
    pts = [int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", raw.stderr)]
    if len(pts) != COUNT or b"config in time_base: 1/600," not in raw.stderr:
        raise ValueError("Expected 28 native video frames with a 600 Hz media time base")
    frames = np.frombuffer(raw.stdout, np.uint8).reshape(COUNT, 1212, 1206)
    right = frames[:, :, -WIDTH:]
    tops = [rim(frame)-6 for frame in right]
    crops = np.stack([frame[y:y+HEIGHT] for y, frame in zip(tops, right)])
    # Keep only a single column statistic, never a keyboard screenshot.
    profiles = np.median(frames[:, :, 75:240], axis=2).astype(np.uint8)
    return {"first": start, "pts600": pts, "topPx": [y+BASE for y in tops]}, crops, profiles


def measure(crop, origin):
    # Compare the four arms of the dark × to bright points on the two
    # axes at the same offsets. The small window excludes the keyboard.
    y0 = rim(crop)
    xx = np.arange(21, 105)[None, :]
    yy = np.arange(y0+27, y0+105)[:, None]
    p = crop.astype(int)
    score = 0
    for d in range(8, 19, 2):
        score += p[yy, xx+d]+p[yy, xx-d]+p[yy-d, xx]+p[yy+d, xx]
        score -= p[yy-d, xx-d]+p[yy-d, xx+d]+p[yy+d, xx-d]+p[yy+d, xx+d]
    i, j = np.unravel_index(score.argmax(), score.shape)
    if y0 != 6 or score[i, j] < 24*30:
        raise ValueError("Ambiguous Close mark or displaced rim")
    x, y = xx[0, j]+.5, yy[i, 0]+.5
    return 340+x/3, (origin+y)/3, (y-y0)/3


def table(samples):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["take", "frame", "ms", "closeX", "closeY", "rimRadius", "keyboardTop", "closeProgress", "keyboardProgress"])
    for take, (meta, crops, profiles) in enumerate(samples, 1):
        pts = meta["pts600"]
        assert len(crops) == len(pts) == len(meta["topPx"]) == COUNT and min(np.diff(pts)) > 0
        assert profiles.shape == (COUNT, 1212)
        keys = [(BASE+np.flatnonzero(np.convolve(row > 183, np.ones(5), "valid") == 5)[0])/3
                for row in profiles]
        # Use the last frame before the keyboard edge first moves.
        zero = next(i for i, top in enumerate(keys) if top > 547)-1
        assert 8 <= zero <= 13 and min(np.diff(keys)) >= 0 and np.isclose(keys[0], 546)
        points = [measure(crop, top) for crop, top in zip(crops, meta["topPx"])]
        assert np.allclose(points[0], (370, 514, 24), atol=1)
        assert np.allclose(points[zero], (370, 514, 32.5), atol=1)
        assert np.allclose(points[-1], (352, 780, 22.5), atol=2)
        for i, ((x, y, r), top) in enumerate(zip(points, keys)):
            ms = (pts[i]-pts[zero])*1000/600
            writer.writerow([take, meta["first"]+i, round(ms, 1), round(x, 2), round(y, 2),
                             round(r, 2), round(top, 2), round((y-514)/308, 4), round((top-546)/328, 4)])
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("evidence/interaction/convergence/search-apple/close"))
    parser.add_argument("--movie", nargs=2, action="append", metavar=("MOVIE", "FIRST_FRAME"))
    args = parser.parse_args()
    folder = args.directory
    manifest, report = folder/"frames.json", folder/"close.csv"
    rows = COUNT//COLUMNS
    if args.movie:
        if len(args.movie) != 2:
            parser.error("provide two --movie arguments")
        samples = [capture(movie, int(first)) for movie, first in args.movie]
        result = table(samples)
        folder.mkdir(parents=True, exist_ok=True)
        for n, (_, crops, profiles) in enumerate(samples, 1):
            sheet = crops.reshape(rows, COLUMNS, HEIGHT, WIDTH).transpose(0, 2, 1, 3)
            Image.fromarray(sheet.reshape(rows*HEIGHT, COLUMNS*WIDTH)).save(folder/f"close-{n}.png")
            Image.fromarray(profiles).save(folder/f"keyboard-edge-{n}.png")
        manifest.write_text(json.dumps([s[0] for s in samples], indent=2)+"\n")
        report.write_text(result)
    records = json.loads(manifest.read_text())
    assert len(records) == 2
    samples = []
    for n, meta in enumerate(records, 1):
        sheet = np.array(Image.open(folder/f"close-{n}.png"))
        crops = sheet.reshape(rows, HEIGHT, COLUMNS, WIDTH).transpose(0, 2, 1, 3)
        profiles = np.array(Image.open(folder/f"keyboard-edge-{n}.png"))
        samples.append((meta, crops.reshape(COUNT, HEIGHT, WIDTH), profiles))
    if table(samples) != report.read_text():
        raise ValueError("Close measurements differ from the saved trace")
    print("Verified both iPhone Close traces (56 samples)")


if __name__ == "__main__":
    main()
