#!/usr/bin/env python3
"""Check the same presentation choices and focus restoration over three launches."""

import argparse
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/notebook-layout"


def plan():
    def customize(tag):
        return [f"{tag}Menu 300 28", f"{tag}Choice end", f"{tag} enter"]

    return [
        {
            "mode": "regular",
            "desk": True,
            "width": 800,
            "height": 530,
            "steps": [
                "start",
                "split ctrl-shift-i",
                "changed right",
                "back ctrl-shift-i",
                "noTools ctrl-shift-t",
                "disabled 300 28",
                "cancel escape",
                "tools ctrl-shift-t",
                *customize("edit"),
                "move click Move",
                "remove click Hide",
                "again click Show",
                "original click System",
                "hideSystem click Hide",
                "showSystem click Show",
                "moved click Move",
                "leading click Move",
                "omit click Remove_Pin_Note",
                "finish click Done",
                "pin ctrl-shift-p",
                "inspect click Inspector",
                "close click Done",
                "hidden ctrl-shift-t",
                "restore ctrl-shift-t",
            ],
        },
        {
            "mode": "compact",
            "desk": True,
            "width": 608,
            "height": 530,
            "steps": [
                "reopen",
                "compact ctrl-shift-i",
                "preview right",
                "escape escape",
                "reopenSheet ctrl-shift-i",
                "done click Done",
                "noTools ctrl-shift-t",
                "compactBare ctrl-shift-i",
                "retreat ctrl-shift-i",
                "show ctrl-shift-t",
                *customize("custom"),
                "reset click Reset",
                "finish click Done",
                "pin click Pin_Note",
                "details click Details",
                "escapeAgain escape",
            ],
        },
        {
            "mode": "restored",
            "desk": True,
            "width": 800,
            "height": 530,
            "steps": [
                "default",
                "second 314 347",
                "inspect ctrl-shift-i",
                "less left",
                "back escape",
                "unmount ctrl-shift-t",
                "restore ctrl-shift-t",
                "again ctrl-shift-i",
                "finish ctrl-shift-i",
            ],
        },
    ]


def capture(dest):
    import control_replay

    def observe(lines, frames):
        snapshots = []
        last = None
        for line in lines:
            if line.startswith("desk state "):
                last = json.loads(line.removeprefix("desk state "))
            if line == "desk observed":
                assert last is not None
                snapshots.append(last)
        for frame, state in zip(frames, snapshots, strict=True):
            frame["state"] = state

    keys = {
        "ctrl-shift-i": "ctrl-cmd-i",
        "ctrl-shift-t": "alt-cmd-t",
        "ctrl-shift-p": "shift-cmd-p",
    }
    for case in plan():
        lines = []
        for row in case["steps"]:
            name, *args = row.split()
            if args and args[0] == "click":
                args = ["ax", args[1].replace("_", " ")]
            lines.append(":".join([name, *(keys.get(arg, arg) for arg in args)]))

        def launch(folder, width=case["width"]):
            path = (dest / (folder.name + ".json")).resolve()
            return [str(width), "--desk-study", "--layout", str(path)], None

        control_replay.capture(
            dest / case["mode"],
            "desk",
            "\n".join(lines),
            scene="notebook",
            launch=launch,
            observe=observe,
        )


DEFAULT = {"pin": True, "leading": False, "detail": "label", "hidden": False}
SAVED = dict(DEFAULT, pin=False, leading=True, detail="system")
MODES = ("regular", "compact", "restored")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def archive(source, target, host):
    import shutil

    compact = runpy.run_path(str(ROOT / "scripts/verify-daybreak-guests.py"))["compact"]
    if host == "mac":
        for mode in MODES:
            compact(source / mode, target / mode, ("light", "dark"))
            shutil.copy(source / mode / "host.txt", target / mode)
        for theme in ("light", "dark"):
            shutil.copy(source / (theme + ".json"), target)
    else:
        compact(source, target, MODES)
        shutil.copy(source / "toolbar.json", target)


def references(root):
    frames = read(root / "swiftui.json")
    assert [r["step"] for r in frames] == [
        "start",
        "bare",
        "tools",
        "inspectBinding",
        "closeBinding",
    ]
    assert [r["toolbar"] for r in frames] == [True, False, True, True, True]
    assert [r["inspector"] for r in frames] == [False, False, False, True, False]
    for row in frames:
        assert row["active"] and row["os"] == frames[0]["os"] and "27." in row["os"]
        view = {i["title"]: i for i in row["menus"]["View"]}
        action = view["Hide Toolbar" if row["toolbar"] else "Show Toolbar"]
        assert (
            action["command"]
            and action["option"]
            and action["key"] == "t"
            and action["enabled"]
        )
        assert view["Customize Toolbar…"]["enabled"]
    inspector = next(i for i in frames[0]["menus"]["View"] if "Inspector" in i["title"])
    assert inspector["control"] and inspector["command"] and inspector["key"] == "i"
    assert not inspector["enabled"]
    refs = {"macOS": frames[0]["os"], "macInspectorInput": "binding"}
    for device in ("iPhone", "iPad"):
        path = ROOT / "evidence/interaction/apple-27/catalog/0.3/sequence"
        report = read(path / (device + ".json"))
        states = read(path / (device + "-states.json"))
        assert "27." in states["os"]
        refs[device] = states["os"]
        for theme in ("light", "dark"):
            mode = report["modes"][theme]
            for test in (
                "testCommandPanels",
                "testToolbarCommands",
                "testToolbarSearch",
            ):
                assert mode["tests"][test] == "Passed"
                assert mode["conditions"][test]["os"] == states["os"]
        for key in (
            "testCommandPanels Inspector via shortcut",
            "testCommandPanels Restored after dismissal",
        ):
            assert json.dumps(states).count(key + ".png") >= 2
    return refs


