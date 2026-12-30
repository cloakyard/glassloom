#!/usr/bin/env python3
"""Compare a hidden GPUI Metal reader with the SwiftUI stack and grid captures."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/verification"
STACK = BASE / "stack-reader/swiftui"
GRID = BASE / "lazy-grid/swiftui"
ARCHIVE = BASE / "stack-reader/mac"
THEMES = ("light", "dark")


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/reader.rs"
        scene = "crates/glassloom/examples/stack_reader/scene.rs"
        _, files = inspector["sources"]({example: native / "StackReader.rs", scene: ROOT / scene})
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / "EdgeAppearance.m").read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example",
                   "reader", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "reader"]
        for theme in THEMES:
            data = subprocess.check_output([binary, theme], cwd=out, timeout=90)
            (out / f"{theme}.json").write_bytes(data)


def read(path):
    return json.loads(path.read_text())


def pixels(path):
    with Image.open(path) as image:
        if "icc_profile" in image.info:
            source = ImageCms.ImageCmsProfile(BytesIO(image.info["icc_profile"]))
            image = ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"), outputMode="RGB")
        return np.array(image.convert("RGB"), dtype=int)


def grade(scene, out):
    sources = sorted(scene.glob("*.png"))
    assert len(sources) == (14 if scene == STACK else 24)
    maximum = 0
    for source in sources:
        errors = np.abs(pixels(source) - pixels(out / source.name))
        assert errors.max() <= 1, (source.name, errors.max())
        maximum = max(maximum, int(errors.max()))
    return {"images": len(sources), "maxChannelError": maximum}


def check_edit(data):
    native = GRID if data["grid"] else STACK
    recorded = read(native / (data["axis"] + ".json"))["states"]
    assert len(recorded) == 6
    for gpui, swift in zip(data["states"], recorded, strict=True):
        assert gpui["step"] == swift["step"]
        for field, ref in zip(gpui["controls"], swift["controls"], strict=True):
            left, top, right, bottom = field["bounds"]
            assert [left, top, right-left, bottom-top] == ref["bounds"]
            assert field["focus"] == ref["focused"] and field["value"] == ref["value"]


def check_motion(samples, reference):
    times = np.array([t for t, _ in samples])
    assert len(times) == 44 and np.all(np.diff(times) > 0)
    errors = []
    for axis in (0, 1):
        positions = np.array([pair[axis] for _, pair in samples])
        assert np.all(np.diff(positions) >= 0)
        assert positions[0] < 1 and positions[-1] == 260
        t, y = np.array([(t, y) for i, t, y in reference if i == axis]).T
        assert len(t) >= 40 and np.all(np.diff(t) > 0)
        expected = np.interp(times, np.r_[0, t], np.r_[0, y])
        error = np.abs(positions - expected)
        assert error.max() < 8, (axis, error.max())
        errors.append(round(float(error.max()), 3))
    return errors


def check_touch(samples):
    cases = [("vertical", False), ("horizontal", False),
             ("vertical", True), ("horizontal", True),
             ("gap", False), ("clipped", False)]
    assert [(r["running"], r["target"], r["pan"]) for r in samples] == [
        (moving, target, pan) for moving in (False, True) for target, pan in cases]
    for row in samples:
        before, held, after = (row[k] for k in ("before", "held", "cancelled"))
        assert len(before) == len(held) == len(after) == 2
        for i, axis in enumerate(("vertical", "horizontal")):
            if row["running"]:
                assert 0 < before[i] < 260
            else:
                assert before[i] == 0
            if axis == row["target"]:
                assert held[i] == before[i], row
                assert abs(after[i] - held[i] - (16 if row["pan"] else 0)) < .001, row
            else:
                # A second strip is animating at the same time. In the gap
                # and below clipped content, neither strip should stop.
                assert before[i] < held[i] < after[i] <= 260, row


def verify(out):
    report = {"stack": grade(STACK, out), "grid": grade(GRID, out)}
    for theme in THEMES:
        row = read(out / (theme + ".json"))
        native = read(STACK / (theme + ".json"))
        settings = row["settings"]
        assert settings["appearance"].lower() == theme
        assert settings["scale"] == native["scale"] == 2
        assert not settings["reduceTransparency"] and not settings["increaseContrast"]
        assert row["hits"] == native["hits"] and len(row["hits"]) == 14
        assert row["gridHits"] == [[axis + " 0", axis + " 14"] for axis in "vh" for _ in range(8)]
        assert [(d["axis"], d["grid"]) for d in row["edits"]] == [
            (a, g) for a in ("vertical", "horizontal") for g in (False, True)]
        for case in row["edits"]:
            check_edit(case)
        # 240 pt minus 32 and 44 pt pinned bars leaves a 164 pt slot.
        # Track five spans 344..416, so its centered offset must be 298.
        expected = [0, 298, 980, 712, 576, 0] * 2
        assert row["pinned"] == [[offset, offset] for offset in expected]
        # The event travels through the idle viewport, before an animation
        # frame has been rendered. With no event the spring must advance.
        assert len(row["beforeDraw"]) == 2
        for click, wheel, key, control in row["beforeDraw"]:
            assert click == key == 0 and wheel == 16 and 0 < control < 260
        check_touch(row["touch"])
        assert len(row["keys"]) == 2
        for before, after in row["keys"]:
            assert 0 < before < 260 and before == after
        assert [i["event"] for i in row["interruptions"]] == ["mouse", "wheel", "replace", "stop"]
        for item in row["interruptions"]:
            before = np.array(item["before"])
            assert np.all((before > 0) & (before < 260))
            first, last = item["after"]
            assert first == last
            if item["event"] == "mouse":
                # The second strip can draw again between the two clicks.
                assert first[0] == before[0] and before[1] <= first[1] < 260
            elif item["event"] == "wheel":
                np.testing.assert_allclose(first, before + 16, atol=.001)
            elif item["event"] == "replace":
                assert first == [712, 712]
            else:
                np.testing.assert_allclose(first, before, atol=.001)
        report[theme] = {"maxMotionErrorPt": check_motion(row["motion"], native["axisTimeOffset"]),
                         "stackHits": len(row["hits"]), "gridHits": len(row["gridHits"]) * 2,
                         "fieldCheckpoints": sum(len(d["states"]) for d in row["edits"]),
                         "pinnedOffsets": 2 * len(row["pinned"]),
                         "beforeFirstDraw": 3 * len(row["beforeDraw"]),
                         "touchStops": sum(r["target"] in ("vertical", "horizontal") for r in row["touch"]),
                         "touchPans": sum(r["pan"] for r in row["touch"]),
                         "touchMisses": sum(r["target"] in ("gap", "clipped") for r in row["touch"]),
                         "interruptions": 2 * len(row["interruptions"]) + len(row["keys"])}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Record a new directory using the macOS inspector")
    parser.add_argument("--recorded", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    print(json.dumps(verify(args.capture or args.recorded), indent=2))
