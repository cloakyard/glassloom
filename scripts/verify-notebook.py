#!/usr/bin/env python3
"""Grade notebook commands from the visible result, AppKit menus and Linux accessibility trees."""
import argparse
import json
from pathlib import Path

import numpy as np

from studio_capture import ClientFrames

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/interaction/notebook"


def steps(name):
    return [line.split(":")[0] for line in (ROOT / f"ports/{name}.steps").read_text().splitlines()]


STEPS, MAC = steps("notebook"), steps("notebook-mac")
MENUS = {
    "File": ["Mark Draft", "Save Snapshot"],
    "Edit": ["Undo", "Redo", "Cut", "Copy", "Paste", "Select All"],
    "View": ["Toggle Sidebar", "Toggle Inspector", "Toggle Toolbar", "Customize Toolbar…"],
    "Notebook": ["Pin Note", "Archive Copy"],
}
POPUP = {s: title for title, names in {
    "Notebook": "notebook first enabled last", "Edit": "edit cut-choice history undo-choice",
    "View": "view sidebar unavailable configure custom-choice", "File": "file draft-choice",
}.items() for s in names.split()}
TARGET = {"first": "Pin Note", "last": "Archive Copy", "draft-choice": "Mark Draft",
          "sidebar": "Toggle Sidebar", "custom-choice": "Customize Toolbar…",
          "inspect": "Glass strength", "cut-choice": "Cut", "undo-choice": "Undo"}


def read(path):
    return json.loads(path.read_text())


def expected_title(folder, step, name):
    # The frozen notebook evidence predates state-dependent captions. Always
    # require the new wording on live replays, including the original decks.
    if folder.resolve().is_relative_to(EVIDENCE):
        return name
    if name == "Toggle Sidebar":
        return "Show Sidebar" if step == "native-show" else "Hide Sidebar"
    if name == "Pin Note":
        if step in ("enabled", "last") or (step in MAC and step not in ("native-disabled", "native-pin")):
            return "Unpin Note"
    return name


def check_tree(folder):
    rows = read(folder / "tree.json")
    assert [r["step"] for r in rows] == STEPS
    selected = {}
    for r in rows:
        step, controls = r["step"], r["controls"]
        menu = POPUP.get(step)
        options = {c["name"]: c["enabled"] for c in controls if c["role"] == "menu item"}
        assert list(options) == [expected_title(folder, step, name) for name in MENUS.get(menu, [])], (step, options)
        disabled = set()
        if step in ("notebook", "first"):
            disabled = {"Archive Copy"}
        if step == "unavailable":
            disabled = {"Customize Toolbar…"}
        if step in ("edit", "cut-choice"):
            disabled = {"Undo", "Redo"}
        if step in ("history", "undo-choice"):
            disabled = {"Redo", "Cut", "Copy", "Select All"}
        assert {name for name in options if not options[name]} == disabled, (step, options)
        focused = [c["name"] for c in controls if c["focused"]]
        second = STEPS.index(step) >= STEPS.index("location")
        expected = TARGET.get(step, menu or ("Location" if second else "Title"))
        assert focused == [expected_title(folder, step, expected)], (step, focused, expected)
        fields = {c["name"]: c for c in controls if "value" in c}
        title = "" if step in ("cut", "redo", "history", "undo-choice") else "North"
        location = "North" if step in ("paste", "reapply", "repin", "append") else "Lake"
        assert fields["Title"]["value"] == title and fields["Location"]["value"] == location, (step, fields)
        if step in ("select", "edit", "cut-choice", "undo", "revert"):
            assert fields["Title"]["selection"] == [0, 5], (step, fields)
        if step in ("second", "restore-text"):
            assert fields["Location"]["selection"] == [0, 4], (step, fields)
        if step in TARGET or step in ("escape", "hidden", "close", "paste", "reapply"):
            selected[step] = focused[0]
    return selected


def check_native(folder):
    """AppKit validates before each invocation. The snapshot precedes that action."""
    # keyEquivalentModifierMask uses bits 17–20 for Shift, Control, Option, Command.
    cmd, shift, ctrl, option = 1 << 20, 1 << 17, 1 << 18, 1 << 19
    bindings = {
        "Pin Note": ("p", cmd | shift), "Archive Copy": ("k", cmd | shift),
        "Save Snapshot": ("p", cmd), "Toggle Sidebar": ("s", cmd | ctrl),
        "Toggle Inspector": ("i", cmd | ctrl), "Toggle Toolbar": ("t", cmd | option),
        "Undo": ("z", cmd), "Redo": ("z", cmd | shift), "Cut": ("x", cmd),
        "Copy": ("c", cmd), "Paste": ("v", cmd), "Select All": ("a", cmd),
    }
    available = {}
    for step in MAC:
        menu = read(folder / f"{step}.json")
        items = {}
        for title, labels in MENUS.items():
            rows = menu[title]
            expected = [expected_title(folder, step, label) for label in labels]
            assert [row["title"] for row in rows[:len(labels)]] == expected, (step, rows)
            # AppKit appends input services to Edit, including alternate key
            # equivalents. Never count those as commands contributed by the app.
            for extra in rows[len(labels):]:
                assert title == "Edit" and extra["title"] in (
                    "AutoFill", "Start Dictation…", "Emoji & Symbols"
                ), (step, title, extra)
            items.update(zip(labels, rows))
        available[step] = [title for title, row in items.items() if row["enabled"]]
        for title, (key, flags) in bindings.items():
            row = items[title]
            assert (row["key"], row["flags"]) == (key, flags), (step, row)
    assert "Paste" not in available["native-close"]  # inspector slider
    assert "Paste" in available["native-toolbar"]  # editor restored
    assert "Archive Copy" not in available["native-disabled"]
    assert "Archive Copy" in available["native-archive"]
    assert "Customize Toolbar…" not in available["native-tools"]
    assert "Cut" in available["native-cut"] and "Cut" not in available["native-undo"]
    assert "Undo" in available["native-undo"] and "Redo" in available["native-redo"]
    return available


