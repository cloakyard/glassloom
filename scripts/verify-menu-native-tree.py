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


# The highlighted branch previews its child while keeping keyboard focus.
# Left dismisses that child without immediately opening it again.
PANELS = {**DEPTH, "opened": 1, "reopen": 1, "style": 2, "weight": 3}
ACTIVE_Y = dict(first=110, style=158, child=182, weight=217, grandchild=217,
                back=217, again=217, skip=265, prefix=206)


def focus_ring(image, center=142, scale=2):
    # The flat SwiftUI and GPUI captures place the outer edges 46 pt
    # from the trigger center. Sample both sides independently of focus state.
    for x in (center-46, center+46):
        r, g, b = image[82*scale:98*scale, x*scale-3:x*scale+3].astype(np.int16).transpose(2, 0, 1)
        if ((b-r > 80) & (b-g > 28)).sum() < 8*scale**2:
            return False
    return True


def highlights(image, scale, neutral=None):
    # Restrict the blue-mask test to panel rows, below the trigger focus ring.
    top = 107 * scale
    r, g, b = image[top:].transpose(2, 0, 1)
    if neutral is None:
        # Reduced transparency uses a deeper blue in both appearances.
        mask = (b > 190) & (g < 146) & (r < 80)
    else:
        mask = (np.abs(image[top:].astype(np.int16) - neutral).max(axis=2) <= 2)
    columns = np.flatnonzero(mask.sum(axis=0) > 3 * scale)
    groups = np.split(columns, np.flatnonzero(np.diff(columns) > 3 * scale) + 1)
    boxes = []
    for group in groups:
        if len(group) < 30 * scale:
            continue
        left, right = int(group[0]), int(group[-1]) + 1
        y = np.flatnonzero(mask[:, left:right].sum(axis=1) > 8 * scale)
        # Dividers can share the same gray as the inactive selection.
        # Require a continuous band, keeping separate rows distinct.
        for band in np.split(y, np.flatnonzero(np.diff(y) > 1)+1):
            if len(band) > 3 * scale:
                boxes.append([left/scale, (top+int(band[0]))/scale,
                              (right-left)/scale, len(band)/scale])
    return boxes


def load(path, theme, reduced=False, baseline=False):
    receipt = json.loads((path/"events.json").read_text())
    scale = 1 if reduced else 2
    assert receipt["key"] and receipt["scale"] == scale and receipt["dark"] == (theme == "dark"), path
    assert not receipt["increaseContrast"], path
    assert receipt["reduceTransparency"] == receipt["reduceMotion"] == reduced, path
    if not baseline or "keyboardNavigation" in receipt:
        assert receipt["keyboardNavigation"] == (not reduced), path
    assert [event["name"] for event in receipt["events"]] == STOPS, path
    if not reduced:
        assert receipt["events"][0]["focused"], "Enable Keyboard Navigation for the recording"
    frames = {}
    for event in receipt["events"]:
        name = event["name"]
        with Image.open(path/f"{name}.png") as image:
            assert image.width == 640*scale and image.height in (340*scale, 341*scale), (path, name, image.size)
            frames[name] = np.asarray(image.convert("RGB"), dtype=np.int16)[:340*scale]
    retries = receipt.get("frameRetries", {})
    for name, count in retries.items():
        assert name in STOPS[1:] and count in (1, 2), (path, name, count)
        prior = STOPS[STOPS.index(name)-1]
        previous = (path/f"{prior}.png").read_bytes()
        for attempt in range(1, count+1):
            assert (path/f"{name}-unchanged-{attempt}.png").read_bytes() == previous, (path, name, attempt)
        assert not np.array_equal(frames[prior], frames[name]), (path, "unchanged", name)
    if retries:
        print(path, "Repeated screenshots after input", retries)
    return receipt, frames


def check_event(event):
    name = event["name"]
    expected = (1, 7) if name in ("chosen", "reopen", "prefix", "cancel") else (0, 0)
    return (event["actions"], event["selection"]) == expected