def expected(mode, step):
    regular, compact = mode == "regular", mode == "compact"
    settings = DEFAULT.copy()
    if regular:
        # Each set names all checkpoints with that property. These values
        # do not come from the implementation's trace or from another port.
        settings["leading"] = step in [
            "move",
            "remove",
            "again",
            "original",
            "hideSystem",
            "showSystem",
            "leading",
            "omit",
            "finish",
            "pin",
            "inspect",
            "close",
            "hidden",
            "restore",
        ]
        settings["hidden"] = step in ("remove", "hideSystem")
        if step in [
            "original",
            "hideSystem",
            "showSystem",
            "moved",
            "leading",
            "omit",
            "finish",
            "pin",
            "inspect",
            "close",
            "hidden",
            "restore",
        ]:
            settings["detail"] = "system"
        settings["pin"] = step not in [
            "omit",
            "finish",
            "pin",
            "inspect",
            "close",
            "hidden",
            "restore",
        ]
        editing = step in [
            "edit",
            "move",
            "remove",
            "again",
            "original",
            "hideSystem",
            "showSystem",
            "moved",
            "leading",
            "omit",
        ]
        toolbar = step not in ["noTools", "disabled", "cancel", "hidden"]
        inspector = step in ("split", "changed", "inspect")
        pinned = step in ["pin", "inspect", "close", "hidden", "restore"]
        strength = 50 if step in ("start", "split") else 55
    elif compact:
        if step not in ["reset", "finish", "pin", "details", "escapeAgain"]:
            settings = SAVED
        editing = step in ("custom", "reset")
        toolbar = step not in ("noTools", "compactBare", "retreat")
        inspector = step in [
            "compact",
            "preview",
            "reopenSheet",
            "compactBare",
            "details",
        ]
        pinned = step in ("pin", "details", "escapeAgain")
        strength = 50 if step in ("reopen", "compact") else 55
    else:
        editing = pinned = False
        toolbar = step != "unmount"
        inspector = step in ("inspect", "less", "again")
        strength = 50 if step in ("default", "second", "inspect") else 45
    focus = "title" if mode != "restored" or step == "default" else "location"
    if step.endswith(("Menu", "Choice")) or step == "disabled":
        focus = "other"
    if inspector:
        focus = "slider"
    return {
        "toolbar": toolbar,
        "editing": editing,
        "inspector": inspector,
        "pinned": pinned,
        "strength": strength,
        "layout": settings,
        "focus": focus,
        "sidebar": True,
    }


def check_row(row, case, mac):
    mode, width, step = case["mode"], case["width"], row["step"]
    want = expected(mode, step)
    assert row["state" if mac else "status"] == want, (mode, step, "model")
    peers = row["ax" if mac else "peers"]
    name, bounds = ("label", "frame") if mac else ("name", "bounds")

    def find(label, visible=True):
        matches = [p for p in peers if p[name] == label]
        assert len(matches) == int(visible), (mode, step, label, visible)
        return matches[0] if matches else None

    prefs = want["layout"]
    opened, editing = want["inspector"], want["editing"]
    full = opened and mode == "compact"
    if step == "disabled" or step.endswith(("Menu", "Choice")):
        item = find("Customize Toolbar…")
        assert item["enabled"] == want["toolbar"]
        if step.endswith("Choice"):
            assert item["focused"]
        # UI Automation switches to the popup tree for the menu lifetime.
        if not mac and peers[0]["role"] == "Menu":
            assert [p["name"] for p in peers] == [
                "View",
                "Hide Sidebar",
                "Toggle Inspector",
                "Toggle Toolbar",
                "Customize Toolbar…",
            ]
            return want
    for label in ("Details", "Inspector"):
        system = prefs["detail"] == "system"
        show = (
            (label == "Inspector") == system and want["toolbar"] and not prefs["hidden"]
        )
        item = find(label, show)
        if item:
            x, y, w, h = item[bounds]
            assert item["enabled"] and 63 <= y <= 73 and 24 <= h <= 32
            assert x <= 16 if prefs["leading"] else width - 12 <= x + w <= width
    for label in ("Pin Note", "Unpin"):
        visible = (
            want["toolbar"] and prefs["pin"] and (label == "Unpin") == want["pinned"]
        )
        # Menu actions have separate names and roles from the toolbar.
        find(label, visible)
    find("Field Notes", not full)
    find("Resize inspector", opened and not full)
    slider = find("Glass strength", opened)
    if slider:
        assert slider["focused"] and slider["enabled"]
        assert abs(slider["value"] * 100 - want["strength"]) < 0.1
        x, _, w, _ = slider[bounds]
        assert (x < 24 and w > width - 48) if full else (x > width - 190 and w < 180)
    if not mac and want["focus"] in ("title", "location"):
        assert find(want["focus"].title())["focused"]
    find("Done", editing or opened)
    if editing:
        items = [
            find(k)
            for k in (
                "Move",
                "Show" if prefs["hidden"] else "Hide",
                "Remove Pin Note" if prefs["pin"] else "Add Pin Note",
                "Done",
                "System",
                "Reset",
            )
        ]
        assert items[0]["enabled"] == (not prefs["hidden"])
        edge = 0
        for item in items:
            x, y, w, h = item[bounds]
            assert (
                edge <= x and w > 0 and x + w <= width and 108 <= y and y + h <= 150
            ), (mode, step, item)
            edge = x + w
    return want


