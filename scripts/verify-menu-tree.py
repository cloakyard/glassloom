#!/usr/bin/env python3
"""Check nested panel geometry, highlights, AT-SPI focus and command counts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


DESKTOPS = ("x11-1", "x11-2", "wayland-1", "wayland-2")
PANELS = ("Layers", "Style", "Weight")
ROWS = (("Depth contours", "Currents", "Style", "Unavailable", "Soundings", "Reset view"),
        ("No fill", "Ink", "Weight"), ("Fine", "Medium", "Heavy"))
DISABLED = {"Currents", "Unavailable", "No fill", "Medium"}
# Visible panel count and the only command which may own accessibility focus.
STEPS = {
    "rest": (0, None), "parent": (1, "Style"), "child": (2, "Ink"),
    "grandchild": (3, "Fine"), "back": (2, "Weight"), "root": (1, "Style"),
    "keyboard": (0, None), "prefix": (1, "Soundings"), "first": (1, "Depth contours"),
    "last": (1, "Reset view"), "cycle": (1, "Soundings"), "diagonal": (3, None),
    "held": (3, "Fine"),
    "drag": (0, None), "accessible": (3, "Fine"), "invoked": (0, None),
    "disabled": (3, None), "sibling": (1, "Soundings"), "dwell": (1, "Soundings"),
    "outside": (0, None),
}
IMAGES = ("rest", "parent", "child", "grandchild", "back", "root", "keyboard",
          "held", "drag", "sibling", "dwell", "outside")


def read(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def collect(source, output, desktop):
    folder = source/desktop
    assert "llvmpipe" in (folder/"vulkan.txt").read_text()
    frames = [read(folder/f"{name}.png") for name in IMAGES]
    Image.fromarray(np.vstack(frames)).save(output/f"{desktop}.png")
    trace = [line for line in (folder/"window.log").read_text().splitlines() if line.startswith("glass-")]
    return dict(steps=json.loads((folder/"tree.json").read_text()), trace=trace,
                hashes=[sha256(a.tobytes()).hexdigest() for a in frames])


def check_step(data, name, opens_left, result):
    count, focus = STEPS[name]
    assert data["status"] == result, ("command count", name, data["status"])
    assert data["menus"] == list(PANELS[:count]), ("panels", name, data["menus"])
    assert data["trigger_focused"] == (count == 0 and name != "rest"), ("trigger focus", name)
    items = data["items"]
    assert set(items) == {label for level in ROWS[:count] for label in level}, name
    if name in ("diagonal", "dwell"):
        # A direct jump to the destination would miss the bug entirely.
        sibling = "Unavailable" if name == "diagonal" else "Soundings"
        x, y, w, h = items[sibling]["rect"]
        u, v = data["crossing"]
        assert x < u < x+w and y < v < y+h, ("missed sibling", name, u, v)
        assert (u < x+w/2) == opens_left, ("wrong direction", name, u)
    selected = set(PANELS[1:count])
    if focus:
        selected.add(focus)
    for label, item in items.items():
        enabled = label not in DISABLED
        assert item["enabled"] == item["sensitive"] == enabled, ("enabled", name, label)
        assert item["actions"] == (["click"] if enabled else []), ("action", name, label)
        assert item["selected"] == (label in selected), ("highlight", name, label)
        assert item["focused"] == (label == focus), ("command focus", name, label)
        if label in PANELS[1:]:
            expanded = label in PANELS[1:count]
            assert item["description"] == ("Submenu, expanded" if expanded else "Submenu, collapsed")
        x, y, w, h = item["rect"]
        assert x >= 4 and y >= 4 and x+w <= 636 and y+h <= 336 and h == 24 and w > 50, (name, label)
    for i in range(1, count):
        x, y, w, _ = items[PANELS[i]]["rect"]
        a, b, width, _ = items[ROWS[i][0]]["rect"]
        gap = x-a-width if opens_left else a-x-w
        assert abs(y-b) <= 1 and abs(gap-10) <= 1, ("branch placement", name, gap, y-b)


def grade(folder, desktop, theme, row):
    scale = int(desktop[-1])
    trace = row["trace"]
    assert sum(line.startswith("glass-worker ") for line in trace) == 1
    pipelines = [line for line in trace if line.startswith("glass-pipeline ")]
    assert len(pipelines) == 1 and pipelines[0].startswith("glass-pipeline ordinary=true "), pipelines
    steps = row["steps"]
    assert list(steps) == list(STEPS)
    status = "None / 0"
    for name, data in steps.items():
        status = {"keyboard": "Heavy / 1", "drag": "Fine / 2", "invoked": "Heavy / 3"}.get(name, status)
        check_step(data, name, scale == 2, status)
    atlas = read(folder/f"{desktop}.png")
    assert atlas.shape == (len(IMAGES)*340*scale, 640*scale, 3)
    frames = dict(zip(IMAGES, np.vsplit(atlas, len(IMAGES)), strict=True))
    assert [sha256(a.tobytes()).hexdigest() for a in frames.values()] == row["hashes"]
    x = 526 if scale == 2 else 96
    label = frames["rest"][78*scale:102*scale, x*scale:(x+91)*scale]
    assert (label.max() > 230) == (theme == "dark"), "trigger appearance"
    for name, frame in frames.items():
        for label, item in steps[name]["items"].items():
            x, y, w, h = [round(v*scale) for v in item["rect"]]
            highlight = np.all(frame[y:y+h, x:x+w] == (0, 122, 255), axis=2)
            assert (highlight.mean() > .35) == item["selected"], ("paint", name, label)
        if not steps[name]["menus"]:
            changed = np.any(frame != frames["rest"], axis=2)
            if name == "drag" and desktop.startswith("wayland"):
                # Sway captures the pointer left over the released Fine row.
                x, y, w, h = steps["held"]["items"]["Fine"]["rect"]
                u, v = round(x+w/2), round(y+h/2)
                changed[(v-3)*scale:(v+25)*scale, (u-3)*scale:(u+20)*scale] = False
            assert not changed[111*scale:294*scale].any(), name
    return [name for name, data in steps.items() if "early" in data]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-recorded", action="store_true")
    group.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.output or args.folder
    root.mkdir(exist_ok=True, parents=True)
    for desktop in DESKTOPS:
        path = root/f"{desktop}.json"
        row = json.loads(path.read_text()) if args.check_recorded else collect(args.folder, root, desktop)
        early = grade(root, desktop, args.theme, row)
        if not args.check_recorded:
            path.write_text(json.dumps(row, ensure_ascii=False)+"\n")
        print(args.theme, desktop, len(STEPS), "menu states passed, earlier tree samples", early)
