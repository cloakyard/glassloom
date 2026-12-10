#!/usr/bin/env python3
"""Check Linux switch travel, cancellation and state through pixels, AT-SPI and host callbacks."""
import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

PHASES = """lift right-0 right-1 right-2 right-3 left-0 left-1 left-2 left-3 returned
early reverse canceled vertical outside beyond drag-on early-off off-again
strict-drag strict-disabled strict-release strict-back replaced-drag remove replaced-back replaced-release
restore-drag restore-disabled restore-back restore-release restore-reset
finish-drag finish-disabled finish-release finish-back finish-reset still-held still-on still-release fresh idle""".split()
ON = set("drag-on early-off restore-release finish-release finish-back still-release".split())
DISABLED = set("strict-disabled strict-release restore-disabled finish-disabled finish-release".split())
HELD = set("lift early reverse vertical beyond early-off strict-drag replaced-drag restore-drag restore-back finish-drag".split())


def read(path):
    return json.loads(path.read_text())


def geometry(folder, name, scale):
    with Image.open(folder/(name+".png")) as image:
        assert image.size == (360*scale, 200*scale)
        a = np.asarray(image.convert("RGB"))[74*scale:126*scale, 140*scale:220*scale]
    if name == "remove":
        assert np.ptp(a, axis=(0, 1)).max() == 0
        return None
    white = np.flatnonzero(a[26*scale].min(axis=1) > 235)
    if name in HELD or name.startswith(("right-", "left-")):
        assert len(white) == 0, (folder, name, len(white))
        row = a[25*scale:27*scale].mean(axis=(0, 2))
        left = int(row[:40*scale].argmin())
        right = 40*scale+int(row[40*scale:].argmin())
        center, span = (left+right+1)/(2*scale)-40, (right-left)/scale
        assert 49 <= span <= 54 and abs(center) <= 11, (name, center, span)
        if name in ("early", "early-off"):
            assert abs(center) < 8
        elif name in HELD:
            assert abs(center - (-9 if name in ("lift", "reverse", "vertical") else 9)) < 2
        return dict(center_pt=center, rim_span_pt=span)
    right = name in ON or name in ("still-on", "restore-disabled", "finish-disabled")
    assert len(white) == 32*scale and np.all(np.diff(white) == 1), (folder, name, len(white))
    center = float((white[0]+white[-1]+1)/(2*scale)-40)
    assert center == (9 if right else -9), (name, center)
    return dict(center_pt=center, white_width_pt=32)


def check_events(events):
    assert [row["name"] for row in events] == PHASES
    for row in events:
        name = row["name"]
        start, end = row["beginMs"], row["endMs"]
        assert 0 <= start < end
        if name == "remove":
            assert "checked" not in row and "click" not in row
        else:
            assert row["checked"] == (name in ON) and row["click"] == (name not in DISABLED), row
        if name.startswith(("left-", "right-")):
            target = [85, 158, 310, 760][int(name[-1])]
            assert target-1 <= start and end <= target+70, row
        elif name in ("early", "early-off"):
            assert 99 <= start < end <= 175, row
        elif name == "idle":
            assert start >= 499


def first_hold(folder, scale):
    # Separate, earlier run. Never use it as the settled reference for travel.
    row = read(folder/"first-hold.json")
    assert row["name"] == "lift" and row["click"] and not row["checked"]
    assert 0 < row["beginMs"] < row["endMs"]
    with Image.open(folder/"first-hold.png") as image:
        line = np.asarray(image.convert("RGB"))[100*scale, 140*scale:220*scale]
    white = int((line.min(axis=1) > 235).sum())/scale
    return dict(begin_ms=row["beginMs"], end_ms=row["endMs"], white_width_pt=white)


def grade(folder, backend, scale):
    log = read(folder/"drag.json")
    assert log["backend"] == backend and log["scale"] == scale
    check_events(log["events"])
    changes = (folder/"changes.txt").read_text().splitlines()
    # Two initial accessibility actions, followed by four pointer round trips.
    assert changes == ["switch change true", "switch change false"]*5
    stops = {name: geometry(folder, name, scale) for name in PHASES}
    with Image.open(folder/"fresh.png") as a, Image.open(folder/"idle.png") as b:
        assert np.array_equal(a, b)
    travel = {}
    for direction, sign in (("right", 1), ("left", -1)):
        leg = [stops[f"{direction}-{i}"] for i in range(4)]
        centers = [p["center_pt"]*sign for p in leg]
        peak = max(p["rim_span_pt"] for p in leg)
        held = stops["lift"]["rim_span_pt"]
        assert -9 < centers[0] < 0 < centers[1] < 9, centers
        assert 9 < centers[2] <= 11 and centers[3] == 9, centers
        assert held < peak <= held+3 and leg[-1]["rim_span_pt"] == held
        travel[direction] = dict(sampled_peak_pt=peak, stretch_pt=peak-held, overshoot_pt=centers[2]-9)
    adapter = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                   if "deviceName" in line)
    result = dict(adapter=adapter, checkpoints=len(stops), pointer_changes=len(changes)-2, travel=travel, stops=stops)
    if (folder/"first-hold.json").exists():
        result["earlier_hold"] = first_hold(folder, scale)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", choices=["light", "dark"])
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    baseline = runpy.run_path(str(Path(__file__).with_name("verify-switch.py")))["linux"]
    assert baseline(args.root, args.theme) == read(args.root/"results.json")
    results = {f"{backend}-{scale}": grade(args.root/f"{backend}-{scale}", backend, scale)
               for backend in ("x11", "wayland") for scale in (1, 2)}
    report = dict(appearance=args.theme, windows=results)
    path = args.root/"drag-results.json"
    if args.check_recorded:
        assert read(path) == report, "Stale Linux switch measurements"
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    print("Linux switch drag checks passed", args.root)
