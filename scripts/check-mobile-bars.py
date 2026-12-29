#!/usr/bin/env python3
"""Export or recheck SwiftUI tab badges and toolbar spacing, using XCTest frames and native pixels."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image
from webkit_fixture import MODELS, RUNTIME, SOURCE, sim

ROOT = SOURCE.parents[1]
SAVED = ROOT / "evidence/verification/mobile-bars"
SIZES = {"iPhone-17": (402, 874, 3), "iPad-A16": (820, 1180, 2)}
MODES = ("light", "dark", "rtl")
TABS = ("initial", "updated", "selected", "restored")
TOOLS = ("separate", "joined", "split")
LABELS = ("Inbox", "Saved", "Explore")
TOP = ("Write", "Flag", "Add")
BOTTOM = ("Begin", "Pause", "Finish")


def capture(model, out):
    project = SOURCE.with_name("bar-study")
    out.mkdir()
    for name in ("project.yml", "BarStudy.swift", "BarStudyTests.swift"):
        (out / name).write_bytes((project / name).read_bytes())
    subprocess.run(["xcodegen", "generate"], cwd=out, check=True)
    device = sim("create", "Glassloom Bar Study", "com.apple.CoreSimulator.SimDeviceType." + model, RUNTIME)
    try:
        sim("bootstatus", device, "-b")
        with (out / "test.log").open("w") as log:
            subprocess.run(["xcodebuild", "test", "-scheme", "BarStudy", "-jobs", "4",
                            "-destination", "id=" + device, "-derivedDataPath", str(out.parent / "build"),
                            "-resultBundlePath", "results.xcresult", "-parallel-testing-enabled", "NO"],
                           cwd=out, stdout=log, stderr=subprocess.STDOUT, timeout=420, check=True)
        docs = Path(sim("get_app_container", device, "org.cloakyard.glass.barstudy", "data")) / "Documents"
        for mode in MODES:
            file = mode + ".json"
            (out / file).write_bytes((docs / file).read_bytes())
    finally:
        try:
            sim("shutdown", device)
        finally:
            sim("delete", device)
    subprocess.run(["xcrun", "xcresulttool", "export", "attachments", "--filter", "*.png",
                    "--path", "results.xcresult", "--output-path", "raw"], cwd=out,
                   check=True, stdout=subprocess.DEVNULL)


def extract(src, dest, model):
    log = (src / "test.log").read_text()
    assert "SUCCEEDED **" in log and log.count("Test Case '-[BarStudyTests.BarStudyTests test") == 6
    width, height, scale = SIZES[model]
    modes = {m: dict(conditions=json.loads((src / (m + ".json")).read_text()), frames={}, images={})
             for m in MODES}
    for line in log.splitlines():
        if line.startswith("BAR_FRAME "):
            _, mode, state, data = line.split(" ", 3)
            assert state not in modes[mode]["frames"]
            modes[mode]["frames"][state] = json.loads(data)
    folder = dest / model
    folder.mkdir(parents=True)
    for test in json.loads((src / "raw/manifest.json").read_text()):
        for a in test["attachments"]:
            assert not a["isAssociatedWithFailure"]
            mode, state = a["suggestedHumanReadableName"].rsplit("_", 2)[0].split("-")
            assert state in (*TABS, *TOOLS) and state not in modes[mode]["images"]
            assert test["testIdentifier"] == "BarStudyTests/test" + ("Mirrored" if mode == "rtl" else mode.title()) + "()"
            with Image.open(src / "raw" / a["exportedFileName"]) as image:
                assert image.size == (width * scale, height * scale)
                # Exclude the simulator status line. Do not scale or interpolate.
                top = image.crop((0, 28*scale, width*scale, 128*scale))
                bottom = image.crop((0, (height-100)*scale, width*scale, height*scale))
                if state in TABS:
                    band = bottom if model == "iPhone-17" else top
                else:
                    band = Image.new(image.mode, (width*scale, 200*scale))
                    band.paste(top)
                    band.paste(bottom, (0, 100*scale))
                path = folder / f"{mode}-{state}.png"
                band.save(path)
            modes[mode]["images"][state] = sha256(path.read_bytes()).hexdigest()
    report = dict(model=model, runtime=RUNTIME, modes=modes)
    (dest / (model + ".json")).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def badge_boxes(pixels, scale):
    red = (pixels[:, :, 0] > 180) & (pixels[:, :, 0] > pixels[:, :, 1] + 70)
    edges = np.flatnonzero(np.diff(np.r_[False, red.any(axis=0), False])).reshape(-1, 2)
    boxes = []
    for left, right in edges:
        rows = np.flatnonzero(red[:, left:right].any(axis=1))
        boxes.append([float(x) / scale for x in (left, rows[0], right-left, rows[-1]-rows[0]+1)])
    return boxes


def centers(row, keys, width, height, rtl):
    result = []
    for key in keys:
        item = row[key]
        assert item["type"] == 9 and item["enabled"] is True
        x, y, w, h = item["frame"]
        assert 0 <= x < x+w <= width and 0 <= y < y+h <= height and min(w, h) >= 32
        result.append(x + w/2)
    assert result == sorted(result, reverse=rtl)
    return np.array(result)


def verify(folder, model):
    report = json.loads((folder / (model + ".json")).read_text())
    width, height, scale = SIZES[model]
    assert (report["model"], report["runtime"]) == (model, RUNTIME)
    assert set(report["modes"]) == set(MODES)
    positions = {}
    for mode in MODES:
        tablet, rtl = model == "iPad-A16", mode == "rtl"
        row = report["modes"][mode]
        assert row["conditions"] == dict(scale=scale, os="Version 27.3 (Build 24C64)", key=True,
                                         rtl=rtl, dark=mode == "dark", increasedContrast=False,
                                         reduceMotion=False, reduceTransparency=False)
        frames = row["frames"]
        assert set(frames) == set(row["images"]) == set(TABS + TOOLS)
        for state in TABS + TOOLS:
            path = folder / model / f"{mode}-{state}.png"
            assert sha256(path.read_bytes()).hexdigest() == row["images"][state]
            with Image.open(path) as image:
                assert image.size == (width * scale, (100 if state in TABS else 200) * scale)
                pixels = np.asarray(image.convert("RGB"), dtype=int)
            data = frames[state]
            if state in TABS:
                xs = centers(data, LABELS, width, height, rtl)
                assert [key for key in LABELS if data[key]["selected"]] == [
                    "Explore" if state in ("selected", "restored") else "Inbox"]
                changed = state in ("updated", "selected")
                values = ["7 items", "", "128 items"] if changed else ["", "New", "12 items"]
                # iPad shows the same badges but XCTest reports empty values.
                assert [data[k]["value"] for k in LABELS] == ([""]*3 if tablet else values)
                boxes = badge_boxes(pixels, scale)
                assert len(boxes) == 2
                for i, (x, _, w, h) in zip((0 if changed else 1, 2), boxes[::-1] if rtl else boxes):
                    dx = (x + w/2 - xs[i]) * (-1 if rtl else 1)
                    assert 4 <= dx <= 48 and 16 <= w <= 38 and 16 <= h <= 22, (model, mode, state, boxes)
                    assert abs(x + w/2 - xs[i]) == min(abs(x + w/2 - xs))
            else:
                xs = centers(data, TOP, width, height, rtl)
                bottom = centers(data, BOTTOM, width, height, rtl)
                assert abs(bottom[1] - width/2) <= 0.5 and abs(bottom[0] + bottom[2] - width) <= 1
                assert np.allclose(bottom, positions.setdefault((mode, "bottom"), bottom))
            axis = width-xs if rtl else xs
            key = "tabs" if state in TABS else "joined" if state == "joined" else "separate"
            assert np.allclose(axis, positions.setdefault(key, axis), atol=.5)
    fixed = np.diff(positions["separate"])[1]
    joined = np.diff(positions["joined"])[1]
    assert 2 <= fixed - joined <= 6
    print(model, "21 frames, 24 painted badges, fixed gap adds", round(fixed - joined, 3), "pt")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture", type=Path, help="fresh output directory for new simulator captures")
    group.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O")
    folder = args.capture.resolve() if args.capture else SAVED
    if args.capture:
        folder.mkdir(parents=True)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            for model in MODELS:
                scratch = Path(tmp) / model
                capture(model, scratch)
                extract(scratch, folder, model)
    for model in MODELS:
        verify(folder, model)


if __name__ == "__main__":
    main()
