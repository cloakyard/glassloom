#!/usr/bin/env python3
"""Measure portrait Search launches in check-webkit-search movies or replay archived crops."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image

# Coordinates in points match check-webkit-search's contact_sheet. Ignore the page
# beneath the iPad toolbar. The patch centers sample two blank parts of the plate.
PROFILES = {
    "iPhone-17": ("phone", 3, (402, 874), (0, 770, 402), np.s_[18:84, 10:395], [(150, 52), (285, 52)]),
    "iPad-A16": ("pad", 2, (820, 1180), (240, 22, 580), np.s_[0:64, 15:580], [(28, 31), (99, 32)]),
}
HEIGHT = 96


def decode(movie, model):
    _, scale, size, (x, y, width), _, _ = PROFILES[model]
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,time_base:packet=pts", "-of", "json", movie]))
    stream, = probe["streams"]
    if (stream["width"], stream["height"]) != tuple(scale * v for v in size):
        raise ValueError(f"Expected a portrait {model} recording")
    pts = sorted(int(packet["pts"]) for packet in probe["packets"])
    filters = (f"crop={width*scale}:{HEIGHT*scale}:{x*scale}:{y*scale},"
               f"scale={width}:{HEIGHT}:flags=area,format=rgb24,showinfo")
    # simctl H.264 can have reordered DTS. Verify the actual presentation sequence
    # against packet timestamps before associating even one crop with a time.
    with tempfile.TemporaryFile() as raw:
        proc = subprocess.run([
            "ffmpeg", "-hide_banner", "-fflags", "+igndts", "-copyts", "-i", movie,
            "-map", "0:v:0", "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
            stdout=raw, stderr=subprocess.PIPE, check=True)
        actual = [int(v) for v in re.findall(rb"\bn:\s*\d+\s+pts:\s*(-?\d+)", proc.stderr)]
        if actual != pts or raw.tell() != len(pts)*HEIGHT*width*3:
            raise ValueError("Cannot match decoded frames to presentation timestamps")
        frames = np.memmap(raw, mode="r", dtype=np.uint8, shape=(len(pts), HEIGHT, width, 3))
    return frames, pts, stream["time_base"]


def classify(frames, archive, model):
    name, scale, _, (x, _, width), roi, patches = PROFILES[model]
    # Use the prior lossless screenshots, never the first movie frame as ground truth.
    with Image.open(archive / f"{name}.webp") as sheet:
        def reference(row):
            box = (scale*x, scale*HEIGHT*row, scale*(x+width), scale*HEIGHT*(row+1))
            crop = sheet.crop(box).resize((width, HEIGHT), Image.Resampling.BOX)
            return np.asarray(crop.convert("RGB"), dtype=np.int16)[roi]

        tabs, field = reference(sheet.height // (HEIGHT*scale) - 1), reference(1)

    for frame in frames:
        view = frame[roi]
        if view.mean() > 248 and view.std() < 4:
            yield "blank"
        elif np.abs(view - tabs).mean() < 3:
            yield "glass"
        elif np.abs(view - field).mean() < 3:
            yield "search"
        elif all(frame[y-3:y+3, x-3:x+3].min() > 210 for x, y in patches):
            yield "solid"
        # The blue launch plate is opaque too. Require both empty patches
        # to be flat and close to the launch color after movie compression.
        elif all(np.abs(frame[y-3:y+3, x-3:x+3] - [186, 219, 237]).max() <= 10
                 for x, y in patches):
            yield "solid"
        elif np.abs(view - tabs).mean() > 7:
            yield "changed"
        else:
            yield "near"


def measure(frames, pts, base, archive, model):
    if len(pts) != len(frames) or any(b < a for a, b in zip(pts, pts[1:])) or Fraction(base) <= 0:
        raise ValueError("Expected one nondecreasing PTS per crop and a positive time base")
    states = list(classify(frames, archive, model))
    starts = [i for i in range(1, len(states)) if states[i-1] == "blank" and states[i] in ("solid", "glass")]
    if len(starts) != 2:
        raise ValueError(f"Expected two launches from blank, found {starts}")
    for start, end in zip(starts, [starts[1], len(states)]):
        glass = states.index("glass", start, end)
        opening = states.index("changed", glass, end)
        crossing = states.index("search", opening, end)
        # A moving field can pass through the reference and overshoot it again.
        search = next((i for i in range(crossing, end-2) if states[i:i+3] == ["search"]*3), None)
        if search is None:
            raise ValueError(f"Search did not match three consecutive samples after {opening}")
        stop = search + 3
        if any(v != "solid" for v in states[start:glass]) or "solid" in states[glass:search]:
            raise ValueError(f"Unexpected material sequence at frame {start}")

        if len(set(pts[start-1:stop])) != stop-start+1:
            raise ValueError("Repeated PTS inside the measured launch window")

        def elapsed(a, b):
            return round(float((pts[b] - pts[a]) * Fraction(base) * 1000), 1)

        yield start-1, stop, {
            "firstBar": 1, "firstGlass": glass-start+1, "opening": opening-start+1,
            "firstFieldMatch": crossing-start+1, "selected": search-start+1, "solidSamples": glass-start,
            "firstToLastSolidMs": elapsed(start, glass-1) if glass > start else None,
            "firstBarToGlassMs": elapsed(start, glass),
            "firstBarToOpeningMs": elapsed(start, opening),
            "firstBarToFieldMatchMs": elapsed(start, crossing),
            "firstBarToSelectedMs": elapsed(start, search),
            "openingToSelectedMs": elapsed(opening, search),
        }


def record(source, archive):
    report = json.loads((source / "frames.json").read_text())
    model = report["model"]
    name = PROFILES[model][0]
    if report != json.loads((archive / f"{name}.json").read_text()):
        raise ValueError("Need matching packaged page, runtime and WebKit geometry")
    movie = source / "movie.mov"
    frames, pts, base = decode(movie, model)
    windows, strips = [], []
    for first, stop, metrics in measure(frames, pts, base, archive, model):
        windows.append(dict(firstMovieFrame=first, pts=pts[first:stop], **metrics))
        strips.append(frames[first:stop])
    rows = np.vstack(strips)
    Image.fromarray(rows.reshape(-1, rows.shape[2], 3)).save(archive / f"{name}-startup.webp", lossless=True)
    with movie.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    receipt = dict(model=model, movieSha256=digest, timeBase=base, movieFrames=len(pts),
                   rgbSha256=hashlib.sha256(rows).hexdigest(), launches=windows)
    (archive / f"{name}-startup.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return name


def replay(archive, name):
    receipt = json.loads((archive / f"{name}-startup.json").read_text())
    model = receipt["model"]
    if PROFILES[model][0] != name or json.loads((archive / f"{name}.json").read_text())["model"] != model:
        raise ValueError("Reference device differs from recording")
    launches = receipt["launches"]
    previous_end = 0
    for window in launches:
        first = window["firstMovieFrame"]
        if first < previous_end or first + len(window["pts"]) > receipt["movieFrames"]:
            raise ValueError("Invalid or overlapping movie windows")
        previous_end = first + len(window["pts"])
    pts = [t for window in launches for t in window["pts"]]
    with Image.open(archive / f"{name}-startup.webp") as sheet:
        if sheet.size != (PROFILES[model][3][2], len(pts)*HEIGHT):
            raise ValueError("Unexpected launch strip dimensions")
        frames = np.asarray(sheet.convert("RGB")).reshape(len(pts), HEIGHT, sheet.width, 3)
    if hashlib.sha256(frames).hexdigest() != receipt["rgbSha256"]:
        raise ValueError("Launch crops have changed")
    results = measure(frames, pts, receipt["timeBase"], archive, model)
    for window, (first, stop, metrics) in zip(launches, results, strict=True):
        if window["pts"] != pts[first:stop] or any(window[k] != v for k, v in metrics.items()):
            raise ValueError(f"{name} launch measurements have changed")
        print(name, window["firstMovieFrame"], metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="directory with matching phone/pad WebP strips and reports")
    parser.add_argument("--record", type=Path, nargs="+", help="capture directories with movie.mov and frames.json")
    args = parser.parse_args()
    if args.record:
        for source in args.record:
            replay(args.archive, record(source, args.archive))
    else:
        for device in ("phone", "pad"):
            replay(args.archive, device)
