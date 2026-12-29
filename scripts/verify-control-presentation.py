#!/usr/bin/env python3
"""Check GPUI profile changes against AppKit row identities, host state and paint."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/control-presentation"
STEPS = ["initial", "select", "touch", "next", "desktop", "back", "again"]
TOUCH = {"touch", "next", "again"}
TABLE = "Albums Cascade Dawn Fields Glass Harbor Moss North Orbit Pine Rain Surf Wind".split()
SIDEBAR = ["Inbox", "Saved", "Local", "Projects"]


def check(actual, expected, context):
    if actual != expected:
        raise ValueError(f"{context}: expected {expected!r}, got {actual!r}")


def host_selection(folder, control, expected):
    # The sidebar logs changes only. The table can also emit a snapshot
    # when the number of visible rows changes without moving selection.
    steps, selection = {}, None
    for line in (folder / "inputs.log").read_text().splitlines():
        if line.startswith("navigation "):
            step = line.split()[1]
            steps[step] = selection
        elif line.startswith(control + " "):
            selection = int(line.split()[1])
            if steps:
                check(selection, expected[step], (folder, step, "host callback"))
                steps[step] = selection
    check(list(steps), STEPS, folder)
    check(steps, expected, folder)


def verify(folder, control, theme):
    table = control == "table"
    names = TABLE if table else SIDEBAR
    appearance = "NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua"
    conditions = json.loads((folder / "conditions.json").read_text())
    states = list(map(json.loads, (folder / "outline.jsonl").read_text().splitlines()))
    check([state["step"] for state in states], STEPS, folder)
    selections = dict(zip(STEPS, [0 if table else 1, 2, 2, 3, 3, 2, 2]))
    host_selection(folder, control, selections)
    first = states[0]
    tokens = [item["token"] for item in first["order"]]
    check(len(set(tokens + [first["token"]])), len(names) + 1, folder)
    check(first["headings"], [] if table else ["Favorites", "Library"], folder)
    images = {}
    measured = 0
    for state in states:
        step = state["step"]
        image = folder / f"{step}.png"
        condition = conditions[image.name]
        for key, value in {
            "appearance": appearance, "scale": 2, "applicationActive": True,
            "keyWindow": True, "mainWindow": True, "reduceMotion": False,
            "increaseContrast": False, "reduceTransparency": False,
        }.items():
            check(condition[key], value, (image, key))
        check(condition["os"], conditions["initial.png"]["os"], image)
        height = 44 if step in TOUCH else (24 if table else 32)
        # The table has a 28 or 44 pt header plus a 5 pt inset.
        # The sidebar adds one full-height heading before each pair.
        if table:
            ys = list(range(max(height, 28) + 5, 264, height))
        else:
            ys = [i * height for i in (1, 2, 4, 5)]
        selection = selections[step]
        expected = [names[selection - 1]] if selection else []
        focused = [] if step == "initial" else expected
        check(state["action"], names[1] if step == "select" else "", image)
        check(state["selected"], expected, image)
        check(state["count"], len(names), image)
        for field in ("token", "headers", "headings", "name"):
            check(state[field], first[field], (image, field))
        order, rows = state["order"], state["rows"]
        check([item["name"] for item in order], names, image)
        check([item["index"] for item in order], list(range(len(names))), image)
        check([item["token"] for item in order], tokens, image)
        check([item["name"] for item in order if item["visible"]], names[:len(ys)], image)
        check([row["name"] for row in rows if row["focused"]], focused, image)
        for items in (order, rows):
            check([item["name"] for item in items if item["selected"]], expected, image)
        check(len(rows), len(ys), image)
        for i, (row, y) in enumerate(zip(rows, ys)):
            # The last visible table row is clipped by its 264 pt viewport.
            visible_height = min(height, 264 - y) if table else height
            check((row["index"], row["name"], row["token"], row["y"], row["height"]),
                  (i, names[i], tokens[i], y, visible_height), image)
            check(row["cells"], first["rows"][i]["cells"], image)
        measured += len(rows)

        with Image.open(image) as frame:
            check(frame.size, (1120, 720) if table else (1040, 768), image)
            rgb = np.asarray(frame.convert("RGB"))
        # A clear lane inside the selection, away from labels and rounded ends.
        r, g, b = rgb[:, (500 if table else 170) * 2].T
        blue = (r < 75) & (g > 45) & (b > 160)
        edges = np.flatnonzero(np.diff(blue, prepend=False, append=False)).tolist()
        expected_edges = []
        if focused:
            # 32 pt window title and an additional 64 pt toolbar in the table.
            top = (96 if table else 32) + ys[selection - 1]
            expected_edges = [top * 2, (top + height) * 2]
        check(edges, expected_edges, (image, "selection edges in pixels"))
        images[step] = rgb

    for a, b in (("select", "back"), ("touch", "again")):
        check(int(np.count_nonzero(images[a] != images[b])), 0, (folder, a, b, "RGB changes"))
    print(f"{control} {theme} · {condition['os']} · {measured} visible row bounds · 2 exact RGB returns")
    return measured


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    args = parser.parse_args()
    count = sum(verify(args.root / control / theme, control, theme)
                for control in ("table", "sidebar") for theme in ("light", "dark"))
    print(f"28 frames · {count} visible row bounds · 24 focused selections · 8 exact RGB returns")


if __name__ == "__main__":
    main()
