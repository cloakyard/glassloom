#!/usr/bin/env python3
"""Pair iPad SwiftUI Search taps with app receipts and visible display-link targets."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess

import numpy as np
from PIL import Image

scripts = Path(__file__).parent
tabs = runpy.run_path(str(scripts / "check-tablet-repeats.py"))
drag = runpy.run_path(str(scripts / "check-search-drag-clock.py"))
DEFAULT = drag["DEFAULT"].parents[1] / "back" / "clock"


def capture(folder, source):
    records = sorted(json.loads(p.read_text()) for p in (source / "receipts").glob("*.json"))
    (folder / "receipts.json").write_text(drag["render"](records))
    movie = subprocess.run([
        "ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", source / "movie.mov",
        "-vf", "crop=480:48:580:224,format=gray,showinfo",
        "-fps_mode", "passthrough", "-f", "rawvideo", "-"], check=True, capture_output=True)
    if b"time_base: 1/600," not in movie.stderr:
        raise ValueError("Expected 600 Hz simulator media time")
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", movie.stderr)])
    cells = np.frombuffer(movie.stdout, np.uint8).reshape(len(pts), 3, 16, 12, 40)
    windows, bits = [], []
    for take in json.loads((folder / "frames.json").read_text())["takes"]:
        # A short tap can end before enough distinct targets have been
        # recorded. Keep the clock for 1.5 s even after the bar settles.
        start = take["first"]
        end = np.searchsorted(pts, pts[start+1]+900)
        windows.append(pts[start:end].tolist())
        bits.append(cells[start:end, :, 4:12, :, 10:30].mean(axis=(2, 4)))
    (folder / "targets.json").write_text(drag["render"](windows))
    Image.fromarray(np.concatenate(bits).reshape(-1, 12).round().astype(np.uint8)).save(folder / "timing.png")


def contacts(records):
    raw = np.asarray(records, dtype=float)
    if (raw.shape != (2, 5) or not np.isfinite(raw).all() or raw[:, 4].tolist() != [0, 3]
            or not np.allclose(raw[:, 1:3], [304, 54], atol=.5)
            or not np.allclose(raw[0, 1:3], raw[1, 1:3])):
        raise ValueError("Expected a stationary Listen press and release")
    elapsed = (raw[1, [0, 3]] - raw[0, [0, 3]]) * 1000
    if min(elapsed) <= 0 or abs(elapsed[0]-elapsed[1]) > 50:
        raise ValueError("Disagreement between delivery and UITouch clocks")
    return elapsed.round(3).tolist()


def check(folder, source=None):
    tracks = tabs["native"](folder, source)
    if source:
        capture(folder, source)

    def read(name):
        return json.loads((folder / name).read_text())

    takes, tails = read("frames.json")["takes"], read("lens-tail.json")
    records, windows = read("receipts.json"), read("targets.json")
    intervals = [contacts(pair) for pair in records]
    for times in zip(*intervals, strict=True):
        tabs["check_contacts"](times)
    if any(a[-1][i] >= b[0][i] for a, b in zip(records, records[1:]) for i in (0, 3)):
        raise ValueError("Reordered app contacts")
    with Image.open(folder / "timing.png") as image:
        bits = np.array(image).reshape(sum(map(len, windows)), 3, 12)
    offset, replay = 0, []
    for i, (take, rows, tail, pts, (lift, duration)) in enumerate(
            zip(takes, tracks, tails, windows, intervals, strict=True), 1):
        if pts[:len(rows)+1] != take["pts600"] + tail or min(np.diff(pts)) <= 0:
            raise ValueError("The contour and clock timestamps disagree")
        end = offset + len(pts)
        ms = drag["clock"](bits[offset:end], [[0], [lift]], np.asarray(pts))
        offset = end
        zero = take["zero"] - take["first"]
        if not (0 < ms[1] < lift and abs(ms[zero]-lift) < 50 and ms[len(rows)] > lift+550):
            raise ValueError("Unexpected app receipt or selection time")
        frames = []
        for j, row in enumerate(rows, 1):
            if int(row["frame"]) != take["first"] + j:
                raise ValueError("Missing frame")
            x, w = (float(row[k]) if row[k] else None for k in ["center", "width"])
            frames.append([int(row["frame"]), ms[j], x, w])
        replay.append(dict(take=i, lift=lift, touchDuration=duration, lastDetached=ms[zero], frames=frames))
        print(f"  {folder.name}/{i}: down to first change {ms[1]} ms, lift {lift} ms, last detached {ms[zero]} ms")
    if source:
        (folder / "replay.json").write_text(drag["render"](replay))
    if read("replay.json") != replay:
        raise ValueError("Replay differs from SwiftUI contours, display times or app receipts")
    return read("frames.json")["sha256"]


def check_sessions(root):
    if check(root / "one") == check(root / "two"):
        raise ValueError("Expected two different movies")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="output of capture-search-tabs iPad-A16 DIR back-clock")
    parser.add_argument("--directory", type=Path)
    args = parser.parse_args()
    if args.capture and (not args.directory or args.directory.exists()):
        parser.error("Capture requires a new --directory")
    if args.directory:
        check(args.directory, args.capture)
    else:
        check_sessions(DEFAULT)
