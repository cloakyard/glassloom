#!/usr/bin/env python3
"""Check independent iPad Search return captures and their optional WebGPU replays."""
import argparse
import csv
import importlib.util
import io
from itertools import groupby
import json
import math
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

spec = importlib.util.spec_from_file_location("back", Path(__file__).with_name("check-search-back.py"))
back = importlib.util.module_from_spec(spec)
spec.loader.exec_module(back)
DEFAULT = back.DEFAULT.parents[1] / "search-web" / "tablet" / "repeats"
# The shortest clean trajectory starts at x 458. Stop before the overshoot.
CENTERS = range(450, 309, -20)
COLUMNS = ["ms", "lensX", "lensWidth", "lensAlpha", "plateX", "plateWidth", "plateAlpha", "draw"]


def check_contacts(durations):
    # The fixture sends two short taps and a 300 ms hold. Allow for the
    # difference between an observed frame boundary and the actual contact.
    first, second, hold = durations
    if not (0 < first < 150 and 0 < second < 150 and 200 <= hold <= 400):
        raise ValueError(f"Expected two taps then the 300 ms hold, got {durations} ms")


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
    tracks = [[r for r in rows if int(r["take"]) == take][1:] for take in (1, 2, 3)]
    check_contacts([-float(track[0]["ms"]) for track in tracks])
    return tracks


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
    durations = []
    for rows in takes:
        values = stamps[start:start+len(rows)]
        start += len(rows)
        release = values[-1, 3]
        durations.append(int(release))
        if (np.any(np.diff(values[:, 1]) < 0) or np.any(np.diff(values[:, 3]) > 0)
                or set(values[:, 3]) != {4095, release} or not 0 < release < 1000):
            raise ValueError("Missing, inconsistent or unordered app clock")
        for row, record in zip(rows, values, strict=True):
            writer.writerow([row["take"], row["frame"], *(None if x == 4095 else x for x in record)])
        print(f"Take {rows[0]['take']} app receipt span {release} ms, image span {-float(rows[0]['ms'])} ms")
    check_contacts(durations)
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
    raise ValueError(f"Missing center crossing at x {center}")


def visible_shapes(samples, *, destination=(304.5, 81)):
    """Check the recorded handoff before choosing the stronger of the two layers."""
    track, layers = [], []
    for ms, x, w, alpha, px, pw, pa, draw in samples:
        for shape in ((x, w, alpha), (px, pw, pa)):
            if shape == (None, None, None):
                continue
            if (not all(type(v) in (float, int) and math.isfinite(v) for v in shape)
                    or shape[1] <= 0 or not 0 <= shape[2] <= 1):
                raise ValueError(f"Invalid selection geometry at {ms} ms")
        if not (alpha or pa):
            raise ValueError(f"Missing visible selection at {ms} ms")
        lens = alpha is not None and (pa is None or alpha >= pa)
        current = (x, w) if lens else (px, pw)
        if draw not in (0, 1) or (not draw and (not track or current != track[-1])):
            raise ValueError(f"Invalid draw count for moving selection at {ms} ms")
        track.append(current)
        layers.append(lens)
    if [layer for layer, _ in groupby(layers)] != [False, True, False]:
        raise ValueError("Expected the plate, raised lens and plate in order")
    if track[0] != (531.5, 49) or track[-1] != destination:
        raise ValueError("Missing Search or destination endpoint")
    return track


def compare_tap(path, run, rows, web, *, early_score=True):
    if (run["take"] != int(rows[0]["take"]) or run["lift"] != -float(rows[0]["ms"])
            or run["rest"] != [304.5, 81]):
        raise ValueError("Unexpected tap, timing or resting selection")
    errors = {"early": [], "landing": []}
    apple = []
    for i, (sample, native, (x, w)) in enumerate(zip(run["samples"], rows, web, strict=True)):
        ms = sample[0]
        if ms != float(native["ms"]):
            raise ValueError("Mismatched sample times")
        if i == 0:
            continue
        if not native["center"]:
            if apple and apple[-1][0] > CENTERS[-1]:
                raise ValueError("Gap in the SwiftUI trajectory before the last crossing")
            continue
        apple.append((float(native["center"]), float(native["width"])))
        key = "early" if ms <= 66.7 else "landing"
        errors[key].append([x-apple[-1][0], w-apple[-1][1]])
    if len(errors["early"]) < 4 or len(errors["landing"]) < 15:
        raise ValueError("Too few measurable native poses")
    phases = {"full": errors["early"] + errors["landing"], "landing": errors["landing"]}
    if early_score:
        phases["early"] = errors["early"]
    for phase, pairs in phases.items():
        score = run[phase]
        if len(pairs) != score["count"]:
            raise ValueError("Incorrect number of matched frames")
        # JSON geometry and output metrics are both rounded to 0.01 pt.
        for key, delta in zip(("center", "width"), np.abs(pairs).T):
            if not np.allclose([score[key]["mae"], score[key]["max"]],
                               [delta.mean(), delta.max()], atol=0.011, rtol=0):
                raise ValueError(f"Incorrect {phase} {key} errors in {path}")
    widths = [[first_width(t, center) for t in (apple, web)] for center in CENTERS]
    return errors, widths


