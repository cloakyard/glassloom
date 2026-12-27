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


def sequence_ids(movie, scale, y, count=18):
    # A tap can fit between two frames. Use the independent cyan marker,
    # never the number of red-to-blue transitions seen so far.
    crop = f"crop={count*6*scale}:4:{32*scale}:{y-25*scale-2}:exact=1"
    raw = subprocess.check_output(["ffmpeg", "-v", "fatal", "-i", movie, "-vf", crop,
                                   "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    cells = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 4, count, 6*scale, 3)
    r, g, b = cells[:, :, :, 2*scale:4*scale].mean(axis=(1, 3)).transpose(2, 0, 1)
    cyan = (r < 100) & (g > 150) & (b > 150)
    ids = np.where(cyan.sum(axis=1) == 1, cyan.argmax(axis=1), -1)
    if (np.diff(ids[ids >= 0]) < 0).any():
        raise ValueError("Out-of-order gesture markers")
    return ids


def retaps(folder, settings, colors, indices, rows, ids):
    if len(ids) != len(colors) or len(list(folder.glob("gesture-*.json"))) != 18:
        raise ValueError("Expected 18 taps and one sequence row per movie frame")
    dwell = settings.get("fixture") == "dwell"
    scale = settings["scale"]
    strips = np.split(rows, len(OFFSETS), axis=1)
    groups = []
    # Keep the dispatch clock across touch-up and the next touch-down.
    # No interpolation across a missing stamp or an interrupted release.
    for i in range(18):
        points = json.loads((folder/f"gesture-{i+1}.json").read_text())
        down, up = points[0], points[-1]
        if ((down["phase"], up["phase"]) != ("down", "up")
                or down["bindings"]["actions"] != i or up["bindings"]["actions"] != i+1):
            raise ValueError("Unexpected tap or action count")
        row = i//6
        if abs(down["y"] - settings["height"]/2 - OFFSETS[row]) > 1:
            raise ValueError("Wrong button row")
        lines = strips[row]
        start = down["origin"] + down["delivered"]
        if dwell or i % 6 in (0, 1, 3):
            origin = start
            match = np.flatnonzero(ids == i)
            if not len(match) or match[0] == 0:
                raise ValueError("No resting frame before tap sequence")
            groups.append(dict(rest=width(lines[match[0]-1], scale), taps=[]))
        tap = dict(actions=up["bindings"]["actions"], down=round(1000*(start-origin), 3),
                   up=round(1000*(down["origin"] + up["delivered"]-origin), 3))
        taps = groups[-1]["taps"]
        if tap["up"] <= tap["down"] or (taps and taps[-1]["up"] >= tap["down"]):
            raise ValueError("Tap clocks overlap")
        for name, color, event in (("press", 0, down), ("release", 2, up)):
            mask = (ids == i) & (colors == color)
            samples = readings(lines[mask], scale, indices[mask], event[name+"Motion"])
            tap[name] = samples
        if dwell or i % 6 in (0, 2, 5):
            release = up["releaseMotion"]
            if not release or release[-1]["bindings"]["actions"] != i+1:
                raise ValueError("Missing action after tap sequence")
            if dwell and release[-1]["elapsed"] < .4:
                raise ValueError("Incomplete release after independent hold")
        taps.append(tap)
    return dict(conditions=settings, groups=groups)


def exit_metadata(i, appearance, gesture, trace, rest):
    """Check the delivered path before attaching XCTest's requested distances."""
    hold = 200 if i < 4 else 540
    beyond = (None, 36, 56, 64)[i % 4]
    sign = {"light": 1, "dark": -1}[appearance]
    # The visible plate and the accessibility frame can differ by a
    # fraction of a point. Keep enough tolerance for raster rounding.
    expected = sign * (15 if beyond is None else rest / 2 + beyond)
    first = round(1000 * trace["firstMove"], 3)
    if abs(gesture["dx"] - expected) > 2 or abs(gesture["dy"]) > 1:
        raise ValueError("Unexpected horizontal exit path")
    if abs(first - hold) > 150 or gesture["actions"] not in (0, 1):
        raise ValueError("Unexpected exit timing or action count")
    return dict(requestedHoldMs=hold, requestedOutsidePt=beyond,
                firstMoveMs=first, durationMs=round(1000 * trace["duration"], 3),
                samples=trace["samples"])


def analyze(folder, repeated=False, *, exits=False):
    movie = folder.with_suffix(".mp4")
    settings = json.loads((folder/"conditions.json").read_text())
    dwell = settings["fixture"] == "dwell"
    if (not dwell and settings["fixture"] != "buttons") or settings["reduceMotion"]:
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
    if exits and (repeated or dwell):
        raise ValueError("Expected an exit study")
    if repeated or dwell:
        return retaps(folder, settings, colors, indices, rows, sequence_ids(movie, scale, y))
    runs = [(color, next(group)[0]) for color, group in groupby(enumerate(colors), key=lambda p: p[1])]
    drags = touch["drag_markers"](runs)
    expected = 8 if exits else 24
    if len(drags) != expected or (exits and len(list(folder.glob("gesture-*.json"))) != expected):
        raise ValueError(f"Expected {expected} button drags, observed {len(drags)}")
    strips = np.split(rows, len(OFFSETS), axis=1)
    result = []
    for i, (down, move, up) in enumerate(drags):
        points = json.loads((folder/f"gesture-{i+1}.json").read_text())
        start, end = points[0], points[-1]
        row = 1 if exits else i//8
        lines = strips[row]
        if abs(start["y"] - settings["height"]/2 - OFFSETS[row]) > 1:
            raise ValueError("Wrong button row")
        trace = touch["contacts"](points)
        delta = end["releaseMotion"][-1]["bindings"]["actions"] - start["bindings"]["actions"]
        result.append(dict(dx=round(end["x"]-start["x"], 3), dy=round(end["y"]-start["y"], 3), actions=delta))
        if exits:
            # Requested dwell and UI event timestamps are different clocks.
            # Preserve input and action data even for excluded video frames.
            result[-1].update(exit_metadata(i, settings["backdrop"], result[-1], trace,
                                            width(lines[down-1], scale)))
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
    parser.add_argument("folder", type=Path, help="light or dark directory from compare-touch --buttons, --button-exits, --dwell or --retaps")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--button-exits", action="store_true", help="read a compare-touch --button-exits recording")
    modes.add_argument("--retaps", action="store_true", help="read a compare-touch --retaps recording")
    args = parser.parse_args()
    print(json.dumps(analyze(args.folder, args.retaps, exits=args.button_exits), separators=(",", ":")))
