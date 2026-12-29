#!/usr/bin/env python3
"""Replay the Folio launcher with real, isolated files on the desktop hosts."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/folio/desktop"


def plan():
    # The separate Reader window is covered by the original multi-window run.
    steps = []
    for line in (ROOT / "ports/folio.steps").read_text().splitlines():
        step, _, _, action = line.split(":")
        if step in ("reader", "returned"):
            continue
        steps.append(f"{step} {action.replace(',', ' ')}".strip())
        if step == "start":
            steps += ["empty 396 340", "disabledEdit 170 86", "disabledMove 636 340"]
        if step == "archived":
            # Give a different document the same name in Shelf. Neither file
            # may change when we attempt to move it to the occupied location.
            steps += ["other 296 86", "otherExport 516 340", "otherSaved 296 340",
                      "otherRename 456 276", "otherTyped 2", "otherRenamed enter",
                      "otherMove 636 340", "occupied 296 340",
                      "archiveRow 70 182", "shelfRow 70 138"]
        if step == "import":
            steps += ["none 296 340"]
        if step == "edit":
            steps += ["disabledForget 456 312", "select 70 138", "unselect 70 138",
                      "leave escape", "editAgain 170 86"]
        if step == "paste":
            steps += ["press hold 396 340", "outside move 396 240", "cancelPaste release",
                      "settle wait 1000", "hold hold 396 340", "held release",
                      "stable wait 1500", "repeatPaste 396 340"]
        if step == "clipped":
            steps += ["collision 456 276", "same 2", "rejectedName enter"]
        if step == "restore":
            steps += ["axCopy invoke Copy", "axPaste invoke Paste",
                      "axEdit invoke Edit", "axDone invoke Done"]
    return [dict(mode="folio", width=696, height=430, folio=True, steps=steps)]


def inputs():
    commands = []
    position = None
    for step in plan()[0]["steps"]:
        args = step.split()
        if args[1:2] == ["invoke"]:
            args[1] = "ax"
        if args[1:2] in (["hold"], ["move"]):
            position = args[2:]
        if args[1:] == ["release"]:
            require(position is not None, "release without a press")
            args.extend(position)
            position = None
        if args[1:] == ["2"]:
            args.insert(1, "type")
        if args[1:2] != ["wait"]:
            # Picker completion and rename run on the background executor.
            delay = 500 if args[-1] in ("340", "escape", "enter") else 150
            args += ["wait", "600" if args[1:2] == ["hold"] else str(delay)]
        commands.append(":".join(args))
    return "\n".join(commands)


def capture(out):
    import fcntl
    import shutil
    import tempfile
    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        folder = "crates/glassloom/examples/"
        scene = folder + "folio/scene.rs"
        _, files = inspector["sources"]({
            folder + "folio_replay.rs": native / "FolioReplay.rs",
            folder + "control_replay.rs": native / "ControlReplay.rs",
            scene: ROOT / scene,
        })
        for name in ("EdgeAppearance.m", "ControlPeers.m"):
            files["crates/glassloom/src/button_access.m"] += b"\n" + (native / name).read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom",
                   "--example", "folio_replay", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "folio_replay"]
        # Keep a private executable so other captures can reuse the build cache.
        binary = shutil.copy2(binary, tmp)
        fcntl.flock(lock, fcntl.LOCK_UN)
        (out / "host.txt").write_bytes(subprocess.check_output(["sw_vers"]) +
                                      subprocess.check_output(["xcodebuild", "-version"]))
        for theme in ("light", "dark"):
            folder = out / theme
            folder.mkdir()
            env = dict(os.environ, GLASS_TRACE_FIXTURE="1", GLASS_FOLIO_DIR=str(folder.resolve() / "files"))
            data = subprocess.check_output([binary, theme, inputs(), "--folio-study"], env=env,
                                           cwd=folder, timeout=100)
            lines = data.decode().splitlines()
            frames = json.loads(lines[-1])
            states = []
            state = None
            for line in lines:
                if line.startswith("folio state "):
                    state = json.loads(line.removeprefix("folio state "))
                if line == "folio observed":
                    require(state is not None, "missing mounted state")
                    states.append(state)
            for frame, state in zip(frames, states, strict=True):
                frame["state"] = state
            (folder / "states.json").write_text(json.dumps(frames, ensure_ascii=False) + "\n")


def require(ok, *reason):
    if not ok:
        raise AssertionError(reason)


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def paste_reference(folder, scale):
    contacts = (folder / "contacts.txt").read_text()
    pairs = re.findall(r"Pastes (\d+), matches (\d+)", contacts)
    # The simulator checks counts twice after the hold and the repeated tap.
    states = dict(expected())
    counts = [states[step]["pastes"] for step in
              ("copy", "paste", "cancelPaste", "held", "stable", "repeatPaste", "repeatPaste")]
    require(pairs == [(str(n), str(n)) for n in counts], folder, "delivery sequence")
    frame, = re.findall(r"Supported paste AX enabled=true, frame=\(([^)]+)\)", contacts)
    x, y, w, h = [round(float(v) * scale) for v in frame.split(",")]
    require(w > 0 and h > 0, folder, "Paste bounds")
    crops = []
    for step in ("Text ready", "First delivery", "Released outside", "Held inside", "Repeated delivery"):
        with Image.open(folder / f"testAcceptedPaste {step}.png") as image:
            require(x >= 0 and x+w <= image.width and y >= 0 and y+h <= image.height, folder, step)
            crops.append(image.crop((x, y, x+w, y+h)).convert("RGB").tobytes())
    require(len(set(crops)) == 1, folder, "native Paste did not return to rest")


def references():
    catalog = ROOT / "evidence/interaction/apple-27/catalog/0.3"
    cases = {
        "testLocalCommands": {"RenameButton", "EditButton"},
        "testFileImporter": {"fileImporter"},
        "testFileTransfers": {"fileExporter", "fileMover"},
        "testDocumentPreparation": {"DocumentLaunchView"},
    }
    counts = {}
    for device in ("iPhone", "iPad"):
        runs = [
            (read(catalog / "sequence" / f"{device}.json"), cases),
            (read(catalog / "paste" / device / "interactions.json"),
             {"testUnsupportedPaste": {"PasteButton"}}),
            (read(catalog / "paste/accepted" / device / "interactions.json"),
             {"testAcceptedPaste": {"PasteButton"}}),
        ]
        for run, tests in runs:
            for test, controls in tests.items():
                case = run["plan"][test]
                require(controls <= case["targets"].keys(), device, test, "targets")
                for theme in ("light", "dark"):
                    mode = run["modes"][theme]
                    page = mode["pages"][case["page"]]
                    require("27.3" in page["os"] and mode["tests"][test] == "Passed",
                            device, theme, test)
                    if test == "testAcceptedPaste":
                        paste_reference(catalog / "paste/accepted" / device / theme, page["scale"])
                    counts[test] = counts.get(test, 0) + 1
    return counts


RIVER, RIDGE = "Inbox/River.txt", "Inbox/Ridge.md"
SHELF, ARCHIVE_FILE, CLIP = "Shelf/2.txt", "Archive/2.txt", "Shelf/Clipping.txt"
FILES = {
    RIVER: b"Follow the water north.",
    RIDGE: b"Watch for the stone marker.",
    "Inbox/Map.csv": b"x,y\n1,2",
    ARCHIVE_FILE: b"Route, timing and supplies",
    SHELF: b"Today's observations",
    CLIP: b"Watch for the stone marker.",
}
EDIT = "edit disabledForget select unselect editAgain mark forget axEdit".split()
PICKERS = {
    "Import": "import none mixed text invalid choose river ridge".split(),
    "Export": "export again repeat otherExport clip".split(),
    "Move": "move relocate otherMove".split(),
}
RENAME = "rename retry typed otherRename otherTyped collision same".split()
START = "Choose a template or import a file"
CONFLICT = "A file with that name already exists"
MESSAGES = {
    "plan other notes": "New draft from template",
    "export again repeat otherExport clip": "Save a new file without replacing any existing copy",
    "move relocate otherMove": "Choose a folder for this file",
    "import mixed choose": "Select one or more text files from Inbox",
    "cancel stay abort": "Cancelled",
    "saved": "Exported   ·   Plan.txt",
    "otherSaved": "Exported   ·   Notes.txt",
    "conflict occupied rejectedName": CONFLICT,
    "rename retry otherRename collision": "Type a name, then press Return or Escape.",
    "escape": "Rename cancelled",
    "renamed otherRenamed": "Renamed   ·   2.txt",
    "archived": "Moved   ·   2.txt",
    "archiveRow shelfRow recent restore": "Recent document selected",
    "rejected": "Check the file name and type",
    "imported": "Imported 2   ·   River.txt",
    "edit editAgain axEdit": "Select recent items to forget. Files stay on disk.",
    "leave done axDone": "Finished editing",
    "forget": "Removed from Recents only",
    "copy axCopy": "Copied to the private clipboard",
    "paste held repeatPaste axPaste": "Pasted into a new draft",
    "clipped": "Exported   ·   Clipping.txt",
}


def expected():
    # Model the published files and recent ordering separately. Forget must
    # leave the open preview intact and the underlying file on disk.
    changes = {
        "plan": "Plan.txt", "saved": "Shelf/Plan.txt", "renamed": SHELF,
        "archived": ARCHIVE_FILE, "other": "Notes.txt", "otherSaved": "Shelf/Notes.txt",
        "otherRenamed": SHELF, "archiveRow": ARCHIVE_FILE, "shelfRow": SHELF,
        "imported": RIVER, "recent": RIDGE, "paste": "Clipping.txt", "clipped": CLIP,
        "notes": "Notes.txt", "restore": CLIP, "axPaste": "Clipping.txt",
    }
    recents = {
        "saved": ["Shelf/Plan.txt"], "renamed": [SHELF], "archived": [ARCHIVE_FILE],
        "otherSaved": ["Shelf/Notes.txt", ARCHIVE_FILE], "otherRenamed": [SHELF, ARCHIVE_FILE],
        "imported": [RIVER, RIDGE, SHELF, ARCHIVE_FILE], "forget": [RIDGE, SHELF, ARCHIVE_FILE],
        "clipped": [CLIP, RIDGE, SHELF, ARCHIVE_FILE],
    }
    labels = {key: message for keys, message in MESSAGES.items() for key in keys.split()}
    selected = {"text": [0], "invalid": [0, 2], "river": [0], "ridge": [0, 1],
                "select": [0], "mark": [0]}
    pastes, clipboard, recent, message, current = 0, False, [], START, "Notes.txt"
    for command in plan()[0]["steps"]:
        step = command.split()[0]
        current = changes.get(step, current)
        recent = recents.get(step, recent)
        message = labels.get(step, message)
        mode = next((key for key, steps in PICKERS.items() if step in steps),
                    "Edit" if step in EDIT else "Home")
        clipboard |= step == "copy"
        pastes += step in ("paste", "held", "repeatPaste", "axPaste")
        yield step, dict(mode=mode, busy=False, renaming=step in RENAME, pastes=pastes,
                         clipboard=clipboard, name=Path(current).name,
                         path=current if "/" in current else None, recents=recent,
                         selected=selected.get(step, []), message=message)


def controls(state):
    mode, path = state["mode"], state["path"]
    editing = mode == "Edit"
    home = mode == "Home" and not state["renaming"]
    recents = state["recents"]
    buttons = {"Notes": home, "Plan": home, "Import": home}
    buttons["Done" if editing else "Edit"] = editing or (home and bool(recents))
    toggles = {}
    for i, doc in enumerate(recents):
        title = Path(doc).name
        if doc in (SHELF, ARCHIVE_FILE) and SHELF in recents and ARCHIVE_FILE in recents:
            title += " · " + Path(doc).parent.name
        if editing:
            toggles[title] = i in state["selected"]
        else:
            buttons[title] = home
    if mode in PICKERS:
        buttons.update({"Cancel": True, "Browse…": True})
        if mode == "Import":
            buttons["Import files"] = bool(state["selected"])
            for i, title in enumerate(("River.txt", "Ridge.md", "Map.csv")):
                toggles[title] = i in state["selected"]
        else:
            buttons["Archive" if mode == "Move" else "Save copy"] = True
    elif editing:
        buttons["Forget selected"] = bool(state["selected"])
    else:
        buttons.update(Read=home and path is not None, Copy=home, Export=home,
                       Paste=home and state["clipboard"], Move=home and (path or "").startswith("Shelf/"))
        if home and path and not path.startswith("Inbox/"):
            buttons["Rename"] = True
    return buttons, toggles


def guest_labels(state):
    labels = [f"{len(state['recents'])} recent", "Recent", state["message"]]
    if not state["recents"]:
        labels.append("No recent files")
    if state["mode"] == "Import":
        return labels
    labels.append(state["name"])
    if state["mode"] == "Home":
        # The final disk snapshot provides independent expected text even
        # when the same draft was renamed and moved between two previews.
        drafts = {"Plan.txt": ARCHIVE_FILE, "Notes.txt": SHELF, "Clipping.txt": CLIP}
        path = state["path"]
        labels.append(Path(path).parent.name if path else "Template")
        key = path if path in FILES else drafts[state["name"]]
        # Shelf/2.txt belongs to Plan until the first move frees the name.
        if path == SHELF and ARCHIVE_FILE not in state["recents"]:
            key = ARCHIVE_FILE
        labels.append(FILES[key].decode())
    elif state["mode"] == "Edit":
        labels.append(f"{len(state['selected'])} selected")
    elif state["mode"] == "Export":
        labels.append("Save to Shelf or choose another location")
    else:
        labels.append("Move to Archive or choose another folder")
    return labels


def check_peers(row, host, state):
    mac = host == "mac"
    step = row["step"]
    buttons, toggles = controls(state)
    if not mac:
        labels = [p["name"] for p in row["peers"] if p["role"] in ("label", "Text")]
        require(sorted(labels) == sorted(guest_labels(state)), step, "accessible labels", labels)
    nodes = [p for p in row["ax" if mac else "peers"] if p["role"] not in ("label", "Text")]
    fields = state["renaming"] and not mac
    expected = set(buttons) | set(toggles) | ({"File name"} if fields else set())
    roles = {
        "mac": ("AXButton", "AXCheckBox", None),
        "windows": ("Button", "Button", "Edit"),
        "ubuntu": ("button", "toggle button", "entry"),
    }
    button, toggle, entry = roles[host]
    peers = {p["label" if mac else "name"]: p for p in nodes}
    require(len(peers) == len(nodes) and peers.keys() == expected, step, "mounted peers",
            peers.keys() ^ expected)
    boxes = []
    for name, peer in peers.items():
        x, y, w, h = peer["frame" if mac else "bounds"]
        require(w > 0 and h > 0 and x >= 0 and x + w <= 696 and y >= 56 and y + h <= 376,
                step, "bounds", peer)
        for left, top, right, bottom, other in boxes:
            require(x >= right or y >= bottom or x + w <= left or y + h <= top,
                    step, "overlap", name, other)
        boxes.append((x, y, x + w, y + h, name))
        require(peer["enabled"] == buttons.get(name, True), step, "enabled", peer)
        if name in toggles:
            require(peer["role"] == toggle, step, "toggle role", peer)
            require(peer["value" if mac else "selected"] == toggles[name], step, "checked", peer)
        elif name == "File name":
            value = "2" if step in ("typed", "otherTyped", "same") else Path(state["name"]).stem
            require(peer["role"] == entry and peer["value"] == value, step, "editor", peer)
        else:
            require(peer["role"] == button, step, "button role", peer)
    focus = [name for name, peer in peers.items() if peer["focused"]]
    # The in-process AppKit probe only enumerates buttons, not the text client.
    target = ["Notes"]
    if state["renaming"]:
        target = [] if mac else ["File name"]
    elif state["mode"] in PICKERS:
        target = ["Cancel"]
    elif state["mode"] == "Edit":
        target = ["Done"]
    elif step in ("escape", "renamed", "otherRenamed", "rejectedName"):
        target = ["Rename"]
    elif host == "windows" and step in ("axCopy", "axPaste"):
        # UI Automation places keyboard focus on the invoked button.
        target = [step.removeprefix("ax")]
    require(focus == target and all(peers[name]["enabled"] for name in focus), step, "focus", focus)
    return len(peers)


def pixels(path, state, scale, samples):
    with Image.open(path) as image:
        require(image.size == (696 * scale, 430 * scale), path, "frame extent")
        frame = np.asarray(image.convert("RGB"))

    def crop(x, y, w, h):
        return frame[y*scale:(y+h)*scale, x*scale:(x+w)*scale].copy()

    if state["message"] in (START, "Cancelled", "Rename cancelled"):
        color = "526371"
    elif state["message"] in (CONFLICT, "Check the file name and type"):
        color = "994729"
    elif ((state["mode"] != "Home" and state["message"] != "Removed from Recents only")
          or state["renaming"] or state["message"] == "Finished editing"):
        color = "434f78"
    else:
        color = "256358"
    paper = "d0e7e3" if state["path"] else "e8dfca"
    for x, y, rgb in ((12, 395, color), (270, 135, paper), (12, 24, "214b57")):
        require(tuple(frame[y*scale, x*scale]) == tuple(bytes.fromhex(rgb)), path, "paint", rgb)
    require(crop(20, 382, 480, 42).max() > 205, path, "missing status")
    if state["mode"] == "Home":
        # Compare the actual preview of each copied document, even when two
        # distinct payloads have identical file names.
        samples["preview"] = crop(243, 192, 340, 31)
        samples["title"] = crop(243, 135, 340, 51)
        samples["paste"] = crop(356, 320, 80, 39)
        samples["rename"] = crop(366, 248, 180, 56)


def compare(samples):
    def diff(key, left, right):
        a, b = samples[left][key], samples[right][key]
        return float(np.abs(a.astype(float) - b).mean())

    for first, second in (("archived", "archiveRow"), ("otherRenamed", "shelfRow"),
                          ("recent", "restore"), ("clipped", "restore"), ("paste", "axPaste")):
        require(diff("preview", first, second) == 0, "preview", first, second)
    require(diff("title", "archiveRow", "shelfRow") == 0 and
            diff("preview", "archiveRow", "shelfRow") > 1, "ambiguous recent rows")
    for opened, typed in (("retry", "typed"), ("otherRename", "otherTyped"), ("collision", "same")):
        require(diff("rename", opened, typed) > 0.5, "unchanged editor", opened)
    presses = [diff("paste", "paste", step) for step in ("press", "hold")]
    rests = [diff("paste", "paste", step) for step in
             ("outside", "cancelPaste", "settle", "held", "stable", "repeatPaste")]
    require(min(presses) > 1, "missing press feedback", presses)
    require(max(rests) < 1, "stuck highlight", rests)
    return dict(minPressDeltaRGB=round(min(presses), 3), maxRestDeltaRGB=round(max(rests), 3))


def disk(folder):
    if (folder / "disk.json").exists():
        return read(folder / "disk.json")
    root = folder / "files"
    return {p.relative_to(root).as_posix(): p.read_bytes().hex()
            for p in sorted(root.rglob("*")) if p.is_file()}


def grade(folder, host):
    scale = 2 if host == "mac" else 1
    require(disk(folder) == {key: data.hex() for key, data in FILES.items()}, folder, "file bytes")
    rows = read(folder / "states.json")
    samples = {}
    peers = 0
    for (step, state), row in zip(expected(), rows, strict=True):
        require(row["step"] == step, step, "sequence", row["step"])
        actual = row["state" if host == "mac" else "status"]
        require(actual == state, step, "state", actual, state)
        if host == "mac":
            require(row["appearance"].lower() == folder.name and row["scale"] == scale,
                    step, "appearance")
        peers += check_peers(row, host, state)
        file = row.get("image", step + ".png")
        require(Path(file).name == file and file.endswith(".png"), step, "image")
        samples[step] = {}
        pixels(folder / file, state, scale, samples[step])
    return dict(states=len(rows), peers=peers, files=len(FILES), pastes=state["pastes"],
                pasteFeedback=compare(samples))


def pack(folder, target):
    """Keep every state and store identical RGB frames only once."""
    import hashlib
    target.mkdir(parents=True)
    rows = read(folder / "states.json")
    known = {}
    for row in rows:
        file = row["step"] + ".png"
        with Image.open(folder / file) as frame:
            rgb = frame.convert("RGB")
            digest = hashlib.sha256(rgb.tobytes()).digest()
            row["image"] = known.setdefault(digest, file)
            if row["image"] == file:
                rgb.save(target / file)
    lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows]
    (target / "states.json").write_text("[\n" + ",\n".join(lines) + "\n]\n")
    (target / "disk.json").write_text(json.dumps(disk(folder), indent=2) + "\n")


def archive(root, host, source):
    target = root / host
    if host == "mac":
        for theme in ("light", "dark"):
            grade(source / theme, host)
            pack(source / theme, target / theme)
        (target / "host.txt").write_bytes((source / "host.txt").read_bytes())
    else:
        grade(source / "folio", host)
        pack(source / "folio", target)
        (target / "host.json").write_text(json.dumps(read(source / "host.json"), indent=2) + "\n")


def verify(root):
    require("macOS" in (root / "mac/host.txt").read_text(), "Mac provenance")
    windows, ubuntu = (read(root / host / "host.json") for host in ("windows", "ubuntu"))
    require(windows["os"] == "Windows 11" and windows["dpi"] == 96 and windows["build"], "Windows host")
    require(ubuntu["os"].startswith("Ubuntu ") and ubuntu["machine"] == "aarch64"
            and ubuntu["backend"] == "x11" and ubuntu["scale"] == 1, "Ubuntu host")
    return {"references": references(), **{
        key: grade(root / key, key.split("/")[0])
        for key in ("mac/light", "mac/dark", "windows", "ubuntu")
    }}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=ARCHIVE)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", type=Path)
    action.add_argument("--mac", type=Path)
    action.add_argument("--archive", nargs=2, metavar=("HOST", "SOURCE"))
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        capture(args.mac)
    elif args.archive:
        host, source = args.archive
        if host not in ("mac", "windows", "ubuntu"):
            parser.error("Choose mac, windows or ubuntu")
        archive(args.captures, host, Path(source))
    else:
        print(json.dumps(verify(args.captures), indent=2))
