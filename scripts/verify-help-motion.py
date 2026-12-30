#!/usr/bin/env python3
"""Regrade HelpLink feedback and popover motion from application-only Mac captures."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/help-routing/motion"
PROFILES = ("swiftui", "desktop", "touch", "reduced")


def require(ok, *context):
    if not ok:
        raise ValueError(context)


def compact(raw, out):
    report = json.loads((raw / "report.json").read_bytes())
    report["actions"] = (raw / "actions.log").read_text().splitlines()
    for event in report["events"]:
        event["ms"] = round(event["ms"], 3)
    times = report.pop("times")
    # Keep every complete frame but only one RGB pixel every four points.
    # The Swift collector already skipped odd rows of the 500 x 340 pt crop.
    frames = np.memmap(raw / "frames.bgra", mode="r", dtype=np.uint8)
    rgb = frames.reshape(len(times), 170, 500, 4)[:, :, :, 2::-1]
    pixels = rgb[:, ::2, ::4]
    out.mkdir(parents=True)
    at = {e["action"]: e["ms"] for e in report["events"]}
    # Preserve each horizontal point of the face for comparison. Duplicate
    # sampled rows for display only, keeping the original aspect ratio.
    faces = [rgb[np.searchsorted(times, at[key]) - 1, :36, 285:355]
             for key in ("down", "held", "opened")]
    Image.fromarray(np.concatenate(faces, axis=1).repeat(2, axis=0)).save(out / "faces.png")
    Image.fromarray(pixels.reshape(len(times), 85 * 125, 3)).save(out / "samples.png")
    (out / "times.json").write_text(json.dumps([round(v, 3) for v in times]) + "\n")
    (out / "events.json").write_text(json.dumps(report, indent=2) + "\n")


def capture(program, out):
    native = ROOT / "reference/interaction"
    with tempfile.TemporaryDirectory() as folder:
        stage = Path(folder)
        swift, driver = stage / "Reference", stage / "Motion"
        subprocess.run(["swiftc", "-parse-as-library", native / "HelpReference.swift",
                        "-o", swift], check=True)
        subprocess.run(["swiftc", "-O", "-parse-as-library", native / "ControlRecording.swift",
                        native / "HelpMotion.swift", "-o", driver], check=True)
        for profile in PROFILES + ("dark",):
            raw = stage / profile
            role = "swiftui" if profile == "dark" else profile
            exe = swift if role == "swiftui" else program.resolve()
            env = dict(os.environ, GLASS_HELP_REFERENCE_DARK="1" if profile == "dark" else "0")
            subprocess.run([driver, exe, role, raw], check=True, env=env)
            compact(raw, out / profile)


def load(folder):
    report = json.loads((folder / "events.json").read_bytes())
    times = np.asarray(json.loads((folder / "times.json").read_bytes()))
    with Image.open(folder / "samples.png") as image:
        require(image.size == (85 * 125, len(times)), "frame count", folder)
        pixels = np.asarray(image).reshape(len(times), 85, 125, 3)
    with Image.open(folder / "faces.png") as image:
        faces = np.asarray(image)
        require(faces.shape == (72, 210, 3)
                and np.array_equal(faces[::2], faces[1::2]), folder, "missing opener samples")
    return report, times, pixels, faces


def project(samples, times, start, stop):
    # Use a separate pair of actual endpoints for each layout. This scalar
    # measures visual change toward the final frame, not physical opacity.
    area = samples.astype(np.float32)
    base = area[np.searchsorted(times, start) - 1]
    delta = area[np.searchsorted(times, stop) - 1] - base
    require(abs(delta).mean() > 1.0, "no visible endpoint change")
    return ((area - base) * delta).sum(axis=(1, 2, 3)) / (delta * delta).sum()


def check(profile, report, times, pixels, faces):
    native = profile in ("swiftui", "dark")
    resume = profile in ("desktop", "touch")
    before = profile == "before"
    diameter = 44 if profile == "touch" else 24
    require(report["profile"] == ("swiftui" if native else "desktop" if before else profile)
            and report["diameter"] == [diameter, diameter] and report["scale"] == 2,
            profile, "opener or scale")
    require(not any(report[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency")),
            "Use standard system settings", profile)
    steps = ["rest", "down", "held", "lift", "opened", "escape", "closed", "early", "interrupt",
             "interrupted", "again", "reopened"]
    if resume:
        steps += ["leave", "resume", "resumed"]
    steps += ["dismiss", "finished"]
    events = report["events"]
    require([e["action"] for e in events] == steps, profile, "input order")
    at = {e["action"]: e["ms"] for e in events}
    require(np.all(np.diff(times) > 0) and np.all(np.diff(list(at.values())) > 0)
            and times[0] < at["rest"] and times[-1] > at["dismiss"], profile, "clock")
    require(210 < at["lift"] - at["down"] < 350, profile, "press duration")
    if not before:
        require(70 < at["interrupt"] - at["early"] < 160, profile, "interruption timing")
    opener = "Calendar help"
    expected = [opener] * 3
    if not (native or before):
        expected = [opener, "Dismiss Escape"] * 2 + [opener] * (2 if resume else 1) + ["Dismiss Action"]
    require(report["actions"] == expected, profile, "duplicate or missing callback")
    counts = {"rest": 0, "held": 0, "opened": 1, "closed": 1, "interrupted": 2,
              "reopened": 3, "resumed": 4, "finished": 4 if resume else 3}
    for e in events:
        step = e["action"]
        if step not in counts:
            continue
        opened = step in ("opened", "reopened", "resumed")
        require(("done" in e) == opened and e["opens"] == counts[step], profile, step, e)
        if native:
            require(e["focus"] == ["AXWindow", "Almanac"], profile, step, "window focus")
        elif step not in ("rest", "held"):
            require(e["focus"] == ["AXButton", "Done" if opened else opener], profile, step, "focus")
    face = project(pixels[:, 3:16, 74:87], times, at["down"], at["held"])
    panel = project(pixels[:, 19:78], times, at["lift"], at["opened"])

    def interval(series, start, end):
        mask = (times >= at[start]) & (times < at[end])
        require(mask.sum() >= 3, profile, start, "insufficient samples")
        return times[mask] - at[start], series[mask]

    t, held = interval(face, "down", "held")
    require(np.any(held[t < 130] >= 0.8), profile, "delayed feedback")
    require(interval(panel, "down", "lift")[1].max() < 0.08, profile, "opened before lift")
    resting, pressed, _ = np.split(faces.astype(np.int16), 3, axis=1)
    y, x = np.where(abs(resting - pressed).max(axis=2) > 6)
    change = pressed.mean() - resting.mean()
    require(len(x) and (change > 0 if profile == "dark" else change < 0),
            profile, "wrong direction of press feedback")
    extent = [int(np.ptp(v)) + 1 for v in (x, y)]
    require(all(abs(side - diameter) <= 2 for side in extent), profile, "press bounds", extent)
    require(abs(len(x) / (np.pi * (diameter / 2) ** 2) - 1) < 0.12, profile, "press area")
    results = {"pressedPt": extent, "heldMs": round(float(t[held >= 0.8][0]))}
    for start, end in (("lift", "opened"), ("escape", "closed"), ("again", "reopened"),
                       ("dismiss", "finished")):
        t, value = interval(panel, start, end)
        if start in ("escape", "dismiss"):
            value = 1 - value
        require(value[-1] > 0.94, profile, start, "incomplete")
        middle = value[(value >= 0.1) & (value < 0.9)]
        distinct = len(np.unique((middle * 100).round()))
        animated = (native or resume) and (native or start != "dismiss")
        require(distinct >= 3 if animated else distinct == 0, profile, start, "intermediate", distinct)
        span = float(t[value >= 0.9][0] - t[value >= 0.1][0])
        if animated:
            require(25 <= span <= 210, profile, start, "10–90% ms", span)
        results[start] = [distinct, round(span)]
    _, interrupted = interval(panel, "early", "interrupted")
    peak = interrupted.max()
    require(peak > 0.1 and interrupted[-1] < 0.05, profile, "failed cancellation")
    results["interruptPeak"] = round(float(peak), 3)
    if resume:
        require(peak < 0.95, profile, "flashed fully open")
        _, reopening = interval(panel, "leave", "resumed")
        require(0.05 < reopening.min() < 0.95 and reopening[-1] > 0.94, profile, "exit interruption")
        results["resumeMinimum"] = round(float(reopening.min()), 3)
    return results


def grade(directory):
    profiles = PROFILES + ("dark",) + (("before",) if directory.resolve() == ARCHIVE.resolve() else ())
    results = {name: check(name, *load(directory / name)) for name in profiles}
    for name in ("desktop", "touch"):
        for action in ("lift", "escape", "again"):
            require(abs(results[name][action][1] - results["swiftui"][action][1]) <= 65,
                    name, action, "outside reference timing band")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="ALMANAC")
    parser.add_argument("output", nargs="?", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.capture:
        if args.output.exists():
            parser.error("Use a fresh output directory")
        capture(args.capture, args.output)
    for profile, result in grade(args.output).items():
        print(profile, result)
