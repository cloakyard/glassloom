#!/usr/bin/env python3
"""Check shared Field Notes commands through AppKit and GPUI."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/commands/mac"
SWIFTUI = ROOT / "evidence/interaction/notebook/swiftui/frames.json"


def plan():
    return [
        "start:window:First", "disabled:native:Archive Copy", "blocked:key:shift-cmd-k",
        "notebook:click:414", "first:key:down", "reject:press:Archive Copy", "cancel:key:escape",
        "pin:native:Pin Note", "archive:native:Archive Copy", "file:click:72", "draft:key:down",
        "insert:key:enter", "replace:native:Save Snapshot", "again:key:shift-cmd-p",
        "shelf:shelf", "view:click:300", "selected:key:down", "hide:key:enter",
        "second:window:Second", "blocked-second:native:Archive Copy",
        "pin-second:native:Pin Note", "send-second:key:shift-cmd-k",
        "back:window:First", "return-menu:click:300", "show-item:key:down", "dismiss:key:escape",
        "show:key:ctrl-cmd-s", "reopen:click:414",
        "last:key:end", "activate:press:Archive Copy", "unpin:native:Unpin Note",
        "disabled-again:native:Archive Copy", "alternate:window:Second",
        "row:shelf", "hide-second:native:Hide Sidebar", "show-second:native:Show Sidebar",
        "snapshot:key:cmd-p", "first-again:window:First",
    ]


def capture(out):
    import fcntl
    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/command_replay.rs"
        scene = "crates/glassloom/examples/notebook/scene.rs"
        _, files = inspector["sources"]({example: native / "CommandReplay.rs", scene: ROOT / scene})
        for file in ("EdgeAppearance.m", "CommandPeers.m"):
            files["crates/glassloom/src/button_access.m"] += b"\n" + (native / file).read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example", "command_replay",
                   "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        (binary,) = [m["executable"] for m in map(json.loads, messages)
                     if m.get("executable") and m["target"]["name"] == "command_replay"]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"]) + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in ("light", "dark"):
            folder = out / theme
            folder.mkdir()
            data = subprocess.check_output([binary, theme, "\n".join(plan())], cwd=folder, timeout=60)
            # Save equal PNGs once per appearance. Keep the full input
            # sequence and recheck the pixels for every state.
            frames = json.loads(data)
            files = {}
            for frame in frames:
                path = folder / (frame["step"] + ".png")
                previous = files.setdefault(path.read_bytes(), path)
                if previous != path:
                    path.unlink()
                frame["image"] = previous.name
            save_frames(folder, frames)


def save_frames(folder, frames):
    # One line per step keeps successive captures easy to diff.
    lines = [json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in frames]
    (folder / "states.json").write_text("[\n" + ",\n".join(lines) + "\n]\n")


POPUPS = {step: group for group, steps in {
    "File": "file draft",
    "Notebook": "notebook first reject reopen last",
    "View": "view selected return-menu show-item",
}.items() for step in steps.split()}
FOCUS = {"draft": "Mark Draft", "first": "Pin Note", "reject": "Pin Note", "last": "Archive Copy",
         "selected": "Hide Sidebar", "show-item": "Show Sidebar"}


def swiftui():
    frames = {r["step"]: r["menus"] for r in json.loads(SWIFTUI.read_text())}
    start = frames["start"]
    file = [r["title"] for r in start["File"]]
    assert file[:2] == ["New Field Notes Window", "Mark Draft"]
    assert file[-1] == "Save Snapshot" and "Print…" not in file
    flags = ("shift", "control", "option", "command")
    shortcuts = {
        r["title"]: (r["key"], sum(1 << i for i, name in enumerate(flags, 17) if r[name]))
        for rows in start.values() for r in rows if r["key"]
    }
    return frames, shortcuts


def check_menus(step, menus, state, reference, tags):
    frames, shortcuts = reference
    notes = frames["pinned" if state["pinned"] else "start"]["Notebook"]
    # SwiftUI's File menu contributes document actions outside the sample's
    # groups. Compare the inserted and replaced items around that boundary.
    sidebar = "Hide Sidebar" if state["sidebar"] else "Show Sidebar"
    expected = {
        "Notebook": [r["title"] for r in notes],
        "File": ["Mark Draft", "", "Save Snapshot"],
        "View": [sidebar, "", "Toggle Inspector", "", "Toggle Toolbar", "Customize Toolbar…"],
        "Edit": ["Undo", "Redo", "", "Cut", "Copy", "Paste", "", "Select All"],
    }
    view = frames["start" if state["sidebar"] else "hide"]["View"]
    assert any(r["title"] == sidebar and r["enabled"] for r in view)
    assert [r["enabled"] for r in menus["Notebook"]] == [r["enabled"] for r in notes]
    aliases = {"Unpin Note": "Pin Note", "Toggle Inspector": "Show Inspector",
               "Toggle Toolbar": "Hide Toolbar", "Show Sidebar": "Hide Sidebar"}
    for name, labels in expected.items():
        rows = menus[name]
        if name == "Edit":  # ignore the system input services appended by AppKit
            rows = rows[:len(labels)]
        assert [r["title"] for r in rows] == labels, (step, name, rows)
        for item in rows:
            label = item["title"]
            assert item["separator"] == (not label), (step, item)
            if not label:
                continue
            key = aliases.get(label, label)
            assert tags.setdefault(key, item["tag"]) == item["tag"], (step, item)
            if name in ("File", "View"):
                assert item["enabled"], (step, item)
            if key not in ("Mark Draft", "Customize Toolbar…"):
                assert (item["key"], item["flags"]) == shortcuts[key], (step, item)
    assert len(set(tags.values())) == 14


def check_pixels(path, frame):
    import numpy as np
    from PIL import Image

    rows, step, state = frame["rows"], frame["step"], frame["state"]
    image = np.asarray(Image.open(path).convert("RGB"), dtype=np.int16)
    assert image.shape == (920, 1600, 3)
    background = (32, 35, 38) if frame["settings"]["appearance"] == "Dark" else (245, 246, 248)
    assert tuple(image[320, 32]) == ((36, 90, 88) if state["sidebar"] else background), step
    assert tuple(image[332, 1190]) == ((159, 72, 43) if state["pinned"] else (51, 108, 139)), step
    menu = frame["native"]["menus"].get(POPUPS.get(step), [])
    assert [(r["label"], r["enabled"]) for r in rows] == [
        (r["title"], r["enabled"]) for r in menu if not r["separator"]
    ], (step, rows)
    assert [r["label"] for r in rows if r["focused"]] == ([FOCUS[step]] if step in FOCUS else [])
    bottom = 0
    for row in rows:
        x, y, w, h = [round(v * 2) for v in row["frame"]]
        assert 0 <= x < x + w <= 1600 and bottom <= y < y + h <= 920 and h == 48, (step, row)
        bottom = y + h
        strip = image[y:bottom, x:x+w]
        highlight = ((strip[:, :, 2] - strip[:, :, 0]) > 96).mean()
        assert (highlight > .70 if row["focused"] else highlight < .10), (step, row, highlight)


def verify(folder, reference):
    frames = json.loads((folder / "states.json").read_text())
    assert [f["step"] for f in frames] == [line.split(":")[0] for line in plan()]
    settings = frames[0]["settings"]
    assert settings["device"] and settings["scale"] == 2 and not settings["reduced"]
    assert settings["appearance"] == folder.name.title()
    note = ["North", "Lake"]
    windows = {name: dict(text=note, pinned=False, sidebar=True, snapshot=None, archive=[], focus="title")
               for name in ("First", "Second")}
    tags = {}
    for line, frame in zip(plan(), frames):
        step, action, *args = line.split(":")
        if action == "window":
            active = args[0]
        other = "Second" if active == "First" else "First"
        state = windows[active]
        if step in ("pin", "again", "pin-second", "unpin", "insert"):
            state["pinned"] = step not in ("unpin", "insert")
        if step in ("hide", "hide-second", "show", "show-second"):
            state["sidebar"] = step.startswith("show")
        if step in ("replace", "snapshot"):
            state["snapshot"] = note
        if step in ("archive", "send-second", "activate"):
            state["archive"].append(note)
        state["focus"] = None if step in POPUPS else ("sidebar" if action == "shelf" else "title")
        assert frame["state"] == state and frame["other"] == windows[other], (step, frame["state"])
        accepted = step not in ("disabled", "reject", "blocked-second", "disabled-again")
        assert frame["accepted"] is (accepted if action in ("native", "press") else None), step
        native = frame["native"]
        assert native["target"] == active and not native["visible"] and frame["settings"] == settings
        check_menus(step, native["menus"], state, reference, tags)
        assert frame["image"] in {f["step"] + ".png" for f in frames}
        check_pixels(folder / frame["image"], frame)
    return dict(settings=settings, steps=len(frames), windows=len(windows), shortcuts=12,
                stableTags=len(tags), popupStates=len(POPUPS), selectedRows=len(FOCUS),
                accessibilityRows=sum(len(f["rows"]) for f in frames),
                archives={name: len(s["archive"]) for name, s in windows.items()})


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", type=Path, help="record and check in a new directory on macOS")
    mode.add_argument("--captures", type=Path, help="check existing evidence", default=ARCHIVE)
    args = parser.parse_args()
    root = args.capture or args.captures
    if args.capture:
        capture(root)
    reference = swiftui()
    print(json.dumps({name: verify(root / name, reference) for name in ("light", "dark")}, indent=2))
