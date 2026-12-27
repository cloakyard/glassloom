#!/usr/bin/env python3
"""Compare iPad Search lens contraction for 300, 450 and 600 ms holds."""
import argparse
import csv
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image

spec = importlib.util.spec_from_file_location("repeats", Path(__file__).with_name("check-tablet-repeats.py"))
repeats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repeats)
back = repeats.back
ROOT = repeats.DEFAULT.parent / "hold" / "release"
DURATION = {"one": 300, "two": 300, "fresh": 300, "long": 600, "mid": 450}
RUNNER = Path(__file__).resolve().parents[1] / "site/scripts/test-search-tablet.mjs"


def window(name, ms):
    # Both rims are clear of the labels by about 200 ms into each press.
    return 200-DURATION[name] < ms <= 200


def capture(name, folder, source, output):
    digest, pts, frames = back.movie(source, False)
    zeros = back.anchors(frames, False)
    if len(zeros) != 3:
        raise ValueError("Expected two taps and a final press")
    zero = zeros[-1]
    if DURATION[name] > 300:
        # Longer holds can start outside the standard 450 ms lookback.
        # Keep one idle frame before the first change in lettering.
        first = int(np.searchsorted(pts, pts[zero]-450))-1
        end = int(np.searchsorted(pts, pts[zero]+258))+1
        last = int(np.searchsorted(pts, pts[zero]+390))+1
        take = dict(first=first, zero=zero, pts600=pts[first:end].tolist())
        folder.mkdir(parents=True)
        data = dict(sha256=digest, takes=[take])
        (folder / "frames.json").write_text(json.dumps(data, indent=2)+"\n")
        reduced = np.array(Image.fromarray(np.vstack(frames[first:end])).reduce(2))
        tabs = np.hstack((reduced[:, :350], reduced[:, 543:573]))
        Image.fromarray(tabs).save(folder / "tabs.png")
        tail = [pts[end:last].tolist()]
        (folder / "lens-tail.json").write_text(json.dumps(tail, indent=2)+"\n")
        Image.fromarray(np.vstack(frames[end:last, :, :700])).reduce(2).save(folder / "lens-tail.png")
    data = json.loads((folder / "frames.json").read_text())
    if digest != data["sha256"] or zero != data["takes"][-1]["zero"]:
        raise ValueError(f"Wrong movie or lift marker for {name}")
    ids = [i for i, t in enumerate(pts) if window(name, round((t-pts[zero])/0.6, 1))]
    Image.fromarray(np.vstack(frames[ids, 54:66, :280])).save(output / f"{name}.png")


def edge(profile, low, high, direction):
    # Scan toward the darker rim from outside, between the label strokes.
    # Require a unique maximum outside the same three-point neighborhood.
    cols = np.arange(2*(low-230), 2*(high-230))
    contrast = profile[cols+direction]-profile[cols]
    i = contrast.argmax()
    other = contrast[np.abs(cols-cols[i]) > 6].max()
    if contrast[i] < 12 or contrast[i]-other < 2:
        raise ValueError("Indistinct or ambiguous rim")
    return 230+(int(cols[i])+int(direction > 0))/2


def native(name, source, directory=ROOT):
    folder = directory / name if DURATION[name] > 300 else repeats.DEFAULT / name
    if source:
        capture(name, folder, source, directory)
    data = json.loads((folder / "frames.json").read_text())
    take = data["takes"][-1]
    frames = np.array(Image.open(folder / "tabs.png")).reshape(-1, 60, 380)
    if DURATION[name] > 300:
        zero = take["zero"]-take["first"]
        accessory = frames[:, 15:45, 350:].mean(axis=(1, 2))
        if not (min(accessory[:zero+1]) >= 110 and max(accessory[zero+1:]) <= 76):
            raise ValueError("Unexpected detached Search button transition")
        back.check_lens(folder, data["takes"], frames, bool(source))
    else:
        repeats.native(folder, None)
    with (folder / "lens.csv").open() as file:
        rows = [r for r in csv.DictReader(file) if int(r["take"]) == len(data["takes"])]
    if abs(float(rows[1]["ms"])+DURATION[name]) > 50:
        raise ValueError(f"Wrong hold duration for {name}")
    # Every 2× strip must reduce exactly to its previously retained 1× crop.
    indices = [int(r["frame"])-take["first"] for r in rows if window(name, float(r["ms"]))]
    low = frames[-len(take["pts600"]):][indices, 27:33, :140]
    strips = Image.open(directory / f"{name}.png")
    if not np.array_equal(np.vstack(low), np.asarray(strips.reduce(2))):
        raise ValueError(f"Native strips differ from {name} at 1×")
    bounds = {}
    for i, strip in zip(indices, np.array(strips).reshape(-1, 12, 280), strict=True):
        profile = strip.mean(axis=0)
        bounds[float(rows[i]["ms"])] = (edge(profile, 234, 271, -1), edge(profile, 328, 366, 1))
    return rows, bounds


def reference(path, tracks):
    with path.open("w") as file:
        writer = csv.DictWriter(file, tracks[0][0].keys(), lineterminator="\n")
        writer.writeheader()
        for rows in tracks:
            writer.writerows(rows)


def pairs(inputs):
    # Replay two flights per browser session with every original clock tick.
    for pair in (("one", "two"), ("fresh", "long"), ("mid", "mid")):
        yield pair, [[dict(r, take=str(i)) for r in inputs[n][0]] for i, n in enumerate(pair, 1)]


