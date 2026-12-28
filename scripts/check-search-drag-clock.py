#!/usr/bin/env python3
"""Pair delivered UIKit drag contacts with iPad Search contours on a measured clock."""
import argparse
import csv
import json
from pathlib import Path
import re
import runpy
import subprocess

import numpy as np
from PIL import Image

drag = runpy.run_path(str(Path(__file__).with_name("check-search-drag.py")))
DEFAULT = drag["DEFAULT"] / "timed"
DWELL = [[300, 620, 720, 880, 1080], [300, 460, 660, 740, 840]]


def render(data):
    # One event or measured contour per line, including unresolved edges.
    text = json.dumps(data, allow_nan=False, indent=2)
    row = r"\[(?:[\s\d.,e+-]|null)+\]"
    return re.sub(row, lambda m: "".join(m[0].split()), text) + "\n"


def capture(folder, directory):
    drag["capture"](folder, directory)
    events = sorted(json.loads(f.read_text()) for f in (folder / "receipts").glob("*.json"))
    (directory / "receipts.json").write_text(render(events))
    raw = subprocess.check_output([
        "ffmpeg", "-loglevel", "error", "-fflags", "+igndts", "-i", folder / "movie.mov",
        "-vf", "crop=480:48:580:224,format=gray,setpts=N/TB",
        "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
    # Clock cells are 40 × 16 native pixels. Keep the inner half of each
    # dimension, avoiding H.264 bleed at the edges. Include the idle frame.
    cells = np.frombuffer(raw, np.uint8).reshape(-1, 3, 16, 12, 40)
    takes = json.loads((directory / "gestures.json").read_text())["takes"]
    indices = [t["first"] + i for t in takes for i in range(len(t["pts600"]))]
    bits = cells[indices, :, 4:12, :, 10:30].mean(axis=(2, 4)).round().astype(np.uint8)
    Image.fromarray(np.vstack(bits)).save(directory / "timing.png")


def contacts_for(events, take):
    raw = np.array(events, dtype=float)
    received, x, y, timestamp, phase = raw.T
    if (len(events) < 5 or not np.isfinite(raw).all()
            or phase.tolist() != [0] + [1] * (len(events)-2) + [3]
            or min(np.diff(received)) <= 0 or min(np.diff(timestamp)) <= 0):
        raise ValueError("Expected ordered began, moved and ended receipts")
    turn = np.argmax(x)
    if (not np.allclose(x[[0, turn, -1]], [303.75, 465.25, 383.5], atol=.5)
            or not np.all(y == 54) or np.any(np.diff(x[:turn+1]) < 0)
            or np.any(np.diff(x[turn:]) > 0)):
        raise ValueError("Delivered touch did not follow Listen, Places and Saved in order")
    # Two independent elapsed clocks, starting at the first notification
    # and at the original UITouch timestamp respectively. All times in ms.
    app = (received - received[0]) * 1000
    touch = (timestamp - timestamp[0]) * 1000
    # Only the pause at Places differs between the two schedules. Test
    # the observed pause as well as the overall span to catch mixed runs.
    pause = touch[turn+1] - touch[turn]
    requested = take["ms"][2] - take["ms"][1]
    if abs(touch[-1] - take["ms"][-1]) > 50 or abs(pause - requested) > 50:
        raise ValueError("Touch duration or dwell does not match the selected run")
    print(f"  {len(events)} notifications. First move, Places, first return, Saved and lift "
          f"received at {app[[1, turn, turn+1, -2, -1]].round(1).tolist()} ms. "
          f"UITouch span {touch[-1]:.1f} ms")
    return np.column_stack((app, x, y, touch)).round(3).tolist()


def clock(bits, contacts, pts, *, idle_level=74, quality=None):
    # Before touch down the off-bar strip shows only the fixture background.
    idle = np.all(abs(bits.astype(int)-idle_level) <= 3, axis=(1, 2))
    if not idle[0] or np.any(np.diff(idle.astype(int)) > 0):
        raise ValueError("Missing idle frame or clock disappeared")
    active = bits[~idle]
    if np.any((active > 48) & (active < 207)):
        raise ValueError("Indeterminate clock bit")
    callback, target, count = ((bits > 128) @ (2**np.arange(12))).T
    if (count[0] != 0 or count[-1] != len(contacts) or min(np.diff(count)) < 0
            or min(np.diff(callback)) < 0):
        raise ValueError("Missing or reordered receipts in clock strip")
    # The probe stamps the count at callback entry. At integer-ms precision,
    # a receipt within half a millisecond of that callback can go either way.
    received = np.array([row[0] for row in contacts])
    valid = count > 0
    if not np.array_equal(valid, ~idle):
        raise ValueError("Empty clock after touch down")
    if (np.any(count[valid] < np.searchsorted(received, callback[valid] - .501))
            or np.any(count[valid] > np.searchsorted(received, callback[valid] + .501))):
        raise ValueError("Clock count disagrees with app receipts")
    # First appearance of each display-link target only. Multiple movie
    # frames can carry a frozen stamp while the lens itself keeps moving.
    anchors = valid & (target != 4095) & (np.diff(target, prepend=0) != 0)
    if (anchors.sum() < 50 or min(np.diff(target[anchors])) <= 0
            or max(abs(target[anchors] - callback[anchors])) > 50):
        raise ValueError("Missing or implausible display-link targets")
    # Use a fixed 600 Hz media timebase and estimate only the intercept.
    # Thirds of a millisecond keep the difference exact until the median.
    elapsed = (pts - pts[0]) * 5
    offsets = target[anchors] * 3 - elapsed[anchors]
    origin = np.median(offsets)
    residual = abs(offsets - origin) / 3
    p90 = np.percentile(residual, 90)
    if p90 > 16.7:
        raise ValueError("Clock residual exceeds one 60 Hz interval at p90")
    if quality is not None:
        quality.update(anchors=int(anchors.sum()), p90Ms=round(float(p90), 3),
                       peakMs=round(float(max(residual)), 3))
    print(f"  {anchors.sum()} clock anchors. Absolute residual p90 {p90:.1f} ms, "
          f"peak {max(residual):.1f} ms")
    return ((elapsed + origin) / 3).round(3)


def check(directory, create=False, dwell=False):
    digest = drag["check"](directory, create, DWELL if dwell else drag["TIMES"])
    takes = json.loads((directory / "gestures.json").read_text())["takes"]
    events = json.loads((directory / "receipts.json").read_text())
    with (directory / "lens.csv").open() as file:
        rows = list(csv.DictReader(file))
    bits = np.array(Image.open(directory / "timing.png")).reshape(len(rows), 3, 12)
    start, replay = 0, []
    for take, records in zip(takes, events, strict=True):
        print(f"{directory.name} take {take['take']}")
        contacts = contacts_for(records, take)
        pts = np.array(take["pts600"])
        end = start + len(pts)
        ms = clock(bits[start:end], contacts, pts)
        frames = [[int(row["frame"]), t, float(row["center"]) if row["center"] else None,
                   float(row["width"]) if row["width"] else None]
                  for row, t in zip(rows[start:end], ms, strict=True) if t > 0]
        zero = take["zero"] - take["first"]
        # Compare the farthest right pose from receipt at Places until
        # receipt of lift, excluding the initial selection near x 531.
        reach = max(contacts, key=lambda row: row[1])[0]
        lifted = contacts[-1][0]
        paired = [f for f in frames if f[2] is not None]
        peak = max((f for f in paired if reach <= f[1] <= lifted), key=lambda row: row[2])
        print(f"  First frame {frames[0][1]:.1f} ms, last detached button {ms[zero]:.1f} ms, "
              f"first Saved {ms[zero+1]:.1f} ms. Inferred start {ms[zero] - take['ms'][-1]:+.1f} ms")
        print(f"  {len(paired)}/{len(frames)} measurable after down. Rightmost x {peak[2]} pt, "
              f"width {peak[3]} pt at {peak[1]:.1f} ms")
        replay.append(dict(take=take["take"], contacts=contacts, frames=frames))
        start = end
    path = directory / "replay.json"
    if create:
        path.write_text(render(replay))
    if json.loads(path.read_text()) != replay:
        raise ValueError("Replay differs from receipts, in-frame clocks or native contours")
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="capture-search-tabs iPad-A16 DIR drag-timed or drag-dwell output")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--dwell", action="store_true", help="expect the alternate drag-dwell schedule")
    args = parser.parse_args()
    if args.capture:
        if not args.directory or args.directory.exists():
            parser.error("--capture needs a new --directory for the extracted evidence")
        capture(args.capture, args.directory)
    if args.directory:
        check(args.directory, bool(args.capture), args.dwell)
    elif args.dwell:
        parser.error("--dwell needs --directory")
    else:
        runs = ["one", "two", "dwell-one", "dwell-two"]
        if len({check(DEFAULT / name, dwell=name.startswith("dwell-")) for name in runs}) != len(runs):
            raise ValueError("Expected four independent simulator recordings")
