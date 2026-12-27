#!/usr/bin/env python3
"""Score two iPadOS Search turns twice and optionally build a standalone viewer."""
import argparse
import base64
import csv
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


def visible(run, clock):
    """Same higher-opacity rule as test-search-tablet, using the recorded numbers."""
    samples = run["samples"]
    require([s[0] for s in samples] == [-run["lift"], *clock], "wrong clock or missing frame")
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


def audit(directory, viewer):
    reports = [json.loads(p.read_text()) for p in
               (WEB / "previous.json", directory / "webgpu.json", directory / "webgl.json")]
    old, new, gl = reports
    require(new["package"] == gl["package"] != old["package"], "wrong package pair")
    for report in reports:
        require(report["columns"] == repeats["COLUMNS"], "wrong submission schema")
        browser, = report["browsers"]
        require(browser["engine"] == "chromium" and len(browser["runs"]) == 4, "missing Chromium replay")
    records = []
    phase_rows = {"Launch and hold": [], "Outward": [], "Reverse": [], "After lift": []}
    for index in range(4):
        source = NATIVE / "repeat" if index >= 2 else NATIVE
        take = 1 + index % 2
        gesture = json.loads((source / "gestures.json").read_text())["takes"][take-1]
        start, _, turn, _, lift = gesture["ms"]
        with (source / "lens.csv").open() as f:
            rows = [(i, row) for i, row in enumerate(csv.DictReader(f))
                    if int(row["take"]) == take and float(row["ms"]) > -lift]
        clock = [float(row["ms"]) for _, row in rows]
        runs = [r["browsers"][0]["runs"][index] for r in reports]
        for i, run in enumerate(runs):
            require((run["take"], run["repeat"], run["lift"]) == (take, index >= 2, lift), "wrong turn")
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
            for phase, a, b in (("full", -lift, math.inf), ("outward", start-lift, turn-lift),
                                ("reverse", turn-lift, 0), ("landing", 66.7, math.inf)):
                verify(run, phase, frames, a, b, 4+2*i)
        bounds = [-lift, start-lift, turn-lift, 0, math.inf]
        for phase, a, b in zip(phase_rows, bounds, bounds[1:]):
            phase_rows[phase].extend(row for row in frames if a < row[0] <= b)
        _, x, peak_x, w, peak_w = score(frames, start-lift, turn-lift, 6)
        _, prior_x, _, prior_w, _ = score(frames, start-lift, turn-lift, 4)
        require(x < min(8, prior_x) and w < min(7, prior_w) and peak_x < 30 and peak_w < 15,
                f"outward regression on take {index+1}")
        if viewer:
            records.append(dict(frames=[f[:8] for f in frames], start=start-lift, reverse=turn-lift,
                                strip=strip(source, rows[0][0], len(rows))))
    for phase, frames in phase_rows.items():
        values = [score(frames, -math.inf, math.inf, col) for col in (4, 6)]
        print(phase, values[0][0], "before → after (mean / peak pt)",
              " → ".join(f"center {x:.2f} / {mx:.2f}, width {w:.2f} / {mw:.2f}" for _, x, mx, w, mw in values))
    if viewer:
        template = Path(__file__).with_name("tablet-drag.html").read_text()
        data = dict(packages=[old["package"], new["package"]], records=records)
        require(template.count("/*study*/") == 1, "missing viewer placeholder")
        viewer.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
        viewer.write_text(template.replace("/*study*/", payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, default=WEB, help="folder containing webgpu.json and webgl.json")
    parser.add_argument("--viewer", type=Path, help="write an offline HTML comparison")
    args = parser.parse_args()
    audit(args.compare, args.viewer)
