#!/usr/bin/env python3
"""Match standalone labeled commands on Mac, Windows and Ubuntu with SwiftUI."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/verification/control-group"
PAIRED = ROOT / "evidence/verification/group-box/swiftui"
MODES = ("inline", "inline-touch")
LABELS = ("Save", "Edit", "Send")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def plan():
    steps = [
        "wide F5", "save hold-item Save", "saved release", "edit hold-item Edit",
        "ignored release", "send hold-item Send", "sent release",
        "focus F3", "next Tab", "call space", "back shift-Tab", "access invoke Save",
        "compact F5", "narrow F5", "wrapped hold-item Send", "picked release",
        "restored F5", "enable F6", "start F3", "middle Tab", "edited space",
        "last Tab", "invoke invoke Edit", "outside 597 148",
    ]
    for direction in ("ltr", "rtl"):
        yield dict(mode="inline-" + direction, width=640, height=280, steps=steps,
                   toolbar=["inline", direction, "372,214,92,372"])


def sequence(mode, rtl):
    # Drive the same order as the guest plus rejection, cancellation, and
    # cross-command drag on the hidden Metal window.
    more = [] if mode == "inline-touch" else [
        "hold:hold:Save", f"cross:move:{267 if rtl else 153}:36", "drop:release",
        "retry:hold:Save", "away:move:577:100",
        f"back-inside:move:{369 if rtl else 51}:36", "release:release",
    ]
    return [
        "wide:width:372", "save:hold:Save", "saved:release",
        "edit:hold:Edit", "ignored:release", "send:hold:Send", "sent:release",
        *more,
        "focus:focus:Save", "next:next", "call:key:space", "back:previous",
        "block:press:Edit", "access:press:Save", "compact:width:214",
        "narrow:width:92", "wrapped:hold:Send", "picked:release",
        "restored:width:372", "enable:remove", "start:focus:Save",
        "middle:next", "edited:key:space", "last:next", "invoke:press:Edit",
        "outside:gap:597", "down:touch:Save", "stop:cancel",
        "again:touch:Save", "done:lift",
    ]


def capture(folder):
    replay = runpy.run_path(str(ROOT / "scripts/verify-desktop-toolbar.py"))
    replay["capture"](folder, MODES, sequence)
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "control-group"
        src = ROOT / "reference/interaction/ControlGroupReference.swift"
        subprocess.run(["swiftc", "-parse-as-library", src, "-o", binary], check=True)
        for direction, lang, reverse in (("ltr", "en", "NO"), ("rtl", "ar", "YES")):
            # Set direction only in the reference process. The segment order
            # comes from AppKit even when the SwiftUI environment is mirrored.
            subprocess.run(
                [binary, folder / (direction + ".json"), "-AppleLanguages", f"({lang})",
                 "-AppleTextDirection", reverse, "-NSForceRightToLeftWritingDirection", reverse],
                check=True,
            )


def native(folder, direction, theme):
    report = read(folder / (direction + ".json"))
    assert report["os"] and not any(
        report[key] for key in ("contrast", "reduceMotion", "reduceTransparency")
    )
    assert len(report["states"]) == 8
    states = {}
    for state in report["states"]:
        if state["dark"] != (theme == "dark"):
            continue
        step = state["step"]
        assert state["rtl"] == (direction == "rtl") and state["scale"] == 2
        assert state["width"] == (214 if step == "compact" else 372)
        peers = state["peers"]
        assert tuple(p["label"] for p in peers) == LABELS
        assert all(p["frame"][1] == 24 and p["frame"][3] == 24 for p in peers)
        actions = list(LABELS) if step == "enable" else ["Save", "Send"]
        assert state["calls"] == [p["label"] for p in peers if p["enabled"]] == actions
        states[step] = [p["frame"] for p in peers]
    assert list(states) == ["wide", "compact", "restored", "enable"]
    assert states["wide"] == states["restored"] == states["enable"]
    return states


def reference_colors(theme):
    # Reuse the original active SwiftUI window for held pointer states.
    # The current hidden reference supplies AX frames and command dispatch.
    report = read(PAIRED / (theme + ".json"))
    assert report["hits"][-2:] == ["Save", "Send"] and report["keyWindow"]
    assert report["scale"] == 2
    colors = {}
    for label, x in zip(LABELS, (50, 101, 153), strict=True):
        with Image.open(PAIRED / f"{theme}-hold-{x}.png") as image:
            colors[label] = image.getpixel((2 * x, 420))[0]
    assert colors["Save"] == colors["Send"] and colors["Edit"] != colors["Save"]
    return colors["Edit"], colors["Save"]


def reference_dividers(theme):
    # Keep this difference separate from the face measurement. The active
    # SwiftUI control removes the rule beside a pressed command.
    observed = {}
    for step, source in (("wide", "wide"), ("save", "hold-50"), ("send", "hold-153")):
        with Image.open(PAIRED / f"{theme}-{source}.png") as image:
            observed[step] = [image.getpixel((x, 424))[0] for x in (155, 250)]
    return observed


ACTIVATIONS = {
    "saved": "Save", "sent": "Send", "release": "Save", "call": "Send",
    "access": "Save", "picked": "Send", "edited": "Edit", "invoke": "Edit", "done": "Save",
}
HELD = {
    "save": "Save", "send": "Send", "hold": "Save", "retry": "Save",
    "back-inside": "Save", "wrapped": "Send", "down": "Save", "again": "Save",
}
CONTACT = {"down": "begin", "stop": "cancel-press", "again": "begin", "done": "tap"}
KEYS = {"focus": "Save", "next": "Send", "back": "Save", "start": "Save",
        "middle": "Edit", "last": "Send"}


def check_command(frame, bounds, reference, scale, focused, enabled):
    x, y, w, h = [round(value * scale) for value in bounds]
    button = frame[y:y+h, x:x+w]
    # Sample at a depth of four points with the same method as
    # the web comparison. Check ink and the focus ring independently.
    error = int(np.abs(button[4 * scale, w // 2] - reference).max())
    assert error <= 2, ("background", bounds, reference, error)
    ring = button[:2 * scale, 7 * scale:-7 * scale]
    blue = ring[:, :, 2] - ring[:, :, 0] > 45
    assert (blue.mean() > .9 if focused else not blue.any()), ("ring", bounds, focused)
    ink = button[h // 2 - 8*scale:h // 2 + 8*scale, 5*scale:-5*scale]
    delta = np.abs(ink[:, :, 0] - reference)
    ys, xs = np.where(delta > 30)
    assert len(xs) >= 20 * scale**2, ("label missing", bounds)
    assert (delta.max() > 100 if enabled else delta.max() < 75), ("ink", delta.max(), enabled)
    dx = abs(xs.min() + xs.max() + 1 - ink.shape[1]) / (2 * scale)
    dy = abs(ys.min() + ys.max() + 1 - ink.shape[0]) / (2 * scale)
    assert dx <= 2 and dy <= 2, ("label center", dx, dy)
    return error, float(max(dx, dy))


def check_row(bounds, native_frames, width, height, rtl, mac):
    edge = 24 + width if rtl else 24
    largest = 0
    for index, (x, y, w, h) in enumerate(bounds):
        assert h == height and 24 <= x <= 24 + width - w and w >= 44, bounds
        if width == 92:
            assert (x, y, w) == (24, 24 + index * h, 92), ("reflow", bounds)
        else:
            assert y == 24 and (x + w if rtl else x) == edge, ("row order", bounds)
            edge = x if rtl else x + w
            left, top, size, _ = native_frames[index]
            error = max(abs(x - left), abs(y - top), abs(w - size), abs(x + w - left - size))
            # Installed system fonts differ on 1x guests. Enforce both an
            # individual advance budget and a total position limit.
            assert abs(w - size) <= (2 if mac else 6), ("advance", w, size)
            assert error <= (2 if mac else 16), ("position", x, left)
            largest = max(error, largest)
    return largest


def verify(folder, names, references, colors, *, rtl, mode=None, windows=False):
    mac = mode is not None
    scale = 2 if mac else 1
    height = 44 if mode == "inline-touch" else 24
    if mac:
        data = read(folder / (mode + ".json"))
        host = data["settings"]
        assert host["scale"] == 2 and host["device"] and not host["contrast"] and not host["reduced"]
        assert folder.parent.name == host["appearance"].lower()
        rows = data["states"]
    else:
        rows = read(folder / "states.json")
    assert [r["step"] for r in rows] == names, folder
    role = "AXButton" if mac else "Button" if windows else "button"
    calls, previous, focused = [], {}, None
    dividers = {}
    width = 372
    active = False
    position = center = shade = 0
    for row in rows:
        name = row["step"]
        path = folder / (f"{mode}-{name}.png" if mac else name + ".png")
        status = row if mac else row["status"]
        width = {"compact": 214, "narrow": 92, "restored": 372}.get(name, width)
        active |= name == "enable"
        if name in ACTIVATIONS:
            calls.append(ACTIVATIONS[name])
        assert status["width"] == width and status["calls"] == calls, (path, status, calls)
        focused = KEYS.get(name, focused)
        if mac:
            assert row["accepted"] is {"access": True, "block": False, "invoke": True}.get(name), path
            assert row["focus"] == ("Save" if focused == "Save" else None), path
            assert row.get("contact", []) == ([CONTACT[name]] if name in CONTACT else []), path
        if name == "invoke" and windows:
            focused = "Edit"
        if name == "outside" and not mac:
            focused = None
        nodes = [p for p in row["peers"] if p["role"] == role]
        assert len(nodes) == len(row["peers"]), path
        assert tuple(p["label" if mac else "name"] for p in nodes) == LABELS, path
        if not mac:
            assert all(p["selected"] is False for p in nodes), path
        if windows:
            assert all(p["parent"] == "Group" for p in nodes), path
        boxes = [p["frame" if mac else "bounds"] for p in nodes]
        key = name if name in references else "compact" if width == 214 else "wide"
        with Image.open(path) as image:
            assert image.size == (640 * scale, 280 * scale), path
            frame = np.asarray(image.convert("RGB"), dtype=np.int16)
        if name in ("wide", "save", "send"):
            dividers[name] = [int(frame[(y + 6)*scale, (x if rtl else x+w-1)*scale, 0])
                              for x, y, w, _ in boxes[:2]]
            if name == "wide":
                assert len(set(dividers[name])) == 1 and abs(dividers[name][0] - colors[0]) > 35
        try:
            position = max(position, check_row(boxes, references[key], width, height, rtl, mac))
            for label, peer, bounds in zip(LABELS, nodes, boxes, strict=True):
                assert peer["enabled"] == (active or label != "Edit"), peer
                assert peer["focused"] == (focused == label), (peer, focused)
                state = int(HELD.get(name) == label)
                ring = peer["focused"] and name not in CONTACT
                delta, offset = check_command(frame, bounds, colors[state], scale, ring, peer["enabled"])
                shade, center = max(shade, delta), max(center, offset)
        except AssertionError as error:
            raise AssertionError(f"{path}: {error}") from error
        # Same pixels after release, disabled press, cancellation and reflow.
        matches = {"saved": "wide", "edit": "wide", "ignored": "wide", "sent": "wide",
                   "cross": "wide", "drop": "wide", "away": "wide", "back-inside": "save",
                   "picked": "narrow", "restored": "focus", "edited": "middle", "done": "stop"}
        if name in matches.values():
            previous[name] = frame
        if name in matches:
            assert np.array_equal(previous[matches[name]], frame), ("restoration", path)
    theme = folder.parent.name if mac else "light"
    return dict(frames=len(rows), calls=calls, maxEdgeOrSizeError=position,
                maxLabelOffset=center, maxShadeError=shade,
                dividerSamples=dict(actual=dividers, swiftUI=reference_dividers(theme)))


def grade_mac(folder):
    report = {}
    for theme in ("light", "dark"):
        colors = reference_colors(theme)
        for direction in ("ltr", "rtl"):
            refs = native(folder, direction, theme)
            rtl = direction == "rtl"
            for mode in MODES:
                names = [s.split(":")[0] for s in sequence(mode, rtl)]
                report[f"{theme}-{direction}-{mode}"] = verify(
                    folder / theme / direction, names, refs, colors, rtl=rtl, mode=mode)
    return report


def grade(folder):
    host = read(folder / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["dpi"] == 96 and host["build"]
        assert host["input"] == "SendKeys, UI Automation and pointer"
    else:
        assert host["backend"] == "x11" and host["machine"] == "aarch64" and host["scale"] == 1
        assert host["input"] == "xdotool" and host["display"] == "Xvfb"
    report = {"host": host}
    for case in plan():
        direction = case["toolbar"][1]
        refs = native(BASE / "mac", direction, "light")
        names = [s.split()[0] for s in case["steps"]]
        report[direction] = verify(folder / case["mode"], names, refs, reference_colors("light"),
                                   rtl=direction == "rtl", windows=windows)
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    for key in ("plan", "captures", "mac", "capture-mac"):
        action.add_argument("--" + key, type=Path)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(list(plan()), indent=2) + "\n")
    elif args.captures:
        print(json.dumps(grade(args.captures), indent=2))
    else:
        if args.capture_mac:
            capture(args.capture_mac.resolve())
        print(json.dumps(grade_mac(args.mac or args.capture_mac), indent=2))
