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
    tails, extra = [], []
    for zero in zeros:
        # Include the last iPad resting frame before the touch. An idle
        # simulator may have no samples for over a second before input.
        first = int(np.searchsorted(pts, pts[zero]-270)) - int(not phone)
        end = int(np.searchsorted(pts, pts[zero]+258))+1
        records.append(dict(first=first, zero=zero, pts600=pts[first:end].tolist()))
        samples.append(frames[first:end])
        if not phone:
            # The selected tab is still changing size at 430 ms. Keep
            # the central row through 650 ms without extending other traces.
            last = int(np.searchsorted(pts, pts[zero]+390))+1
            tails.append(pts[end:last].tolist())
            extra.append(frames[end:last, :, :700])
    output.mkdir(parents=True, exist_ok=True)
    joined = np.concatenate(samples)
    if phone:
        rows = joined[:, 83:157:4]
        Image.fromarray(np.vstack(rows)).save(output / "strips.png")
        profiles = np.median(joined[:, :, 146:166], axis=2).astype(np.uint8)
        Image.fromarray(profiles).save(output / "rim.png")
    else:
        tail = np.concatenate(extra)
        check_native_resolution(np.concatenate((joined[:, :, :700], tail)))
        Image.fromarray(np.vstack(tail)).reduce(2).save(output / "lens-tail.png")
        (output / "lens-tail.json").write_text(json.dumps(tails, indent=2)+"\n")
    picture = Image.fromarray(np.vstack(joined)).reduce(3 if phone else 2)
    picture.save(output / "controls.png")
    metadata = dict(sha256=digest, takes=records)
    (output / "frames.json").write_text(json.dumps(metadata, indent=2)+"\n")


def lens_edge(frame, scale=1):
    # Fit the visible dark contour using rows above and below the tab
    # lettering. Compare several radii plus a flat edge during launch.
    y = np.r_[14*scale:23*scale, 37*scale:46*scale]
    x = np.arange(4*scale, 337*scale)
    scores = []
    for radius in (17, 19, 21, 23, 25, 28, None):
        offset = np.zeros(len(y), dtype=int)
        if radius:
            arc = radius*scale - np.sqrt((radius*scale)**2 - (y+0.5-30*scale)**2)
            offset = np.rint(arc).astype(int)
        cols = x[None, :] + offset[:, None]
        contrast = frame[y[:, None], cols-scale] - frame[y[:, None], cols]
        scores.append(contrast.clip(-24, 24).mean(axis=0))
    best = np.max(scores, axis=0)
    i = best.argmax()
    # Do not fill in the rim when it fades into the tab bar or when
    # a different contour gives a comparably strong response.
    if best[i] < 12 or best[i] - best[abs(x-x[i]) > 6*scale].max() < 2:
        return None
    return int(x[i])


def check_native_resolution(frames):
    # During capture, repeat the scan on the 2x source before discarding
    # it. Only compare frames with unambiguous edges at both resolutions.
    differences = []
    for frame in frames:
        lo = np.array(Image.fromarray(frame).reduce(2), dtype=np.int16)
        hi = frame.astype(np.int16)
        edges1 = (lens_edge(lo), lens_edge(lo[:, ::-1]))
        edges2 = (lens_edge(hi, 2), lens_edge(hi[:, ::-1], 2))
        if None not in edges1+edges2:
            dl, dr = np.array(edges1) - np.array(edges2)/2
            differences.append([abs(dl-dr)/2, abs(dl+dr)])
    if not differences:
        raise ValueError("No measurable iPad lens at both scales")
    center, width = np.max(differences, axis=0)
    print(f"Compared {len(differences)} samples at 1x and 2x. Max difference in points "
          f"for center {center} and width {width}")


def check_lens(output, takes, frames, create):
    tails = json.loads((output / "lens-tail.json").read_text())
    extras = np.array(Image.open(output / "lens-tail.png")).reshape(sum(map(len, tails)), 60, 350)
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["take", "frame", "ms", "left", "right", "center", "width"])
    offset = tail = measured = 0
    for number, (take, times) in enumerate(zip(takes, tails, strict=True), 1):
        first = take["first"]
        pts = np.array(take["pts600"]+times)
        ms = (pts-pts[take["zero"]-first])*1000/600
        if min(np.diff(pts)) <= 0 or ms[-1] < 650:
            raise ValueError("Missing or out-of-order lens timestamps")
        n = len(take["pts600"])
        pictures = np.concatenate((frames[offset:offset+n, :, :350], extras[tail:tail+len(times)]))
        offset += n
        tail += len(times)
        for j, frame in enumerate(pictures.astype(np.int16)):
            left = lens_edge(frame)
            right = lens_edge(frame[:, ::-1])
            if left is not None:
                left = 230+left
            if right is not None:
                right = 580-right
            center = width = None
            if left is not None and right is not None:
                center, width = (left+right)/2, right-left
                if width <= 0:
                    raise ValueError("Reversed lens edges")
                measured += 1
            if j in (0, len(ms)-1):
                expected = (531, 49) if j == 0 else (304, 80)
                if center is None or not np.allclose((center, width), expected, atol=2):
                    raise ValueError("Unrecognized lens at a settled endpoint")
            writer.writerow([number, first+j, round(ms[j], 1), left, right, center, width])
    report = output / "lens.csv"
    if create:
        report.write_text(text.getvalue())
    if report.read_text() != text.getvalue():
        raise ValueError("Lens measurements differ from the iPad captures")
    print(f"Verified both lens edges in {measured} of {offset+tail} iPad frames")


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
    if not phone:
        check_lens(output, takes, frames, create)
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