def replay(folder, platform, theme, scale=None):
    data = {}
    if platform == "linux":
        data["focus"] = check_tree(folder)
    if platform == "windows":
        states = read(folder / "observations.json")["states"]
        assert [s["state"] for s in states] == STEPS
        assert all(s["windows"] == 1 and s["size"] == [800, 460] and s["dpi"] == 96 for s in states)
        scale = 1
    mac = platform == "mac"
    frames = ClientFrames(folder, platform, scale)
    scale = frames.scale
    if mac:
        data["reduceTransparency"] = frames.conditions["start.png"]["reduceTransparency"]
        data["nativeAvailable"] = check_native(folder)
    dark = theme == "dark"
    base = [32, 35, 38] if dark else [245, 246, 248]
    steps = STEPS + (MAC if mac else [])
    # Retain small comparison regions only. The archive count, editor
    # preview, toolbar and snapshot each update independently.
    regions = {}
    positions = {}
    pinned = False
    for step in steps:
        frame = frames.read(step, 800, 460)
        if mac:
            desc = frames.conditions[step + ".png"]
            assert ("Dark" in desc["appearance"]) == dark

        def sample(x, y, color):
            pixel = frame[round(y*scale), round(x*scale)]
            assert abs(pixel - np.array(color)).max() <= 2, (folder, step, x, y, pixel, color)

        def part(x, y, x2, y2):
            return frame[round(y*scale):round(y2*scale), round(x*scale):round(x2*scale)].copy()

        if step in ("pinned", "repin", "native-pin"):
            pinned = True
        if step in ("draft", "native-draft"):
            pinned = False
        hidden = step in ("hidden", "native-sidebar")
        inspect = step in ("inspect", "native-inspector")
        bare = step in ("bare", "unavailable", "escape", "native-toolbar")
        custom = step in ("custom", "removed")
        sample(10, 10, base)
        sample(12, 420, base if hidden else [36, 90, 88])
        sample(781, 420, [36, 68, 84] if inspect else base)
        sample(610, 72, base if bare else ([50, 67, 73] if dark else [221, 233, 236]))
        top = 80 if bare else 172 if custom else 132
        color = np.array([159, 72, 43] if pinned else [51, 108, 139])
        # A column past the menu and clear of the live text gives the actual
        # top and bottom of the preview card, including after customization.
        rows = np.flatnonzero(abs(frame[:, round((552 if inspect else 610)*scale)]-color).max(axis=1) <= 2)
        assert len(rows) and abs(rows[0]/scale-top) <= 1 and abs((rows[-1]+1)/scale-top-92) <= 1, (step, rows[:2], rows[-2:])
        if step not in POPUP:
            sample(228, top+16, color)
            sample(564 if inspect else 757, top+42, color)
        if step in ("start", "hidden", "inspect", "bare", "custom", "done"):
            positions[step] = round(float(rows[0]/scale), 2)
        regions[step] = dict(archive=part(24, 200, 150, 236), note=part(208, 144, 426, 219),
                             toolbar=part(609, 60, 722, 102), status=part(188, 363, 477, 408),
                             menu=part(355, 43, 568, 111))

    def compare(region, before, after, changed=True):
        delta = abs(regions[before][region].astype(int) - regions[after][region])
        different = float((delta.max(axis=2) > 15).sum()/scale**2)
        assert different >= 12 if changed else different <= 1, (folder, region, before, after, different)
        return round(different, 2)

    data["changedAreaPt2"] = {
        "archive": compare("archive", "pinned", "archived"),
        "append": compare("archive", "repin", "append"),
        "snapshot": compare("status", "draft", "snapshot"),
        "customize": compare("toolbar", "custom", "removed"),
        "cut": compare("note", "select", "cut"),
        "paste": compare("note", "location", "paste"),
        "availability": compare("menu", "notebook", "enabled"),
    }
    compare("archive", "start", "disabled", False)
    compare("toolbar", "removed", "done", False)
    for a, b in [("undo", "select"), ("cut", "redo"), ("undo", "revert"),
                 ("location", "restore-text"), ("paste", "reapply")]:
        compare("note", a, b, False)
    if mac:
        compare("archive", "native-draft", "native-disabled", False)
        compare("archive", "native-pin", "native-archive")
        compare("note", "native-all", "native-cut")
        compare("note", "native-all", "native-undo", False)
        compare("note", "native-redo", "native-cut", False)
        compare("note", "native-paste", "native-all", False)
    data.update(scale=scale, frames=len(steps), previewTopPt=positions)
    return data


def verify(folder, platform):
    if platform == "linux":
        cases = [(f"x11/{s}", "light", s) for s in (1, 1.25, 1.5, 2)]
        cases += [(f"wayland/{t}/{s}", t, s) for t in ("light", "dark") for s in (1, 2)]
    else:
        cases = [(t, t, None) for t in ("light", "dark")]
    result = {}
    for name, theme, scale in cases:
        print(platform, name, flush=True)
        result[name] = replay(folder / name, platform, theme, scale)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--desktop", type=Path)
    mode.add_argument("--linux", type=Path)
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.desktop:
        verify(args.desktop, "mac" if (args.desktop / "light/conditions.json").exists() else "windows")
    elif args.linux:
        verify(args.linux, "linux")
    else:
        for name in ("linux", "windows", "mac"):
            folder = EVIDENCE / name
            results = verify(folder, name)
            if args.write:
                (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            else:
                assert read(folder / "results.json") == results, name
