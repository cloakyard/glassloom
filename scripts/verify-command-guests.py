#!/usr/bin/env python3
"""Compare the Windows and Linux Field Notes menus to the Mac and SwiftUI studies."""

import argparse
import json
import runpy
from copy import deepcopy
from pathlib import Path

import numpy as np
from PIL import Image

MAC = runpy.run_path(str(Path(__file__).with_name("verify-desktop-commands.py")))


def plan():
    steps = [
        "start",
        "disabled ctrl-shift-k",
        "notebook 414 28",
        "first down",
        "skip end",
        "cancel escape",
        "retry 414 28",
        "choose down",
        "pin enter",
        "reopen 414 28",
        "last end",
        "activate invoke Archive_Copy",
        "file 72 28",
        "draft down",
        "insert enter",
        "disabled-again ctrl-shift-k",
        "replace ctrl-p",
        "again ctrl-shift-p",
        "view 300 28",
        "selected down",
        "hide enter",
        "return-menu 300 28",
        "show-item down",
        "dismiss escape",
        "show ctrl-shift-s",
        "title edit Trip",
        "next Tab",
        "location edit River",
        "send ctrl-shift-k",
        "snapshot ctrl-p",
        "hide-again ctrl-shift-s",
        "hidden 300 28",
        "restore-item down",
        "restore enter",
        "unpin ctrl-shift-p",
        "check 414 28",
        "escape escape",
        "blocked ctrl-shift-k",
    ]
    return [
        {
            "mode": "notebook",
            "commands": True,
            "width": 800,
            "height": 460,
            "steps": steps,
        }
    ]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


# Match each popup against the equivalent 2× Mac interaction. End over a
# disabled final row should stop at the same item as a rejected press.
POPUPS = {
    **{name: name for name in MAC["POPUPS"] if name != "reject"},
    "skip": "reject",
    "retry": "notebook",
    "choose": "first",
    "hidden": "return-menu",
    "restore-item": "show-item",
    "check": "notebook",
}


def references():
    swift = MAC["swiftui"]()
    tags = {}
    frames = read(MAC["ARCHIVE"] / "light/states.json")
    # Bind the captions, disabled states and File placement to SwiftUI via
    # the same AppKit checks as the Mac study. The actual guest menu uses
    # Ctrl shortcuts and system fonts, so widths need not match the Mac.
    for frame in frames:
        MAC["check_menus"](
            frame["step"], frame["native"]["menus"], frame["state"], swift, tags
        )
    return {frame["step"]: frame for frame in frames}


def advance(state, step):
    if step in ("pin", "again", "insert", "unpin"):
        state["pinned"] = step in ("pin", "again")
    if step in ("hide", "hide-again", "show", "restore"):
        state["sidebar"] = step in ("show", "restore")
    if step in ("activate", "send"):
        state["archive"].append(state["text"].copy())
    if step in ("replace", "snapshot"):
        state["snapshot"] = state["text"].copy()
    if step == "title":
        state["text"][0] = "Trip"
    if step == "location":
        state["text"][1] = "River"


def check_menu(image, menus, rows, mac):
    step = mac["step"]
    label = MAC["POPUPS"][step]
    assert [m["name"] for m in menus] == [label]
    x, y, w, h = menus[0]["bounds"]
    assert 0 <= x < x + w <= 800 and 0 <= y < y + h <= 460
    assert menus[0]["enabled"] and y == mac["rows"][0]["frame"][1] - 5
    _, last_y, _, last_height = mac["rows"][-1]["frame"]
    assert y + h == last_y + last_height + 5
    actions = [r for r in mac["native"]["menus"][label] if not r["separator"]]
    assert [(r["name"], r["enabled"]) for r in rows] == [
        (a["title"], a["enabled"]) for a in actions
    ]
    assert len(rows) == len(mac["rows"])
    for row, ref in zip(rows, mac["rows"], strict=True):
        left, top, width, height = row["bounds"]
        assert top == ref["frame"][1] and height == ref["frame"][3] == 24
        assert abs(left - ref["frame"][0]) <= 8
        assert (left, width) == (x + 5, w - 10), row
        # A stale menu may report the new focused row in UIA or AT-SPI
        # even though the last keyboard highlight is still painted.
        strip = image[top : top + height, left : left + width]
        blue = (strip[:, :, 2] - strip[:, :, 0] > 96).mean()
        assert blue > 0.7 if ref["focused"] else blue < 0.10, (row, blue)
        # Sample glyphs away from the rounded edges. An unavailable command
        # must remain visible but visibly dimmer than an enabled command.
        text = strip[4:-4, 6:-6]
        if ref["focused"]:
            ink = text[:, :, 0] > 155
        elif ref["enabled"]:
            ink = text[:, :, 1] < 100
        else:
            assert text[:, :, 1].min() > 125, "dark disabled text"
            ink = text[:, :, 1] < 210
        assert ink[:, :70].sum() >= 30, "command label"
        if ref["label"] not in ("Mark Draft", "Customize Toolbar…"):
            assert ink[:, -50:].sum() >= 25, "shortcut hint"
    if label == "File":
        # The divider after the inserted group must also be visible.
        mid = rows[0]["bounds"][1] + 24 + 5
        strip = image[mid - 1 : mid + 2, x + 20 : x + w - 20, 1]
        assert np.median((strip[0] + strip[2]) / 2 - strip[1]) > 12, "missing divider"


def field_tops(windows):
    # The native font line heights place the second field 1 pt higher on
    # Windows. These coordinates include the editor's 1 pt border.
    return 267, 333 if windows else 334


