#!/usr/bin/env python3
"""Compare guest sidebar paint, committed state and accessible tree with SwiftUI."""

import argparse
import json
import runpy
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = runpy.run_path(str(ROOT / "scripts/verify-windows-layouts.py"))
SIDE = LAYOUT["SIDEBAR"]
CONTRAST = runpy.run_path(str(ROOT / "scripts/verify-field-cards.py"))["contrast"]
ARCHIVE = ROOT / "evidence/verification/sidebar/guests"
NATIVE = ROOT / "evidence/performance/sidebar-keys/appearance/sidebar"
BRANCHES = (3, 6, 7)


def plan():
    def steps(study):
        path = ROOT / "reference/interaction" / f"{study}.steps"
        return [s.replace(":", " ") for s in path.read_text().splitlines()]

    return [
        {
            "mode": "sidebar",
            "sidebar": True,
            "width": 520,
            "height": 352,
            "steps": steps("sidebar")
            + [
                "zero b",
                "large b",
                "restore b",
                "ax-open invoke Expand_Design",
                "ax-select invoke Icons",
                "ax-hide invoke Collapse_Projects",
                "ax-show invoke Expand_Projects",
                "leaf right",
                "design-parent left",
                "contract left",
                "projects-parent left",
                "close left",
                "back up",
                "reveal hold 19 144",
                "release release",
                "exit invoke Collapse_Local",
                "add i",
                "first up",
                "inbox up",
                "shared up",
                "limit up",
                "reverse m",
                "remove d",
                "finish m",
            ],
        },
        {
            "mode": "sidebar-scroll",
            "sidebar": True,
            "width": 520,
            "height": 215,
            "steps": steps("sidebar-scroll"),
        },
    ]


def expected(mode, step):
    """Independent oracle for selection, including hidden and removed rows."""
    favorites = [1, 2]
    if mode == "sidebar-scroll":
        selected = LAYOUT["SHORT"][step]
        expanded = [step not in ("initial", "saved", "local"), False, False]
    elif step in SIDE["STEPS"]:
        selected = SIDE["SELECTIONS"][SIDE["STEPS"].index(step)]
        rows, branches = SIDE["layout"](step)
        favorites = rows[1 : rows.index(0, 1)]
        # Folding Projects hides Design without clearing its expanded state.
        expanded = [branches[3], branches[6], branches[7] or step == "folded"]
    else:
        selected = {
            "zero": 7,
            "large": 7,
            "restore": 7,
            "ax-open": 7,
            "ax-select": 8,
            "ax-hide": 8,
            "ax-show": 8,
            "leaf": 8,
            "design-parent": 7,
            "contract": 7,
            "projects-parent": 6,
            "close": 6,
            "back": 3,
            "reveal": 3,
            "release": 3,
            "exit": 3,
            "add": 3,
            "first": 2,
            "inbox": 1,
            "shared": 10,
            "limit": 10,
            "reverse": 10,
            "remove": 1,
            "finish": 1,
        }[step]
        design = step in ("ax-open", "ax-select", "ax-hide", "ax-show", "leaf", "design-parent")
        projects = (design and step != "ax-hide") or step in (
            "zero",
            "large",
            "restore",
            "contract",
            "projects-parent",
        )
        expanded = [step in ("reveal", "release"), projects, design]
        if step in ("add", "first", "inbox", "shared", "limit"):
            favorites = [10, 1, 2]
        elif step == "reverse":
            favorites = [2, 1, 10]
        elif step == "remove":
            favorites = [2, 1]
    inbox = {"zero": 0, "large": 999}.get(step, 12)
    return {"selection": selected, "expanded": expanded, "favorites": favorites, "inbox": inbox}


def projection(state):
    local, projects, design = state["expanded"]
    rows = [0, *state["favorites"], 0, 3]
    if local:
        rows += [4, 5]
    rows.append(6)
    if projects:
        rows += [7, 8, 9] if design else [7, 9]
    return rows, dict(zip(BRANCHES, state["expanded"]))


def badges(state):
    return {**SIDE["BADGES"], 1: state["inbox"]}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


