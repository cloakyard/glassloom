"""Compare physical placement, logical focus and invoked commands in a mirrored toolbar."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
BAR = runpy.run_path(str(HERE / "verify-adaptive-toolbar.py"))
CAPTIONS = runpy.run_path(str(HERE / "verify-toolbar-captions.py"))
ROOT = BAR["ROOT"] / "direction"
read = BAR["read"]
LABELS = ["Previous", "Next", "Pin", "Copy", "Share", "Add"]
NAV, TOOLS = "Previous / Next", "Pin / Copy / Share"
WIDTHS = [640, 537, 536, 529, 528, 520, 388, 387, 360, 640]
# A tuple gives the focused popup row and its vertical center. Pointer
# activation of inline controls is scored by command and visible status.
STEPS = {
    "start": "Next", "tab": "Pin", "tab-again": "Share", "backtab": "Pin", "forward": "Share",
    "tight": "Share", "collapsed": "More", "all": (NAV, 64), "tools": (TOOLS, 88),
    "pin": ("Pin", 88), "share": ("Share", 136), "back": (TOOLS, 88), "reenter": ("Pin", 88),
    "selected": ("Share", 136), "ltr": ("Share", 136), "rtl": ("Share", 136), "invoke": "More",
    "again": (NAV, 64), "first": ("Previous", 64), "second": ("Next", 88), "next": "More",
    "show": (NAV, 64), "organize": (TOOLS, 88), "enter-group": ("Pin", 88),
    "choose-share": ("Share", 136), "promoted": "Share", "chosen-action": "Share",
    "partial": "More", "more": (TOOLS, 64), "add": ("Add", 88), "created": "More", "wide": "Share",
    **{"press-" + command.lower(): None for command in LABELS},
    "narrow": None, "press-more": (NAV, 64), "pointer-tools": (TOOLS, 88),
    "pointer-pin": ("Pin", 88), "pointer-share": ("Share", 136), "pointer-invoke": "More",
}
SIZES = {"start": 640, "tight": 536, "collapsed": 360, "promoted": 640,
         "partial": 520, "wide": 640, "narrow": 360}


def check_chevrons(gray, scale, dark, x, rtl, path):
    # Compare the two tips on the centerline with their tails. The same
    # button bounds could otherwise hide a reversed glyph.
    strip = gray[:round(36 * scale)]
    ys, xs = np.nonzero(strip > 120 if dark else strip < 150)
    dx = (xs + 0.5) / scale - x
    dy = abs((ys + 0.5) / scale - 26)
    tips = dx[(abs(dx) < 9) & (dy <= 1.25)]
    tails = dx[(abs(dx) < 9) & (dy >= 4.5) & (dy <= 6)]
    assert tips.size and tails.size, path
    assert (tips.mean() - tails.mean()) * (-1 if rtl else 1) > 2, path


def native(folder, rtl):
    inputs = read(folder / "inputs.json")
    assert all(r["rtl"] == rtl for r in inputs), folder
    forward = "left" if rtl else "right"
    assert [(r["width"], r["input"]) for r in inputs[:3]] == [(520, "down"), (360, "left"), (360, "right")]
    for r in inputs[:3]:
        assert r["actions"] == (["Share"] if r["input"] == forward else ["Add"]), r
    for cmd, row in zip(LABELS, inputs[3:], strict=True):
        assert row["actions"] == ([] if cmd == "Copy" else [cmd]), row
    keys = read(folder / "focus/tree.json")
    assert all(state["keyboardNavigation"] for state in keys)
    focus = {r["step"]: r["focused"]["label"] for r in keys}
    for step in ("start", "idle", "next-tab", "tab", "tab-again", "backtab"):
        assert focus[step] == STEPS.get(step, "Next"), (folder, step, focus)
    frames = {}
    for index, (width, row) in enumerate(zip(WIDTHS, read(folder / "toolbar.json"), strict=True)):
        assert row["active"] and row["width"] == width
        labels = []
        for item in row["items"]:
            if item["visible"] and (item["label"] or item.get("members")):
                labels.extend([pair[0] for pair in item["members"]] if "members" in item else [item["label"]])
        count = 6 if width >= 537 else 5 if width >= 529 else 2 if width >= 388 else 0
        assert labels == LABELS[:count], (folder, width, labels)
        if count < 6:
            labels.append("More")
        scale = row["scale"]
        gray = BAR["pixels"](folder / f"frame-{index}.png", scale, False, native=True)
        # Measure in reading order, excluding title and traffic lights.
        xs = BAR["centers"](gray[:, ::-1] if rtl else gray, scale, False)
        icons = dict(zip(labels, [width - x if rtl else x for x in xs], strict=True))
        if width == 360:
            check_chevrons(gray, scale, False, icons["More"], rtl, folder)
        if width in frames:
            assert frames[width] == icons
        frames[width] = icons
    for label, action in zip(LABELS, inputs[3:], strict=True):
        assert abs(frames[640][label] - int(action["input"].removeprefix("click-"))) <= 3
    return frames, focus


def measure(folder, scale, dark, reference):
    states = read(folder / "tree.json")
    assert [s["step"] for s in states] == list(STEPS), folder
    lines = (folder / "app.log").read_text(errors="replace").splitlines()
    actions = [s for s in lines if s.startswith("action ")]
    expected = ["360 Share", "360 Next", "640 Share", "520 Add"]
    expected += ["640 " + label for label in LABELS if label != "Copy"] + ["360 Share"]
    assert actions == ["action " + value for value in expected], (folder, actions)
    width = None
    rows = {}
    previous = None
    for state in states:
        name = state["step"]
        width = SIZES.get(name, width)
        target = STEPS[name]
        popup = isinstance(target, tuple)
        label, y = target if popup else (target, None)
        controls = state["controls"]
        focused = [n["label"] for n in controls if n["focused"]]
        # Static text on macOS has no enabled action.
        commands = (n for n in controls if n["role"] != "AXStaticText")
        assert state.get("key", True) and all(n["enabled"] == (n["label"] != "Copy") for n in commands), (folder, name)
        if label:
            assert focused == [label], (folder, name, focused, label)
        items = [n["label"] for n in controls if n["role"] in ("AXMenuItem", "menu item")]
        assert popup == bool(items), (folder, name, items)
        if popup:
            assert label in items and TOOLS in items and ("Add" in items) and ((NAV in items) == (width == 360))
            if label in ("Pin", "Share"):
                assert "Copy" in items
        path = folder / f"{name}.png"
        frame = CAPTIONS["pixels"](path)[-round(280*scale):]
        assert abs(frame.shape[1] - 640*scale) <= 2, path
        row = rows[name] = {"focused": focused}
        highlight = CAPTIONS["selection"](frame, scale)
        assert bool(highlight) == popup, (path, highlight)
        if popup:
            left, right, center = highlight
            assert abs(center-y) <= 2, (path, highlight)
            child = label in ("Pin", "Share", "Previous", "Next")
            if name == "ltr":
                assert left > 425, (path, highlight)
            elif child:
                assert 120 < left < 228 and right < 310, (path, highlight)
            else:
                assert 6 <= left <= 13, (path, highlight)
            row["highlight"] = highlight
        if label:
            # Avoid color fringes in the title and sample the physical focus ring.
            x = reference[width]["More" if popup else label]
            if name == "ltr":
                x = width - x
            red, _, blue = frame[:round(48*scale), :round(width*scale)].transpose(2, 0, 1)
            mask = (blue-red > 52) & (blue > 145)
            if name == "ltr":
                mask[:, :round(175*scale)] = False
            else:
                mask[:, round((width-175)*scale):] = False
            _, ink = np.nonzero(mask)
            assert ink.size > 130*scale**2 and np.ptp(ink) <= 46*scale, (path, ink.size)
            row["ring"] = round(float(ink.min()+ink.max()+1)/(2*scale), 2)
            assert abs(row["ring"] - x) <= 3, (path, x, row)
        if name in ("ltr", "rtl"):
            check_chevrons(BAR["pixels"](path, scale, dark), scale, dark, x, name == "rtl", path)
        if name in SIZES:
            icons = reference[width]
            gray = BAR["pixels"](path, scale, dark)
            centers = BAR["centers"](gray, scale, dark, icons.values())
            row["icons"] = dict(zip(icons, centers))
            row["max_delta"] = round(max(abs(a-b) for a, b in zip(icons.values(), centers)), 2)
            assert row["max_delta"] <= 3, (path, row)
            pane = frame[:, :round(width*scale)]
            title = CAPTIONS["title_bounds"](pane[:, ::-1], scale, 198)
            assert title and 104 <= title[0] <= 113, (path, title)
            row["title_inset"] = title[0]
        if name.startswith("press-") and not popup:
            status = frame[round(91*scale):round(138*scale), round(250*scale):round(390*scale)]
            if previous is not None:
                changed = np.count_nonzero(previous != status)
                assert (changed == 0 if name == "press-copy" else changed > 15 * scale**2), (path, changed)
            previous = status
    assert rows["selected"]["highlight"] == rows["rtl"]["highlight"], folder
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=ROOT/"swiftui")
    parser.add_argument("--record", action="store_true")
    platforms = ("mac", "windows", "linux")
    for key in platforms:
        parser.add_argument("--"+key, type=Path)
    args = parser.parse_args()
    left, lkeys = native(args.native/"ltr", False)
    right, rkeys = native(args.native/"rtl", True)
    for width, icons in left.items():
        assert all(abs(width-x-right[width][label]) <= 3 for label, x in icons.items())
    result = {"swiftui": {"ltr": lkeys, "rtl": rkeys}}
    paths = {k: getattr(args, k) for k in platforms if getattr(args, k)}
    for platform, folder in (paths or {k: ROOT/k for k in platforms}).items():
        if platform == "linux":
            cases = [(f"x11/{s}", s, False) for s in (1, 1.25, 1.5, 2)]
            cases += [(f"wayland/{t}/{s}", s, t == "dark") for t in BAR["THEMES"] for s in (1, 2)]
        else:
            cases = [(f"{t}/direction", 1, t == "dark") for t in BAR["THEMES"]]
        data = result[platform] = {key: measure(folder/key, s, dark, right) for key, s, dark in cases}
        print(platform, len(cases)*len(STEPS), "observations, maximum icon difference",
              max(row.get("max_delta", 0) for steps in data.values() for row in steps.values()), "pt")
    if not paths:
        path = ROOT/"results.json"
        if args.record:
            path.write_text(json.dumps(result, indent=2)+"\n")
        else:
            assert result == read(path), path


if __name__ == "__main__":
    main()
