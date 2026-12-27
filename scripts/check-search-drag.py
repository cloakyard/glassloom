#!/usr/bin/env python3
"""Verify two continuous iPad Search → Listen → Places → Saved touch paths."""
import argparse
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

spec = importlib.util.spec_from_file_location("back", Path(__file__).with_name("check-search-back.py"))
back = importlib.util.module_from_spec(spec)
spec.loader.exec_module(back)
DEFAULT = back.DEFAULT.parent / "drag"
TIMES = [[300, 620, 820, 980, 1180], [300, 460, 560, 640, 740]]


def capture(folder, directory):
    log = (folder / "run.log").read_text()
    takes = [json.loads(line) for line in re.findall(r"^Search turn (.*)$", log, re.M)]
    if "** TEST EXECUTE SUCCEEDED **" not in log or len(takes) != len(TIMES):
        raise ValueError("Expected a passing XCUITest with two turns")
    source = folder / "movie.mov"
    # Read the rail, detached Search button and page text from the same
    # decoded frames. The page label independently witnesses the commit.
    filters = ("split[a][b];[a]crop=1180:120:460:48[rail];"
               "[b]crop=200:80:720:1200,pad=1180:80:0:0[page];"
               "[rail][page]vstack,format=gray,showinfo")
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", source,
                          "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                         check=True, capture_output=True)
    if b"time_base: 1/600," not in raw.stderr:
        raise ValueError("Expected 600 Hz simulator media clock")
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", raw.stderr)])
    frames = np.frombuffer(raw.stdout, np.uint8).reshape(len(pts), 200, 1180)
    zeros = back.anchors(frames[:, :120], False)
    samples = []
    for take, zero in zip(takes, zeros, strict=True):
        # Include one resting frame. The idle simulator can skip ~1 s.
        first = int(np.searchsorted(pts, pts[zero] - take["ms"][-1]*0.6 - 120)) - 1
        end = int(np.searchsorted(pts, pts[zero] + 390)) + 1
        take.update(first=first, zero=zero, pts600=pts[first:end].tolist())
        samples.append(frames[first:end])
    joined = np.concatenate(samples)
    back.check_native_resolution(joined[:, :120, :700])
    directory.mkdir(parents=True, exist_ok=False)
    Image.fromarray(np.vstack(joined[:, :120])).reduce(2).save(directory / "controls.png")
    Image.fromarray(np.vstack(joined[:, 120:, :200])).reduce(2).save(directory / "pages.png")
    metadata = dict(sha256=hashlib.sha256(source.read_bytes()).hexdigest(), takes=takes)
    (directory / "gestures.json").write_text(json.dumps(metadata, indent=2)+"\n")


def inspect_turns(writer, frames, take, ms, listen, places):
    # The first changed sample and the last appearance of Search give
    # different time origins. Compare each against the same visual turns.
    changed = np.abs(frames.astype(np.int16) - frames[0]).mean((1, 2)) > 0.5
    first = ms[np.flatnonzero(changed)[0]]
    hold, _, reverse, _, duration = take["ms"]
    for label, pivot, planned in [("Listen", listen, hold), ("Places", places, reverse)]:
        # Measure the dark rim outside the lettering independently of
        # the side arcs. Do not fill in missing arc measurements.
        for j in np.flatnonzero(abs(ms-ms[pivot]) <= 65):
            strip = frames[j, np.r_[0:7, 53:60], :350]
            x = np.flatnonzero(strip.min(axis=0) < 58)
            if not len(x) or x[-1]-x[0] < 34:
                raise ValueError("Missing upper and lower shadow during turn")
            center = 230 + (x[0]+x[-1]+1)/2
            writer.writerow([take["take"], take["first"]+j, label, round(ms[j], 1), center,
                             round(ms[j]-first-planned, 1), round(ms[j]+duration-planned, 1)])


