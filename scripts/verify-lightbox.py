#!/usr/bin/env python3
"""Check tray activation, capture routing, keyboard focus and toolbar edits in Lightbox."""
from functools import partial

import numpy as np

from studio_capture import ROOT, read_rows, rgb, run, step_list, changes_at

ARCHIVE = ROOT / "evidence/interaction/lightbox"
STEPS = step_list("lightbox")
until = partial(changes_at, STEPS)
MENU = {"scanner", "scan-focus", "tablet-menu", "camera-focus", "sketch-focus",
        "unavailable", "skip", "camera-menu", "photo-focus"}
PANEL = {"panel", "done-focus", "wrapped", "tablet", "reverse", "offline-panel", "reopen"}
ENABLED = {"Camera": ["Take Photo"], "Scanner": ["Scan Document"],
           "Tablet": ["Take Photo", "Add Sketch"], "Offline": []}
IMPORTS = {"scanned": "Field record", "sketch": "Contour study", "photo": "Delta survey"}
LAYOUTS = {"Standard": ["Sidebar", "Capture", "Inspector"], "Moved": ["Capture", "Sidebar", "Inspector"],
           "Hidden": ["Capture", "Inspector"], "Replaced": ["Clear", "Capture", "Inspector"]}


def source(step):
    return until(step, ("start", "Scanner"), ("tablet", "Tablet"), ("offline", "Offline"), ("camera", "Camera"))


def layout(step):
    return until(step, ("start", "Standard"), ("moved", "Moved"), ("hidden", "Hidden"),
                 ("replaced", "Replaced"), ("restored", "Standard"))


def check_actions(folder, linux):
    lines = (folder / "actions.tsv").read_text(encoding="utf-8").splitlines()
    registration, *events = lines
    assert registration in [f"{label}\tScanner\tStandard\t0" for label in ("registered", "window-only")], registration
    if linux:
        assert registration.startswith("registered")
        assert (folder / "status.tsv").read_text().splitlines() == [
            "offline-panel\tCapture\tActive\tActivate", "reopen\tCapture\tActive\tContextMenu"]
    actions = dict(IMPORTS, sources="sidebar", details="inspector", cleared="clear")
    actions.update({"moved-click": "sidebar", "close-details": "inspector"})
    for name, states in [("layout", ["moved", "hidden", "replaced", "restored"]),
                         ("device", ["tablet", "offline", "camera"]),
                         ("style", ["panel-mode", "menu-mode", "offline-mode", "again"])]:
        actions.update(dict.fromkeys(states, name))
    expected = []
    count = 0
    for step in STEPS:
        if step in IMPORTS:
            count += 1
        elif step == "cleared":
            count = 0
        if step in actions:
            expected.append(f"{actions[step]}\t{source(step)}\t{layout(step)}\t{count}")
    assert events == expected, (events, expected)
    return registration.split("\t")[0]


def check_access(row):
    step, controls = row["state"], row["controls"]
    assert not row["assisted"]
    buttons = [n["name"] for n in controls if n["role"] in ("button", "push button")]
    style = until(step, ("start", "Use panel"), ("panel-mode", "Use menu"),
                  ("menu-mode", "Use panel"), ("offline-mode", "Use menu"), ("again", "Use panel"))
    expected = LAYOUTS[layout(step)] + [style, "Layout"]
    if step in PANEL:
        expected += ["Next device", "Done"]
    assert buttons == expected, (step, buttons, expected)
    assert [n["name"] for n in controls if n.get("checked")] == [source(step)], step
    items = [n for n in controls if n["role"] == "menu item"]
    assert [n["name"] for n in items] == (["Take Photo", "Scan Document", "Add Sketch"] if step in MENU else []), step
    if items:
        assert [n["name"] for n in items if n["enabled"]] == ENABLED[source(step)], step
    assert [n["name"] for n in controls if n["role"] == "dialog"] == (["Capture"] if step in PANEL else []), step
    target = ("button", "Capture")
    if step in MENU:
        selected = {"scan-focus": "Scan Document", "camera-focus": "Take Photo",
                    "sketch-focus": "Add Sketch", "photo-focus": "Take Photo"}.get(step)
        target = ("menu item", selected) if selected else ("menu", "Capture")
    elif step in PANEL:
        target = ("button", "Done" if step in ("done-focus", "reverse") else "Next device")
    focused = [(n["role"], n["name"]) for n in controls if n["focused"]]
    assert focused == [target], (step, focused, target)
    return " · ".join(target)


