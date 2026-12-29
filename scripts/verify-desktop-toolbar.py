#!/usr/bin/env python3
"""Compare adaptive toolbar spacing, menu actions and live AppKit peers."""

import argparse
import json
import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/toolbar-overflow/mac"
SWIFTUI = runpy.run_path(str(ROOT / "scripts/verify-adaptive-toolbar.py"))
MODES = ["native", "fixed", "flex", "touch", "custom"]


def sequence(mode, rtl):
    if mode == "native":
        return [f"width-{i}:width:{w}" for i, w in enumerate(SWIFTUI["WIDTHS"])]
    if mode == "fixed":
        return [
            "wide:width:510.5",
            "focus:focus:Pin",
            "next:next",
            "back:previous",
            "pressed:hold:Pin",
            "picked:release",
            "disabled:click:Copy",
            "block:press:Copy",
            "access:press:Share",
            f"gap:gap:{139.25 if rtl else 371.25}",
            "narrow:width:284",
            "restored:width:510.5",
        ]
    if mode == "flex":
        return [
            "wide:width:535.5",
            "focus:focus:Pin",
            "smaller:width:416",
            "narrow:width:244",
            "compact:width:140",
            "widen:width:255",
            "restored:width:535.5",
            "call:key:space",
        ]
    if mode == "touch":
        return [
            "wide:width:460",
            "down:touch:More",
            "stop:cancel",
            "next:touch:More",
            "launch:lift",
            "early:delay:70",
            "middle:delay:95",
            "late:delay:70",
            "settled:delay:210",
            "select:touch:Duplicate trip",
            "picked:lift",
            "start:touch:More",
            "change:width:180",
            "end:lift",
            "retry:touch:More",
            "released:lift",
            "open:wait",
            "option:touch:Duplicate trip",
            "finish:lift",
        ]
    return [
        "wide:width:460",
        "selected:focus:Save",
        "fit:width:232",
        "lost:width:231.5",
        "threshold:width:243.5",
        "restore:width:244",
        "menu:focus:More",
        "begin:key:down",
        "duplicate:key:enter",
        "again:key:up",
        "submenu:key:" + ("left" if rtl else "right"),
        "shown-submenu:wait",
        "skip:key:down",
        "choose:key:enter",
        "compact:width:180",
        "save:key:down",
        "wide-again:width:460",
        "inline:key:space",
        "access:press:More",
        "access-row:press:Duplicate trip",
        "mouse:click:More",
        "choose-row:click:Duplicate trip",
        "to-menu:focus:More",
        "enter-row:key:down",
        "hold:hold:Duplicate trip",
        "conflict:width:180",
        "late:release",
        "again-wide:width:460",
        "trigger:focus:More",
        "last:key:down",
        "remove:remove",
        "call:key:space",
    ]


def capture(out, modes=MODES, steps_for=sequence):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/toolbar_replay.rs"
        shared = "crates/glassloom/examples/adaptive_toolbar/overflow.rs"
        _, files = inspector["sources"]({example: native / "ToolbarReplay.rs", shared: ROOT / shared})
        for name in ["EdgeAppearance.m", "ToolbarPeers.m"]:
            files["crates/glassloom/src/button_access.m"] += b"\n" + (native / name).read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = [
            "cargo",
            "build",
            "--locked",
            "--quiet",
            "-p",
            "glassloom",
            "--example",
            "toolbar_replay",
            "--message-format=json-render-diagnostics",
        ]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "toolbar_replay"
        ]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"]) + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in ("light", "dark"):
            for direction in ("ltr", "rtl"):
                folder = out / theme / direction
                folder.mkdir(parents=True)
                for mode in modes:
                    steps = "\n".join(steps_for(mode, direction == "rtl"))
                    data = subprocess.check_output(
                        [binary, theme, mode, direction, steps], cwd=folder, timeout=90
                    )
                    (folder / f"{mode}.json").write_bytes(data)


