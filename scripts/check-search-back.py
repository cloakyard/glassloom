#!/usr/bin/env python3
"""Measure SwiftUI Search returning to Listen without opening the keyboard."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

DEFAULT = Path(__file__).resolve().parents[1] / "evidence/interaction/convergence/search-apple/back"


def movie(folder, phone):
    log = (folder / "run.log").read_text()
    target = "(52.0, 822.0)" if phone else "(303.75, 54.0)"
    if ("** TEST EXECUTE SUCCEEDED **" not in log
            or re.findall(r"Back verified (\d)", log) != ["1", "2", "3"]
            or any(f"Back target {i} {target}" not in log for i in (1, 2, 3))):
        raise ValueError("Expected two verified taps and a press on "+target)
    source = folder / "movie.mov"
    # Crop out the status bar. Decode at the native scale before sampling.
    width, height, x, y = (1206, 240, 0, 2346) if phone else (1180, 120, 460, 48)
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", source,
                          "-vf", f"crop={width}:{height}:{x}:{y},format=gray,showinfo",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                         check=True, capture_output=True)
    if b"time_base: 1/600," not in raw.stderr:
        raise ValueError("Expected 600 Hz simulator media clock")
    pts = np.array([int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(\d+)", raw.stderr)])
    frames = np.frombuffer(raw.stdout, np.uint8).reshape(len(pts), height, width)
    return hashlib.sha256(source.read_bytes()).hexdigest(), pts, frames


def edges(strip):
    # Same center scan and threshold as the iPhone expansion trace.
    row = np.percentile(strip, 80, axis=0)
    changes = np.diff(np.r_[0, (row > 118).astype(int), 0])
    spans = [(round(a/3, 2), round(b/3, 2)) for a, b in zip(
        np.flatnonzero(changes > 0), np.flatnonzero(changes < 0)) if b-a >= 7]
    if len(spans) == 1:
        # During a long press the two inner edges can merge.
        return spans[0][0], None, None, spans[0][1]
    if len(spans) != 2:
        return None
    return (*spans[0], *spans[1])


def radius(profile):
    rows = np.flatnonzero(np.convolve(profile > 118, np.ones(5), "valid") == 5)
    if not len(rows):
        raise ValueError("Missing leading control")
    return round(40 - rows[0]/3, 2)


def accessory(picture):
    # x 773–803 pt, y 39–69 pt inside the detached Search circle.
    return round(float(picture[15:45, 543:573].mean()), 2)


def anchors(frames, phone):
    if phone:
        # Last frame before the leading control widens into the rail.
        scans = [edges(frame[83:157:4]) for frame in frames]
        return [i for i, (a, b) in enumerate(zip(scans, scans[1:]))
                if a and b and a[1] and b[1] and a[0] < 29 and a[1] <= 90 < b[1] and abs(a[3]-374) < 1]
    # On iPad the row remains visible as the extra button disappears.
    light = [accessory(np.array(Image.fromarray(frame).reduce(2))) for frame in frames]
    return [i for i, (a, b) in enumerate(zip(light, light[1:]))
            if a > 110 and abs(b-74) < 2 and np.median(frames[i+1, 40:80, 180:380]) > 118]


def capture(folder, output, phone):
    digest, pts, frames = movie(folder, phone)
    zeros = anchors(frames, phone)
    if len(zeros) != 3:
        raise ValueError(f"Expected three returns, got {zeros}")
    records, samples = [], []
    for zero in zeros:
        # Include the last iPad resting frame before the touch. An idle
        # simulator may have no samples for over a second before input.
        first = int(np.searchsorted(pts, pts[zero]-270)) - int(not phone)
        end = int(np.searchsorted(pts, pts[zero]+258))+1
        records.append(dict(first=first, zero=zero, pts600=pts[first:end].tolist()))
        samples.append(frames[first:end])
    output.mkdir(parents=True, exist_ok=True)
    joined = np.concatenate(samples)
    if phone:
        rows = joined[:, 83:157:4]
        Image.fromarray(np.vstack(rows)).save(output / "strips.png")
        profiles = np.median(joined[:, :, 146:166], axis=2).astype(np.uint8)
        Image.fromarray(profiles).save(output / "rim.png")
    picture = Image.fromarray(np.vstack(joined)).reduce(3 if phone else 2)
    picture.save(output / "controls.png")
    metadata = dict(sha256=digest, takes=records)
    (output / "frames.json").write_text(json.dumps(metadata, indent=2)+"\n")


def check(output, phone, create):
    takes = json.loads((output / "frames.json").read_text())["takes"]
    count = sum(len(t["pts600"]) for t in takes)
    height, width = (80, 402) if phone else (60, 590)
    frames = np.array(Image.open(output / "controls.png")).reshape(count, height, width)
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    if phone:
        strips = np.array(Image.open(output / "strips.png")).reshape(count, 19, 1206)
        profiles = np.array(Image.open(output / "rim.png")).reshape(count, 240)
        names = ["leadingLeft", "leadingRight", "searchLeft", "searchRight", "upperExtent"]
    else:
        names = ["searchGray"]
    writer.writerow(["take", "frame", "ms", *names])
    if len(takes) != 3:
        raise ValueError("Expected three takes")
    offset = 0
    previews = []
    for number, record in enumerate(takes, 1):
        pts = np.array(record["pts600"])
        first = record["first"]
        zero = record["zero"]-first
        if not 0 < zero < len(pts)-1 or min(np.diff(pts)) <= 0:
            raise ValueError("Unordered frames or invalid anchor")
        times = (pts-pts[zero])*1000/600
        if phone:
            rows = []
            for idx in range(offset, offset+len(pts)):
                bounds = edges(strips[idx])
                if not bounds:
                    raise ValueError(f"Ambiguous iPhone rail in sample {idx}")
                rows.append([*bounds, radius(profiles[idx])])
            if (not np.allclose(rows[0], [28, 76, 88, 374, 24], atol=1)
                    or not np.allclose(rows[-1], [21, 311, 319, 381, 31], atol=1)
                    or not rows[zero][1] <= 90 < rows[zero+1][1]):
                raise ValueError("Unexpected starting, launch or ending iPhone bounds")
            print(f"Take {number} peak before rail expansion {max(row[4] for row in rows[:zero+1]):.2f} pt, "
                  f"leftmost rail {min(row[0] for row in rows):.2f} pt")
        else:
            rows = [[accessory(frame)] for frame in frames[offset:offset+len(pts)]]
            if min(r[0] for r in rows[:zero+1]) < 110 or max(r[0] for r in rows[zero+1:]) > 76:
                raise ValueError("Unexpected iPad Search button transition")
            print(f"Take {number} first absent iPad Search button at {times[zero+1]:.1f} ms")
        for j, row in enumerate(rows):
            writer.writerow([number, first+j, round(times[j], 1), *row])
        # Compare the same phases of the two taps and the 300 ms press.
        indices = [0, int(np.argmin(abs(times+40))), zero, zero+1]
        indices.extend(int(np.argmin(abs(times-t))) for t in (50, 90, 120, 180, 235, 400))
        previews.append(np.vstack(frames[offset+np.array(indices)]))
        offset += len(pts)
    summary = np.hstack(previews)
    picture, csv_path = output / "comparison.png", output / "trace.csv"
    if create:
        Image.fromarray(summary).save(picture)
        csv_path.write_text(text.getvalue())
    if csv_path.read_text() != text.getvalue() or not np.array_equal(np.array(Image.open(picture)), summary):
        raise ValueError("Measurements or contact sheet differ from the retained frames")
    print("Verified", count, "frames in", output.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--capture", nargs=2, type=Path, metavar=("PHONE", "PAD"),
                        help="rebuild from the two capture-search-tabs back output folders")
    args = parser.parse_args()
    for i, name in enumerate(("phone", "pad")):
        output = args.directory / name
        if args.capture:
            capture(args.capture[i], output, i == 0)
        check(output, i == 0, bool(args.capture))


if __name__ == "__main__":
    main()
