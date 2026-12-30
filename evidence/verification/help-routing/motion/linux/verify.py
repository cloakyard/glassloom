"""Regrade Ubuntu HelpLink button feedback, interruption, focus and held key delivery."""
import argparse
import json
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "scripts/verify-help-motion.py").is_file())
MAC = runpy.run_path(str(ROOT / "scripts/verify-help-motion.py"))
require = MAC["require"]
face_stats = runpy.run_path(str(MAC["ARCHIVE"] / "windows/face/verify.py"))["face_stats"]


def face(strip, diameter, light_ink=False):
    stats = face_stats(strip, diameter)
    require(min(stats["contrast"]) >= 4.5, "glyph contrast", stats)
    rest, held, up = np.split(strip.astype(np.float32), 3, axis=1)
    y, x = np.where(abs(rest - held).max(axis=2) > 6)
    extent = [int(np.ptp(axis)) + 1 for axis in (x, y)]
    require(all(abs(n - diameter) <= 2 for n in extent), "held diameter", extent)
    require(abs(len(x) / (np.pi * (diameter / 2)**2) - 1) < .12, "held area", len(x))
    y, x = np.indices(rest.shape[:2])
    radius = np.hypot(y - 35.5, x - 34.5) / (diameter / 2)
    ring = (radius >= .5) & (radius < .8)
    resting, pressed, released = [float(img[ring].mean()) for img in (rest, held, up)]
    change = pressed - resting
    require((change > 15 if light_ink else change < -15) and abs(resting - released) < 3,
            "release", resting, pressed, released)
    return dict(bounds=extent, rest=round(resting, 2), delta=round(change, 2),
                contrast=stats["contrast"])


def reference(profile="swiftui"):
    raw = MAC["load"](MAC["ARCHIVE"] / profile)
    return face(raw[-1], 24, profile == "dark"), MAC["check"](profile, *raw)


def focus(nodes, expected):
    names = [key for key, info in nodes.items() if info[-2]]
    require(names == ([expected] if expected else []), "focused controls", names, expected)
    if expected:
        require(nodes[expected][0] == "button" and nodes[expected][-1], expected, "disabled")


def nested(report):
    states = report["states"]
    for stage, name in [("click", "Session help"), ("single", "Calendar help"), ("open", "Session help"), ("next", "Done"), ("previous", "Session help"),
                        ("session", "Back"), ("blocked", "Back"), ("held", "Session help"),
                        ("fresh", "Calendar help"), ("reopen", "Session help"), ("invoke", "Back"),
                        ("back", "Session help"), ("done", "Calendar help"), ("keyboard", "Session help"),
                        ("child", "Back"), ("return", "Session help"), ("last", "Done"), ("finished", "Calendar help")]:
        focus(states[stage], name)
        require(("Back" in states[stage]) == (name == "Back"), stage, "child visibility")
        require(("Done" in states[stage]) == (name != "Calendar help"), stage, "parent visibility")
    require(report["actions"] == ["Calendar help", "Dismiss Escape", "Calendar help",
                                  "Session help", "Dismiss Escape"] +
            ["Calendar help", "Session help", "Dismiss Action"] * 2, "nested callbacks")