@lru_cache(maxsize=1)
def references():
    """Read the paired SwiftUI pixels and bindings, independent of either guest."""
    full = NATIVE / "light/swiftui"
    short = SIDE["REFERENCE"] / "scroll-215/light/swiftui"
    for folder in (full, short):
        conditions = read(folder / "conditions.json")
        assert conditions["keyWindow"] and conditions["scale"] == 2
        assert conditions["appearance"] == "NSAppearanceNameAqua"
        assert not any(
            conditions[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast")
        )
    palette = SIDE["colors"](full, False, 2)
    native = SIDE["inspect"](full, 2, "light", native=True, palette=palette)
    positions = {}
    states = (short / "state.txt").read_text().splitlines()
    for i, ((step, selection), line) in enumerate(
        zip(LAYOUT["SHORT"].items(), states, strict=True)
    ):
        assert line == f"{step} {selection} {int(i >= 3)}"
        positions[step] = LAYOUT["scroll_frame"](short, step, selection, i >= 3, 2, 215)
    return native, positions


def check_tree(frame, state, windows, height, offset):
    """Selection remains bound when a parent hides its selected descendant."""
    rows, branches = projection(state)
    counts = badges(state)
    labels = LAYOUT["LABELS"]
    peers = frame["peers"]
    assert all(p["enabled"] for p in peers)
    roles = {
        "tree": [],
        "treeitem": [],
        "button": [],
        "heading": [],
    }
    for peer in peers:
        role = peer["role"].lower().replace(" ", "")
        if windows and role == "text":
            role = "heading"
        assert role in roles, peer
        roles[role].append(peer)
    assert [p["bounds"] for p in roles["tree"]] == [[0, 0, 248, height]]
    headings, items, buttons = [], [], []
    partially_visible = 0
    for index, row in enumerate(rows):
        top = index * 32 - offset
        y, bottom = max(0, top), min(height, top + 32)
        if bottom <= y:
            continue
        h = bottom - y
        partially_visible += row != 0 and h < 32
        # UI Automation returns the intersection with the viewport. AT-SPI
        # returns the complete layout extent for each intersecting row.
        if not windows:
            y, h = top, 32
        if not row:
            headings.append(("Library" if index else "Favorites", [0, y, 248, h]))
            continue
        label = labels[row]
        items.append((label, [10, y, 228, h]))
        if row in branches:
            command = "Collapse" if branches[row] else "Expand"
            buttons.append((f"{command} {label}", [23 if row == 7 else 11, y, 14, h]))
    for role, expected_peers in (("heading", headings), ("treeitem", items), ("button", buttons)):
        actual = [(p["name"], p["bounds"]) for p in roles[role]]
        assert actual == expected_peers, (role, expected_peers, actual)
    selected = labels[state["selection"]]
    shown = selected in [label for label, _ in items]
    assert [p["name"] for p in peers if p["selected"]] == ([selected] if shown else [])
    # The Windows tree retains keyboard focus. On Linux the active descendant
    # takes focus whenever the selected item is visible.
    focused = [p for p in peers if p["focused"]]
    if frame["step"] == "initial":
        assert not focused, focused
    elif windows or not shown:
        assert focused == roles["tree"], focused
    else:
        assert [p["name"] for p in focused] == [selected], focused
    badges_seen = expansions = 0
    for peer in roles["treeitem"]:
        row = labels.index(peer["name"])
        count = counts.get(row)
        description = str(count) if count else ""
        assert peer["description"] == description, (peer, description)
        badges_seen += bool(count)
        # The pinned adapters do not always expose the optional expansion
        # property. In both cases the button name and children must agree.
        if peer["expanded"] is not None:
            assert row in branches and peer["expanded"] is branches[row], peer
            expansions += 1
    return {
        "rows": len(items),
        "buttons": len(buttons),
        "badges": badges_seen,
        "expansionProperties": expansions,
        "hiddenSelections": int(not shown),
        "clippedRows": partially_visible,
    }


def badge_contrasts(pixels, state, scale=1):
    # Use the darkest or lightest painted core of each glyph run. Averaging
    # antialiased edges into this value would also average in the row fill.
    counts = badges(state)
    for index, row in enumerate(projection(state)[0]):
        if not counts.get(row):
            continue
        y = index * 32 + 16
        run = pixels[(y - 10) * scale : (y + 10) * scale, 195 * scale : 234 * scale]
        yield row, float(CONTRAST(run, pixels[y * scale, 170 * scale]).max())


def check_badges(pixels, state, minimum, scale=1):
    for row, contrast in badge_contrasts(pixels, state, scale):
        assert contrast >= 4.5, ("low badge contrast", row, contrast)
        kind = "unselected" if row != state["selection"] else "selected"
        minimum[kind] = min(contrast, minimum.get(kind, contrast))


def check_inbox_edit(folder, pixels, step, windows):
    # An update may change the count, never move another label or row.
    previous = SIDE["read"](folder / "previous.png", 1)
    changed = np.any(pixels != previous, axis=2)
    assert changed.any(), "badge did not change"
    changed[38:58, 195:234] = False
    assert not changed.any(), "paint changed outside badge"
    if step == "large":
        if windows:
            # At 1×, adjacent Segoe UI nines have touching antialias fringes.
            # In addition to their total width, count the separated cores.
            ink = abs(pixels[38:58, 195:234] - pixels[48, 170]).max(axis=2)
            columns = np.flatnonzero(ink.max(axis=0) >= 0.7 * ink.max())
            glyphs = np.split(columns, np.flatnonzero(np.diff(columns) > 1) + 1)
            assert len(glyphs) == 3 and all(3 <= len(g) <= 6 for g in glyphs), glyphs
        # Shared and Inbox occupy the same slot in these two independent
        # states. Reusing the old 103 glyphs would pass the digit-count test.
        inserted = SIDE["read"](folder / "inserted.png", 1)
        assert not np.array_equal(pixels[38:58, 195:234], inserted[38:58, 195:234]), (
            "badge still shows Shared's count"
        )


# Compare like states reached through different input paths, including
# the mouse press and release against the keyboard expansion.
SAME_PAINT = {
    "repeat": "expanded",
    "reopened": "parent",
    "restore": "previous",
    "ax-open": "parent",
    "ax-select": "icons",
    "ax-hide": "folded",
    "ax-show": "icons",
    "leaf": "icons",
    "design-parent": "parent",
    "contract": "collapsed",
    "back": "local",
    "reveal": "expanded",
    "release": "expanded",
    "exit": "local",
    "limit": "shared",
}


def grade(root):
    host = read(root / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["build"] and host["dpi"] == 96
    else:
        assert host["machine"] == "aarch64" and host["backend"] == "x11" and host["scale"] == 1

    native, positions = references()
    measured, summary, offsets, minimum = {}, {}, {}, {}
    for case in plan():
        folder = root / case["mode"]
        frames = read(folder / "states.json")
        assert [f["step"] for f in frames] == [line.split()[0] for line in case["steps"]]
        total = {"states": len(frames)}
        summary[case["mode"]] = total
        for frame in frames:
            step = frame["step"]
            path = folder / f"{step}.png"
            state = expected(case["mode"], step)
            try:
                assert state == frame["status"], (state, frame["status"])
                height = case["height"]
                if height == 215:
                    scroll = LAYOUT["scroll_frame"](
                        folder, step, state["selection"], state["expanded"][0], 1, height
                    )
                    assert scroll == positions[step], (scroll, positions[step])
                    offset = offsets[step] = scroll["offset"]
                else:
                    offset = 0
                    pixels = SIDE["read"](path, 1)
                    paint = SIDE["measure"](
                        pixels,
                        1,
                        step,
                        state["selection"],
                        "light",
                        projection=projection(state),
                        badges=badges(state),
                        count_badge_digits=windows and step != "large",
                    )
                    check_badges(pixels, state, minimum)
                    if step in ("zero", "large"):
                        check_inbox_edit(folder, pixels, step, windows)
                    if step in SAME_PAINT:
                        earlier = SIDE["read"](folder / (SAME_PAINT[step] + ".png"), 1)
                        assert np.array_equal(pixels, earlier), (
                            "different paint",
                            SAME_PAINT[step],
                        )
                    if step in SIDE["STEPS"]:
                        measured[step] = paint
                for key, value in check_tree(frame, state, windows, height, offset).items():
                    total[key] = total.get(key, 0) + value
            except AssertionError as error:
                raise AssertionError(f"{path}: {error}") from error
    return {
        "host": host,
        "accessibility": summary,
        "swiftui": SIDE["compare"](native, {"states": measured}),
        "scrollOffsets": offsets,
        "identicalSidebarImages": len(SAME_PAINT),
        "minimumBadgeCoreContrast": {k: round(v, 3) for k, v in minimum.items()},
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
