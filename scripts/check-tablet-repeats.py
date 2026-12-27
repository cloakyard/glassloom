#!/usr/bin/env python3
"""Check independent iPad Search return captures and their optional WebGPU replays."""
import argparse
import csv
import importlib.util
import io
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

spec = importlib.util.spec_from_file_location("back", Path(__file__).with_name("check-search-back.py"))
back = importlib.util.module_from_spec(spec)
spec.loader.exec_module(back)
DEFAULT = back.DEFAULT.parents[1] / "search-web" / "tablet" / "repeats"


def native(folder, source):
    if source:
        folder.mkdir(parents=True)
        back.capture(source, folder, False)
        # Keep the 350 pt central rail and 30 pt from the detached Search button.
        path = folder / "controls.png"
        frames = np.array(Image.open(path))
        Image.fromarray(np.hstack((frames[:, :350], frames[:, 543:573]))).save(folder / "tabs.png")
        path.unlink()
    takes = json.loads((folder / "frames.json").read_text())["takes"]
    if len(takes) != 3:
        raise ValueError("Expected two taps and one hold")
    count = sum(len(t["pts600"]) for t in takes)
    frames = np.array(Image.open(folder / "tabs.png")).reshape(count, 60, 380)
    start = 0
    for take in takes:
        end = start + len(take["pts600"])
        marker = frames[start:end, 15:45, 350:].mean(axis=(1, 2))
        zero = take["zero"] - take["first"]
        if not (0 < zero < len(marker)-1 and min(marker[:zero+1]) >= 110 and max(marker[zero+1:]) <= 76):
            raise ValueError("Unexpected detached Search button transition")
        start = end
    back.check_lens(folder, takes, frames, bool(source))
    with (folder / "lens.csv").open() as file:
        rows = list(csv.DictReader(file))
    # Skip the idle pose, which may still show the preceding tap's frozen clock.
    return [[r for r in rows if int(r["take"]) == take][1:] for take in (1, 2, 3)]


def timing(folder, source, takes):
    path = folder / "timing.png"
    if source:
        raw = subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-fflags", "+igndts", "-i", source / "movie.mov",
            "-vf", "crop=480:64:580:224,format=gray,setpts=N/TB",
            "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
        # Use original frame ordinals. Average only the inner half of each bit.
        pixels = np.frombuffer(raw, np.uint8).reshape(-1, 4, 16, 12, 40)
        means = pixels[:, :, 4:12, :, 10:30].mean(axis=(2, 4))
        indices = [int(row["frame"]) for rows in takes for row in rows]
        Image.fromarray(np.vstack(means[indices]).round().astype(np.uint8)).save(path)
    bits = np.array(Image.open(path)).reshape(sum(map(len, takes)), 4, 12)
    if np.any((bits > 48) & (bits < 207)):
        raise ValueError("Indeterminate clock bit")
    stamps = (bits > 128) @ (2**np.arange(12))
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["take", "frame", "contactMs", "callbackMs", "targetMs", "releaseMs"])
    start = 0
    for rows in takes:
        values = stamps[start:start+len(rows)]
        start += len(rows)
        release = values[-1, 3]
        if (np.any(np.diff(values[:, 1]) < 0) or np.any(np.diff(values[:, 3]) > 0)
                or set(values[:, 3]) != {4095, release} or not 0 < release < 1000):
            raise ValueError("Missing, inconsistent or unordered app clock")
        for row, record in zip(rows, values, strict=True):
            writer.writerow([row["take"], row["frame"], *(None if x == 4095 else x for x in record)])
        print(f"Take {rows[0]['take']} app receipt span {release} ms, image span {-float(rows[0]['ms'])} ms")
    report = folder / "timing.csv"
    if source:
        report.write_text(text.getvalue())
    if report.read_text() != text.getvalue():
        raise ValueError("Timing table differs from clock bits")


def first_width(track, center):
    # Interpolate independently in each trajectory. Repeated frames do not
    # affect the choice of the last point before crossing.
    for (x0, w0), (x1, w1) in zip(track, track[1:]):
        if x0 > center >= x1:
            return w0 + (w1-w0)*(x0-center)/(x0-x1)
    raise ValueError("Missing center crossing")


def replay(path, takes):
    report = json.loads(path.read_text())
    runs = report["browsers"][0]["runs"]
    groups = {"early": [], "landing": [], "width410": [], "width350": []}
    for number, (run, rows) in enumerate(zip(runs, takes[:2], strict=True), 1):
        if (number != run["take"] or run["adapter"]["isFallbackAdapter"]
                or run["lift"] != -float(rows[0]["ms"]) or run["rest"] != [304.5, 81]):
            raise ValueError("Unexpected tap, timing, adapter or resting selection")
        errors = {"early": [], "landing": []}
        apple, web = [], []
        for i, (sample, native) in enumerate(zip(run["samples"], rows, strict=True)):
            ms, x, w, alpha, plate_x, plate_w, plate_alpha, _ = sample
            if ms != float(native["ms"]):
                raise ValueError("Mismatched sample times")
            if x is None or (plate_x is not None and plate_alpha > alpha):
                x, w = plate_x, plate_w
            web.append((x, w))
            if i == 0 or not native["center"]:
                continue
            apple.append((float(native["center"]), float(native["width"])))
            key = "early" if ms <= 66.7 else "landing"
            errors[key].append([x-apple[-1][0], w-apple[-1][1]])
        for center in (410, 350):
            groups[f"width{center}"].append([first_width(t, center) for t in (apple, web)])
        for phase, pairs in errors.items():
            score = run[phase]
            if len(pairs) != score["count"]:
                raise ValueError("Incorrect number of matched frames")
            # JSON geometry and output metrics are both rounded to 0.01 pt.
            for key, delta in zip(("center", "width"), np.abs(pairs).T):
                if not np.allclose([score[key]["mae"], score[key]["max"]],
                                   [delta.mean(), delta.max()], atol=0.011):
                    raise ValueError(f"Incorrect {phase} {key} errors in {path}")
            groups[phase].extend(pairs)
    return report["package"], groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--capture", nargs=3, type=Path, metavar=("ONE", "TWO", "CLOCK"),
                        help="two clean back folders and one back-timed folder, writing new directories")
    args = parser.parse_args()
    recordings = {}
    for name, source in zip(("one", "two", "clock"), args.capture or [None]*3):
        folder = args.directory / name
        takes = native(folder, source)
        if name == "clock":
            timing(folder, source, takes)
        recordings[folder] = takes
    if args.capture:
        return
    for label in ("baseline", "candidate"):
        pooled = {}
        versions = set()
        for folder, takes in recordings.items():
            version, groups = replay(folder / f"{label}.json", takes)
            versions.add(version)
            if folder.name != "clock":
                for key, pairs in groups.items():
                    pooled.setdefault(key, []).extend(pairs)
        if len(versions) != 1:
            raise ValueError("Inconsistent replay packages")
        print(label, versions.pop(), "four clean taps only")
        for key in ("early", "landing"):
            x, w = np.abs(pooled[key]).mean(axis=0)
            print(f"{key} {len(pooled[key])} samples. Center MAE {x:.2f} pt, width MAE {w:.2f} pt")
        for center in (410, 350):
            a, b = np.array(pooled[f"width{center}"]).T
            print(f"Width at x {center}, SwiftUI {a.min():.1f}–{a.max():.1f} pt, Web {b.min():.1f}–{b.max():.1f} pt")


if __name__ == "__main__":
    main()
