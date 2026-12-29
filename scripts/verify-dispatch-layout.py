#!/usr/bin/env python3
"""Grade Dispatch interactions, detent geometry and reader coverage on desktop hosts."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/dispatch-replay/desktop"


def plan():
    steps = [
        "start", "press hold 180 153", "pull move 250 153", "reveal release", "pin 74 153",
        "trailing right", "cancel escape", "leading left", "unpin enter",
        "drag hold 574 153", "armed move 90 153", "reverse move 558 153", "revert release",
        "vertical hold 432 134", "downward move 430 174", "reject release",
        "actions right", "later 540 153", "archive hold 600 153", "full move 98 153",
        "archived release", "show enter",
        "short hold 352 350", "down42 move 352 392", "rest release",
        "expand hold 352 350", "up55 move 352 68", "expanded release", "small home",
        "grab hold 352 350", "lift move 352 150", "snap release",
        "raise up", "limit up", "high hold 352 70", "lower move 352 224",
        "interrupt escape", "late release", "minimum home", "second hold 352 350",
        "stretch move 352 250", "maximum end", "ignored release", "shrink down",
        "next Tab", "closefocus Tab", "cycle Tab", "previous shift-Tab", "readfocus shift-Tab",
        "reader space", "backfocus Tab", "backcycle Tab", "masked 440 84", "back escape",
        "reopen invoke Read_full", "return invoke Back", "dismiss escape",
        "pointer 310 153", "backdrop 320 98", "mirror 440 84", "rtlpress hold 184 153",
        "rtlpull move 327 153", "rtlopen release", "rtllater 160 153",
        "frost 536 84", "frosted 310 153", "closed invoke Close", "reset 631 84",
    ]
    return [dict(mode="dispatch", width=704, height=512, dispatch=True, steps=steps)]


def inputs():
    commands = []
    position = None
    for step in plan()[0]["steps"]:
        args = step.replace("Tab", "tab").split()
        if args[1:2] == ["invoke"]:
            args[1] = "ax"
            args[2] = args[2].replace("_", " ")
        if args[1:2] in (["hold"], ["move"]):
            position = args[2:]
        if args[1:] == ["release"]:
            assert position
            args.extend(position)
            position = None
        if args[0] in ("expanded", "small", "snap", "raise", "minimum", "maximum", "shrink",
                       "reveal", "revert", "rtlopen", "actions", "leading", "trailing"):
            args.extend(("wait", "275"))
        commands.append(":".join(args))
    return "\n".join(commands)


def capture(out):
    import fcntl
    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        folder = "crates/glassloom/examples/"
        scene = folder + "dispatch/scene.rs"
        _, files = inspector["sources"]({
            folder + "dispatch_replay.rs": native / "DispatchReplay.rs",
            folder + "control_replay.rs": native / "ControlReplay.rs",
            scene: ROOT / scene,
        })
        for name in ("EdgeAppearance.m", "ControlPeers.m"):
            files["crates/glassloom/src/button_access.m"] += b"\n" + (native / name).read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom",
                   "--example", "dispatch_replay", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "dispatch_replay"]
        (out / "host.txt").write_bytes(subprocess.check_output(["sw_vers"]) +
                                      subprocess.check_output(["xcodebuild", "-version"]))
        for theme in ("light", "dark"):
            folder = out / theme
            folder.mkdir()
            data = subprocess.check_output([binary, theme, inputs()], cwd=folder, timeout=100)
            frames = json.loads(data.splitlines()[-1])
            (folder / "states.json").write_text("[\n" + ",\n".join(
                "  " + json.dumps(row, ensure_ascii=False) for row in frames) + "\n]\n")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, *context):
    if not condition:
        raise ValueError(context)


def references():
    parity = runpy.run_path(str(ROOT / "scripts/verify-sheet-parity.py"))
    grips = set()
    for device, model in (("iPhone", "iPhone-17"), ("iPad", "iPad-A16")):
        recording = read(parity["CATALOG"] / f"{device}.json")
        for theme in ("light", "dark"):
            native = parity["mobile"](device, theme)
            require(native["small"]["top"] - native["large"]["top"] > 100, device, theme)
            grips.add(tuple(native["large"]["grip"]))
            require(recording["modes"][theme]["tests"]["testRowActions"] == "Passed", device, theme)
            actions = ROOT / "evidence/verification/swipe-motion/appearance"
            leading, trailing = [read(actions / f"{model}-{theme}-native-{side}-bounds.json")
                                 for side in ("leading", "trailing")]
            require(leading["Pin"][0] < leading["viewport"][0] / 2 < trailing["Flag"][0]
                    < trailing["Later"][0], device, theme, "native action order")
    grip, = grips
    return grip


PREVIEW = {"up55": 456, "lift": 376, "lower": 302, "stretch": 276}
FOCUS = {"next": "Read full", "closefocus": "Close", "previous": "Close",
         "readfocus": "Read full", "backfocus": "Back", "backcycle": "Back", "masked": "Back",
         "back": "Read full", "return": "Read full"}
ACTIONS = {"reveal": {"Pin": 28}, "leading": {"Unpin": 28},
           "trailing": {"Archive": 588, "Later": 500}, "actions": {"Archive": 588, "Later": 500},
           "rtlopen": {"Archive": 28, "Later": 116}}
FIRST = "Ferries to the outer islands"
SECOND = "A field guide to tide pools"


def expected():
    detent, selected = 176, 0
    sheet = cover = pinned = later = archived = saved = rtl = frost = False
    for command in plan()[0]["steps"]:
        name = command.split()[0]
        if name in ("pin", "unpin"):
            pinned = name == "pin"
        if name == "later":
            later = True
        if name == "archived":
            archived = True
        if name in ("show", "pointer", "frosted"):
            sheet, selected, detent = True, 1, 176
        if name in ("dismiss", "backdrop", "closed"):
            sheet = False
        if name in ("reader", "reopen"):
            cover = True
        if name in ("back", "return"):
            cover = False
        detent = {"expanded": 456, "small": 176, "snap": 350, "raise": 456, "minimum": 176, "maximum": 456,
                  "shrink": 350}.get(name, detent)
        if name == "mirror":
            rtl = True
        if name == "rtllater":
            saved = True
        if name == "frost":
            frost = True
        if name == "reset":
            later = archived = saved = rtl = frost = False
        yield name, dict(selected=selected, sheet=sheet, detent=detent, cover=cover, rtl=rtl,
                         frost=frost, pinned=[pinned, False, False, False],
                         later=[later, saved, False, False], archived=[archived, False, False, False])


def check_peers(row, platform, state, top):
    name = row["step"]
    mac = platform == "mac"
    key = "label" if mac else "name"
    bounds = "frame" if mac else "bounds"
    nodes = row["ax" if mac else "peers"]
    focus = [n[key] for n in nodes if n.get("focused")]
    target = FOCUS.get(name)
    if not mac:
        if state["cover"]:
            target = target or "Trip reader"
        elif state["sheet"]:
            target = target or "Trip details"
        elif platform == "ubuntu":
            target = SECOND if state["archived"][0] else FIRST
    require(focus == ([target] if target else []), name, "focus", focus, target)
    dialog = "Trip reader" if state["cover"] else "Trip details"
    if not mac and state["sheet"]:
        modal, = [n for n in nodes if n[key] == dialog]
        role = "Pane" if platform == "windows" else "dialog"
        require(modal["role"] == role and modal[bounds] == [0, 0, 704, 512], name, "modal", modal)
    if platform == "windows" and state["sheet"]:
        expected = {dialog, "Back"} if state["cover"] else {dialog, "Read full", "Close"}
        require({n[key] for n in nodes} == expected and len(nodes) == len(expected), name,
                "modal children", [n[key] for n in nodes])
    active = ACTIONS.get(name, {})
    needed = {label: (x, 120, 88, 66) for label, x in active.items()}
    if state["sheet"] and not state["cover"]:
        needed.update({"Read full": (480, top + 35, 104, 30), "Close": (596, top + 35, 80, 30)})
    for label, box in needed.items():
        peer, = [n for n in nodes if n[key] == label]
        require(peer["enabled"] and max(abs(a - b) for a, b in zip(peer[bounds], box, strict=True)) <= 1,
                name, peer, box)
    for node in nodes:
        label = node[key]
        if label in ("Archive", "Later", "Pin", "Unpin"):
            require(label in active, name, "stale action", label)
        if label in ("Read full", "Close", "Trip details"):
            require(state["sheet"], name, "stale sheet", label)
        if label in ("Back", "Trip reader"):
            require(state["cover"], name, "stale reader", label)
    if state["cover"]:
        back, = [n for n in nodes if n[key] == "Back"]
        x, y, w, h = back[bounds]
        require(back["enabled"] and x <= 640 < x + w and y <= 34 < y + h, name, back)
    if platform == "windows" and state["sheet"]:
        return  # The background toggles are absent from the modal UIA tree.
    for label, field in (("Mirror", "rtl"), ("Frost", "frost")):
        peer, = [n for n in nodes if n[key] == label]
        require(peer["value" if mac else "selected"] == state[field], name, peer)


def color(pixels, tint):
    return np.max(np.abs(pixels - np.array(tint, dtype=np.int16)), axis=2) <= 5


def check_panel(frame, scale, name, top, grip):
    # The first numbered stop moves with the content even when focus
    # changes the grip from solid blue to a translucent gray.
    dotted = frame[:, 35 * scale:47 * scale]
    y, _ = np.where(color(dotted, [19, 86, 116]))
    require(len(y) > 120 * scale ** 2, name, "first stop missing")
    error = abs(int(y.min()) / scale - 83 - top)
    require(error <= 1, name, "height error", error)
    # Include the rounded antialiased tips. On a 1× surface the outermost
    # blue pixel mixes with about eight percent of the plate color.
    strip = frame[:, 300 * scale:404 * scale]
    y, x = np.where(np.max(np.abs(strip - np.array([24, 126, 250], dtype=np.int16)), axis=2) <= 24)
    if name in FOCUS:
        require(len(y) == 0, name, "grip still focused")
    else:
        require(len(y) > 150 * scale ** 2, name, "unfocused grip")
        size = [(int(np.ptp(dim)) + 1) / scale for dim in (x, y)]
        require(abs((int(y.min()) + int(y.max()) + 1) / (2 * scale) - top - 14) <= 0.5
                and abs((int(x.min()) + int(x.max()) + 1) / (2 * scale) - 52) <= 0.5
                and max(abs(a - b) for a, b in zip(grip, size)) <= 1, name, "grip", size, grip)
    return error


def check_cover(frame, scale, name, windows=False):
    # Windows rounds the outside of the entire client. Check both boundary
    # pixels 8 pt along each edge, beyond the compositor's clipped corners.
    for (x, y), rgb in zip(((0, 0), (-1, 0), (0, -1), (-1, -1)),
                           ((1, 108, 96), (83, 163, 166), (247, 244, 239), (247, 244, 239))):
        xx, yy = (8 if x == 0 else -9), (8 if y == 0 else -9)
        for a, b in ([(xx, y), (x, yy)] if windows else [(x, y)]):
            require(max(abs(frame[b, a].astype(int) - rgb)) <= 4, name, "corner", a, b, frame[b, a])
    sun = frame[80 * scale:164 * scale, 550 * scale:626 * scale]
    require(color(sun, [255, 221, 148]).sum() > 5200 * scale ** 2, name, "reader content")


def check_row(frame, scale, name):
    pin, later, archive = [23, 100, 88], [115, 78, 145], [177, 61, 64]
    tints = {"Pin": pin, "Unpin": pin, "Archive": archive, "Later": later}
    for label, start in ACTIONS.get(name, {}).items():
        sample = frame[130 * scale:176 * scale, start * scale:(start + 88) * scale]
        require(color(sample, tints[label]).sum() > 2450 * scale ** 2 and
                (sample.min(2) > 192).sum() > 18 * scale ** 2, name, label, "button or text")
    if name in ("pin", "later", "rtllater"):
        patch = frame[140 * scale:166 * scale, 582 * scale:658 * scale]
        require(color(patch, pin if name == "pin" else later).sum() > 950 * scale ** 2, name, "badge")
    motion = {"pull": (pin, 28, 98), "armed": (archive, 192, 676),
              "reverse": (archive, 660, 676), "full": (archive, 174, 676),
              "rtlpull": (archive, 28, 116)}
    if name in motion:
        tint, left, right = motion[name]
        band = frame[130 * scale:176 * scale]
        cols = np.flatnonzero(color(band, tint).sum(0) > 27 * scale)
        require(cols.size > (right - left) * scale * 0.75
                and abs(cols[0] / scale - left) <= 3 and abs((cols[-1] + 1) / scale - right) <= 3,
                name, "swipe edge", cols[:1], cols[-1:])
    if name in ("start", "revert", "reject", "archived", "dismiss", "reset"):
        tint = [1, 108, 96] if name in ("archived", "dismiss") else [21, 85, 123]
        face = frame[133 * scale:173 * scale, 46 * scale:86 * scale]
        require(color(face, tint).sum() > 800 * scale ** 2, name, "sender order")


def check_repaints(folder, rows, scale):
    files = {r["step"]: folder / r.get("image", r["step"] + ".png") for r in rows}

    def changed(a, b, rect):
        box = tuple(v * scale for v in rect)
        with Image.open(files[a]) as left, Image.open(files[b]) as right:
            x, y = (np.asarray(im.crop(box).convert("RGB"), dtype=np.int16) for im in (left, right))
        return int((np.abs(x - y).max(axis=2) > 12).sum()) / scale ** 2

    for a, b in (("start", "reset"), ("interrupt", "late"), ("maximum", "ignored"), ("back", "return")):
        require(changed(a, b, (28, 120, 676, 424)) <= 8, a, b, "stale paint after restoration")
    sheet = changed("pointer", "frosted", (32, 370, 670, 492))
    inbox = changed("rtllater", "frost", (34, 123, 670, 337))
    require(sheet > 1100 and inbox > 1500, "missing glass response", sheet, inbox)
    return {"rows": inbox, "sheet": sheet}


def grade(folder, platform, grip):
    rows = read(folder / "states.json")
    scale = 2 if platform == "mac" else 1
    errors, covers = [], 0
    for row, (name, state) in zip(rows, expected(), strict=True):
        require(row["step"] == name, name, "sequence")
        actual = row["state" if platform == "mac" else "status"]
        require(actual == state, name, actual, state)
        if platform == "mac":
            require(row["appearance"].lower() == folder.name and row["scale"] == scale
                    and not row["contrast"] and not row["reduced"], name, "appearance")
        top = 512 - PREVIEW.get(name, state["detent"])
        check_peers(row, platform, state, top)
        picture = row.get("image", name + ".png")
        require(Path(picture).name == picture, name, picture)
        with Image.open(folder / picture) as image:
            require(image.size == (704 * scale, 512 * scale), name, "dimensions")
            frame = np.asarray(image.convert("RGB"))
        if state["cover"]:
            check_cover(frame, scale, name, platform == "windows")
            covers += 1
        elif state["sheet"]:
            errors.append(check_panel(frame, scale, name, top, grip))
        else:
            check_row(frame, scale, name)
    return dict(states=len(rows), sheetFrames=len(errors), coverFrames=covers,
                maxHeightErrorPt=max(errors), swipeTrays=len(ACTIONS),
                frostChangedPt2=check_repaints(folder, rows, scale))


def check_change(folder):
    # These are captures of the same revision of Dispatch on this Mac,
    # before and after the grip change. Compare only the pinned recordings.
    changed = {}
    for theme in ("light", "dark"):
        after = folder / "mac" / theme
        steps = {row["step"]: row for row in read(after / "states.json")}
        for name, top in (("show", 336), ("raise", 56)):
            with Image.open(folder.parent / "before" / f"{theme}-{name}.png") as original:
                before = np.asarray(original.convert("RGB"))
            with Image.open(after / steps[name]["image"]) as revised:
                current = np.asarray(revised.convert("RGB"))
            check_panel(before, 2, name, top, (46, 5))
            y, x = np.where((before != current).any(axis=2))
            require(len(y) > 0 and min(x) >= 322 * 2 and max(x) < 382 * 2
                    and min(y) >= (top + 11) * 2 and max(y) < (top + 17) * 2,
                    theme, name, "changes outside the grip")
            changed[f"{theme}/{name}"] = len(y)
    return changed


def verify(root):
    grip = references()
    report = {"nativeExpandedGripPt": grip}
    for theme in ("light", "dark"):
        report[f"mac/{theme}"] = grade(root / "mac" / theme, "mac", grip)
    for platform in ("windows", "ubuntu"):
        folder = root / platform
        host = read(folder / "host.json")
        if platform == "windows":
            require(host["os"] == "Windows 11" and host["build"] and host["dpi"] == 96, host)
        else:
            require(host["os"].startswith("Ubuntu") and host["machine"] == "aarch64"
                    and host["backend"] == "x11" and host["scale"] == 1, host)
        report[platform] = grade(folder / "dispatch", platform, grip)
    if root.resolve() == ARCHIVE.resolve():
        report["changedMacPixels"] = check_change(root)
    return report


def archive(raw, output):
    """Keep each distinct RGB image once and preserve the state of every input."""
    report = verify(raw)
    compact = runpy.run_path(str(ROOT / "scripts/verify-daybreak-guests.py"))["compact"]
    compact(raw / "mac", output / "mac", ("light", "dark"))
    shutil.copyfile(raw / "mac/host.txt", output / "mac/host.txt")
    for host in ("windows", "ubuntu"):
        compact(raw / host, output / host, ("dispatch",))
    result = verify(output)
    require(all(result[key] == value for key, value in report.items()), "archived measurements changed")
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled to regrade the SwiftUI captures")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", type=Path)
    action.add_argument("--mac", type=Path)
    action.add_argument("--captures", type=Path, help="Raw or archived desktop recordings")
    parser.add_argument("--archive", type=Path, help="Save a lossless copy in a new directory")
    args = parser.parse_args()
    if args.archive and not args.captures:
        parser.error("--archive requires --captures")
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        capture(args.mac)
    elif args.archive:
        print(json.dumps(archive(args.captures, args.archive), indent=2))
    else:
        print(json.dumps(verify(args.captures or ARCHIVE), indent=2))
