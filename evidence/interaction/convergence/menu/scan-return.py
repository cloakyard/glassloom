"""Read the fast Layers → Terrain return from the archived light-mode movies."""
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np


def scan(movie, scale, start, left, top):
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
        if not rows or rows[-1][1:] != [width, height]:
            rows.append([round(float(stamp)*1000), width, height])
    # First occurrence of the widest visible outline before it closes.
    peak = max(rows, key=lambda row: row[1])[0]
    if rows[-1][0] < peak+320:
        raise ValueError("Incomplete return")
    return dict(peakMs=peak, samples=[[t-peak, w, h] for t, w, h in rows if peak <= t <= peak+320])


if __name__ == "__main__":
    phone, tablet = map(Path, sys.argv[1:])
    print(json.dumps(dict(iPhone=scan(phone, 3, 86.30, 202, 570),
                          iPad=scan(tablet, 2, 75.45, 594, 692))))