def panel_count(mask, scale):
    # Probe a strip through each pane, outside the left neighbor's shadow.
    # This also detects a preview with no selected row or a stale child.
    strips = [(130, 150, 120, 250), (290, 310, 170, 230), (375, 395, 230, 280)]
    visible = [mask[(y-107)*scale:(end-107)*scale, x*scale:right*scale].mean() > .55
               for x, right, y, end in strips]
    return int(sum(visible)) if visible == sorted(visible, reverse=True) else -1


def compare(root, theme, reduced=False, baseline=False):
    native, reference = load(root/theme/"swiftui", theme, reduced, baseline)
    probe, actual = load(root/theme/"gpui", theme, reduced, baseline)
    scale = native["scale"]
    top = 107*scale
    assert native["os"] == probe["os"]
    assert native.get("typing") == probe.get("typing"), "mismatched event sources"
    report = {}
    for a, b in zip(native["events"], probe["events"], strict=True):
        name = a["name"]
        differences = []
        if not check_event(a) or not check_event(b):
            differences.append("action or selection")
        if a["focused"] != b["focused"] or a["focused"] == reduced:
            differences.append("trigger focus")
        left, right = reference[name], actual[name]
        rings = [focus_ring(frame, scale=scale) for frame in (left, right)]
        if rings != [not reduced]*2:
            differences.append("visible ring")
        boxes = [highlights(frame, scale) for frame in (left, right)]
        if boxes[0] != boxes[1]:
            differences.append("highlight geometry")
        if any([box[1] for box in rows] != ([ACTIVE_Y[name]] if name in ACTIVE_Y else []) for rows in boxes):
            differences.append("active row")
        parents = [highlights(frame, scale, 75 if theme == "dark" else 215) for frame in (left, right)]
        if parents[0] != parents[1] or any(len(rows) != max(0, DEPTH.get(name, 0)-1) for rows in parents):
            differences.append("ancestor highlight")
        masks = [np.abs(frames[name][top:]-frames["rest"][top:]).max(axis=2) > 45
                 for frames in (reference, actual)]
        counts = [panel_count(mask, scale) for mask in masks]
        if counts != [PANELS.get(name, 0)]*2:
            differences.append("panel visibility")
        # Measure the union of the changed pixels so a missing panel cannot
        # dilute the error by leaving a large area of uniform background.
        changed = masks[0] | masks[1]
        error = np.abs(left[top:]-right[top:])[changed]
        report[name] = dict(swiftui=a, gpui=b, swiftui_ring=rings[0], gpui_ring=rings[1],
                            swiftui_boxes_pt=boxes[0], gpui_boxes_pt=boxes[1],
                            swiftui_parents_pt=parents[0], gpui_parents_pt=parents[1], panels=counts,
                            changed_rgb_mae=round(float(error.mean()), 3) if error.size else 0.,
                            differences=differences)
    open_errors = [row["changed_rgb_mae"] for name, row in report.items() if name not in CLOSED]
    return dict(os=native["os"], scale=scale, reduced=reduced,
                typing=native.get("typing", "appkit"),
                matching_stops=sum(not row["differences"] for row in report.values()),
                mean_open_rgb_mae=round(float(np.mean(open_errors)), 3), stages=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--reduced", action="store_true", help="1×, Reduce Motion and Reduce Transparency, keyboard navigation off")
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--baseline", action="store_true", help="reproduce the original recorded differences")
    args = parser.parse_args()
    if args.baseline and not (args.check_recorded and args.reduced):
        parser.error("--baseline is only for the original reduced archive")
    results = {theme: compare(args.root, theme, args.reduced, args.baseline) for theme in ("light", "dark")}
    if not args.check_recorded:
        assert all(run["typing"] == "quartz" for run in results.values()), "rebuild the menu replay for Quartz input"
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == results, "menu results changed"
    else:
        path.write_text(json.dumps(results, indent=2)+"\n")
    differences = {f"{theme}/{stage}": row["differences"] for theme, run in results.items()
                   for stage, row in run["stages"].items() if row["differences"]}
    print(f"Nested menu keyboard comparison at {len(STOPS)} stops per appearance", path)
    if differences and args.check_recorded:
        print("Reproduced recorded differences", ", ".join(differences))
    elif differences:
        raise SystemExit(f"Observed differences: {differences}")
