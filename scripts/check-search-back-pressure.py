#!/usr/bin/env python3
"""Verify fresh SwiftUI Search and Back rim profiles around each transition."""
import argparse
import csv
import importlib.util
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

spec = importlib.util.spec_from_file_location("back", Path(__file__).with_name("check-search-back.py"))
back = importlib.util.module_from_spec(spec)
spec.loader.exec_module(back)
DEFAULT = back.DEFAULT / "phone" / "repeats"


def expanding(before, after):
    # Use the outer rims because the two inner ones can merge. Search
    # contracts inward by several points as the row starts withdrawing.
    return (before and after and before[3] >= 383 and after[3] <= 381
            and 20 <= before[0] < 22 <= after[0] < 27)


def extract(folder, output):
    digest, pts, frames = back.movie(folder, True)
    zeros = back.anchors(frames, True)
    if len(zeros) != 3:
        raise ValueError(f"Expected two taps and a hold, got {zeros}")
    records, profiles, anchors = [], [], []
    for zero in zeros:
        first = int(np.searchsorted(pts, pts[zero]-270))
        records.append(dict(first=first, zero=zero, pts600=pts[first:zero+2].tolist()))
        # x 48⅔–55⅓ pt through the center of Listen at 3×.
        profiles.append(np.median(frames[first:zero+1, :, 146:166], axis=2).astype(np.uint8))
        anchors.append(frames[zero:zero+2, 83:157:4])
    output.mkdir(parents=True, exist_ok=False)
    Image.fromarray(np.vstack(profiles)).save(output / "rim.png")
    Image.fromarray(np.concatenate(anchors).reshape(-1, 1206)).save(output / "anchors.png")
    scans = [back.edges(frame[83:157:4]) for frame in frames]
    openings = [i for i, (a, b) in enumerate(zip(scans, scans[1:])) if expanding(a, b)]
    if len(openings) != 3 or not all(prev < start < end for prev, start, end in zip([-1]+zeros, openings, zeros)):
        raise ValueError(f"Missing initial Search taps, got {openings}")
    profiles, anchors = [], []
    for record, zero in zip(records, openings):
        # The simulator need not emit frames while idle. Keep all visible
        # samples in the prior 300 ms without assuming touch-down time.
        first = int(np.searchsorted(pts, pts[zero]-180))
        record["search"] = dict(first=first, zero=zero, pts600=pts[first:zero+2].tolist())
        profiles.append(np.median(frames[first:zero+1, :, 1040:1060], axis=2).astype(np.uint8))
        anchors.append(frames[zero:zero+2, 83:157:4])
    Image.fromarray(np.vstack(profiles)).save(output / "search-rim.png")
    Image.fromarray(np.concatenate(anchors).reshape(-1, 1206)).save(output / "search-anchors.png")
    (output / "frames.json").write_text(json.dumps(dict(sha256=digest, takes=records), indent=2)+"\n")


def inspect(folder, writer, number, search):
    metadata = json.loads((folder / "frames.json").read_text())
    takes = metadata["takes"]
    if len(takes) != 3:
        raise ValueError("Expected two taps and one 300 ms press")
    prefix = "search-" if search else ""
    anchors = np.asarray(Image.open(folder / (prefix+"anchors.png"))).reshape(3, 2, 19, 1206)
    profiles = np.asarray(Image.open(folder / (prefix+"rim.png")))
    offset = 0
    for take, record in enumerate(takes, 1):
        before, after = [back.edges(strip) for strip in anchors[take-1]]
        if search:
            record = record["search"]
            if not expanding(before, after):
                raise ValueError("Missing initial Search expansion")
        elif not (before[0] < 29 and before[1] <= 90 < after[1] and abs(before[3]-374) < 1):
            raise ValueError("Missing expansion boundary")
        pts = np.array(record["pts600"])
        count = len(pts)-1
        if record["first"]+count-1 != record["zero"] or min(np.diff(pts)) <= 0:
            raise ValueError("Invalid frame range")
        radii = [back.radius(row) for row in profiles[offset:offset+count]]
        offset += count
        times = np.round((pts-pts[-2])*1000/600, 1)
        if search:
            for j, radius in enumerate(radii):
                writer.writerow([number, take, record["first"]+j, times[j], radius])
            print(f"Run {number} Search tap {take}: peak {max(radii):.2f} pt, "
                  f"last dip {min(radii[radii.index(max(radii)):]):.2f} pt, final {radii[-1]:.2f} pt")
            continue
        # Retain the same starting rule as test-search-pressure.mjs, including
        # the last resting frame and every repeat through the release anchor.
        start = max(i for i, radius in enumerate(radii) if abs(radius-24) <= .2)
        if start >= count-1:
            raise ValueError("No pressure samples after the last resting frame")
        for j in range(start, count):
            writer.writerow([number, take, record["first"]+j, times[j], round(times[j]-times[start], 1), radii[j]])
        print(f"Run {number} take {take}: {count-start} samples, {-times[start]:.1f} ms, "
              f"peak {max(radii[start:]):.2f} pt, final {radii[-1]:.2f} pt, next frame {times[-1]} ms")
    if offset != len(profiles):
        raise ValueError("Unexpected profile count")
    return metadata["sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--capture", nargs=2, type=Path, help="two fresh iPhone-17 Back capture directories")
    args = parser.parse_args()
    if args.capture:
        args.directory.mkdir(parents=True, exist_ok=False)
        for number, folder in enumerate(args.capture, 1):
            extract(folder, args.directory / str(number))
    for search in (False, True):
        text = io.StringIO()
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(["run", "take", "frame", "ms"] + (["upperExtent"] if search else ["elapsed", "radius"]))
        seen = {json.loads((back.DEFAULT / "phone" / "frames.json").read_text())["sha256"]}
        for number in (1, 2):
            digest = inspect(args.directory / str(number), writer, number, search)
            if digest in seen:
                raise ValueError("Reused source movie")
            seen.add(digest)
        path = args.directory / ("search.csv" if search else "trace.csv")
        if args.capture:
            path.write_text(text.getvalue())
        if path.read_text() != text.getvalue():
            raise ValueError(f"Pressure profiles do not match {path.name}")


if __name__ == "__main__":
    main()
