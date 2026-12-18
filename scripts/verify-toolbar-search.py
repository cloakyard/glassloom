"""Verify the live selection, focus path, completions and submissions during toolbar reflow."""
import argparse
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
CAPTIONS = runpy.run_path(str(HERE / "verify-toolbar-captions.py"))
ROOT = CAPTIONS["ROOT"].parent / "search"
read, pixels = CAPTIONS["read"], CAPTIONS["pixels"]
FIELD = "Find places"
# Selection endpoints in the synthetic ASCII query are also UTF-16 offsets.
ARROWS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth")
PLACES = ("Lake", "Lagoon", "Larch", "Leeds", "Lisbon", "Lima", "London", "Lyon")
SCOPES = {"cycle": "Water", "unfilter": "All", "cycle-back": "Water", "wrap": "All",
          "water": "Water", "act-all": "All"}
# Position in the scrolling list, independent of how the row was reached.
HIGHLIGHTS = {**dict.fromkeys(("highlight", "tiny", "shrink", "top"), 0),
              "water-end": 1, "bottom": 7, **{k: i for i, k in enumerate(ARROWS)}}
EDITS = {
    "start": "", "letter": "l", "prefix": "la", "word": "lak", "typed": "lake",
    "partial": "lake", "selected": "lake", "middle": "lake", "compact": "lake",
    "narrow": "lake", "restored": "lake", "replace": "lag", "highlight": "lag",
    "tiny": "lag", "shrink": "lag", **dict.fromkeys(("accept", "more", "all", "dismiss", "return",
                                      "wide", "tab", "back"), "Lagoon"),
    "clear": "", "refocus": "", "again": "l",
    **dict.fromkeys(("cycle", "water-end", "unfilter", "bottom", "cycle-back", "top", "wrap"), "l"),
    **dict.fromkeys(ARROWS, "l"), "last": "Lyon",
    "reset": "", "reopen": "", "water": "", "filtered": "l", "pointer": "Lake", "act-all": "Lake", "act-lake": "Lake",
}
FOCUS = {"more": "More", "all": "Previous / Next", "dismiss": "More", "tab": "Previous", "clear": None, "reset": None}
SELECTED = {"selected", "middle", "compact", "narrow", "restored"}
NARROW = {"narrow", "shrink", "accept", "more", "all", "dismiss", "return"}


def editor(state, platform):
    if platform == "linux":
        field, = [n for n in state["controls"] if n["role"] == "entry" and n["label"] == FIELD]
        caret = field["caret"]
        (start, end), = field["selections"] or [[caret, caret]]
        assert caret == start, field
        return field["value"], start, end
    if "editor" not in state:
        return None
    field = state["editor"]
    if platform == "mac":
        return field["value"], field["start"], field["end"]
    start = field["start_utf16"]
    return field["value"], start, start + len(field["selected"])


def check_controls(state, platform):
    name = state["step"]
    target = FOCUS.get(name, FIELD)
    nodes = state["controls"]
    if platform == "mac":
        assert state["key"] and state["keyboardNavigation"]
    focused = [n["label"] for n in nodes if n["focused"]]
    expected = [] if target is None else [target]
    if name in SCOPES or name in HIGHLIGHTS:
        if name in SCOPES:
            role, label = "radio button", SCOPES[name]
        else:
            role = "list item"
            label = "Lagoon" if EDITS[name] == "lag" else PLACES[HIGHLIGHTS[name]]
        expected = [label]
        if platform == "mac":
            role = {"radio button": "AXRadioButton", "list item": "AXRow"}[role]
        chosen = [n["label"] for n in nodes if n["role"] == role and n["chosen"]]
        assert chosen == expected, (role, chosen, expected)
    assert focused == expected, (focused, expected)
    items = {n["label"] for n in nodes if n["role"] in ("menu item", "AXMenuItem")}
    if name == "all":
        assert {"Previous / Next", "Pin / Copy / Share", "Add"} <= items, items
    else:
        assert not items, items
        buttons = [n["label"] for n in nodes if n["role"] in ("button", "AXButton", "AXMenuButton")
                   and n["label"] != "Library"]
        expected = (["More"] if name in NARROW or name in ("tiny", "compact") else
                    ["Previous", "Next", "More"] if name == "middle" else
                    ["Previous", "Next", "Pin", "Copy", "Share", "Add"])
        assert sorted(buttons) == sorted(expected), buttons
    # The Windows menu owns a modal UIA subtree. On Mac the input client
    # only supplies a value while the editor is the current input handler.
    if (platform == "windows" and name == "all") or (platform == "mac" and target != FIELD):
        return
    value = EDITS[name]
    start = 2 if name in SELECTED else 3 if name == "partial" else len(value)
    result = editor(state, platform)
    assert result == (value, start, len(value)), result
    if platform == "mac":
        field, = [n for n in nodes if n["role"] == "AXTextField"]
        assert field["label"] == FIELD and field["subrole"] == "AXSearchField", field
        assert (field["value"], *field["range"]) == result, field
        assert field["selection"] == value[start:], field


