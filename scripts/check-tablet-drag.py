#!/usr/bin/env python3
"""Score two iPadOS Search turns twice and optionally build a standalone viewer."""
import argparse
import base64
import csv
from decimal import Decimal, ROUND_HALF_UP
import io
import json
import math
from pathlib import Path
import runpy
from statistics import mean

from PIL import Image

repeats = runpy.run_path(str(Path(__file__).with_name("check-tablet-repeats.py")))
ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/convergence"
WEB = ROOT / "search-web/tablet/drag"
NATIVE = ROOT / "search-apple/drag"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def milliseconds(value):
    # Mirror Number.toFixed(2) in test-search-tablet, including ties.
    return float(Decimal(value).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def visible(run, clock):
    """Same higher-opacity rule as test-search-tablet, using the recorded numbers."""
    samples = run["samples"]
    require([s[0] for s in samples] == [milliseconds(-run["lift"]), *clock], "wrong clock or missing frame")
    require(run["rest"] == [385.5, 81], "wrong resting selection")
    return repeats["visible_shapes"](samples, destination=(385.5, 81))[1:]


def score(frames, start, end, column):
    paired = [row for row in frames if start < row[0] <= end and row[2] is not None]
    require(paired, "no resolved contours")
    def errors(k):
        values = [abs(row[column+k]-row[2+k]) for row in paired]
        return mean(values), max(values)
    return len(paired), *errors(0), *errors(1)


def verify(report, phase, frames, start, end, column):
    count, x, peak_x, width, peak_w = score(frames, start, end, column)
    summary = report[phase]
    require(count == summary["count"], f"{phase} count changed")
    for key, avg, peak in (("center", x, peak_x), ("width", width, peak_w)):
        for stat, measured in (("mae", avg), ("max", peak)):
            # Submitted values and their summaries were rounded separately.
            require(abs(summary[key][stat]-measured) <= .011, f"{phase} {key} {stat} mismatch")


def strip(source, first, count):
    with Image.open(source / "controls.png") as image:
        require(image.width == 590 and image.height >= 60*(first+count), "native strip too small")
        crop = image.crop((0, 60*first, 590, 60*(first+count)))
        buffer = io.BytesIO()
        crop.save(buffer, "PNG")
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def native_take(source, take, timed):
    with (source / "lens.csv").open() as f:
        rows = [(i, row) for i, row in enumerate(csv.DictReader(f)) if int(row["take"]) == take]
    if not timed:
        gesture = json.loads((source / "gestures.json").read_text())["takes"][take-1]
        start, _, turn, _, lift = gesture["ms"]
        rows = [(i, row) for i, row in rows if float(row["ms"]) > -lift]
        return rows, start, turn, lift, None

    replay = json.loads((source / "replay.json").read_text())
    require([r["take"] for r in replay] == [1, 2], "wrong timed takes")
    trace = replay[take-1]
    contacts = trace["contacts"]
    require(len(contacts) > 4, "incomplete contact trace")
    times = [p[0] for p in contacts]
    xs = [p[1] for p in contacts]
    peak = next((i for i, (a, b) in enumerate(zip(xs, xs[1:])) if b < a), -1)
    require(times[0] == 0 and all(a < b for a, b in zip(times, times[1:]))
            and all(p[2] == 54 for p in contacts), "wrong contact clock or row")
    require(1 < peak < len(xs)-2 and xs[peak:] == sorted(xs[peak:], reverse=True)
            and all(260 < x < 510 for x in xs),
            "expected a single turn at Places")
    lift = times[-1]
    # The first crop is the idle Search button. Match each remaining
    # frame to its crop, replacing the inferred CSV times with app time.
    require(rows and (rows[0][1]["center"], rows[0][1]["width"]) == ("531.5", "49"), "missing idle frame")
    rows = rows[1:]
    last = 0
    for (_, row), (frame, t, x, width) in zip(rows, trace["frames"], strict=True):
        contour = [float(row[k]) if row[k] else None for k in ("center", "width")]
        require(int(row["frame"]) == frame and contour == [x, width], "wrong timed frame or contour")
        require(t > last, "unordered frame clock")
        row["ms"] = milliseconds(t-lift)
        last = t
    require(last-lift >= 600, "missing timed landing")
    return rows, times[1], times[peak+1], lift, contacts


def audit(directory, viewer, timed=False, dwell=False):
    timed = timed or dwell
    previous = directory / "previous.json"
    if not timed and not previous.is_file():
        previous = WEB / "previous.json"
    reports = [json.loads(p.read_text()) for p in
               (previous, directory / "webgpu.json", directory / "webgl.json")]
    old, new, gl = reports
    # Copied reports should enforce the same thresholds as the originals.
    original = not timed and old["package"] == json.loads((WEB / "previous.json").read_text())["package"]
    require(new["package"] == gl["package"] != old["package"], "wrong package pair")
    for report in reports:
        require(report["columns"] == repeats["COLUMNS"], "wrong submission schema")
        browser, = report["browsers"]
        require(browser["engine"] == "chromium" and len(browser["runs"]) == 4, "missing Chromium replay")
    records = []
    early_offsets = []
    phase_rows = {"Launch and hold": [], "Outward": [], "Reverse": [], "After lift": []}
    for index in range(4):
        source = NATIVE / "repeat" if index >= 2 else NATIVE
        if timed:
            name = "two" if index >= 2 else "one"
            source = NATIVE / "timed" / ("dwell-" + name if dwell else name)
        take = 1 + index % 2
        rows, start, turn, lift, contacts = native_take(source, take, timed)
        clock = [float(row["ms"]) for _, row in rows]
        runs = [r["browsers"][0]["runs"][index] for r in reports]
        for i, run in enumerate(runs):
            require((run["take"], run["repeat"], run["lift"]) == (take, index >= 2, lift), "wrong turn")
            if timed:
                require(run.get("receipts") == len(contacts), "wrong receipt count")
                require(run.get("idle") == {"callbacks": 0, "submissions": 0}, "missing or active idle check")
            device = run["adapter"]
            if i == 2:
                name = device["renderer"].lower()
                require(name and not any(k in name for k in ("swiftshader", "software", "warp", "llvmpipe", "lavapipe")),
                        "software WebGL")
            else:
                require(device["isFallbackAdapter"] is False and device["vendor"], "software WebGPU")
        before, after, webgl = [visible(run, clock) for run in runs]
        frames = []
        # Compare the same number of sampled ticks on both builds.
        # Both can keep reusing the settled image without another draw.
        require(sum(s[-1] for s in runs[1]["samples"]) <= sum(s[-1] for s in runs[0]["samples"]),
                "more WebGPU submissions than the previous build")
        for (j, row), prior, current, other in zip(rows, before, after, webgl, strict=True):
            require(all(abs(a-b) <= .021 for a, b in zip(current, other)), "WebGL disagrees with WebGPU")
            require(j == rows[0][0]+len(frames), "noncontiguous native frames")
            pair = [float(row[k]) for k in ("center", "width")] if row["center"] else [None, None]
            frames.append([float(row["ms"]), int(row["frame"]), *pair, *prior, *current, *other])
        for i, run in enumerate(runs):
            if timed:
                verify(run, "launch", frames, -lift, start-lift, 4+2*i)
            for phase, a, b in (("full", -lift, math.inf), ("outward", start-lift, turn-lift),
                                ("reverse", turn-lift, 0), ("landing", 66.7, math.inf)):
                verify(run, phase, frames, a, b, 4+2*i)
        bounds = [-lift, start-lift, turn-lift, 0, math.inf]
        if timed:
            # The Web submission and the recorded SwiftUI outline are
            # different pipeline stages. Keep the sign of this gap.
            early_offsets.extend(row[6]-row[2] for row in frames
                                 if row[0]+lift <= 100 and row[2] is not None)
        for phase, a, b in zip(phase_rows, bounds, bounds[1:]):
            phase_rows[phase].extend(row for row in frames if a < row[0] <= b)
        if not timed:
            _, x, peak_x, w, peak_w = score(frames, start-lift, turn-lift, 6)
            require(x < 8 and w < 7 and peak_x < 30 and peak_w < 15, f"outward regression on take {index+1}")
            if original:
                _, prior_x, _, prior_w, _ = score(frames, start-lift, turn-lift, 4)
                require(x < prior_x and w < prior_w, f"outward regression on take {index+1}")
        if viewer:
            records.append(dict(frames=[f[:8] for f in frames], start=start-lift, reverse=turn-lift,
                                strip=strip(source, rows[0][0], len(rows))))
            if contacts:
                records[-1]["contacts"] = [[milliseconds(t-lift), x] for t, x, *_ in contacts]
                records[-1]["dwell"] = dwell
    if timed:
        require(early_offsets, "missing launch samples")
        print(f"First 100 ms, Web minus SwiftUI center ({len(early_offsets)} poses): "
              f"mean {mean(early_offsets):.2f} pt, range {min(early_offsets):.2f} to {max(early_offsets):.2f} pt")
    for phase, frames in phase_rows.items():
        values = [score(frames, -math.inf, math.inf, col) for col in (4, 6)]
        print(phase, values[0][0], "before → after (mean / peak pt)",
              " → ".join(f"center {x:.2f} / {mx:.2f}, width {w:.2f} / {mw:.2f}" for _, x, mx, w, mw in values))
        if phase == "Reverse" and not original:
            (_, old_x, _, old_width, _), (_, x, _, width, _) = values
            require(x <= old_x+.01 and width < old_width, "reverse regression")
    if viewer:
        template = Path(__file__).with_name("tablet-drag.html").read_text()
        data = dict(packages=[old["package"], new["package"]], records=records)
        require(template.count("/*study*/") == 1, "missing viewer placeholder")
        viewer.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
        viewer.write_text(template.replace("/*study*/", payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--timed", action="store_true", help="use measured app receipts and simulator frame times")
    mode.add_argument("--dwell", action="store_true", help="use the independent recordings with pauses exchanged")
    parser.add_argument("--compare", type=Path, help="folder with previous.json, webgpu.json and webgl.json")
    parser.add_argument("--viewer", type=Path, help="write an offline HTML comparison")
    args = parser.parse_args()
    default = WEB / "dwell" if args.dwell else WEB / "timed" if args.timed else WEB
    audit(args.compare or default, args.viewer, args.timed, args.dwell)