def grade_case(folder, case, theme, mac):
    from PIL import Image

    rows = read(folder / "states.json")
    assert [r["step"] for r in rows] == [s.split()[0] for s in case["steps"]]
    checked = set()
    for row in rows:
        want = check_row(row, case, mac)
        scale = 2 if mac else 1
        if mac:
            assert row["scale"] == scale and row["appearance"].lower() == theme
        image = row["image"]
        assert image in checked or image == row["step"] + ".png"
        checked.add(image)
        with Image.open(folder / image) as frame:
            width = case["width"]
            assert frame.size == (scale * width, scale * case["height"])

            def sample(x, y, scale=scale):
                return frame.getpixel((scale * x, scale * y))[:3]

            pane, shelf = (36, 68, 84), (36, 90, 88)
            paper = (32, 35, 38) if theme == "dark" else (245, 246, 248)
            bar = (50, 67, 73) if theme == "dark" else (221, 233, 236)
            compact = want["inspector"] and case["mode"] == "compact"
            assert sample(5, 200) == (pane if compact else shelf), (
                folder,
                row["step"],
                "left pane",
            )
            assert sample(width - 8, 200) == (pane if want["inspector"] else paper), (
                folder,
                row["step"],
                "right pane",
            )
            assert sample(3, 60) == (
                bar if want["toolbar"] else pane if compact else shelf
            )
    assert checked == {p.name for p in folder.glob("*.png")}
    return {"states": len(rows), "distinctImages": len(checked)}


def grade(root):
    result = {"references": references(root)}
    for host in ("mac", "linux", "windows"):
        folder = root / host
        mac = host == "mac"
        if not mac:
            info = read(folder / "host.json")
            if host == "windows":
                assert info["os"] == "Windows 11" and info["dpi"] == 96
            else:
                assert info["os"].startswith("Ubuntu") and info["machine"] == "aarch64"
                assert info["backend"] == "x11" and info["scale"] == 1
        for theme in ("light", "dark") if mac else ("light",):
            assert (
                read(folder / (theme + ".json" if mac else "toolbar.json")) == DEFAULT
            )
            results = {}
            for case in plan():
                path = folder / case["mode"]
                if mac:
                    assert "27.3.1" in (path / "host.txt").read_text()
                    path = path / theme
                results[case["mode"]] = grade_case(path, case, theme, mac)
            result[host + "-" + theme] = results
    profiles = [json.loads(s) for s in (root / "web.jsonl").read_text().splitlines()]
    assert len(profiles) == 24
    assert {
        (p["browser"], p["width"], p["colorScheme"], p["live"]) for p in profiles
    } == {
        (browser, width, theme, live)
        for live in (False, True)
        for browser in ("chromium", "webkit", "firefox")
        if not live or browser == "chromium"
        for width in (390, 820, 1152)
        for theme in ("light", "dark")
    }
    for profile in profiles:
        assert profile["touch"] == (profile["width"] < 1000)
        assert profile["inspectorOnly"] == (profile["width"] == 390)
        assert not profile["touch"] or profile["minTarget"] >= 44
        assert all(
            profile[k]
            for k in (
                "locationRestored",
                "inspectorRetained",
                "reset",
                "storageFallback",
            )
        )
    result["browserProfiles"] = len(profiles)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--mac", type=Path)
    parser.add_argument("--archive", choices=("mac", "windows", "linux"))
    parser.add_argument("--from-dir", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Assertions are required")
    if args.archive:
        if not args.from_dir:
            parser.error("Pass --from-dir with --archive")
        archive(args.from_dir, ARCHIVE / args.archive, args.archive)
    if not (args.plan or args.mac or args.archive):
        print(json.dumps(grade(ARCHIVE), indent=2, sort_keys=True))
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    if args.mac:
        capture(args.mac)


if __name__ == "__main__":
    main()