def check_peers(image, peers, windows, state, popup, editor):
    menu, item, button, field = (
        ("Menu", "MenuItem", "Button", "Edit")
        if windows
        else ("menu", "menu item", "button", "entry")
    )
    menus, rows, buttons, fields = [
        [p for p in peers if p["role"] == role] for role in (menu, item, button, field)
    ]
    focus = [(p["role"], p["name"]) for p in peers if p["focused"]]
    if popup:
        check_menu(image, menus, rows, popup)
        selected = MAC["FOCUS"].get(popup["step"])
        expected = (
            (item, selected) if selected else (menu, MAC["POPUPS"][popup["step"]])
        )
        assert focus == [expected], (focus, expected)
        if windows:
            # UI Automation exposes a modal root while the menu is open.
            assert not fields and not buttons
            return rows
    else:
        assert not menus and not rows
        assert focus == [(field, editor)], (focus, editor)
    assert [(f["name"], f["value"]) for f in fields] == list(
        zip(("Title", "Location"), state["text"], strict=True)
    )
    # UIA reports the contents inside the border. AT-SPI includes it.
    inset = int(windows)
    left = 199 if state["sidebar"] else 24
    for entry, y in zip(fields, field_tops(windows), strict=True):
        assert entry["bounds"] == [
            left + inset,
            y + inset,
            776 - left - 2 * inset,
            24 - 2 * inset,
        ], entry
    titles = [
        "File",
        "Edit",
        "View",
        "Notebook",
        "Unpin" if state["pinned"] else "Pin Note",
        "Details",
    ]
    if state["sidebar"]:
        titles.append("Field Notes")
    assert [b["name"] for b in buttons] == titles, buttons
    assert all(p["enabled"] for p in buttons + fields)
    return rows


def check_paint(image, windows, state, focused):
    # Sample clear of glyphs, rounded edges, the overlapping menu and its
    # shadow. The matching Mac preview is exactly 92 points high.
    sidebar = state["sidebar"]
    left = 199 if sidebar else 24
    color = (159, 72, 43) if state["pinned"] else (51, 108, 139)
    base = (245, 246, 248)
    shelf = (36, 90, 88) if sidebar else base
    assert np.max(abs(image[420, 12] - shelf)) <= 2, "sidebar"
    rows = np.flatnonzero(abs(image[:, 610] - color).max(axis=1) <= 2)
    assert np.array_equal(rows, np.arange(132, 224)), "preview height or pin"
    assert np.max(abs(image[179, left + 7] - color)) <= 2, "preview origin"
    assert np.max(abs(image[179, left - 7] - base)) <= 2, "preview edge"
    for title, y in zip(("Title", "Location"), field_tops(windows), strict=True):
        strip = image[y - 4 : y, left:776]
        blue = (strip[:, :, 2] - strip[:, :, 0] > 64).mean()
        assert blue > 0.5 if title == focused else blue < 0.01, (title, blue)


def check_ink(image, state, history):
    # The app log and editor values can advance before the preview, archive
    # count or snapshot redraws. Compare each region with earlier frames
    # from the same system font and account for the sidebar translation.
    x = 199 if state["sidebar"] else 24
    samples = {
        "snapshot": (state["snapshot"], image[365:410, x : x + 285, 1] < 150),
        "title": (state["text"][0], image[145:181, x + 15 : x + 140, 1] > 180),
        "subtitle": (
            (state["pinned"], state["text"][1]),
            image[182:220, x + 15 : x + 190, 1] > 180,
        ),
    }
    if state["sidebar"]:
        samples["archive"] = (len(state["archive"]), image[200:238, 48:155, 1] > 175)
    for region, (value, ink) in samples.items():
        assert ink.any(), region
        if region in history:
            old_value, old_ink = history[region]
            # A new card background changes antialiasing around the title.
            if value != old_value:
                assert np.count_nonzero(old_ink != ink) >= 12, region
            elif region != "title":
                assert np.array_equal(old_ink, ink), region
        history[region] = value, ink


def grade(root):
    host = read(root / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["dpi"] == 96 and host["build"]
    else:
        assert (
            host["scale"] == 1
            and host["backend"] == "x11"
            and host["machine"] == "aarch64"
        )
    mac = references()
    (case,) = plan()
    folder = root / case["mode"]
    frames = read(folder / "states.json")
    assert [f["step"] for f in frames] == [s.split()[0] for s in case["steps"]]
    state = deepcopy(mac["start"]["state"])
    del state["focus"]
    history = {}
    editor = "Title"
    rows = []
    anchor_errors = []
    for frame in frames:
        step = frame["step"]
        path = folder / (step + ".png")
        try:
            advance(state, step)
            if step == "next":
                editor = "Location"
            assert frame["status"] == state, (frame["status"], state)
            with Image.open(path) as png:
                assert png.size == (800, 460)
                image = np.asarray(png.convert("RGB"), dtype=np.int16)
            popup = mac[POPUPS[step]] if step in POPUPS else None
            actual = check_peers(image, frame["peers"], windows, state, popup, editor)
            if popup:
                rows.extend(actual)
                anchor_errors.append(
                    abs(actual[0]["bounds"][0] - popup["rows"][0]["frame"][0])
                )
            check_paint(image, windows, state, None if popup else editor)
            if not popup:
                check_ink(image, state, history)
        except AssertionError as e:
            raise AssertionError(f"{path}: {e}") from e
    return {
        "host": host,
        "frames": len(frames),
        "popupStates": len(anchor_errors),
        "maxRowOriginErrorPt": max(anchor_errors),
        "accessibilityRows": len(rows),
        "selectedRows": sum(r["focused"] for r in rows),
        "disabledRows": sum(not r["enabled"] for r in rows),
        "archive": state["archive"],
        "snapshot": state["snapshot"],
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the archives")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", type=Path)
    group.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    else:
        print(json.dumps(grade(args.captures), indent=2))
