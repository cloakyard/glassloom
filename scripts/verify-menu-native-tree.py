#!/usr/bin/env python3
"""Compare the SwiftUI and GlassMenu keyboard paths. Retain mismatches for inspection."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

STOPS = "rest opened first style child weight grandchild back again skip chosen reopen prefix cancel".split()
CLOSED = {"rest", "chosen", "cancel"}
DEPTH = {"first": 1, "style": 1, "child": 2, "weight": 2, "grandchild": 3,
         "back": 2, "again": 3, "skip": 3, "prefix": 1}


def focus_ring(image, center=142):
    # The flat SwiftUI and GPUI captures place the outer edges 46 pt
    # from the trigger center. Sample both sides independently of focus state.
    for x in (center-46, center+46):
        r, g, b = image[164:196, 2*x-3:2*x+3].astype(np.int16).transpose(2, 0, 1)
        if ((b-r > 80) & (b-g > 28)).sum() < 32:
            return False
    return True


def highlights(image, scale):
    # Restrict the blue-mask test to panel rows, below the trigger focus ring.
    top = 107 * scale
    r, g, b = image[top:].transpose(2, 0, 1)
    blue = (b > 228) & (g < 146) & (r < 80)
    columns = np.flatnonzero(blue.sum(axis=0) > 3 * scale)
    groups = np.split(columns, np.flatnonzero(np.diff(columns) > 3 * scale) + 1)
    boxes = []
    for group in groups:
        if len(group) < 30 * scale:
            continue
        left, right = int(group[0]), int(group[-1]) + 1
        y = np.flatnonzero(blue[:, left:right].sum(axis=1) > 8 * scale)
        if len(y):
            boxes.append([left/scale, (top+int(y[0]))/scale, (right-left)/scale,
                          (int(y[-1])-int(y[0])+1)/scale])
    return boxes


def load(path, theme):
    receipt = json.loads((path/"events.json").read_text())
    assert receipt["key"] and receipt["scale"] == 2 and receipt["dark"] == (theme == "dark"), path
    assert not any(receipt[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast")), path
    assert [event["name"] for event in receipt["events"]] == STOPS, path
    assert receipt["events"][0]["focused"], "Enable Keyboard Navigation for the recording"
    frames = {}
    for event in receipt["events"]:
        name = event["name"]
        with Image.open(path/f"{name}.png") as image:
            assert image.width == 1280 and image.height in (680, 682), (path, name, image.size)
            frames[name] = np.asarray(image.convert("RGB"), dtype=np.int16)[:680]
    return receipt, frames


def check_event(event):
    name = event["name"]
    expected = (1, 7) if name in ("chosen", "reopen", "prefix", "cancel") else (0, 0)
    return (event["actions"], event["selection"]) == expected


def compare(root, theme):
    native, reference = load(root/theme/"swiftui", theme)
    probe, actual = load(root/theme/"gpui", theme)
    assert native["os"] == probe["os"]
    report = {}
    for a, b in zip(native["events"], probe["events"], strict=True):
        name = a["name"]
        differences = []
        if not check_event(a) or not check_event(b):
            differences.append("action or selection")
        if not (a["focused"] and b["focused"]):
            differences.append("trigger focus")
        left, right = reference[name], actual[name]
        rings = [focus_ring(frame) for frame in (left, right)]
        if not all(rings):
            differences.append("visible ring")
        boxes = [highlights(frame, 2) for frame in (left, right)]
        if boxes[0] != boxes[1]:
            differences.append("highlight geometry")
        if any(len(rows) != DEPTH.get(name, 0) for rows in boxes):
            differences.append("highlighted levels")
        masks = [np.abs(frames[name][214:]-frames["rest"][214:]).max(axis=2) > 45
                 for frames in (reference, actual)]
        if any((mask.sum() > 1000) != (name not in CLOSED) for mask in masks):
            differences.append("panel visibility")
        # Measure the union of the changed pixels so a missing panel cannot
        # dilute the error by leaving a large area of uniform background.
        changed = masks[0] | masks[1]
        error = np.abs(left[214:]-right[214:])[changed]
        report[name] = dict(swiftui=a, gpui=b, swiftui_ring=rings[0], gpui_ring=rings[1],
                            swiftui_boxes_pt=boxes[0], gpui_boxes_pt=boxes[1],
                            changed_rgb_mae=round(float(error.mean()), 3) if error.size else 0.,
                            differences=differences)
    return dict(os=native["os"], stages=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    results = {theme: compare(args.root, theme) for theme in ("light", "dark")}
    path = args.root/"results.json"
    path.write_text(json.dumps(results, indent=2)+"\n")
    differences = {f"{theme}/{stage}": row["differences"] for theme, run in results.items()
                   for stage, row in run["stages"].items() if row["differences"]}
    print(f"Nested menu keyboard comparison at {len(STOPS)} stops per appearance", path)
    if differences:
        raise SystemExit(f"Observed differences: {differences}")