def frames(folder, mode, rtl, dark):
    report = json.loads((folder / f"{mode}.json").read_text())
    host = report["settings"]
    assert host["device"] and host["scale"] == 2 and not host["contrast"] and not host["reduced"]
    assert host["appearance"] == ("Dark" if dark else "Light")
    width = None
    for line, state in zip(sequence(mode, rtl), report["states"], strict=True):
        name, action, *args = line.split(":")
        if action == "width":
            width = float(args[0])
        assert state["step"] == name and state["width"] == width, line
        assert state["accepted"] is ((args[0] != "Copy") if action == "press" else None)
        path = folder / f"{mode}-{name}.png"
        with Image.open(path) as image:
            assert image.size == (1280, 560)
            gray = np.asarray(image.convert("L"), dtype=np.int16)
            rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
        buttons, rows, menus, focus = {}, [], [], []
        for node in state["peers"]:
            label, role = node["label"], node["role"]
            x, y, w, h = node["frame"]
            assert w > 0 and h > 0 and 0 <= x <= 640 - w and 0 <= y <= 280 - h, (path, node)
            assert node["enabled"] == (label != "Copy"), (path, node)
            if node["focused"]:
                focus.append(label)
            if role == "AXMenuItem":
                rows.append(label)
                if name in {"begin", "skip", "open", "settled"}:
                    # In a stationary panel, the blue selection should fill the
                    # focused row, leaving disabled and sibling rows clear.
                    left, top, width_px, height_px = (round(v * 2) for v in node["frame"])
                    row = rgb[top : top + height_px, left : left + width_px]
                    blue = (row[:, :, 2] - row[:, :, 0] > 100).mean()
                    assert blue > 0.7 if node["focused"] else blue < 0.1, (path, label, blue)
                assert h == (44 if mode == "touch" else 24), (path, node)
            elif role == "AXMenu":
                menus.append(label)
            else:
                assert role == ("AXMenuButton" if label == "More" else "AXButton")
                assert label not in buttons and [y, w, h] == [236 if mode == "flex" else 8, 36, 36]
                center = x + 18
                assert 18 <= center <= width - 18
                # Locate the marker or chevrons independently within each hit target.
                cy = 2 * (y + 18)
                left = round(2 * center - 22)
                ink = gray[cy - 22 : cy + 22, left : left + 44]
                if mode == "touch" and name in {"launch", "released"} and label == "More":
                    # The emerging panel starts directly over its source icon.
                    # Verify the overlay's contrast rather than a hidden glyph.
                    assert np.ptp(ink) >= 30, (path, node)
                    buttons[label] = width - center if rtl else center
                    continue
                mask = ink > 160 if dark else ink < 110
                cols = np.flatnonzero(mask.any(axis=0))
                assert len(cols) >= 10, (path, node)
                painted = (left + (cols[0] + cols[-1] + 1) / 2) / 2
                assert abs(painted - center) <= 1, (path, node, painted)
                buttons[label] = width - center if rtl else center
        assert len(focus) <= 1, (path, focus)
        yield name, state, buttons, menus, rows, focus[0] if focus else None, gray


def check_spacers(folder, rtl, dark, reference):
    peak = total = 0
    for frame, native in zip(frames(folder, "native", rtl, dark), reference["frames"], strict=True):
        name, state, buttons, menus, rows, focus, _ = frame
        assert not menus and not rows and not focus and not state["calls"]
        assert buttons.keys() == native["icons"].keys(), (name, buttons)
        for label, x in buttons.items():
            error = abs(x - native["icons"][label])
            assert error <= 3, (name, label, x, error)
            peak = max(peak, error)
            total += 1
    calls = []
    for name, state, buttons, menus, rows, focus, _ in frames(folder, "fixed", rtl, dark):
        assert not menus and not rows
        assert buttons == (
            {"Pin": 124, "Copy": 169, "Share": 214, "More": 258}
            if name == "narrow"
            else {"Previous": 348, "Pin": 394.5, "Copy": 439.5, "Share": 484.5}
        ), (name, buttons)
        if name == "picked":
            calls.append("Pin")
        if name == "access":
            calls.append("Share")
        assert state["calls"] == calls, (name, state["calls"])
        assert focus == {"wide": None, "next": "Share"}.get(name, "Pin"), (name, focus)
    peak_mid = 0
    for name, state, buttons, menus, rows, focus, _ in frames(folder, "flex", rtl, dark):
        assert not menus and not rows
        width = state["width"]
        if name == "compact":
            assert buttons == {"More": 114}
        elif name in ["narrow", "widen"]:
            assert buttons == {"Previous": 122, "Next": width - 70, "More": width - 26}, (name, buttons)
        else:
            assert buttons.keys() == {"Previous", "Pin", "Next"}
            assert buttons["Previous"] == 122 and buttons["Next"] == width - 26
            error = abs(buttons["Pin"] - (122 + width - 26) / 2)
            assert error <= 0.25, (name, buttons)
            peak_mid = max(peak_mid, error)
        expect = None if name == "wide" else "Pin" if "Pin" in buttons else "More"
        assert focus == state["focus"] == expect, (name, focus)
        assert state["calls"] == (["Pin"] if name == "call" else [])
    return {"swiftUICenters": total, "maxCenterErrorPt": peak, "maxMidpointErrorPt": peak_mid}


DUPLICATE = "Duplicate trip"
ROOT_ITEMS = [DUPLICATE, "Organize"]


def toolbar_buttons(state, removed):
    w = state["width"]
    if removed:
        return {"Save": w - 26}
    if w < 232 or state["step"] == "threshold":
        return {"More": w - 26}
    return {"Save": w - 70, "More": w - 26}