def replay(folder, host, scale):
    print(host, scale, flush=True)
    rows, conditions = read_rows(folder, host, STEPS)
    linux = host in ("x11", "wayland")
    status = check_actions(folder, linux)
    frames, focus = {}, {}
    for row in rows:
        step = row["state"]
        assert row["title"] == "Lightbox" and row["windows"] == 1
        if host == "mac":
            info = conditions[step + ".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == scale
        elif host == "windows":
            assert row["size"] == [680, 456] and row["dpi"] == 96
        else:
            focus[step] = check_access(row)
        frame = rgb(folder / (step + ".png"))[32 if host == "mac" else 0:]
        assert frame.shape == (456 * scale, 680 * scale, 3), (step, frame.shape)
        frames[step] = frame

    def crop(step, x, y, right, bottom):
        return frames[step][y*scale:bottom*scale, x*scale:right*scale].astype(np.int16)

    def changed(a, b, box):
        return float((abs(crop(a, *box) - crop(b, *box)).max(2) > 18).sum()) / scale**2

    # The command menu ends above the panel buttons. Reject a stale desktop
    # capture even if its accessibility tree has already reported the new focus.
    for step in STEPS:
        if step in MENU:
            assert crop(step, 531, 69, 604, 115).mean() > 85, step
        if step in PANEL:
            assert crop(step, 412, 85, 638, 193).mean() > 125, step
        if step in ("scanned", "done", "escape", "outside", "panel-escape", "photo"):
            assert crop(step, 524, 82, 607, 173).mean() < 65, step

    areas = {}
    for a, b, region, minimum in [
        ("scanned", "sources", (24, 70, 145, 340), 27000),
        ("sources", "details", (535, 70, 656, 340), 27000),
        ("moved", "moved-click", (24, 70, 145, 340), 27000),
        ("details", "moved", (8, 6, 580, 46), 950),
        ("moved-click", "hidden", (380, 6, 580, 46), 340),
        ("hidden", "replaced", (8, 6, 210, 46), 1150),
        ("replaced", "cleared", (188, 96, 492, 272), 49000),
        ("scanner", "scan-focus", (476, 48, 660, 140), 1250),
        ("camera-focus", "sketch-focus", (476, 48, 660, 140), 2400),
        ("done", "sketch", (188, 96, 492, 272), 49000),
        ("again", "photo", (188, 96, 492, 272), 46000),
    ]:
        area = changed(a, b, region)
        assert area > minimum, (a, b, area)
        areas[b] = area
    # No import on a disabled row, no bleed-through of a backdrop click,
    # and the same placement after removal and replacement.
    for a, b, box in [
        ("start", "restored", (8, 6, 238, 46)), ("scanned", "replaced", (182, 88, 498, 286)),
        ("offline", "escape", (40, 62, 646, 332)), ("offline", "outside", (40, 62, 646, 332)),
        ("offline", "panel-escape", (40, 62, 646, 332)), ("unavailable", "skip", (498, 50, 660, 136)),
    ]:
        area = changed(a, b, box)
        assert area < (490 if host == "wayland" else 48), (a, b, area)
    for name, color in [("scanned", (255, 247, 231)), ("sketch", (228, 242, 235))]:
        area = (abs(crop(name, 181, 88, 498, 278) - color).max(2) < 8).sum()/scale**2
        assert area > 35000, (name, area)
    return dict(frames=len(frames), scale=scale, status=status, imports=IMPORTS, changedAreaPt2=areas, focus=focus)


def verify(folder, host):
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale)
                for name in ("x11", "wayland") for scale in (1, 2)}
    return replay(folder, host, 1)


if __name__ == "__main__":
    run(ARCHIVE, verify)
