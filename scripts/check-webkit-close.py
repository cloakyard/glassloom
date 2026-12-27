#!/usr/bin/env python3
"""Compare two recorded iPhone WebKit Close gestures or verify the saved samples."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

# All coordinates are points on an iPhone 17 at 3x. The accessory starts
# at 478, well above the accessibility keyboard frame that begins at 590.
BASE = 380
SCALE = 3
WIDTH = 402
HEIGHT = 874
RADIUS = 40
LEFT = 340
TIMES = (-100, 0, 35, 70, 100, 130, 160, 200, 250, 310)


def video(movie, filters, width, count=None):
    # A tied simulator PTS can make the decoder choose decode times for
    # later frames. Use the presentation clock even on those recordings.
    args = ["ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", movie, "-vf", filters+",format=gray,showinfo"]
    if count:
        args.extend(["-frames:v", str(count)])
    raw = subprocess.run([*args, "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                         check=True, capture_output=True)
    if b"config in time_base: 1/600," not in raw.stderr:
        raise ValueError("Expected simulator presentation timestamps in 1/600 s units")
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", raw.stderr)])
    return pts, np.frombuffer(raw.stdout, np.uint8).reshape(len(pts), (HEIGHT-BASE)*SCALE, width)


def edge(profile):
    # The leftmost six points of the light WebKit accessory stay white
    # even as the labels and the glass pass one another nearer the center.
    hits = np.flatnonzero(np.convolve(profile > 240, np.ones(6), "valid") == 6)
    return int(hits[0]) if len(hits) else len(profile)


def capture(run):
    report = json.loads((run/"frames.json").read_text())
    if report["model"] != "iPhone-17" or report["runtime"] != "27.3":
        raise ValueError("Expected an iPhone 17 WKWebView run on iOS 27.3")
    typed = report["frames"]["typed"]
    if (typed["close"] != [346, 422, 48, 48] or typed["accessory"][1] != 478
            or report["frames"]["returned"]["search"] != [319, 791, 62, 62]):
        raise ValueError("Unexpected settled Close or keyboard location")
    movie = run/"movie.mov"
    # The first sustained departure is the XCTest Close tap. A second
    # keyboard departure belongs to the separate Submit test.
    pts, margin = video(movie, "crop=18:1482:0:1140", 18)
    profiles = np.median(margin, axis=2).astype(np.uint8)
    keys = np.array([edge(row) for row in profiles])/SCALE+BASE
    zero = next((i for i in range(16, len(keys)-12) if np.all(abs(keys[i-16:i+1]-478) <= 1)
                 and keys[i+1] > 479 and keys[i+12] > 620), None)
    if zero is None:
        raise ValueError("No sustained departure of the WebKit keyboard")
    # Eight preceding frames through at least 320 ms of motion at 600 ticks/s.
    first, last = zero-8, int(np.searchsorted(pts, pts[zero]+192))
    filters = rf"select=between(n\,{first}\,{last}),crop=1206:1482:0:1140"
    times, frames = video(movie, filters, WIDTH*SCALE, last-first+1)
    if not np.array_equal(times, pts[first:last+1]):
        raise ValueError("The two video passes disagree on sample times")
    profiles = profiles[first:last+1]
    centers, crops = [], []
    for frame, profile in zip(frames, profiles):
        stop = edge(profile)
        # Follow the largest bright horizontal band in the central 240 pt.
        # Neither the keyboard nor a result label can set the bar center.
        bright = np.median(frame[:stop, 240:960], axis=1) > 170
        spans = np.flatnonzero(np.diff(np.r_[False, bright, False])).reshape(-1, 2)
        a, b = max(spans, key=lambda pair: pair[1]-pair[0])
        center = int(a+b)//2
        if b-a < 80 or center < SCALE*RADIUS or center+SCALE*RADIUS > len(frame):
            raise ValueError("No clear bar near frame "+str(first+len(centers)))
        crop = frame[center-SCALE*RADIUS:center+SCALE*RADIUS].copy()
        crop[stop-center+SCALE*RADIUS:] = 32
        centers.append(center+BASE*SCALE)
        crops.append(crop)
    meta = dict(package=report["package"], sha256=report["sha256"], first=first, zero=zero,
                pts600=times.tolist(), barCenterPx=centers)
    return meta, np.stack(crops), profiles


def cross(crop):
    # Require dark strokes along all four arms. The bright plus-shaped
    # surroundings distinguish the mark from the returning magnifier.
    p = crop.astype(int)
    x = np.arange(21, 111)[None, :]
    y = np.arange(10, len(p)-10)[:, None]
    scores = []
    for a, b in [(-1, 1), (-1, -1), (1, 1), (1, -1)]:
        scores.append(sum(p[y, x+b*d]+p[y+a*d, x]-2*p[y+a*d, x+b*d] for d in (6, 8))/4)
    score = np.min(scores, axis=0)
    i, j = np.unravel_index(score.argmax(), score.shape)
    if score[i, j] < 50:
        return None
    return LEFT+(x[0, j]+.5)/SCALE, (y[i, 0]+.5)/SCALE-RADIUS


def rim(crop, dy):
    # Use the upper rim only before the keyboard departs. Once the two
    # glass pieces merge this boundary no longer identifies Close.
    band = crop[:, (365-LEFT)*SCALE:(375-LEFT)*SCALE]
    bright = np.median(band, axis=1) > 160
    hits = np.flatnonzero(np.convolve(bright, np.ones(5), "valid") == 5)
    if not len(hits):
        raise ValueError("Cannot locate the upper rim")
    return round(RADIUS+dy-hits[0]/SCALE, 2)


def measure(meta, crops, profiles):
    output = io.StringIO()
    rows = csv.writer(output, lineterminator="\n")
    rows.writerow(["frame", "ms", "accessoryTop", "barY", "closeX", "closeY", "closeProgress",
                   "accessoryProgress", "rimRadius"])
    pts = np.array(meta["pts600"])
    zero = meta["zero"]-meta["first"]
    if profiles.shape != (len(pts), (HEIGHT-BASE)*SCALE) or min(np.diff(pts)) <= 0:
        raise ValueError("Missing or out-of-order frame data")
    times = 1000*(pts-pts[zero])/600
    edges = np.array([edge(row) for row in profiles])/SCALE+BASE
    if (np.any(abs(edges[:zero+1]-478) > 1) or edges[zero+1] <= 479
            or edges[-1] < 860 or min(np.diff(edges)) < -1):
        raise ValueError("Missing or ambiguous keyboard departure")
    for i, (crop, top, offset) in enumerate(zip(crops, edges, meta["barCenterPx"], strict=True)):
        mark = cross(crop)
        y = offset/SCALE
        values, radius = ["", "", ""], ""
        if mark:
            x, dy = mark
            values = [round(x, 2), round(y+dy, 2), round((y+dy-446)/376, 4)]
        if times[i] <= 0:
            if not mark or abs(x-370) > 1 or abs(y+dy-446) > 1:
                raise ValueError("Unrecognized resting Close at frame "+str(i+meta["first"]))
            radius = rim(crop, dy)
        rows.writerow([i+meta["first"], round(times[i], 1), round(top, 2), round(y, 2),
                       *values, round((top-478)/396, 4), radius])
    indices = [np.argmin(abs(times-t)) for t in TIMES]
    return output.getvalue(), indices, times[indices].round(1).tolist()


def motion(rows, edge_column):
    # Never interpolate across a missing × or extrapolate beyond the
    # visible mark. A later contact can produce several crossings.
    def first_crossing(axis, value, field, digits):
        for a, b in zip(rows, rows[1:]):
            if not (a[axis] and b[axis] and a[field] and b[field]):
                continue
            left, right = float(a[axis]), float(b[axis])
            if left <= value <= right and right > left:
                x, y = float(a[field]), float(b[field])
                return round(x+(y-x)*(value-left)/(right-left), digits)
        return None

    return dict(samples=len(rows),
                closeHalfMs=first_crossing("closeProgress", .5, "ms", 1),
                keyboardHalfMs=first_crossing(edge_column, .5, "ms", 1),
                closeXPt=first_crossing("ms", 108.3, "closeX", 2),
                closeProgress=first_crossing("ms", 108.3, "closeProgress", 4))


def reference():
    path = Path(__file__).resolve().parents[1]/"evidence/interaction/convergence/search-apple/close/close.csv"
    with path.open() as stream:
        samples = list(csv.DictReader(stream))
    return [motion([row for row in samples if row["take"] == take], "keyboardProgress")
            for take in sorted({row["take"] for row in samples})]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="saved comparison directory")
    parser.add_argument("--capture", type=Path, nargs=2, metavar=("BEFORE", "AFTER"),
                        help="folders from check-webkit-search --record-video")
    parser.add_argument("--json", action="store_true", help="print verified timings and both SwiftUI references")
    args = parser.parse_args()
    metrics = {}
    if args.capture:
        args.output.mkdir(parents=True, exist_ok=False)
    pictures, positions = [], []
    for i, label in enumerate(["before", "after"]):
        folder = args.output/label
        manifest, report = folder/"samples.json", folder/"trace.csv"
        if args.capture:
            meta, crops, profiles = capture(args.capture[i])
            folder.mkdir()
            # Preserve the mark at 3x for measurement. Keep the rest of
            # each bar at 1x for inspecting tab and field overlap.
            Image.fromarray(np.vstack(crops[:, :, LEFT*SCALE:])).save(folder/"close.png")
            Image.fromarray(np.vstack(crops[:, :, :LEFT*SCALE])).reduce(SCALE).save(folder/"rail.png")
            Image.fromarray(profiles).save(folder/"accessory.png")
            manifest.write_text(json.dumps(meta, indent=2)+"\n")
        meta = json.loads(manifest.read_text())
        controls = np.array(Image.open(folder/"close.png"))
        rail = np.array(Image.open(folder/"rail.png"))
        profiles = np.array(Image.open(folder/"accessory.png"))
        n = len(meta["pts600"])
        crops = controls.reshape(n, 2*SCALE*RADIUS, SCALE*(WIDTH-LEFT))
        text, indices, times = measure(meta, crops, profiles)
        if args.capture:
            report.write_text(text)
        if report.read_text() != text:
            raise ValueError("Trace differs from saved crops in "+label)
        positions.append(times)
        right = np.array(Image.fromarray(controls).reduce(SCALE))
        bars = np.hstack((rail, right)).reshape(n, 2*RADIUS, WIDTH)
        pictures.append(Image.fromarray(np.vstack(bars[indices])))
        if args.json:
            metrics[label] = dict(package=meta["package"],
                                  **motion(list(csv.DictReader(io.StringIO(text))), "accessoryProgress"))
        else:
            print(label, meta["package"], len(crops), "samples with zero at frame", meta["zero"])
    sheet = Image.new("L", (2*WIDTH+8, len(TIMES)*(2*RADIUS+4)-4), 28)
    for i, panel in enumerate(pictures):
        for j in range(len(TIMES)):
            y = j*2*RADIUS
            sheet.paste(panel.crop((0, y, WIDTH, y+2*RADIUS)), (i*(WIDTH+8), y+j*4))
    comparison = args.output/"comparison.png"
    metadata = args.output/"times.json"
    timing = json.dumps(dict(beforeMs=positions[0], afterMs=positions[1]), indent=2)+"\n"
    if args.capture:
        sheet.save(comparison)
        metadata.write_text(timing)
    if metadata.read_text() != timing or not np.array_equal(np.array(Image.open(comparison)), np.array(sheet)):
        raise ValueError("The comparison does not match the sampled controls")
    if args.json:
        print(json.dumps(dict(sampleMs=108.3, swiftUI=reference(), webKit=metrics), indent=2))


if __name__ == "__main__":
    main()
