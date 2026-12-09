#!/usr/bin/env python3
"""Compare settled Windows menu and sheet frames, callback counts and UI Automation focus with SwiftUI."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image, ImageCms

from sheet_pixels import check, frame

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent / "evidence/interaction"
MENU = runpy.run_path(str(SCRIPTS / "verify-menu.py"))
SHEET = runpy.run_path(str(SCRIPTS / "verify-sheet.py"))
COMMANDS = ("Depth contours", "Currents", "Soundings", "Reset view")


def read(path):
    return json.loads(path.read_text())


def observations(folder, title, stages):
    rows = read(folder / "observations.json")["states"]
    assert [r["state"] for r in rows] == ["initial", *stages], folder
    assert len({r["window"] for r in rows}) == 1
    assert all(r["windows"] == 1 and r["title"] == title and r["dpi"] == 96
               and r["size"] == [360, 340] and r["translation_px"] == [0, 0] for r in rows)
    return {r["state"]: r["automation"] for r in rows}


def native_rgb(folder, stage):
    # Compare in sRGB after integrating the native 2× samples into 1× pixels.
    with Image.open(folder / (stage + ".png")) as image:
        source = ImageCms.getOpenProfile(BytesIO(image.info["icc_profile"]))
        rgb = ImageCms.profileToProfile(image.convert("RGB"), source, ImageCms.createProfile("sRGB"))
        return np.asarray(rgb).reshape(340, 2, 360, 2, 3).mean(axis=(1, 3))


def mean_error(delta, rect):
    x, y, w, h = rect
    return round(float(delta[y:y+h, x:x+w].mean()), 3)


def identity(node):
    return node["role"], node["name"]


def highlight(image):
    r, g, b = image[106:224].transpose(2, 0, 1)
    y, x = np.where((b > 228) & (g < 146) & (r < 80))
    if not len(x):
        return None
    assert len(x) > 2000
    return [int(x.min()), int(y.min()+106), int(x.max()-x.min()+1), int(y.max()-y.min()+1)]


def menu(folder, theme):
    ref = ROOT / "menu" / theme / "swiftui"
    os, originals = MENU["recording"](ref, theme)
    native = {e["name"]: e for e in read(ref / "events.json")["events"]}
    extra = {"client-open": "Reset view / 4", "client-focus": "Reset view / 4",
             "client-return": "Soundings / 5", "client-reopen": "Soundings / 5",
             "client-choose": "Depth contours / 6"}
    names = [*native, *extra]
    tree = observations(folder, "Glass menu", names)
    states = read(folder / "states.json")
    assert list(states) == names
    rest = frame(folder, "rest")
    trigger, = tree["rest"]["controls"]
    x, top, width, _ = (round(v) for v in trigger["rect"])
    report = {}
    active = {122: "Depth contours", 170: "Soundings", 205: "Reset view"}
    for name in names:
        if name in native:
            n = native[name]
            choice = ("None", *COMMANDS)[n["selection"]]
            expected = f"{choice} / {n['actions']}"
        else:
            expected = extra[name]
        assert states[name] == expected, (name, states[name], expected)
        opened = name in MENU["OPEN"] or name in ("client-open", "client-focus", "client-reopen")
        y = 170 if name == "client-focus" else MENU["ROWS"].get(name)
        nodes = tree[name]["controls"]
        labels = {identity(c): c for c in nodes}
        assert len(labels) == len(nodes), name
        target = ("MenuItem", active[y]) if y else ("Menu" if opened else "Button", "Layers")
        assert identity(tree[name]["focused"]) == target, (name, tree[name]["focused"], target)
        if opened:
            assert set(labels) == {("Menu", "Layers"), *(("MenuItem", c) for c in COMMANDS)}, (name, labels)
            for command in COMMANDS:
                item = labels["MenuItem", command]
                assert item["enabled"] == item["invoke"] == (command != "Currents"), (name, command, item)
        else:
            assert set(labels) == {("Button", "Layers")} and labels["Button", "Layers"]["invoke"], (name, labels)
        im = frame(folder, name)
        r, g, b = np.median(im[top-2, x+10:x+width-10], axis=0)
        assert b-r > 80 and b-g > 28, (name, "trigger focus ring", r, g, b)
        changed = abs(im - rest)[110:220, 138:250].max(2) > 45
        assert (changed.sum() > 250) == opened, (name, "painted panel")
        box = highlight(im)
        if y:
            assert box and abs(box[1] + box[3]/2 - y) <= .5 and box[3] == 24, (name, box, y)
            rect = labels[target]["rect"]
            assert max(abs(a-b) for a, b in zip(box, rect)) <= 1, (name, box, rect)
        else:
            assert box is None, (name, box)
        row = dict(receipt=states[name], focus=list(target), highlight_pt=box)
        if name in native:
            diff = abs(im - native_rgb(ref, name))
            if name == "rest":
                row["trigger_rgb_mae"] = mean_error(diff, [128, 73, 104, 32])
            if opened:
                row["panel_rgb_mae"] = mean_error(diff, [131, 105, 126, 117])
            if y:
                original = originals[name]
                r, g, b = original[215:450].transpose(2, 0, 1)
                yy, xx = np.where((b > 228) & (g < 146) & (r < 80))
                row["swiftui_highlight_pt"] = [float(xx.min()/2), float((215+yy.min())/2),
                                              float((xx.max()-xx.min()+1)/2), float((yy.max()-yy.min()+1)/2)]
        report[name] = row
    panels = [r["panel_rgb_mae"] for r in report.values() if "panel_rgb_mae" in r]
    boxes = [r for r in report.values() if "swiftui_highlight_pt" in r]
    center_errors = [abs(r["highlight_pt"][1] + r["highlight_pt"][3]/2 -
                         (r["swiftui_highlight_pt"][1] + r["swiftui_highlight_pt"][3]/2)) for r in boxes]
    return dict(swiftui_os=os, matched_states=len(native), client_steps=len(extra), results=report,
                max_highlight_center_error_pt=max(center_errors),
                mean_open_panel_rgb_mae=round(float(np.mean(panels)), 3))


def sheet(folder, theme):
    ref = ROOT / "sheet" / theme / "swiftui"
    os, _ = SHEET["recording"](ref, theme)
    native = {e["name"]: e for e in read(ref / "events.json")["events"]}
    extra = {"client-open": (7, 3, 3, 2), "client-cancel": (7, 3, 4, 1),
             "client-reopen": (8, 3, 4, 2), "client-reset": (8, 4, 4, 1)}
    names = [*native, *extra]
    tree = observations(folder, "Glass sheet", names)
    states = read(folder / "states.json")
    assert list(states) == names
    report = {}
    for name in names:
        opens, applied, cancelled, focus = (tuple(native[name][k] for k in ("opens", "applied", "cancelled", "focus"))
                                            if name in native else extra[name])
        opened = focus != 1
        assert states[name] == f"{opens} {applied} {cancelled} {str(opened).lower()}", (name, states[name])
        target = ("Button", ("Map options", "Cancel", "Reset")[focus-1])
        assert identity(tree[name]["focused"]) == target, (name, tree[name]["focused"], target)
        nodes = tree[name]["controls"]
        labels = {identity(c) for c in nodes}
        expected = {("Pane", "Reset view?"), ("Button", "Cancel"), ("Button", "Reset")} if opened else {target}
        assert labels == expected and len(nodes) == len(labels), (name, labels)
        assert all(c["enabled"] and (c["role"] != "Button" or c["invoke"]) for c in nodes), name
        if opened:
            pane, = [c for c in nodes if c["role"] == "Pane"]
            assert pane["rect"] == [36, 92, 288, 156], (name, pane)
        im = frame(folder, name)
        check(im, focus, theme == "dark", 1, (folder, name))
        row = dict(opens=opens, applied=applied, cancelled=cancelled, focus=list(target), open=opened)
        if opened and name in native:
            delta = abs(im - native_rgb(ref, name))
            row["panel_rgb_mae"] = mean_error(delta, [36, 92, 288, 156])
            row["backdrop_rgb_mae"] = mean_error(delta, [50, 50, 260, 30])
        report[name] = row
    return dict(swiftui_os=os, matched_states=len(native), client_steps=len(extra), panel_size_pt=[288, 156],
                results=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    for name, grade in (("menu", menu), ("sheet", sheet)):
        folder = args.capture / f"{name}-{args.theme}" if args.capture else ROOT / name / "windows" / args.theme
        result = grade(folder, args.theme)
        path = folder / "results.json"
        if args.check_recorded:
            assert read(path) == result, path
        else:
            path.write_text(json.dumps(result, indent=2) + "\n")
        print(name, args.theme, result["matched_states"], "SwiftUI states and", result["client_steps"], "assistive steps")
