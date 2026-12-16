"""Require the visible ring, accessibility focus and invoked command to agree during reflow."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/focus"
NAV = "Previous / Next"
TOOLS = "Pin / Copy / Share"
# One focused control at each step. Menu headers can preview a child
# panel, but the first child must not take focus until Right.
EXPECTED = {
    "start": "Next", "collapsed": "More", "all": NAV, "first": "Previous", "second": "Next",
    "partial": "Next", "next-action": "Next", "wide": "Next", "share": "Share",
    "moved": "More", "more": TOOLS, "pin": "Pin", "selected": "Share", "same-items": "Share",
    "more-items": "More", "restored": "Share", "share-action": "Share", "hide": "More",
    "open": TOOLS, "reordered": "More", "original": "More", "leave": "Library",
    "outside": "Library", "return": "Share", "remove": "Add", "back": "Add", "navigate": "Next",
    "everything": "More", "show": NAV, "organize": TOOLS, "enter-group": "Pin",
    "choose-share": "Share", "promoted": "Share", "chosen-action": "Share",
}
# Center of the painted selection. The pane changes within a fixed 640 pt
# window. At 520 pt the child opens left. At 400 pt it must move to the
# right or it covers the relocated parent, even if AX focus is still correct.
POPUPS = {
    "all": (395, 64), "first": (516, 64), "second": (516, 88),
    "more": (552, 64), "pin": (440, 64), "selected": (440, 112),
    "same-items": (550, 112), "open": (552, 64), "show": (395, 64),
    "organize": (395, 88), "enter-group": (508, 88), "choose-share": (508, 136),
}
MIDDLE = {"partial", "next-action", "moved", "more", "pin", "selected", "hide",
          "open", "reordered", "original", "leave"}
SMALL = {"collapsed", "all", "first", "second", "more-items", "everything", "show",
         "organize", "enter-group", "choose-share"}


def read(path):
    return json.loads(path.read_text())


def ring(path, scale, expected, popup):
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    # AppKit includes the titlebar. The client view is always 280 pt tall.
    pixels = pixels[-round(280*scale):]
    red, _, blue = pixels.transpose(2, 0, 1)
    accent = (blue - red > 52) & (blue > 145)
    top = accent[:round(47*scale), round(140*scale):]
    outside = accent[round(165*scale):round(212*scale)]
    menu = accent[round(49*scale):round(161*scale)]
    assert (menu.sum() > 500 * scale**2) == bool(popup), (path, menu.sum())
    if popup:
        # Use the longest contiguous band to ignore small blue glyphs.
        cols = np.flatnonzero(menu.sum(axis=0) > 12 * scale)
        band = max(np.split(cols, np.flatnonzero(np.diff(cols) > 1) + 1), key=len)
        assert len(band) >= 42 * scale, path
        rows = np.flatnonzero(menu[:, band].sum(axis=1) > 30 * scale)
        assert len(rows) >= 20 * scale, path
        center = (band[0] + band[-1] + 1) / (2 * scale)
        center_y = (rows[0] + rows[-1] + 1) / (2 * scale) + 49
        assert abs(center - popup[0]) <= 12 and abs(center_y - popup[1]) <= 2, (path, center, center_y)
    if expected == "Library":
        assert top.sum() < 30 * scale**2 and outside.sum() > 250 * scale**2, path
        return None
    assert top.sum() > 140 * scale**2 and outside.sum() < 180 * scale**2, path
    _, x = np.where(top)
    assert np.ptp(x) <= 46 * scale, path
    return round(float(x.min() + x.max() + 1) / (2*scale) + 140, 2)


def check_frame(path, scale, step):
    # Library has a focus ring below the toolbar. ring() checks its pixels
    # and returns no horizontal toolbar coordinate in that case.
    x = ring(path, scale, EXPECTED[step], POPUPS.get(step))
    if x is not None:
        width = 360 if step in SMALL else 520 if step in MIDDLE else 400 if step == "same-items" else 640
        target = width - 26 if step in POPUPS or EXPECTED[step] == "More" else {
            "Next": 319 if width == 520 else 420, "Share": 562, "Add": 614,
        }[EXPECTED[step]]
        assert abs(x-target) <= 2, (path, x, target)
    return x


def replay(folder, platform, scale):
    states = read(folder / "tree.json")
    assert [s["step"] for s in states] == list(EXPECTED), folder
    # Existing Linux and Windows captures inline any early controls. AppKit
    # writes a separate tree so a missing settled frame still fails the replay.
    before = folder / "early/tree.json"
    if platform == "mac" and before.is_file():
        frames = read(before)
        reflows = ["collapsed", "partial", "wide", "moved", "same-items", "more-items",
                   "restored", "hide", "outside", "everything", "promoted"]
        assert [s["step"] for s in frames] == reflows, before
        by_name = {s["step"]: s for s in states}
        for frame in frames:
            by_name[frame["step"]]["early"] = frame["controls"]
    actions = [line for line in (folder / "app.log").read_text(errors="replace").splitlines()
               if line.startswith("action ")]
    assert actions == ["action 520 Next", "action 640 Share", "action 640 Share"], (folder, actions)
    trace = []
    early = {}
    for state in states:
        step, nodes = state["step"], state["controls"]
        assert state.get("key", True), (folder, step)
        focused = [n for n in nodes if n["focused"]]
        assert [n["label"] for n in focused] == [EXPECTED[step]], (folder, step, focused)
        assert focused[0]["enabled"], (folder, step)
        popup = step in POPUPS
        is_item = lambda n: n["role"] in ("AXMenuItem", "menu item")
        items = [n["label"] for n in nodes if is_item(n)]
        assert is_item(focused[0]) == popup and bool(items) == popup, (folder, step, nodes)
        # Static text on macOS has no enabled action.
        commands = (n for n in nodes if n["role"] != "AXStaticText")
        assert all(n["enabled"] == (n["label"] != "Copy") for n in commands), (folder, step, nodes)
        if popup:
            assert {TOOLS, "Add"}.issubset(items) and (NAV in items) == (step in SMALL), (folder, step, items)
            if step in ("selected", "same-items", "choose-share"):
                assert {"Pin", "Copy", "Share"}.issubset(items), (folder, step, items)
        # The AccessKit Windows adapter exposes only the modal tree while a menu is open.
        if not (popup and platform == "windows"):
            visible = [n["label"] for n in nodes if n["role"] in ("button", "push button", "AXButton", "AXMenuButton")]
            labels = ["Previous", "Next", "Pin", "Copy", "Share", "Add"]
            if step in SMALL:
                labels = ["More"]
            elif step in MIDDLE or step == "same-items":
                labels = ["Previous", "Next", "More"]
            elif step == "remove":
                labels.remove("Share")
            assert sorted(visible) == sorted(labels + ["Library"]), (folder, step, visible)
        x = check_frame(folder / f"{step}.png", scale, step)
        if "early" in state:
            labels = [n["label"] for n in state["early"] if n["focused"]]
            sample = folder / f"{step}-early.png"
            try:
                check_frame(sample, scale, step)
                painted = True
            except AssertionError:
                painted = False
            early[step] = dict(focus=labels, paint_matches=painted)
            if labels != [EXPECTED[step]] or not painted:
                print(folder, step, "early focus", labels, "early paint matches", painted)
        trace.append(dict(step=step, focus=focused[0]["label"], role=focused[0]["role"], toolbar_ring_x_pt=x))
    return dict(scale=scale, actions=actions, early=early, transitions=trace)


def native(folder):
    """Measure the system's focus policy separately from Glassloom keyboard navigation."""
    records = read(folder / "tree.json")
    steps = ["start", "collapsed", "partial", "wide", "share", "moved", "more-items", "restored"]
    assert [s["step"] for s in records] == steps, folder
    commands = ["Previous", "Next", "Pin", "Copy", "Share", "Add"]
    results = []
    for state in records:
        step = state["step"]
        controls = state["controls"]
        assert any(n["role"] == "AXToolbar" for n in controls), (folder, step)
        visible = [n for n in controls if n["role"] == "AXButton" and n["label"] in commands]
        labels = [] if step in SMALL else commands[:2] if step in MIDDLE else commands
        assert [n["label"] for n in visible] == labels, (folder, step, visible)
        assert all(n["enabled"] == (n["label"] != "Copy") for n in visible), (folder, step)
        more = [n for n in controls if n["role"] == "AXPopUpButton" and n["enabled"]]
        assert len(more) == int(labels != commands), (folder, step, more)
        request = {"start": "Next", "share": "Share"}.get(step, "")
        focused = [n for n in controls if n.get("focused")]
        assert focused == [state["focused"]], (folder, step, focused)
        assert state["request"] == request
        if request:
            assert state["matches"] == 1 and state["result"] == 0, state
            assert focused[0]["label"] == request, (folder, step)
        results.append(dict(step=step, request=request, keyboard_navigation=state["keyboardNavigation"],
                            role=focused[0]["role"], focus=focused[0]["label"], inline=labels))
    return results


def verify(platform, path):
    if platform == "swiftui":
        results = {theme: native(path / theme / "focus") for theme in ("light", "dark")}
        print(platform, "2 replays, 16 external AX observations")
        return results
    if platform == "linux":
        cases = [(f"x11/{s}", s) for s in (1, 1.25, 1.5, 2)]
        cases += [(f"wayland/{theme}/{s}", s) for theme in ("light", "dark") for s in (1, 2)]
    else:
        cases = [(f"{theme}/focus", 1) for theme in ("light", "dark")]
    data = {name: replay(path / name, platform, scale) for name, scale in cases}
    print(platform, len(cases), "replays,", len(cases)*len(EXPECTED), "focus observations")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    platforms = ("swiftui", "mac", "linux", "windows")
    for platform in platforms:
        parser.add_argument("--" + platform, type=Path)
    args = parser.parse_args()
    paths = {key: getattr(args, key) for key in platforms if getattr(args, key)}
    for key, folder in (paths or {key: ROOT / key for key in platforms}).items():
        data = verify(key, folder)
        if args.record:
            (folder / "results.json").write_text(json.dumps(data, indent=2) + "\n")
        elif not paths:
            assert data == read(folder / "results.json"), folder


if __name__ == "__main__":
    main()
