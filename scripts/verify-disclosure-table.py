#!/usr/bin/env python3
"""Check selection, disclosure and sibling recovery through nested table edits."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/disclosure-table"


def plan():
    steps = [
        "start",
        "shore 116 181",
        "pine 116 205",
        "collapse 44 157",
        "reopen 44 157",
        "ancestor left",
        "closed left",
        "open right",
        "child down",
        "range shift-down",
        "hide 31 133",
        "show 31 133",
        "root 18 109",
        "return 18 109",
        "leaf 110 181",
        "removed delete",
        "last delete",
        "outer delete",
        "back delete",
        "near delete",
        "rest delete",
        "brother delete",
        "prior delete",
        "empty delete",
        "noop delete",
        "reset F4",
        "pick 112 181",
        "up left",
        "fold left",
        "parent left",
        "parentFold left",
        "subtree delete",
        "home home",
        "end end",
        "retreat up",
        "reset2 F4",
        "manual 112 181",
        "sort 110 76",
        "ordered delete",
        "reverse 110 76",
        "after delete",
        "restore F4",
        "begin 112 181",
        "extend shift-down",
        "multiple delete",
        "final F4",
    ]
    return [{"mode": "table", "width": 560, "height": 328, "table": True, "steps": steps}]


# Display order, selected IDs, expanded IDs and the visible keyboard cursor.
# Keep the expected transitions independent of the Rust projection.
ROWS = {
    1: ("Records", 0, "Folder", "32"),
    2: ("Coastal", 1, "Folder", "23"),
    3: ("Live", 2, "Folder", "18"),
    4: ("Shore", 3, "Ambient", "10"),
    5: ("Pine", 3, "Folk", "8"),
    6: ("Foam", 2, "Jazz", "5"),
    7: ("Tide", 1, "Electronic", "9"),
    8: ("Drift", 0, "Folk", "4"),
    9: ("Reed", 0, "Ambient", "11"),
}


def expected():
    base, fold, hide = "123456789", "1236789", "12789"
    order, selection, expanded = base, "", "123"
    sort = None
    for line in plan()[0]["steps"]:
        step = line.split()[0]
        if step in ("reset", "reset2", "restore", "final"):
            order, selection, expanded, sort = base, "", "123", None
        elif step in ("shore", "child", "leaf", "pick", "manual", "begin"):
            selection = "4"
        elif step in ("ancestor", "up"):
            selection = "3"
        elif step in ("range", "extend"):
            selection = "45"
        elif step in ("collapse", "closed", "fold"):
            order, expanded = fold, "12"
        elif step in ("reopen", "open", "show", "return"):
            order, expanded = base, "123"
        elif step == "sort":
            order, sort = "812635479", ["title", False]
        elif step == "reverse":
            order, sort = "91723568", ["title", True]
        else:
            order, selection, expanded = {
                "start": (base, "", "123"),
                "pine": (base, "5", "123"),
                "hide": (hide, "45", "13"),
                "root": ("189", "45", "23"),
                "removed": ("12356789", "5", "123"),
                "last": (fold, "3", "12"),
                "outer": ("126789", "6", "12"),
                "back": (hide, "2", "1"),
                "near": ("1789", "7", "1"),
                "rest": ("189", "1", ""),
                "brother": ("89", "8", ""),
                "prior": ("9", "9", ""),
                "empty": ("", "", ""),
                "noop": ("", "", ""),
                "parent": (fold, "2", "12"),
                "parentFold": (hide, "2", "1"),
                "subtree": ("1789", "7", "1"),
                "home": ("1789", "1", "1"),
                "end": ("1789", "9", "1"),
                "retreat": ("1789", "8", "1"),
                "ordered": ("81263579", "5", "123"),
                "after": ("9172368", "3", "12"),
                "multiple": (fold, "3", "12"),
            }[step]
        current = int(selection[-1]) if selection else None
        cursor = {"collapse": 3, "hide": 2, "root": 1}.get(step, current)
        yield (
            step,
            {
                "visible": list(map(int, order)),
                "selected": list(map(int, selection)),
                "expanded": list(map(int, expanded)),
                "current": current,
                "cursor": cursor,
                "sort": sort,
            },
        )


def references():
    base = ROOT / "evidence/interaction/apple-27/catalog/0.3/sequence"
    results = []
    for device in ("iPhone", "iPad"):
        run = json.loads((base / f"{device}.json").read_text())
        log = json.loads((base / f"{device}-states.json").read_text())
        for theme in ("light", "dark"):
            test = "testTableSelection"
            assert run["modes"][theme]["tests"][test] == "Passed"
            (ref,) = [
                item
                for item in log["attempts"][0]["compared"]
                if item["appearance"] == theme and item["state"] == test + " Expanded table.png"
            ]
            path = ROOT / "evidence/verification/atlas-adaptive/native" / f"{device}-{theme}-table.png"
            digest = sha256(path.read_bytes()).hexdigest()
            assert digest in ref["pngSHA256"]
            results.append(
                {
                    "device": run["device"],
                    "os": log["os"],
                    "input": run["input"],
                    "appearance": theme,
                    "image": digest,
                }
            )
    return results


def mac_peers(outline, state):
    assert outline["label"] == "Releases" and outline["role"] == "AXOutline"
    heading = "Title"
    if state["sort"]:
        heading += ", descending" if state["sort"][1] else ", ascending"
    assert outline["columns"] == [
        [heading, 0, False, 242],
        ["Genre", 1, False, 172],
        ["Tracks", 2, False, 109],
    ]
    rows, selected, visible = [], [], []
    for index, ident in enumerate(state["visible"]):
        title, depth, genre, tracks = ROWS[ident]
        chosen = ident in state["selected"]
        if chosen:
            selected.append(index)
        rows.append([title, index, chosen, ident == state["cursor"], ident in state["expanded"], depth])
        visible.append([index, 24, [title, genre, tracks]])
    assert outline["rows"] == rows and outline["selected"] == selected
    assert outline["visible"] == visible


def pixels(path, state, scale, dark):
    # Sample an empty swath of the title column across the entire viewport.
    # This also detects stale highlights below the last surviving row.
    with Image.open(path) as image:
        assert image.size == (560 * scale, 328 * scale)
        for i in range(9):
            y = 109 + 24 * i
            patch = image.crop(tuple(v * scale for v in (203, y - 6, 222, y + 6))).convert("RGB")
            selected = i < len(state["visible"]) and state["visible"][i] in state["selected"]
            if selected:
                rgb = (0, 89, 209) if dark else (0, 100, 225)
                assert all(
                    max(abs(lo - c), abs(hi - c)) <= 2 for (lo, hi), c in zip(patch.getextrema(), rgb)
                ), path
            else:
                assert all(max(color) - min(color) <= 2 for _, color in patch.getcolors(4096)), path


def check(folder, platform, theme):
    mac = platform == "mac"
    frames = json.loads((folder / "states.json").read_text(encoding="utf-8-sig"))
    assert len(frames) == len(plan()[0]["steps"])
    rows = highlights = 0
    for (name, state), frame in zip(expected(), frames):
        assert frame["step"] == name, (name, frame["step"])
        if mac:
            assert frame["appearance"].lower() == theme and frame["scale"] == 2
            actual = frame["state"].copy()
            outline = actual.pop("outline")
            mac_peers(outline, state)
        else:
            actual = frame["status"]
            guest_peers(frame["peers"], state, platform, name)
        assert actual == state, (name, actual, state)
        image = frame.get("image", name + ".png")
        assert Path(image).name == image and image.endswith(".png")
        pixels(folder / image, state, 2 if mac else 1, theme == "dark")
        rows += len(state["visible"])
        highlights += len(set(state["visible"]).intersection(state["selected"]))
    return {
        "frames": len(frames),
        "visibleRows": rows,
        "paintedSelections": highlights,
        "distinctFrames": len({f["image"] for f in frames if "image" in f}),
    }


def pack(source, platform):
    import runpy

    compact = runpy.run_path(str(ROOT / "scripts/verify-daybreak-guests.py"))["compact"]
    dest = ARCHIVE / platform
    compact(source, dest, ("light", "dark") if platform == "mac" else ("table",))
    if platform == "mac":
        (dest / "host.txt").write_bytes((source / "host.txt").read_bytes())


def guest_peers(peers, state, platform, step):
    windows = platform == "windows"
    grid, row, cell, button, header = (
        ("DataGrid", "TreeItem", "DataItem", "Button", "DataItem")
        if windows
        else ("tree table", "table row", "table cell", "button", "column header")
    )
    (root,) = [p for p in peers if p["role"] == grid]
    assert root["name"] == "Releases" and root["bounds"] == [0, 64, 560, 264]
    ids = state["visible"]
    rows = [p for p in peers if p["role"] == row]
    assert len(rows) == len(ids)
    # UIA keeps focus on the grid. AT-SPI reports the active descendant.
    cursor = None if windows else state["cursor"]
    assert root["focused"] == (step != "start" and cursor is None)
    heading = "Title"
    if state["sort"]:
        heading += ", descending" if state["sort"][1] else ", ascending"
    assert [
        (p["name"], p["bounds"]) for p in peers if p["role"] == header and p["bounds"][1] == 64
    ] == [(heading, [10, 64, 242, 27]), ("Genre", [252, 64, 172, 27]), ("Tracks", [424, 64, 109, 27])]
    buttons = []
    for index, (peer, ident) in enumerate(zip(rows, ids)):
        name, level, genre, count = ROWS[ident]
        y = 97 + index * 24
        assert peer["name"] == name and peer["bounds"] == [10, y, 523, 24]
        assert peer["selected"] == (ident in state["selected"])
        assert peer["focused"] == (ident == cursor), (step, name, peer)
        items = [p for p in peers if p["role"] == cell and p["bounds"][1] == y + 4]
        assert [p["name"] for p in items] == [name, genre, count]
        assert items[0]["bounds"] == [25 + level * 13, y + 4, 221 - level * 13, 16]
        if ident in state["expanded"] or (step, ident) in {
            ("collapse", 3),
            ("closed", 3),
            ("hide", 2),
            ("root", 1),
            ("fold", 3),
            ("parent", 3),
            ("parentFold", 2),
        }:
            verb = "Collapse" if ident in state["expanded"] else "Expand"
            buttons.append((f"{verb} {name}", [10 + level * 13, y, 15, 24]))
    assert [
        (p["name"], p["bounds"])
        for p in peers
        if p["role"] == button and p["name"].startswith(("Collapse ", "Expand "))
    ] == buttons


def grade():
    results = {"swiftui": references()}
    for platform in ("mac", "windows", "linux"):
        folder = ARCHIVE / platform
        if platform == "mac":
            host = (folder / "host.txt").read_text().splitlines()
            assert host[0].endswith("macOS")
            results[platform] = {"host": host}
            for theme in ("light", "dark"):
                results[platform][theme] = check(folder / theme, platform, theme)
        else:
            host = json.loads((folder / "host.json").read_text())
            if platform == "windows":
                assert host["os"] == "Windows 11" and host["build"] and host["dpi"] == 96
            else:
                assert host["os"].startswith("Ubuntu") and host["machine"] == "aarch64"
                assert host["backend"] == "x11" and host["input"] == "xdotool" and host["scale"] == 1
            results[platform] = {"host": host, "light": check(folder / "table", platform, "light")}
    print(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--mac", type=Path)
    parser.add_argument("--archive", choices=("mac", "windows", "linux"))
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.archive or args.source:
        if not args.archive or not args.source:
            parser.error("--archive and --source are required together")
        pack(args.source, args.archive)
    elif not args.plan and not args.mac:
        grade()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    if args.mac:
        import control_replay

        inputs = "\n".join(step.replace(" ", ":").replace(":F4", ":f4") for step in plan()[0]["steps"])
        control_replay.capture(args.mac, "disclosure", inputs, scene="table", outline=True)


if __name__ == "__main__":
    main()
