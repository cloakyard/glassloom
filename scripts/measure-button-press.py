#!/usr/bin/env python3
"""Match visible SwiftUI button widths to marked presses, excursions and action delivery."""
import argparse
from itertools import groupby
import json
from pathlib import Path
import runpy
import subprocess

import numpy as np

touch = runpy.run_path(str(Path(__file__).with_name("sample-touch.py")))
OFFSETS = (-130, 0, 130)


def width(row, scale):
    # Read both outer shoulders from the uniform field. A central text
    # stroke can have a stronger gradient than either glass boundary.
    bg = np.median(row[:10*scale], axis=0)
    contrast = np.max(np.abs(row.astype(float)-bg), axis=1)
    hits = np.flatnonzero(contrast >= 28)
    if len(hits) < 4*scale or hits[0] < 4*scale or hits[-1] >= len(row)-4*scale:
        raise ValueError("Absent or clipped button")
    if abs((hits[0]+hits[-1]+1)-len(row)) > 12*scale:
        raise ValueError("Off-center button")
    return round(float(hits[-1]+1-hits[0])/scale, 3)


def readings(rows, scale, stamps, clock):
    seen = {}
    for row, index in zip(rows, stamps, strict=True):
        if index < 0:
            continue
        if index >= len(clock) or (seen and index < next(reversed(seen))):
            raise ValueError("Probe and contact clocks disagree")
        if index not in seen:
            seen[index] = [round(clock[index]["elapsed"]*1000, 2), width(row, scale)]
    return list(seen.values())


def analyze(folder):
    movie = folder.with_suffix(".mp4")
    settings = json.loads((folder/"conditions.json").read_text())
    if settings["fixture"] != "buttons" or settings["reduceMotion"]:
        raise ValueError("Expected a standard-motion button study")
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                       "-show_entries", "stream=width,height:frame=best_effort_timestamp_time", "-of", "json", movie]))
    stream = info["streams"][0]
    scale, y = touch["recording_geometry"](settings, stream["width"], stream["height"])
    pts = np.array([float(f["best_effort_timestamp_time"]) for f in info["frames"]])
    phase, indices, rows = touch["probe_rows"](["ffmpeg", "-v", "fatal", "-i", movie], scale, y, OFFSETS)
    if len(pts) != len(phase):
        raise ValueError("Presentation count differs from the decoded frames")
    colors = np.where(np.ptp(phase, axis=1) > 150, np.argmax(phase, axis=1), -1)
    runs = [(color, next(group)[0]) for color, group in groupby(enumerate(colors), key=lambda p: p[1])]
    drags = touch["drag_markers"](runs)
    if len(drags) != 24:
        raise ValueError(f"Expected 24 button drags, observed {len(drags)}")
    strips = np.split(rows, len(OFFSETS), axis=1)
    result = []
    for i, (down, move, up) in enumerate(drags):
        points = json.loads((folder/f"gesture-{i+1}.json").read_text())
        start, end = points[0], points[-1]
        row = i//8
        lines = strips[row]
        if abs(start["y"] - settings["height"]/2 - OFFSETS[row]) > 1:
            raise ValueError("Wrong button row")
        trace = touch["contacts"](points)
        delta = end["releaseMotion"][-1]["bindings"]["actions"] - start["bindings"]["actions"]
        result.append(dict(dx=round(end["x"]-start["x"], 3), dy=round(end["y"]-start["y"], 3), actions=delta))
        try:
            touch["align_drag"](trace, pts[down], pts[move], pts[up])
        except ValueError as exc:
            result[-1].update(excluded=str(exc))
            continue
        stop = drags[i+1][0] if i+1 < len(drags) else len(pts)
        def sample(index):
            return width(lines[index], scale)
        press = readings(lines[down:move], scale, indices[down:move], start["pressMotion"])
        # The last magenta press cell can persist through the first blue
        # frame. Do not attribute it to a late point of the return spring.
        fresh = up
        while fresh < stop and indices[fresh] == indices[up-1]:
            fresh += 1
        release = readings(lines[fresh:stop], scale, indices[fresh:stop], end["releaseMotion"])
        if not press or not release:
            result[-1].update(excluded="Missing stamped press or release frames")
            continue
        result[-1].update(rest=sample(down-1), held=sample(move-1), dragged=sample(up-1),
                          last=release[-1][1], press=press, release=release)
    return dict(conditions=settings, gestures=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="light or dark directory from scripts/compare-touch --buttons")
    args = parser.parse_args()
    print(json.dumps(analyze(args.folder), separators=(",", ":")))
