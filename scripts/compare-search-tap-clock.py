#!/usr/bin/env python3
"""Regrade matched iPad Search returns, including timing sensitivity on a held-out session."""
import argparse
import base64
import json
import math
from pathlib import Path
import runpy

import numpy as np

capture = runpy.run_path(str(Path(__file__).with_name("check-search-tap-clock.py")))
native = capture["DEFAULT"]
DEFAULT = capture["tabs"]["DEFAULT"].parent / "clock"


def pairs(run, reference, opaque):
    visual = run["clock"] == "visual"
    frames = reference["frames"]
    offset = frames[0][1] if visual else 0
    lift = reference["lastDetached"] - offset if visual else reference["lift"]
    if not math.isclose(run["lift"], lift, abs_tol=.001) or run["rest"] != [304.5, 81]:
        raise ValueError("Wrong release or final selection")
    times = np.array([0] + [row[1]-offset for row in frames[int(visual):]])
    samples = run["samples"]
    if len(samples) != len(times) or not np.allclose(
            [s[0] for s in samples], times-lift, atol=.006, rtol=0):
        raise ValueError("Different Web sample times")
    if opaque:
        if any(not (math.isfinite(x) and math.isfinite(width) and 0 < opacity <= 1 and width > 0)
               for _, x, width, opacity in samples):
            raise ValueError("Invisible fallback")
        web = [s[1:3] for s in samples]
    else:
        web = capture["tabs"]["visible_shapes"](samples)
    # The visual run treats the first changed frame as time zero.
    # Exclude the extra resting sample in the app-clock run only.
    matched = np.asarray(web)[-len(frames):]
    errors = np.array([[ms, *abs(p-[x, width])] for (_, ms, x, width), p in
                       zip(frames, matched, strict=True) if x is not None])
    for name, group in (("full", errors), ("first100", errors[errors[:, 0] <= 100]),
                        ("landing", errors[errors[:, 0] > lift+offset+66.7])):
        if len(group) != run[name]["count"]:
            raise ValueError(f"Different {name} frame count")
        for i, axis in enumerate(("center", "width"), 1):
            for stat, reducer in (("mae", np.mean), ("max", np.max)):
                if not math.isclose(run[name][axis][stat], reducer(group[:, i]), abs_tol=.011):
                    raise ValueError(f"Stale {name} {axis} {stat}")
    return matched, np.column_stack((times, web))


def grade(report, references, api):
    opaque = api == "trajectory"
    expected = ["chromium", "firefox", "webkit"] if opaque else ["chromium"]
    if [b["engine"] for b in report["browsers"]] != expected:
        raise ValueError("Missing browser")
    results = {}
    for browser in report["browsers"]:
        for run, (key, reference) in zip(browser["runs"], references.items(), strict=True):
            if (run["session"], run["take"], run["clock"]) != key:
                raise ValueError("Incorrect replay order")
            adapter = run.get("adapter") or {}
            if api == "hardware" and (adapter.get("vendor") != "apple"
                                      or adapter.get("isFallbackAdapter") is not False):
                raise ValueError("Missing hardware WebGPU adapter")
            if api == "webgl" and "Metal" not in adapter.get("renderer", ""):
                raise ValueError("Missing Metal WebGL renderer")
            result = pairs(run, reference, opaque)
            if browser["engine"] == "chromium":
                results[key] = result
    return results


def launch_errors(references, results, session, clock, delay=0):
    rows = []
    for (name, take, kind), ref in references.items():
        if name != session or kind != clock:
            continue
        matched, curve = results[(name, take, kind)]
        for j, (frame, t, x, width) in enumerate(ref["frames"]):
            if x is None or t > 100:
                continue
            value = matched[j]
            if delay:
                # Never extrapolate before down. The initial selection
                # remains at its resting bounds until the shifted clock starts.
                value = [np.interp(max(0, t-delay), curve[:, 0], p) for p in curve[:, 1:].T]
            rows.append([frame, *np.subtract(value, [x, width])])
    return np.array(rows)


def describe(errors):
    values = np.abs(errors[:, 1:])
    return f"{len(values)} poses, mean {values.mean(axis=0).round(2)}, peak {values.max(axis=0).round(2)}"


def analyze(folder, viewer=None):
    references = {}
    for name in ("one", "two"):
        for ref in json.loads((native / name / "replay.json").read_text()):
            for clock in ("visual", "receipt"):
                references[name, ref["take"], clock] = ref
    builds, paths = {}, {}
    for stage in ("old", "new"):
        for api in ("hardware", "webgl", "trajectory"):
            if stage == "old" and api == "trajectory":
                continue
            report = json.loads((folder / f"{stage}-{api}.json").read_text())
            if builds.setdefault(stage, report["package"]) != report["package"]:
                raise ValueError("Mixed modules within one stage")
            paths[stage, api] = grade(report, references, api)
    if builds["old"] == builds["new"]:
        raise ValueError("Expected two distinct packages")
    current = paths["new", "hardware"]
    for (stage, api), data in paths.items():
        if api == "trajectory":
            continue
        delta = np.vstack([data[k][0]-current[k][0] for k in current])
        peak = np.abs(delta).max(axis=0)
        if max(peak) > .05:
            raise ValueError(f"WebGPU and {stage} {api} diverged by {peak}")
        print(stage, api, len(delta), "samples, max changes", peak.round(3))
    # Estimate a common time translation once on session one. Do not
    # change the original scores or recalibrate on session two.
    def shifted(name, delay):
        return launch_errors(references, current, name, "receipt", delay)
    delay = min(np.arange(0, 36, .25), key=lambda d: abs(shifted("one", d)[:, 1]).mean())
    for name in ("one", "two"):
        first = launch_errors(references, current, name, "visual")
        second = shifted(name, 0)
        if not np.array_equal(first[:, 0], second[:, 0]):
            raise ValueError("Different SwiftUI frames on the two clocks")
        print(f"{name} visual: {describe(first)}")
        print(f"{name} receipt: {describe(second)}, Web left of SwiftUI on {int(sum(second[:, 1]<0))} frames")
        print(f"{name} diagnostic +{delay} ms: {describe(shifted(name, delay))}")
    if viewer:
        export(viewer, references, current, builds["new"])


def export(viewer, references, results, module):
    sessions = []
    def encode(path):
        return base64.b64encode(path.read_bytes()).decode("ascii")

    for name in ("one", "two"):
        folder = native / name
        strips = json.loads((folder / "frames.json").read_text())["takes"]
        runs, head, tail = [], 0, 0
        for i, strip in enumerate(strips, 1):
            ref = references[name, i, "receipt"]
            rows = []
            lengths = len(strip["pts600"])
            for k, frame in enumerate(ref["frames"], 1):
                image = [0, head+k] if k < lengths else [1, tail+k-lengths]
                rows.append([*frame, *image, *results[name, i, "visual"][0][k-1],
                             *results[name, i, "receipt"][0][k-1]])
            runs.append(dict(lift=ref["lift"], rows=rows))
            head += lengths
            tail += len(rows)+1-lengths
        sessions.append(dict(runs=runs, images=[encode(folder / "tabs.png"), encode(folder / "lens-tail.png")]))
    template = Path(__file__).with_name("tablet-clock.html").read_text()
    payload = json.dumps(dict(module=module, sessions=sessions), allow_nan=False, separators=(",", ":"))
    viewer.write_text(template.replace("/*study*/", payload.replace("<", r"\u003c")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--viewer", type=Path)
    args = parser.parse_args()
    analyze(args.directory, args.viewer)