def replay(path, takes):
    report = json.loads(path.read_text())
    browser, = report["browsers"]
    if report.get("columns") != COLUMNS or browser["engine"] != "chromium":
        raise ValueError("Expected Chromium WebGPU lens and plate samples")
    groups = {"early": [], "landing": [], "crossings": [], "tracks": []}
    for run, rows in zip(browser["runs"], takes[:2], strict=True):
        if run["adapter"].get("isFallbackAdapter") is not False:
            raise ValueError("Expected a hardware WebGPU adapter")
        track = visible_shapes(run["samples"])
        errors, widths = compare_tap(path, run, rows, track)
        groups["tracks"].append(track)
        groups["crossings"].append(widths)
        for phase, pairs in errors.items():
            groups[phase].extend(pairs)
    return report["package"], groups


def package_path(folder, label):
    return label / f"{folder.name}.json" if isinstance(label, Path) else folder / f"{label}.json"


def write_viewer(output, directory, label):
    """Embed just the timing, visible spans and first crossings. Keep missing poses as gaps."""
    records = []
    versions = set()
    for name in ("one", "two", "fresh"):
        folder = directory / name
        takes = native(folder, None)
        before, old = replay(package_path(folder, "candidate"), takes)
        after, new = replay(package_path(folder, label), takes)
        versions.add((before, after))
        for i, rows in enumerate(takes[:2]):
            frames = []
            for r, previous, current in zip(rows, old["tracks"][i], new["tracks"][i], strict=True):
                pose = [float(r[k]) if r[k] else None for k in ("center", "width")]
                frames.append([float(r["ms"]), int(r["frame"]), *pose, *previous, *current])
            positions = [[x, 0, x, a[0], x, a[1], x, b[1]]
                         for x, a, b in zip(CENTERS, old["crossings"][i], new["crossings"][i], strict=True)]
            records.append(dict(source=name, take=i+1, frames=frames, positions=positions))
    if len(versions) != 1:
        raise ValueError("The viewer needs one previous and one current package across all six taps")
    study = json.dumps(dict(packages=versions.pop(), records=records), separators=(",", ":"), allow_nan=False)
    template = Path(__file__).with_name("tablet-returns.html").read_text()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("/*study*/", study.replace("<", r"\u003c")))


def summarize(recordings, label):
    pooled = {}
    versions = set()
    for folder, takes in recordings.items():
        path = package_path(folder, label)
        version, groups = replay(path, takes)
        versions.add(version)
        if folder.name != "clock":
            for key, pairs in groups.items():
                pooled.setdefault(key, []).extend(pairs)
    if len(versions) != 1:
        raise ValueError("Inconsistent replay packages")
    print(label, versions.pop(), len(pooled["crossings"]), "clean taps")
    metrics = {}
    for key in ("early", "landing"):
        data = np.abs(pooled[key])
        metrics[key + " center"] = data[:, 0]
        if key == "landing":
            metrics["landing width"] = data[:, 1]
        x, w = data.mean(axis=0)
        xmax, wmax = data.max(axis=0)
        print(f"{key} {len(data)} samples. Center MAE {x:.2f} pt, width MAE {w:.2f} pt. "
              f"Peak center {xmax:.2f} pt, width {wmax:.2f} pt")
    native, web = np.moveaxis(np.array(pooled["crossings"]), -1, 0)
    delta = np.abs(web-native)
    print(f"{delta.size} crossings. Width MAE {delta.mean():.2f} pt, peak {delta.max():.2f} pt")
    for center, a, b in zip(CENTERS, native.T, web.T, strict=True):
        print(f"Width at x {center}, SwiftUI {a.min():.1f}–{a.max():.1f} pt, "
              f"Web {b.min():.1f}–{b.max():.1f} pt, MAE {np.abs(b-a).mean():.2f} pt")
    metrics["crossing width"] = delta
    return metrics


def check_regression(candidate, revised):
    # Early widths at a fixed time mix changes in speed with changes in
    # stretch. During travel check width by position and center by time.
    for name, before in candidate.items():
        after = revised[name]
        if after.mean() > before.mean() + .011 or after.max() > before.max() + .011:
            raise ValueError(f"Regression in {name} mean or peak")
        if name == "crossing width" and np.any(after.mean(axis=1) > before.mean(axis=1) + .011):
            raise ValueError("Regression in a single tap's crossing width")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", nargs=3, type=Path, metavar=("ONE", "TWO", "CLOCK"),
                      help="two clean back folders and one back-timed folder, writing new directories")
    mode.add_argument("--compare", action="append", type=Path, metavar="LABEL_OR_DIRECTORY",
                      help="also score LABEL.json beside each recording or one.json, two.json and clock.json "
                           "in DIRECTORY (repeatable)")
    parser.add_argument("--viewer", type=Path, metavar="OUTPUT.html",
                        help="compare candidate to the last --compare package or transit, including fresh taps")
    parser.add_argument("--check", action="store_true",
                        help="reject regressions against candidate.json for every --compare replay")
    args = parser.parse_args()
    if args.viewer and (args.capture or args.viewer.suffix.lower() != ".html"):
        parser.error("--viewer needs saved measurements and an HTML output path")
    if args.check and not args.compare:
        parser.error("--check requires --compare")
    recordings = {}
    for name, source in zip(("one", "two", "clock"), args.capture or [None]*3):
        folder = args.directory / name
        takes = native(folder, source)
        if name == "clock":
            timing(folder, source, takes)
        recordings[folder] = takes
    if args.capture:
        return
    summarize(recordings, "baseline")
    candidate = summarize(recordings, "candidate")
    label = "transit"
    for source in args.compare or []:
        label = source if source.is_dir() else str(source)
        revised = summarize(recordings, label)
        if args.check:
            check_regression(candidate, revised)
    if args.viewer:
        write_viewer(args.viewer, args.directory, label)
        print("Saved", args.viewer)


if __name__ == "__main__":
    main()
