#!/usr/bin/env python3
"""Grade interrupted switch gestures from the binding log and the presented frames."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from switch_recording import Recording, rim

PHASES = """escape-off escape-press escape-drag escape escape-release
disabled-off disabled-press disabled-drag disabled-disable disabled-release enable-idle
restored-off restored-press restored-drag restored-disable enable-held restored-release
replaced-off replaced-press replaced-drag remove remount replaced-release
late-left-off late-left-press late-left-drag late-left-release
late-right-off late-right-press late-right-drag late-right-release fresh-press fresh-release""".split()
CASES = ("escape", "disabled", "restored", "replaced", "late-left", "late-right")


def measure(image, lifted, right):
    if lifted:
        center, width = rim(image)
        assert 48 <= width <= 54 and abs(center - (9 if right else -9)) < 2, (center, width)
        return dict(center_pt=center, rim_span_pt=width)
    white = np.flatnonzero(image[52].min(axis=1) > 235)
    assert 62 <= len(white) <= 66 and np.all(np.diff(white) == 1), len(white)
    center = float((white[0]+white[-1]+1-160)/4)
    assert abs(center - (9 if right else -9)) <= 1, center
    return dict(center_pt=center, white_width_pt=len(white)/2)


def grade(run, before=False):
    count = value = end = 0
    stops = {}
    assert list(run.events) == PHASES
    for name, event in run.events.items():
        assert end <= event["ms"] < event["end"]
        end = event["end"]
        previous = value
        if name.endswith("-off"):
            value = 0  # The host resets between independent cases.
        elif name == "fresh-release":
            value = 1-value
        elif name.endswith("-release"):
            on = ("escape", "late-left") if before else ("escape", "disabled", "restored", "late-right")
            value = int(name.removesuffix("-release") in on)
        count += previous != value
        assert (event["changes"], event["value"]) == (count, value), event
        image = run.at(name, end-event["ms"])
        if name == "remove":
            assert np.ptp(image, axis=(0, 1)).max() == 0
            continue
        lifted = (name.endswith(("-press", "-drag")) or name == "escape"
                  or (not before and name == "enable-held"))
        right = (value or (name.endswith("-drag") and name != "late-right-drag") or name == "escape"
                 or (not before and name in ("disabled-disable", "restored-disable", "enable-held")))
        stops[name] = measure(image, lifted, right)
    outcomes = {key: run.events[key+"-release"]["value"] for key in CASES}
    return dict(releases=outcomes, changes=count, stops=stops)


def movie(root, theme, runs, case):
    # Align input boundaries. Use the end of the reset so each clip starts at rest.
    path = root/f"{theme}-{case}"
    steps = [(case+"-off", 180), (case+"-press", 330), (case+"-drag", 370)]
    if case == "restored":
        steps.extend([("restored-disable", 350), ("enable-held", 360)])
    steps.append((case+"-release", 780))
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "480x104", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for name, duration in steps:
            for ms in np.arange(0, duration, 1000/60):
                frame = np.concatenate([run.at(name, ms+(550 if name.endswith("-off") else 0))
                                        for run in runs.values()], axis=1)
                writer.stdin.write(frame.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0
    Image.fromarray(frame).save(path.with_suffix(".png"))


def compare(root, theme, video):
    apps = ["swiftui", "gpui"]
    if (root/theme/"before").exists():
        apps.insert(1, "before")
    runs = {app: Recording(root/theme/app, theme, PHASES) for app in apps}
    assert len({run.os for run in runs.values()}) == 1
    results = {app: grade(run, app == "before") for app, run in runs.items()}
    for report in results.values():
        report["matched"] = sum(report["releases"][key] == results["swiftui"]["releases"][key] for key in CASES)
    if video:
        assert "before" in runs, "The three-column films require the previous build"
        for case in ("late-left", "restored"):
            movie(root, theme, runs, case)
    return dict(phases=len(PHASES), cases=len(CASES), **results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = {theme: compare(args.root, theme, args.video) for theme in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, "Stale switch measurements"
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    print("Switch release checks passed", args.root)