def measure(inputs, directory):
    directory.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="glassloom-hold-") as scratch:
        path = Path(scratch) / "reference.csv"
        for names, tracks in pairs(inputs):
            reference(path, tracks)
            for backend, mode in (("webgpu", "hardware"), ("webgl", "webgl")):
                out = directory / f"{'-'.join(names)}-{backend}.json"
                subprocess.run(["node", RUNNER, "--reference", path, "--measure-"+mode, out], check=True)


def score(inputs, directory):
    errors = {}
    poses = {}
    versions = set()
    for names, tracks in pairs(inputs):
        for backend in ("webgpu", "webgl"):
            path = directory / f"{'-'.join(names)}-{backend}.json"
            report = json.loads(path.read_text())
            browser, = report["browsers"]
            versions.add((report["package"], browser["version"]))
            if browser["engine"] != "chromium" or report["columns"] != repeats.COLUMNS:
                raise ValueError(f"Expected Chromium draw samples in {path}")
            for i, (name, rows, run) in enumerate(zip(names, tracks, browser["runs"], strict=True)):
                adapter = run["adapter"]
                renderer = adapter.get("renderer")
                if (backend == "webgpu" and adapter.get("isFallbackAdapter") is not False
                        or backend == "webgl" and (not renderer or re.search(
                            "swiftshader|llvmpipe|lavapipe|warp|software", renderer, re.I))):
                    raise ValueError(f"Missing hardware adapter in {path}")
                web = repeats.visible_shapes(run["samples"])
                # Recheck the original contour scores, clock, handoff and endpoint.
                repeats.compare_tap(path, run, rows[1:], web)
                if name == "mid" and i == 1:
                    # Repeating the independent holdout checks determinism.
                    # It only contributes once to the scores.
                    previous = repeats.visible_shapes(browser["runs"][0]["samples"])
                    if not np.allclose(web, previous, atol=.02, rtol=0):
                        raise ValueError(f"Inconsistent repeated holdout in {path}")
                    continue
                for sample, (x, w) in zip(run["samples"], web, strict=True):
                    ms = sample[0]
                    if not window(name, ms):
                        continue
                    left, right = inputs[name][1][ms]
                    if backend == "webgpu":
                        poses[name, ms] = x, w
                    phase = next(end for end in (-100, 0, 100, 200) if ms <= end)
                    key = (f"{DURATION[name]} ms", phase, backend)
                    errors.setdefault(key, []).append([x-(left+right)/2, w-(right-left),
                                                       x-w/2-left, x+w/2-right])
    (package, version), = versions
    print(f"{directory.name} • {package} • Chromium {version}")
    print("Absolute errors in pt (center, width, left, right)")
    results = {}
    for (press, phase, backend), values in errors.items():
        if backend != "webgpu":
            continue
        delta = np.abs(values)
        other = errors[press, phase, "webgl"]
        if not np.allclose(values, other, atol=.02, rtol=0):
            raise ValueError(f"WebGPU and WebGL 2 differ for {press} through {phase} ms")
        stats = np.array([delta.mean(axis=0), delta.max(axis=0)])
        print(f"{press} through {phase:4} ms ({len(delta):2} poses)",
              "mean", stats[0].round(2), "peak", stats[1].round(2))
        results[press, phase] = stats
    if len(results) != 11:
        raise ValueError("Missing hold intervals")
    return results, poses


def trace(path, inputs, before, after):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["capture", "frame", "msFromDown", "msFromLift", "swiftCenter", "swiftWidth",
                         "previousCenter", "previousWidth", "currentCenter", "currentWidth"])
        for name, (rows, bounds) in inputs.items():
            for row in rows:
                ms = float(row["ms"])
                if ms in bounds:
                    left, right = bounds[ms]
                    writer.writerow([name, row["frame"], round(ms-float(rows[1]["ms"]), 1), ms,
                                     (left+right)/2, right-left, *before[name, ms], *after[name, ms]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", nargs=6, type=Path, metavar=("OUT", "ONE", "TWO", "FRESH", "LONG", "MID"),
                        help="reconstruct strips and longer holds in a new directory from five captures")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--measure", type=Path, help="replay GLASSLOOM_WEB_PACKAGE into a new directory")
    mode.add_argument("--compare", type=Path, help="score a saved replay directory")
    parser.add_argument("--trace", type=Path, help="export native and WebGPU poses to CSV")
    args = parser.parse_args()
    folder = args.measure or args.compare or ROOT / "candidate"
    directory, *sources = args.capture or [ROOT]+[None]*len(DURATION)
    if args.capture:
        directory.mkdir(parents=True)
    inputs = {n: native(n, s, directory) for n, s in zip(DURATION, sources, strict=True)}
    if args.measure:
        measure(inputs, folder)
    old, before = score(inputs, ROOT / "transit")
    new, after = score(inputs, folder)
    if args.trace:
        trace(args.trace, inputs, before, after)
    for key, stats in old.items():
        # The retained two-decimal samples can differ by a hundredth per backend.
        if np.any(new[key][:, :2] > stats[:, :2]+.02):
            raise ValueError(f"Regression in center or width mean or peak for {key}")
        if np.any(new[key][:, :2] > [[1.25, 3], [2.5, 6]]):
            raise ValueError(f"Excessive hold contraction error for {key}")


if __name__ == "__main__":
    main()
