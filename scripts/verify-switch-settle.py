#!/usr/bin/env python3
"""Measure the last visible change after a switch release and verify the subsequent idle window."""
import argparse
import json
import runpy
import subprocess
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image

from switch_recording import Recording

PHASES = """off click-right click-left early-right early-left turn-right reset-right on
turn-left reset-left off-again late-right late-left repeat-right repeat-left""".split()
CASES = [name for name in PHASES if name.startswith(("click-", "early-", "turn-", "late-", "repeat-"))]


def white(image, right):
    core = np.flatnonzero(image[52].min(axis=1) > 235)
    assert 62 <= len(core) <= 66 and np.all(np.diff(core) == 1)
    assert abs((core[0]+core[-1]+1-160)/4 - (9 if right else -9)) <= .75


def stable_ms(times, mismatch):
    # An early match followed by another oscillation is not the end of motion.
    assert len(times) == len(mismatch) and not mismatch[-1]
    idx = np.flatnonzero(mismatch)
    return round(float(times[idx[-1]+1] if len(idx) else times[0]), 2)


def measure(run, native):
    results = {}
    value = changes = end = 0
    assert list(run.events) == PHASES
    for name, e in run.events.items():
        assert end <= e["ms"] < e["end"]
        end = e["end"]
        if name in ("on", "off-again") or (name in CASES and not name.startswith("turn-")):
            changes += 1
            value = 1-value
        assert (e["changes"], e["value"]) == (changes, value), name
        if name not in CASES:
            if not name.startswith("reset-"):
                white(run.at(name, end-e["ms"]), value)
            continue
        assert e["ms"] < e["drag"] <= e["turn"] <= e["release"] < e["settled"]
        kind, side = name.split("-")
        assert value == ((side == "right") != (kind == "turn"))
        outward = e["turn"]-e["drag"]
        expected = {"early": 95, "late": 230, "turn": 230}.get(kind, 0)
        assert abs(outward-expected) < 12 and abs(e["release"]-e["turn"]-(65 if kind == "turn" else 0)) < 12
        assert e["settled"]-e["release"] >= 800 and end-e["settled"] >= 200
        # Compare against the other click at the same endpoint, never against
        # the last sample of this gesture, which might itself be stuck.
        ref = ("click" if kind == "repeat" else "repeat") + ("-right" if value else "-left")
        event = run.events[ref]
        target = run.at(ref, event["end"]-event["ms"])
        white(target, value)
        ids = np.flatnonzero((run.times >= e["release"]) & (run.times < end))
        times = run.times[ids]-e["release"]
        assert len(ids) >= 25 and times[0] < 60 and times[-1] >= 975, name
        # Small SwiftUI edge-color fluctuations can persist after the thumb
        # stops moving. Keep a shared visual threshold and exact GPUI check.
        error = abs(run.frames[ids].astype(np.int16)-target).max(axis=(1, 2, 3))
        assert error.max() > 60 and (error[times >= 800] <= 5).all(), name
        row = dict(outward_ms=round(outward, 2), visible_ms=stable_ms(times, error > 5),
                   last_error=int(error[-1]))
        if native:
            assert e["renders"] == e["finalRenders"] == e["idleRenders"] == -1
        else:
            assert 0 <= e["renders"] < e["finalRenders"] == e["idleRenders"], (name, e)
            assert not error[times >= 800].any(), name
            row.update(exact_ms=stable_ms(times, error > 0),
                       renders=e["finalRenders"]-e["renders"], idle=e["idleRenders"]-e["finalRenders"])
        results[name] = row
    assert list(results) == CASES and changes == 10
    return results


def compare(root):
    apps = ["swiftui", "gpui"]
    if (root/"light"/"previous").exists():
        apps.insert(1, "previous")
    if (root/"light"/"short").exists():
        apps.insert(1, "short")
    runs, summary = {}, {}
    for theme in ("light", "dark"):
        rows = {}
        for app in apps:
            run = Recording(root/theme/app, theme, PHASES)
            if app == "swiftui":
                os = run.os
            assert run.os == os
            rows[app] = measure(run, app == "swiftui")
            for name, row in rows[app].items():
                row["error_ms"] = round(abs(row["visible_ms"]-rows["swiftui"][name]["visible_ms"]), 2)
        runs[theme] = dict(os=os, **rows)
    for app in apps:
        rows = [(name, row) for run in runs.values() for name, row in run[app].items()]
        metrics = dict(count=len(rows), median_ms=round(median(r["visible_ms"] for _, r in rows), 2),
                       mean_error_ms=round(sum(r["error_ms"] for _, r in rows)/len(rows), 2),
                       by_kind_ms={k: round(median(r["visible_ms"] for n, r in rows if n.startswith(k)), 2)
                                   for k in ("click", "early", "turn", "late", "repeat")})
        if app != "swiftui":
            metrics.update(renders=sum(r["renders"] for _, r in rows), idle=sum(r["idle"] for _, r in rows),
                           latest_exact_ms=max(r["exact_ms"] for _, r in rows))
        summary[app] = metrics
    return dict(runs=runs, summary=summary)