def check(directory, create, schedules=TIMES):
    metadata = json.loads((directory / "gestures.json").read_text())
    takes = metadata["takes"]
    count = sum(len(t["pts600"]) for t in takes)
    controls = np.array(Image.open(directory / "controls.png")).reshape(count, 60, 590)
    pages = np.array(Image.open(directory / "pages.png")).reshape(count, 40, 100)
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["take", "frame", "ms", "left", "right", "center", "width"])
    turns = io.StringIO()
    turn_writer = csv.writer(turns, lineterminator="\n")
    turn_writer.writerow(["take", "frame", "turn", "ms", "shadowX", "fromFirstMs", "fromLiftMs"])
    previews = []
    offset = last = 0
    for number, (take, times) in enumerate(zip(takes, schedules, strict=True), 1):
        points = take["points"]
        if (take["take"] != number or take["ms"] != times
                or points != [[303.75, 54], [383.5, 54], [465.25, 54]]
                or take["selected"] != ["Saved"] or take["field"] or take["keyboard"]):
            raise ValueError("Unexpected XCTest path, selected tab or editing state")
        pts = np.array(take["pts600"])
        zero = take["zero"] - take["first"]
        if take["first"] < last or not 0 < zero < len(pts)-1:
            raise ValueError("Unexpected capture window")
        last = take["first"] + len(pts)
        ms = (pts - pts[zero])*1000/600
        if min(np.diff(pts)) <= 0 or ms[-1] < 650 or ms[0] > -times[-1]:
            raise ValueError("Incomplete or out-of-order timestamps")
        frames = controls[offset:offset+len(pts)]
        labels = pages[offset:offset+len(pts)].astype(np.int16)
        offset += len(pts)
        search = np.array([back.accessory(f) for f in frames])
        if min(search[:zero+1]) < 110 or max(search[zero+1:]) > 76:
            raise ValueError("Search did not disappear at the recorded transition")
        # Check the page does not change at either turn. Allow slight video
        # compression noise within each label, but require distinct endpoints.
        ref = np.where((ms <= 0)[:, None, None], labels[0], labels[-1])
        if (np.abs(labels - ref).mean((1, 2)).max() > 3
                or np.abs(labels[0] - labels[-1]).mean() < 8):
            raise ValueError("Unexpected page before or after the commit")
        centers, widths = np.full((2, len(pts)), np.nan)
        for j, frame in enumerate(frames[:, :, :350].astype(np.int16)):
            left = back.lens_edge(frame)
            right = back.lens_edge(frame[:, ::-1])
            if left is not None:
                left = 230 + left
            if right is not None:
                right = 580 - right
            center = width = None
            # During a fast reversal both fits can latch onto one dark
            # stroke. Reject pairs narrower than the smallest fitted arc.
            if left is not None and right is not None and right-left < 2*17:
                left = right = None
            if left is not None and right is not None:
                center, width = (left+right)/2, right-left
                centers[j], widths[j] = center, width
            if j in (0, len(pts)-1):
                expected = (531.5, 49) if j == 0 else (384, 80)
                if center is None or not np.allclose((center, width), expected, atol=2):
                    raise ValueError("Unexpected resting tab")
            writer.writerow([number, take["first"]+j, round(ms[j], 1), left, right, center, width])
        # Require two observed turns in order, even if the final tab is right.
        listen = np.nanargmin(centers[:zero])
        places = listen + np.nanargmax(centers[listen:zero])
        observed = centers[[listen, places, zero]]
        expected = [points[i][0] for i in (0, 2, 1)]
        if not np.allclose(observed, expected, atol=20):
            raise ValueError("Missing Listen, Places or Saved contour")
        inspect_turns(turn_writer, frames, take, ms, listen, places)
        # The page label comes from lower on the same frame.
        indices = [0, np.nanargmax(widths[:listen]), listen, places, zero,
                   zero+1, zero+np.nanargmin(widths[zero:]), len(pts)-1]
        page = np.pad(labels[indices], ((0, 0), (10, 10), (0, 0)), mode="edge")
        previews.append(np.vstack(np.concatenate((page, frames[indices]), axis=2)))
        print(f"Take {number}, {np.isfinite(centers).sum()}/{len(pts)} complete contours, "
              f"turns at {centers[listen]} → {centers[places]} → {centers[zero]} pt, Saved")
    picture = directory / "comparison.png"
    preview = np.hstack(previews).astype(np.uint8)
    if create:
        Image.fromarray(preview).save(picture)
    if not np.array_equal(np.array(Image.open(picture)), preview):
        raise ValueError("Comparison differs from recorded frames")
    for name, data in [("lens.csv", text), ("turns.csv", turns)]:
        report = directory / name
        if create:
            report.write_text(data.getvalue())
        if report.read_text() != data.getvalue():
            raise ValueError(f"{name} differs from captured contours")
    return metadata["sha256"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Output from capture-search-tabs iPad-A16 DIR drag")
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    args = parser.parse_args()
    if args.capture:
        if args.directory.exists():
            parser.error("--capture needs a new --directory for the extracted evidence")
        capture(args.capture, args.directory)
    digest = check(args.directory, bool(args.capture))
    if args.directory == DEFAULT and check(DEFAULT / "repeat", False) == digest:
        raise ValueError("Expected two different simulator recordings")
