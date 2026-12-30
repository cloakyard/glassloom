#!/usr/bin/env python3
"""Check nested panel geometry, highlights, AT-SPI or UI Automation focus and command counts."""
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


# Keep the original pre-preview recordings reproducible.
PREVIEWS = {
    "rest": (0, None), "parent": (2, "Style"), "past": (1, "Soundings"),
    "child": (2, "Ink"), "preview": (3, "Weight"),
    **dict(list(STEPS.items())[3:]),
}
PREVIEW_IMAGES = ("rest", "parent", "past", "child", "preview", *IMAGES[3:])


def read(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def collect(source, output, desktop, images, opaque=False):
    folder = source/desktop
    assert "llvmpipe" in (folder/"vulkan.txt").read_text()
    frames = [read(folder/f"{name}.png") for name in images]
    Image.fromarray(np.vstack(frames)).save(output/f"{desktop}.png")
    log = (folder/"window.log").read_text().splitlines()
    trace = [line for line in log if line.startswith("glass-")]
    if opaque:
        # An empty log cannot prove the renderer skipped glass work.
        trace = [line for line in log if line.startswith(("glass-", "menu state "))]
        trace = [line for i, line in enumerate(trace) if i == 0 or trace[i-1] != line]
    return dict(steps=json.loads((folder/"tree.json").read_text()), trace=trace,
                hashes=[sha256(a.tobytes()).hexdigest() for a in frames])


def check_step(data, name, opens_left, result, previews=False):
    count, focus = (PREVIEWS if previews else STEPS)[name]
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
    check_geometry(items, count, name, opens_left, previews)


def check_geometry(items, count, name, opens_left, previews=False):
    for label, item in items.items():
        x, y, w, h = item["rect"]
        assert x >= 4 and y >= 4 and x+w <= 636 and y+h <= 336 and h == 24 and w > 50, (name, label)
    for level in ROWS[:count]:
        for before, after in zip(level, level[1:]):
            x, y, w, _ = items[before]["rect"]
            a, b, width, _ = items[after]["rect"]
            step = 35 if after in ("Reset view", "Weight") else 24
            assert x == a and w == width and abs(b-y-step) <= 1, ("row placement", name, after)
    for i in range(1, count):
        x, y, w, _ = items[PANELS[i]]["rect"]
        a, b, width, _ = items[ROWS[i][0]]["rect"]
        gap = x-a-width if opens_left else a-x-w
        assert abs(y-b) <= 1 and abs(gap - (5 if previews else 10)) <= 1, ("branch placement", name, gap, y-b)


def check_paint(frame, items, selected, name, scale, theme=None, focus=None, opaque=False,
                underlays=None):
    blue = (0, 122, 255)
    if opaque:
        blue = (0, 100, 225) if theme == "light" else (0, 82, 210)
        face = (230, 245, 248) if theme == "light" else (1, 25, 30)
    for label, item in items.items():
        x, y, w, h = [round(v*scale) for v in item["rect"]]
        crop = frame[y:y+h, x:x+w]
        if underlays is not None and label in PANELS[1:] and label not in selected:
            # Compare the same branch before and after opening its submenu.
            # Style and Weight are both recorded unselected on each desktop.
            underlays[label] = (item["rect"], crop)
        highlight = np.all(crop == blue, axis=2)
        if opaque and label not in selected:
            # Use the whole row because a child can cast a shadow on its parent.
            assert np.all(crop == face, axis=2).mean() > .35, ("opaque face", name, label)
        accent = label in selected if theme is None else label == focus
        assert (highlight.mean() > .35) == accent, ("paint", name, label)
        if theme is not None and label in selected and not accent:
            if underlays is not None and not opaque:
                assert label in underlays, ("missing untinted branch", name, label)
                rect, base = underlays[label]
                assert rect == item["rect"], ("branch moved", name, label)
                ink, alpha = (0, 26) if theme == "light" else (255, 28)
                expected = base + (ink - base.astype(np.float32)) * (alpha / 255)
                # Exclude pixels where the tint is indistinguishable from the
                # original. Allow rounded corners, text and the child shadow.
                visible = np.abs(expected - base).max(axis=2) > 8
                matches = np.abs(crop - expected).max(axis=2) <= 5
                assert (visible & matches).mean() > .50, ("ancestor tint", name, label)
                continue
            # The edge shadow of a left-opening child can dim its parent.
            tone = 215 if theme == "light" else 75
            neutral = np.abs(crop.astype(np.int16)-tone).max(axis=2) <= 8
            assert neutral.mean() > .35, ("ancestor paint", name, label)


def check_trigger(frame, x, scale, theme, opened):
    # The open panel shadow slightly dims the lower part of the trigger.
    face = frame[83*scale:88*scale, (x+4)*scale:(x+9)*scale].astype(np.int16)
    expected = {
        ("light", False): (52, 132, 151), ("light", True): (47, 119, 136),
        ("dark", False): (71, 151, 170), ("dark", True): (89, 161, 178),
    }[theme, opened]
    assert abs(face-expected).max() <= 3, ("trigger fill", theme, opened)
    label = frame[82*scale:98*scale, (x+11)*scale:(x+60)*scale].astype(np.int16)
    assert abs(label-expected).max() > 80, ("missing trigger label", theme, opened)


def grade(folder, desktop, theme, row, previews=False, opaque=False, solid_trigger=False,
          tinted=False):
    assert not tinted or (previews and not opaque), "tints require transparent previews"
    underlays = {} if tinted else None
    images = PREVIEW_IMAGES if previews else IMAGES
    scale = int(desktop[-1])
    trace = row["trace"]
    if opaque:
        assert trace == ["menu state " + status for status in ("None / 0", "Heavy / 1", "Fine / 2", "Heavy / 3")], (
            "incomplete command log or unexpected glass work", trace)
    else:
        assert sum(line.startswith("glass-worker ") for line in trace) == 1
        pipelines = [line for line in trace if line.startswith("glass-pipeline ")]
        assert len(pipelines) == 1 and pipelines[0].startswith("glass-pipeline ordinary=true "), pipelines
    steps = row["steps"]
    assert list(steps) == list(PREVIEWS if previews else STEPS)
    status = "None / 0"
    for name, data in steps.items():
        status = {"keyboard": "Heavy / 1", "drag": "Fine / 2", "invoked": "Heavy / 3"}.get(name, status)
        check_step(data, name, scale == 2, status, previews)
    atlas = read(folder/f"{desktop}.png")
    assert atlas.shape == (len(images)*340*scale, 640*scale, 3)
    frames = dict(zip(images, np.vsplit(atlas, len(images)), strict=True))
    assert [sha256(a.tobytes()).hexdigest() for a in frames.values()] == row["hashes"]
    trigger_x = 526 if scale == 2 else 96
    if not solid_trigger:
        label = frames["rest"][78*scale:102*scale, trigger_x*scale:(trigger_x+91)*scale]
        assert (label.max() > 230) == (theme == "dark"), "trigger appearance"
    for name, frame in frames.items():
        if solid_trigger:
            check_trigger(frame, trigger_x, scale, theme, bool(steps[name]["menus"]))
        items = steps[name]["items"]
        check_paint(frame, items, {label for label, item in items.items() if item["selected"]},
                    name, scale, theme if previews else None, PREVIEWS[name][1], opaque, underlays)
        if not steps[name]["menus"]:
            changed = np.any(frame != frames["rest"], axis=2)
            if name == "drag" and desktop.startswith("wayland"):
                # Sway captures the pointer left over the released Fine row.
                x, y, w, h = steps["held"]["items"]["Fine"]["rect"]
                u, v = round(x+w/2), round(y+h/2)
                changed[(v-3)*scale:(v+25)*scale, (u-3)*scale:(u+20)*scale] = False
            assert not changed[111*scale:294*scale].any(), name
    return [name for name, data in steps.items() if "early" in data]


# The Windows client invokes branches directly, then walks back and re-enters
# with the keyboard. Match the UIA roles as well as the names because Layers
# can refer to the trigger or to the open menu.
WINDOWS = {
    "layers-first": (1, "Menu", "Layers"), "layers": (1, "Menu", "Layers"),
    "style": (2, "MenuItem", "Ink"),
    "weight": (3, "MenuItem", "Fine"), "back": (2, "MenuItem", "Weight"),
    "skip": (3, "MenuItem", "Heavy"), "return": (0, "Button", "Layers"),
}


def check_automation(tree, name, previews=False):
    count, role, focus = WINDOWS[name]
    target = tree["focused"]
    assert (target["role"], target["name"]) == (role, focus), ("focus", name, target)
    nodes = tree["controls"]
    expected = {("Menu", label) for label in PANELS[:count]}
    expected.update(("MenuItem", label) for level in ROWS[:count] for label in level)
    if not count:
        expected.add(("Button", "Layers"))
    assert {(n["role"], n["name"]) for n in nodes} == expected and len(nodes) == len(expected), name
    items = {n["name"]: n for n in nodes if n["role"] == "MenuItem"}
    for node in nodes:
        label = node["name"]
        assert node["enabled"] == (label not in DISABLED), ("enabled", name, label)
        if node["role"] != "Menu":
            assert node["invoke"] == node["enabled"], ("invoke", name, label)
    check_geometry(items, count, name, False, previews)
    selected = set(PANELS[1:count])
    if role == "MenuItem":
        selected.add(focus)
    return items, selected


def panel_visible(frame, initial, tree, name):
    # A change in the focus ring or the status text is insufficient evidence
    # of an open menu. Look inside the actual UIA root panel.
    panel, = [n for n in tree["controls"] if n["role"] == "Menu" and n["name"] == "Layers"]
    x, y, w, h = map(round, panel["rect"])
    delta = frame[y:y+h, x:x+w].astype(np.int16) - initial[y:y+h, x:x+w]
    visible = (np.abs(delta).max(axis=2) >= 12).sum() > 250
    if name != "layers-first":
        assert visible, ("missing panel", name)
    return bool(visible)


def grade_windows(folder, theme, previews=False, tinted=False):
    assert not tinted or previews, "tints require previews"
    underlays = {} if tinted else None
    rows = json.loads((folder/"observations.json").read_text())["states"]
    states = json.loads((folder/"states.json").read_text())
    assert list(states) == list(WINDOWS)
    assert [r["state"] for r in rows] == ["initial", *WINDOWS]
    assert len({r["window"] for r in rows}) == 1
    for r in rows:
        assert r["title"] == "Glass menu" and r["windows"] == 1 and r["dpi"] == 96
        assert r["size"] == [640, 340] and r["translation_px"] == [0, 0]
    initial = read(folder/"initial.png")
    assert initial.shape == (340, 640, 3)
    assert (initial[78:102, 96:180].max() > 230) == (theme == "dark"), "trigger appearance"
    for r in rows[1:]:
        name = r["state"]
        assert states[name] == ("Heavy / 1" if name == "return" else "None / 0"), ("action", name)
        items, selected = check_automation(r["automation"], name, previews)
        frame = read(folder/f"{name}.png")
        assert frame.shape == initial.shape
        check_paint(frame, items, selected, name, 1, theme if previews else None, WINDOWS[name][2],
                    underlays=underlays)
        if name == "return":
            assert np.array_equal(frame[111:294], initial[111:294]), "panel remained after Return"
        else:
            visible = panel_visible(frame, initial, r["automation"], name)
            if name == "layers-first":
                first_visible = visible
    return first_visible


def check_first_frame(before, after):
    # An early frame may lag the accessible tree. In this paired regression
    # the only visible change must be the first sample after invoking Layers.
    assert np.array_equal(read(before/"layers-first.png"), read(before/"initial.png")), "baseline changed"
    assert np.array_equal(read(after/"layers-first.png"), read(after/"layers.png")), "late first panel"
    for name in ("initial", *WINDOWS):
        if name != "layers-first":
            assert np.array_equal(read(before/f"{name}.png"), read(after/f"{name}.png")), ("changed frame", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--windows", action="store_true", help="read a menu-tree-THEME UI Automation capture")
    parser.add_argument("--before-windows", type=Path, help="check against the closed first-frame regression")
    parser.add_argument("--previews", action="store_true", help="regrade the keyboard preview study")
    parser.add_argument("--tinted-ancestors", action="store_true",
                        help="regrade transparent previews with live parent tints (default for new captures)")
    parser.add_argument("--opaque", action="store_true", help="Linux solid menu panels on teal")
    parser.add_argument("--solid-trigger", action="store_true", help="verify the calibrated opaque trigger")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-recorded", action="store_true")
    group.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.solid_trigger and not args.opaque:
        parser.error("--solid-trigger requires --opaque")
    if args.opaque and (args.windows or args.before_windows):
        parser.error("--opaque requires a Linux capture")
    if args.tinted_ancestors and args.opaque:
        parser.error("--tinted-ancestors requires transparent panels")
    fresh = not (args.check_recorded or args.before_windows)
    tinted = args.tinted_ancestors or (fresh and not args.opaque)
    previews = args.previews or args.opaque or tinted
    if args.before_windows and previews:
        parser.error("--before-windows compares the original startup study")
    if args.before_windows and not args.windows:
        parser.error("--before-windows needs --windows")
    if args.windows:
        if args.output:
            parser.error("Windows captures are checked in place")
        first_visible = grade_windows(args.folder, args.theme, previews, tinted)
        if args.before_windows:
            assert not grade_windows(args.before_windows, args.theme), "expected the original closed first frame"
            assert first_visible, "first root still closed"
            check_first_frame(args.before_windows, args.folder)
        print(args.theme, "Windows", len(WINDOWS), "menu states passed, first root image visible", first_visible)
        raise SystemExit
    root = args.output or args.folder
    root.mkdir(exist_ok=True, parents=True)
    solid_trigger = args.solid_trigger or (args.opaque and not args.check_recorded)
    for desktop in DESKTOPS:
        path = root/f"{desktop}.json"
        row = json.loads(path.read_text()) if args.check_recorded else collect(args.folder, root, desktop, PREVIEW_IMAGES, args.opaque)
        early = grade(root, desktop, args.theme, row, previews, args.opaque, solid_trigger, tinted)
        if not args.check_recorded:
            path.write_text(json.dumps(row, ensure_ascii=False)+"\n")
        print(args.theme, desktop, len(row["steps"]), "menu states passed, earlier tree samples", early)