def measure(folder, report, swift):
    profile = report["profile"]
    reduced = profile == "reduced"
    states = report["states"]
    diameter = 44 if profile == "touch" else 24
    stages = ["start", "rest", "held", "opened", "closed", "keyboard", "outside", "warm",
              "done", "interrupted", "accessible"] + ([] if reduced else ["resumed"]) + ["finished"]
    require(list(states) == stages, profile, "missing or reordered states")
    for state, peers in states.items():
        button = peers["Calendar help"]
        require(button[0] == "button" and button[3:5] == [diameter, diameter]
                and button[1:5] == states["start"]["Calendar help"][1:5], profile, state, button)
        opened = state in ("opened", "keyboard", "warm", "accessible", "resumed")
        require(("Done" in peers) == opened == ("Calendar help dialog" in peers), profile, state)
        if opened:
            require(peers["Calendar help dialog"][1:5] == [374, button[2] + diameter + 13, 306, 222],
                    profile, state, "panel anchor or size")
            focus(peers, "Done")
        elif state not in ("start", "rest", "held"):
            focus(peers, "Calendar help")
    expected = ["Calendar help", "Dismiss Escape", "Calendar help", "Dismiss Outside",
                "Calendar help", "Dismiss Action", "Calendar help", "Dismiss Escape", "Calendar help"]
    if not reduced:
        expected.append("Calendar help")
    require(report["actions"] == expected + ["Dismiss Action"], profile, report["actions"])
    with Image.open(folder / "faces.png") as image:
        require(image.size == (210, 72), "button strip")
        ring = face(np.asarray(image), diameter)
    require(abs(abs(ring["delta"]) - abs(swift[0]["delta"])) < 15, profile, "press contrast")
    # Dark Almanac has an explicit bright toolbar, unlike the dark Mac reference.
    # Its gray face still needs a dark glyph, checked above through all three states.
    if "appearance" in report:
        require(140 < ring["rest"] < 200, profile, "dark app over light toolbar")
    else:
        require(abs(ring["rest"] - swift[0]["rest"]) < 25, profile, "rest contrast")
    times = report["times"]
    with Image.open(folder / "samples.png") as image:
        require(image.size == (88 * 80, sum(map(len, times.values()))), profile, "sample grid")
        pixels = np.asarray(image).reshape(-1, 80, 88, 3).astype(np.float32)
    frames = {}
    off = 0
    for name, t in times.items():
        require(t[0] == 0 < t[-1] and np.all(np.diff(t) > 0), profile, name, "clock")
        frames[name] = pixels[off:off+len(t)]
        off += len(t)

    def project(area, closed, shown):
        delta = shown - closed
        require(abs(delta).mean() > 1, profile, "missing signal")
        return ((area - closed) * delta).sum(axis=(1, 2, 3)) / (delta * delta).sum()

    patch = frames["down"][:, :14, 73:]
    press = project(patch, patch[0], patch[-1])
    response = round(next(t for t, value in zip(times["down"], press) if value >= .8))
    require(response < 130 and 220 <= times["down"][-1] < 350 and report["heldMs"] >= times["down"][-1], profile, "press time", response)
    panel = frames["lift"][:, 17:76]
    levels = {name: project(data[:, 17:76], panel[0], panel[-1]) for name, data in frames.items()}
    require(max(levels["down"]) < .08, profile, "panel opened before release")
    result = dict(face=ring, feedbackMs=response)
    for name in ("lift", "escape", "keyboard", "outside", "warm", "done", "accessible", "action"):
        series = levels[name]
        if name in ("escape", "outside", "done", "action"):
            series = 1 - series
        require(series[0] < .08 and series[-1] > .94, profile, name, "endpoints")
        distinct = len(set(np.round(series[(series >= .1) & (series < .9)] * 100)))
        t = np.asarray(times[name])
        span = round(float(t[series >= .9][0] - t[series >= .1][0]))
        result[name] = [round(float(t[series >= .1][0])), span, distinct]
        if reduced or name in ("done", "action"):
            require(distinct == span == 0, profile, name, "unexpected motion")
        elif name != "lift":
            require(distinct >= 1 and 20 < span <= 220, profile, name, "missing motion", span)
    reverse = levels["reverse"]
    result["peak"] = round(float(reverse.max()), 3)
    require(80 <= report["interruptMs"] < 130 and reverse[-1] < .08, profile, "interruption")
    if reduced:
        require(reverse.max() >= .94, "reduced opening")
    else:
        require(.08 < reverse.max() < .94, profile, "interruption peak", reverse)
        resume = levels["resume"]
        require(50 <= report["resumeMs"] < 100, profile, "resume clock")
        result["resumeMinimum"] = round(float(resume.min()), 3)
        require(.06 < resume.min() < .97 and resume[-1] > .94, profile, "resume", resume)
        for name, target in (("warm", "lift"), ("escape", "escape"), ("accessible", "again")):
            require(abs(result[name][1] - swift[1][target][1]) <= 65, profile, name, "timing band")
    return result