def movie(root, theme):
    runs = [Recording(root/theme/app, theme, PHASES) for app in ("swiftui", "previous", "gpui")]
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "480x184", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(root/(theme+".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for name in ("click-right", "click-left", "early-right", "early-left"):
            # Fixed 20 × 10 px crop at the outer edge of the resting thumb.
            # Repeat whole pixels to show small movements without interpolation.
            x = 130 if name.endswith("right") else 30
            for i in range(120):
                panels = []
                for run in runs:
                    e = run.events[name]
                    frame = run.at(name, e["release"]-e["ms"]-125+i*1000/120)
                    detail = frame[47:57, x-10:x+10].repeat(8, axis=0).repeat(8, axis=1)
                    panels.append(np.concatenate((frame, detail), axis=0))
                strip = np.concatenate(panels, axis=1)
                if name == "click-right" and i == 58:
                    Image.fromarray(strip).save(root/(theme+".png"))
                writer.stdin.write(strip.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


def linux_window(folder, backend, scale):
    data = json.loads((folder/"drag.json").read_text())
    assert data["backend"] == backend and data["scale"] == scale
    assert (folder/"changes.txt").read_text().splitlines() == ["switch change true", "switch change false"]*6
    events = iter(data["events"])

    def read(name, expected, ms):
        event = next(events)
        assert event["name"] == name and event["click"] and event["checked"] == expected, event
        assert ms-1 <= event["beginMs"] < event["endMs"] < ms+125, event
        with Image.open(folder/(name+".png")) as image:
            assert image.size == (360*scale, 200*scale)
            return np.asarray(image.convert("RGB"))

    changes = {}
    for name in CASES:
        kind, side = name.split("-")
        expected = (side == "right") != (kind == "turn")
        early, held, idle = [read(f"{name}-{ms}", expected, ms) for ms in (120, 600, 1000)]
        reference = ("repeat" if kind == "click" else "click") + ("-right" if expected else "-left")
        with Image.open(folder/(reference+"-1000.png")) as image:
            target = np.asarray(image.convert("RGB"))
        assert np.array_equal(held, idle) and np.array_equal(idle, target), (folder, name)
        changes[name] = int(np.count_nonzero(np.any(early != idle, axis=2)))
        assert changes[name] > 0, (folder, name, "no motion")
        if kind == "turn":
            read("reset-"+side, not expected, 780)
    assert next(events, None) is None
    # The same pointer is visible on Sway. Check the exposed part of the
    # track well away from both pointer tips to establish the binding's color.
    with Image.open(folder/"click-left-1000.png") as off, Image.open(folder/"click-right-1000.png") as on:
        for image, right in ((off, False), (on, True)):
            rgb = image.convert("RGB")
            left_red, right_red = [rgb.getpixel((x*scale, 100*scale))[0] for x in (160, 200)]
            assert (left_red < 160 and right_red > 235) if right else (right_red < 160 and left_red > 235)
    adapter = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                   if "deviceName" in line)
    return dict(adapter=adapter, exact_releases=len(changes), changed_pixels_at_120_ms=changes)


def linux(root, theme):
    reference = runpy.run_path(str(Path(__file__).with_name("verify-switch.py")))["linux"]
    assert reference(root, theme) == json.loads((root/"results.json").read_text())
    return {f"{backend}-{scale}": linux_window(root/f"{backend}-{scale}", backend, scale)
            for backend in ("x11", "wayland") for scale in (1, 2)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    if args.video and (args.linux or not (args.root/"light"/"previous").exists()):
        parser.error("--video needs a Mac comparison with both builds")
    report = linux(args.root, args.linux) if args.linux else compare(args.root)
    path = args.root/("settle.json" if args.linux else "results.json")
    if args.video:
        for theme in ("light", "dark"):
            movie(args.root, theme)
    if args.check_recorded:
        if not args.linux:
            after = report["summary"]["gpui"]
            assert after["count"] == 20 and after["latest_exact_ms"] < 600
            if "previous" in report["summary"]:
                before = report["summary"]["previous"]
                assert after["renders"] < before["renders"]
                assert after["mean_error_ms"] < before["mean_error_ms"]
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    if args.linux:
        print("Verified 40 Linux switch releases at 600 and 1000 ms", args.linux)
    else:
        print("Verified 20 switch releases and idle periods", report["summary"]["gpui"])