def check_menu(folder, rtl, dark):
    commands = {
        "duplicate": DUPLICATE,
        "choose": "Share",
        "inline": "Save",
        "access-row": DUPLICATE,
        "choose-row": DUPLICATE,
        "call": "Save",
    }
    calls = []
    save = {
        "selected",
        "fit",
        "restore",
        "wide-again",
        "inline",
        "choose-row",
        "access-row",
        "remove",
        "call",
    }
    active = {
        "begin": DUPLICATE,
        "again": "Organize",
        "submenu": "Organize",
        "shown-submenu": "Pin",
        "skip": "Share",
        "save": "Save",
        "access": DUPLICATE,
        "mouse": DUPLICATE,
        "enter-row": DUPLICATE,
        "hold": DUPLICATE,
        "last": DUPLICATE,
    }
    for name, state, buttons, menus, rows, focus, _ in frames(folder, "custom", rtl, dark):
        if name in commands:
            calls.append(commands[name])
        assert state["calls"] == calls, (name, state["calls"])
        assert buttons == toolbar_buttons(state, name in {"remove", "call"}), (name, buttons)
        owner = None if name in {"wide", "access", "mouse"} else "Save" if name in save else "More"
        assert state["focus"] == owner, (name, state["focus"], owner)
        assert focus == active.get(name, owner), (name, focus)
        if name in active:
            branch = name in ("submenu", "shown-submenu", "skip")
            assert menus == (["More", "Organize"] if branch else ["More"]), (name, menus)
            expect = (["Save"] if name == "save" else []) + ROOT_ITEMS
            if name in ("shown-submenu", "skip"):
                expect += ["Pin", "Copy", "Share"]
            assert rows == expect, (name, rows)
        else:
            assert not menus and not rows
    return len(calls)


def check_touch(folder, rtl, dark):
    painted = {}
    times = {}
    calls = []
    for name, state, buttons, menus, rows, focus, gray in frames(folder, "touch", rtl, dark):
        assert buttons == toolbar_buttons(state, False), (name, buttons)
        if name in {"picked", "finish"}:
            calls.append(DUPLICATE)
        assert state["calls"] == calls, (name, state["calls"])
        if name in {"down", "next", "select", "start", "retry", "option"}:
            expected = ["begin"]
        elif name == "stop":
            expected = ["cancel-press"]
        elif name in {"picked", "finish"}:
            expected = ["drag-ended"]
        elif name in {"end", "launch", "released"}:
            expected = ["tap"]
        else:
            expected = []
        assert state["contact"] == expected, (name, state["contact"])
        if name in {"launch", "early", "released"}:
            assert menus == ["More"] and not rows and focus == "More"
        elif name in {"middle", "late", "settled", "select", "open", "option"}:
            expected_rows = (["Save"] if name in {"open", "option"} else []) + ROOT_ITEMS
            assert menus == ["More"] and rows == expected_rows and focus == expected_rows[0]
        else:
            assert not menus and not rows and not focus, (name, menus, rows, focus)
        if name in {"launch", "early", "middle", "late", "settled"}:
            times[name] = state["ms"]
            # Count changed pixels *below* the bar, excluding the pressed trigger.
            painted[name] = int(np.count_nonzero(abs(gray[104:] - gray[-1, -1]) >= 10))
    assert 0 <= painted["launch"] < painted["middle"] and painted["early"] < painted["middle"]
    assert painted["middle"] < painted["late"] and painted["settled"] > 10000, painted
    elapsed = [round(value - times["launch"], 2) for value in times.values()]
    assert 0 < elapsed[1] < elapsed[2] < elapsed[3] < elapsed[4] and elapsed[4] >= 400
    return {"touchActions": len(calls), "sampleStartMs": elapsed, "inkBelowToolbar": painted}


def grade(path):
    report = {}
    for theme in ("light", "dark"):
        dark = theme == "dark"
        reference = SWIFTUI["native"](SWIFTUI["ROOT"] / "swiftui" / theme, dark)
        for direction in ("ltr", "rtl"):
            rtl = direction == "rtl"
            folder = path / theme / direction
            report[f"{theme}-{direction}"] = dict(
                frames=sum(len(sequence(mode, rtl)) for mode in MODES),
                **check_spacers(folder, rtl, dark, reference),
                menuActions=check_menu(folder, rtl, dark),
                **check_touch(folder, rtl, dark),
            )
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to validate the recordings")
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument(
        "--capture", type=Path, help="Build the hidden Metal replay and capture into an unused directory"
    )
    sources.add_argument(
        "--captures", type=Path, help="Grade an existing capture folder instead of the repository archive"
    )
    args = parser.parse_args()
    if args.capture:
        capture(args.capture.resolve())
    print(json.dumps(grade(args.capture or args.captures or ARCHIVE), indent=2))