def check_pixels(frame, scale, name):
    # Ignore titlebar chrome included in window captures.
    height = round(240*scale)
    frame = frame[-height:]
    assert frame.shape[0] == height and abs(frame.shape[1] - 640*scale) <= 2, frame.shape
    red, _, blue = frame.transpose(2, 0, 1)
    active = (blue - red > 45) & (blue > 130)
    # Measure both edges of the blue ring, away from glyphs and the caret.
    columns = np.flatnonzero(active[:round(12*scale)].sum(axis=0) >= 1.5*scale)
    target = FOCUS.get(name, FIELD)
    if target == FIELD:
        right = 184 if name in NARROW else 244 if name in ("middle", "compact") else 347
        if name == "tiny":
            right = 76
        assert len(columns) > 35*scale and columns[0] < 24*scale, columns
        assert abs(columns[-1]/scale - right) < 12, columns[-1]/scale
        assert active[round(19*scale):round(33*scale), round(8*scale):round(13*scale)].sum() > 18*scale**2
    elif target is None:
        assert not len(columns)
    else:
        center = 377 if name == "tab" else 214
        assert len(columns) and abs(columns.mean()/scale - center) < 3, columns
    # Require actual selection paint between the magnifier and clear button.
    rgb = frame[round(15*scale):round(37*scale), round(40*scale):round(100*scale)]
    selected = max(np.count_nonzero(np.max(abs(rgb-color), axis=2) < 12)
                   for color in ((186, 214, 251), (71, 98, 136)))
    assert (selected > 40*scale**2) == (name in SELECTED or name == "partial"), selected
    # Scope buttons and suggestions share one scrolling popup. The last
    # two rows start below the viewport in a 240 pt tall window.
    if name == "all":
        row = CAPTIONS["selection"](frame, scale)
        assert row and abs(row[2]-64) <= 2, row
        return
    fill = (blue-red > 120) & (blue > 180)
    fill[:round(49*scale)] = False
    rows = np.flatnonzero(fill.sum(axis=1) > 85*scale)
    if name in HIGHLIGHTS:
        expected = min(95 + 24*HIGHLIGHTS[name], 221)
        assert 22*scale <= len(rows) <= 26*scale, len(rows)
        assert abs(rows.mean()/scale - expected) < 2, rows.mean()/scale
        cols = np.flatnonzero(fill.sum(axis=0) >= 10*scale)
        right = {"tiny": 166, "shrink": 178}.get(name, 302)
        assert abs(cols[0]/scale - 18) <= 2 and abs(cols[-1]/scale - right) <= 3, cols
    else:
        assert not len(rows), rows


def native(folder):
    rows = read(folder/"search.json")
    steps = ("start", "selected", "middle", "compact", "narrow", "restored", "replace", "tab", "back")
    assert [r["step"] for r in rows] == list(steps)
    for row, width in zip(rows, (640, 640, 520, 360, 240, 640, 640, 640, 640)):
        name = row["step"]
        assert row["width"] == width and row["query"] == ("" if name == "start" else "lake"), row
        frame = pixels(folder/f"{name}.png")
        assert frame.shape[1] == width, name
        # SwiftUI FocusState does not track the live toolbar field editor
        # on this host. Use the actual first responder and its NSRange.
        if name in ("selected", "middle"):
            assert row["editor"] == "lake" and row["selection"] == [2, 2], row
        elif name != "start":
            assert row["editor"] == "" and row["selection"] == [-1, -1], row
    print("SwiftUI · selection survives at 520 pt, binding survives removal at 360 pt")


def replay(folder, scale, platform):
    states = read(folder / "tree.json")
    assert [r["step"] for r in states] == list(EDITS), folder
    calls = [s.strip() for s in (folder/"app.log").read_text(errors="replace").splitlines()
             if s.startswith(("action ", "submit "))]
    assert calls == ["submit 0 Lagoon", "submit 0 Lyon", "submit 1 Lake", "submit 0 Lake"], (folder, calls)
    for state in states:
        name = state["step"]
        try:
            check_controls(state, platform)
            check_pixels(pixels(folder / f"{name}.png"), scale, name)
        except AssertionError as error:
            raise AssertionError((folder, name, error)) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=ROOT/"swiftui")
    platforms = ("mac", "windows", "linux")
    for key in platforms:
        parser.add_argument("--"+key, type=Path)
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in platforms if getattr(args, k)}
    if args.native.exists() or not paths or "linux" not in paths:
        native(args.native)
    for platform, folder in (paths or {k: ROOT/k for k in platforms}).items():
        if platform == "linux":
            cases = [(f"x11/{s}", s) for s in (1, 1.25, 1.5, 2)]
            cases += [(f"wayland/{t}/{s}", s) for t in ("light", "dark") for s in (1, 2)]
        else:
            cases = [(f"{t}/search", 1) for t in ("light", "dark")]
        for key, scale in cases:
            replay(folder / key, scale, platform)
        print(platform, len(EDITS)*len(cases), "toolbar search observations")


if __name__ == "__main__":
    main()
