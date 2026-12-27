"""Measure the Layers trigger from the first red touch marker to the opening."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import numpy as np


def scan(movie, scale, x, y, marker_y, start):
    # Put the 8 px crop at the center of the contact marker under the
    # 200 × 130 pt trigger crop. Keep presentation times even when two
    # frames have the same timestamp and the decode clock runs behind.
    w, h = 200 * scale, 130 * scale
    left, top = (x - 100) * scale, (y - 65) * scale
    filters = (f"split[a][b];[a]crop={w}:{h}:{left}:{top}[trigger];"
               f"[b]crop=8:8:{20*scale-4}:{marker_y*scale-4},pad={w}:8:0:0[marker];"
               "[trigger][marker]vstack,showinfo,setpts=N/TB")
    result = subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "info", "-fflags", "+igndts",
        "-copyts", "-ss", str(start), "-i", str(movie), "-vf", filters,
        "-frames:v", "36", "-fps_mode", "passthrough", "-pix_fmt", "rgb24",
        "-f", "rawvideo", "-"
    ], capture_output=True, check=True)
    times = re.findall(r" pts:\s*\d+ pts_time:([\d.]+)", result.stderr.decode())
    frames = np.frombuffer(result.stdout, np.uint8).reshape(-1, h+8, w, 3)
    samples = []
    for stamp, frame in zip(times, frames):
        t = round(float(stamp)*1000)
        if not samples:
            r, g, b = frame[h+2:h+6, 2:6].mean(axis=(0, 1))
            if r < 135 or max(g, b) > 135:
                continue
            down = t
        elif t-down == samples[-1][0]:
            continue
        elif t-down < samples[-1][0]:
            raise ValueError(f"Nonmonotonic frame time at {stamp}")
        mask = frame[:h, :, 1] >= 226
        edges = [np.flatnonzero(mask.sum(axis=axis) > 6 * scale) for axis in (0, 1)]
        if any(not len(a) or a[0] == 0 or a[-1] == n-1 for a, n in zip(edges, (w, h))):
            raise ValueError(f"Missing or cropped rim at {stamp}")
        width, height = [round(float(a[-1]+1-a[0]) / scale, 2) for a in edges]
        if samples and width < max(row[1] for row in samples) - 2:
            return dict(downMs=down, narrowingMs=t-down, samples=samples)
        if t-down <= 200:
            samples.append([t-down, width, height])
    raise ValueError(f"No marked press and contraction after {start}")


def lifts(movie, scale, x, y, marker_y, starts):
    return {gesture: scan(movie, scale, x, y, marker_y, start)
            for gesture, start in zip((5, 7, 8, 18), starts)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phone", type=Path)
    parser.add_argument("tablet", type=Path)
    args = parser.parse_args()
    print(json.dumps(dict(
        iPhone=lifts(args.phone, 3, 291, 247, 666, [33.6, 43.3, 49.3, 86.0]),
        iPad=lifts(args.tablet, 2, 500, 400, 819, [24.75, 33.98, 39.75, 75.15]))))
