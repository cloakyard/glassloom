"""Read the fast or settled Layers return from the archived light-mode movies."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import numpy as np


def scan(movie, scale, start, left, top, settled=False):
    # The 280 pt opening crop trims the bottom of the phone's return.
    # Keep the same threshold but measure within a larger square.
    size = 310 * scale
    result = subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "info", "-copyts", "-ss", str(start),
        "-i", str(movie), "-vf", f"crop={size}:{size}:{left}:{top},showinfo",
        "-frames:v", "85", "-fps_mode", "passthrough", "-pix_fmt", "rgb24",
        "-f", "rawvideo", "-"
    ], capture_output=True, check=True)
    times = re.findall(r" pts:\s*\d+ pts_time:([\d.]+)", result.stderr.decode())
    images = np.frombuffer(result.stdout, np.uint8).reshape(-1, size, size, 3)
    if len(times) < len(images):
        raise ValueError("Missing frame timestamps")
    rows = []
    for stamp, frame in zip(times, images):
        mask = frame[..., 1] >= 226
        edges = [np.flatnonzero(mask.sum(axis=axis) > 6 * scale) for axis in (0, 1)]
        if any(not len(axis) or axis[0] == 0 or axis[-1] == size-1 for axis in edges):
            raise ValueError(f"Missing or cropped rim at {stamp}")
        width, height = [round(float(axis[-1]+1-axis[0]) / scale, 2) for axis in edges]
        rows.append([round(float(stamp)*1000), width, height])
    if settled:
        # A long plateau precedes the upward swipe from Relief. Keep
        # the last full-width frame before the first visible contraction.
        first = next((i for i, row in enumerate(rows) if rows[0][1]-row[1]>2), None)
        if first is None:
            raise ValueError("Missing settled menu contraction")
        peak = rows[first-1][0]
    else:
        peak = max(rows, key=lambda row: row[1])[0]
    if rows[-1][0] < peak+320:
        raise ValueError("Incomplete return")
    samples = []
    for t, w, h in rows:
        if peak <= t <= peak+320 and (not samples or samples[-1][1:] != [w, h]):
            samples.append([t-peak, w, h])
    return dict(peakMs=peak, samples=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phone", type=Path)
    parser.add_argument("tablet", type=Path)
    parser.add_argument("--settled", action="store_true", help="select Relief → Contours instead")
    args = parser.parse_args()
    phone, tablet = (82.0, 71.0) if args.settled else (86.30, 75.45)
    print(json.dumps(dict(iPhone=scan(args.phone, 3, phone, 202, 570, args.settled),
                          iPad=scan(args.tablet, 2, tablet, 594, 692, args.settled))))