def keys(report, baseline=False):
    events = report["actions"]
    groups = []
    down = []
    for event in events:
        fields = event.split()
        if fields[0] == "down":
            down.append(fields[1:])
        else:
            require(down and all(row[0] == fields[1] for row in down), "release order", event)
            groups.append((fields[1], down, fields[2] if len(fields) == 3 else ""))
            down = []
    require(not down, "missing keyup")
    require([g[0] for g in groups] == ["b", "b", "a", "c", "a", "a", "escape", "escape"],
            "keys", groups)
    for index, (name, presses, text) in enumerate(groups):
        require((len(presses) >= 4 if index in (0, 6) else len(presses) == 1), "repeat count", index)
        for position, (_, control, repeated) in enumerate(presses):
            require(control == str(index == 2).lower(), index, "modifiers")
            require(repeated == str(position > 0 and not baseline).lower(), index, "repeat flag")
    count = len(groups[0][1])
    require([g[2] for g in groups] == ["b"*count, "b"*(count+1), "b"*(count+1), "c", "ca",
                                       "caa", "caa", "caa"], "text or selection changed")
    return count, len(groups[6][1])


def startup(folder, report):
    require(report["actions"] == ["Calendar help", "Dismiss Escape"] * 2, "startup callbacks")
    with Image.open(folder / "samples.png") as image:
        t = report["times"]
        pixels = np.asarray(image).reshape(-1, 80, 88, 3)[:, 17:76].astype(np.float32)
        require(len(pixels) == sum(map(len, t.values())), "startup frames")
    cursor = 0
    result = []
    for name, times in t.items():
        frames = pixels[cursor:cursor+len(times)]
        cursor += len(times)
        if name not in ("first", "second"):
            continue
        delta = frames[-1] - frames[0]
        require(abs(delta).mean() > 1., "incomplete startup readback")
        levels = ((frames - frames[0]) * delta).sum((1, 2, 3)) / (delta * delta).sum()
        result.append([round(next(ms for ms, value in zip(times, levels) if value >= fraction))
                       for fraction in (.01, .1, .9)])
    require(len(result) == 2, "startup trials")
    return result


def grade(directory):
    swift, dark = reference(), reference("dark")
    print("SwiftUI", swift)
    print("SwiftUI dark", dark)
    reports = {}
    for profile in ("desktop", "touch", "dark", "dark-touch", "reduced", "desktop-nested",
                    "touch-nested", "keys"):
        folder = directory / profile
        report = json.loads((folder / "events.json").read_text())
        is_dark = profile.startswith("dark")
        expected = "desktop" if profile == "dark" else profile.removeprefix("dark-").split("-")[0]
        require(report["profile"] == expected, profile, "wrong profile")
        require(report.get("appearance") == ("(<uint32 1>,)" if is_dark else None),
                profile, "wrong appearance")
        require(report["os"].startswith("Ubuntu") and report["machine"] == "aarch64"
                and report["scale"] == 1 and report["display"] == "Xvfb"
                and report["input"] == "xdotool" and "lvp_icd" in report["driver"],
                "host", profile)
        require(re.fullmatch("[a-f0-9]{64}", report["sha256"]), "binary", profile)
        if profile.endswith("-nested"):
            nested(report)
        elif profile == "keys":
            print("Key repeats", keys(report))
        else:
            print(profile, measure(folder, report, dark if is_dark else swift))
        reports[profile] = report
    require(len({r["sha256"] for name, r in reports.items() if name != "keys"}) == 1,
            "Almanac builds differ")
    for profile in ("cold", "reused", "reused2"):
        folder = directory / profile
        report = json.loads((folder / "events.json").read_text())
        require(report["sha256"] == reports["desktop"]["sha256"], "startup executable")
        print(profile, startup(folder, report))
    if directory == HERE:
        # Archived unpatched X11 runs document the original cross-layer dismissal.
        original = json.loads((directory / "baseline-nested/events.json").read_text())
        require(original["sha256"] != reports["desktop"]["sha256"], "baseline identity")
        focus(original["states"]["blocked"], "Back")
        focus(original["states"]["held"], "Calendar help")
        require("Done" not in original["states"]["held"], "baseline parent did not close")
        keys(json.loads((directory / "baseline-keys/events.json").read_text()), True)
    print("Desktop and touch AT-SPI focus, child dismissal and fresh Escape passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=HERE)
    grade(parser.parse_args().folder)
