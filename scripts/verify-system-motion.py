#!/usr/bin/env python3
"""Regrade live desktop motion changes from bar and spinner crops and AT-SPI readings."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ACTIVITY = Path(__file__).resolve().parents[1]/"evidence/interaction/activity"
PHASES = ("startup", "resume", "stop", "app", "held", "clear", "local", "release", "restored")
ANIMATIONS = {"resume", "held", "clear", "local", "release"}
MOVING = {"resume", "clear", "release"}
DESKTOPS = ("x11-1", "x11-2", "wayland-1", "wayland-2")


def controls(path, scale):
    with Image.open(path) as image:
        assert image.size == (360*scale, 340*scale)
        frame = np.asarray(image.convert("RGB"))
    bar = frame[54*scale:86*scale, 60*scale:300*scale]
    wheel = frame[114*scale:146*scale, 164*scale:196*scale]
    return np.hstack((bar, wheel))


def collect(folder, output, theme):
    data = json.loads((folder/"input.json").read_text())
    assert folder.name == f'{data["backend"]}-{data["scale"]}'
    data["appearance"] = theme
    data["adapter"] = next(line.split("=", 1)[1].strip()
                           for line in (folder/"vulkan.txt").read_text().splitlines()
                           if line.strip().startswith("deviceName"))
    strips = [np.hstack([controls(folder/f"{name}-{index}.png", data["scale"])
                         for index in range(3)]) for name in PHASES]
    Image.fromarray(np.vstack(strips)).save(output/f"{folder.name}.png")
    return data


def grade(atlas, data, theme, desktop):
    scale = int(desktop[-1])
    assert data["appearance"] == theme and "llvmpipe" in data["adapter"]
    assert desktop == f'{data["backend"]}-{data["scale"]}'
    assert list(data["phases"]) == list(PHASES)
    assert atlas.shape == (len(PHASES)*32*scale, 3*272*scale, 3)
    still = controls(ACTIVITY/"linux"/theme/desktop/"reduced-0.png", scale)
    previous = 0
    for name, strip in zip(PHASES, np.vsplit(atlas, len(PHASES))):
        row = data["phases"][name]
        assert row["animations"] == (name in ANIMATIONS), (desktop, name, "desktop setting")
        reduced = name not in ANIMATIONS or name == "held"
        assert row["first"] == "true" and row["last"] == str(reduced).lower(), (desktop, name, "preference")
        assert row["frames"] >= previous
        if name == "held":
            assert row["frames"] == previous, "unchanged effective preference woke the idle view"
        previous = row["frames"]
        assert set(row["nodes"]) == {"Download", "Sync", "Capacity", "Reserve"}
        for label, node in row["nodes"].items():
            busy = label in ("Download", "Sync")
            assert node["role"] == ("progress bar" if busy else "level bar")
            assert node["busy"] is busy and ("Value" in node["interfaces"]) != busy
            assert node["value"] == (None if busy else .5)
        samples = np.stack(np.hsplit(strip, 3))
        if name in MOVING:
            change = np.ptp(samples, axis=0)
            bar = change[12*scale:20*scale, :240*scale]
            wheel = change[:, 240*scale:]
            assert min(bar.max(), wheel.max()) > 20, (desktop, name, "motion missing")
        else:
            assert np.all(samples == still), (desktop, name, "wrong static pose")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--linux", required=True, choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.source
    if args.check_recorded:
        rows = json.loads((args.source/"results.json").read_text())
    else:
        output.mkdir(parents=True, exist_ok=True)
        rows = {d: collect(args.source/d, output, args.linux) for d in DESKTOPS}
    for desktop in DESKTOPS:
        with Image.open(output/f"{desktop}.png") as image:
            grade(np.asarray(image.convert("RGB")), rows[desktop], args.linux, desktop)
    if not args.check_recorded:
        (output/"results.json").write_text(json.dumps(rows, indent=2) + "\n")
    print("Verified desktop, app and control motion settings on X11 and Wayland", args.linux)
