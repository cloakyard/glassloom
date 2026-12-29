#!/usr/bin/env python3
"""Replay the desktop toolbar study on Windows UI Automation and Linux AT-SPI."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
MAC = runpy.run_path(str(HERE / "verify-desktop-toolbar.py"))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def test_width(value, mode, windows):
    # Windows GPUI rounds layout edges at 96 dpi. Sample the last
    # representable pixel below each threshold, keeping fractional gaps.
    return int(value) if windows and mode == "custom" else value


def plan(windows=False):
    for direction in ("ltr", "rtl"):
        for mode in ("native", "fixed", "flex", "custom"):
            steps, widths = [], []
            for line in MAC["sequence"](mode, direction == "rtl"):
                step, action, *args = line.split(":")
                if step == "block":
                    # Disabled native peers reject invoke before it reaches the app.
                    # Check their state and a real mouse click instead.
                    continue
                if action == "width":
                    widths.append(str(test_width(float(args[0]), mode, windows)) if windows else args[0])
                    command = "F5"
                elif action == "focus":
                    command = {"Pin": "F2", "Save": "F3", "More": "F4"}[args[0]]
                elif action == "key":
                    command = args[0]
                elif action in ("press", "click", "hold"):
                    operation = {"press": "invoke", "click": "click", "hold": "hold-item"}[action]
                    command = operation + " " + args[0].replace(" ", "_")
                elif action == "gap":
                    command = f"{round(float(args[0]))} 26"
                else:
                    command = {"next": "Tab", "previous": "shift-Tab", "remove": "F6",
                               "release": "release", "wait": ""}[action]
                if step == "gap":
                    steps.append("refocus F2")
                steps.append(f"{step} {command}".strip())
                if step == "gap":
                    steps.append("activate space")
            yield dict(mode=f"{mode}-{direction}", width=640, height=280,
                       toolbar=[mode, direction, ",".join(widths)], steps=steps)


def check_buttons(image, peers, expected, bottom):
    centers, control, painted = {}, [], []
    assert sorted(p["name"] for p in peers) == sorted(expected)
    for node in peers:
        label = node["name"]
        x, y, w, h = node["bounds"]
        assert [y, w, h] == [236 if bottom else 8, 36, 36], node
        cx, cy = round(x + w/2), round(y + h/2)
        target = expected[label]["frame"][0] + 18
        control.append(abs(x+w/2 - target))
        # Find the square marker or the chevrons without using the ring as ink.
        mask = image[cy-11:cy+11, cx-11:cx+11].mean(axis=2) < 110
        columns = np.flatnonzero(mask.any(axis=0))
        assert len(columns) >= 5, label
        center = float(cx-11 + (columns[0]+columns[-1]+1)/2)
        assert abs(center - (x+w/2)) <= 1, (label, center, x+w/2)
        painted.append(abs(center-target))
        centers[label] = center
    assert max(control) <= 1.5 and max(painted) <= 1.5, (control, painted)
    return centers, max(control), max(painted)


def check_menu(image, menus, rows, expected):
    assert [n["name"] for n in menus] == [n["label"] for n in expected if n["role"] == "AXMenu"]
    assert [n["name"] for n in rows] == [n["label"] for n in expected if n["role"] == "AXMenuItem"]
    for n in menus + rows:
        x, y, w, h = n["bounds"]
        assert 0 <= x < x+w <= 640 and 0 <= y < y+h <= 280, n
    for row in rows:
        x, y, w, h = row["bounds"]
        assert h == 24, row
        strip = image[y:y+h, x:x+w]
        blue = (strip[:, :, 2] - strip[:, :, 0] > 100).mean()
        if row["focused"]:
            assert blue > .70, (row, blue)
        else:
            assert blue < .10, (row, blue)


def grade(folder):
    host = read(folder / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["dpi"] == 96
        roles = ("Button", "Menu", "MenuItem", "ToolBar")
    else:
        assert host["machine"] == "aarch64" and host["backend"] == "x11" and host["scale"] == 1
        roles = ("button", "menu", "menu item", "tool bar")
    swift = MAC["SWIFTUI"]
    native = swift["native"](swift["ROOT"] / "swiftui/light", False)
    reports = {}
    for case in plan(windows):
        name = case["mode"]
        mode, direction, _ = case["toolbar"]
        data = read(folder / name / "states.json")
        assert [s["step"] for s in data] == [s.split()[0] for s in case["steps"]], name
        ref = read(MAC["ARCHIVE"] / "light" / direction / f"{mode}.json")
        baseline = {s["step"]: s for s in ref["states"]}
        report = reports.setdefault(direction, dict(frames=0, actions=0, menu_frames=0,
                                       max_hit_delta=0, max_ink_delta=0, max_midpoint_delta=0,
                                       swiftui_centers=0, max_swiftui_delta=0))
        visible = {}
        last_pin = None
        for index, state in enumerate(data):
            step = state["step"]
            path = folder / name / (step + ".png")
            # AT-SPI and UIA sample a settled menu. The immediate Mac snapshot
            # precedes the submenu's first frame, so use its settled state here.
            anchor = {"submenu": "shown-submenu", "refocus": "access", "activate": "gap"}.get(step, step)
            mac = baseline[anchor]
            expected = mac["peers"]
            if mode == "custom" and step == "again":
                # A delayed hover may already have opened Organize without
                # transferring focus until the user presses the direction key.
                if any(p["name"] == "Pin" for p in state["peers"]):
                    expected = baseline["shown-submenu"]["peers"]
            width = state["status"]["width"]
            assert width == test_width(mac["width"], mode, windows), path
            calls = mac["calls"].copy()
            if mode == "fixed" and step in ("activate", "narrow", "restored"):
                calls.append("Pin")
            assert state["status"]["calls"] == calls, (path, state["status"], calls)
            nodes = state["peers"]
            focus = [(n["role"], n["name"]) for n in nodes if n["focused"]]
            buttons, menus, rows, bars = [[n for n in nodes if n["role"] == role] for role in roles]
            if windows and menus:
                # The UIA popup is a modal root. Nothing behind it should
                # remain exposed, including its trigger and toolbar.
                assert not bars and not buttons, (path, bars, buttons)
            else:
                assert len(bars) == 1, (path, bars)
                x, y, w, h = bars[0]["bounds"]
                assert (x, y, h) == (0, 228 if mode == "flex" else 0, 52), (path, bars)
                assert abs(w - width) <= 1, (path, bars)
                if mode == "native":
                    # The leading title must precede the command group in
                    # traversal order even when commands are mirrored.
                    title, = [p for p in nodes if p["name"] == "Places"]
                    assert title["role"] == ("Text" if windows else "label"), path
                    assert nodes.index(title) < min(nodes.index(p) for p in buttons), path
            target = {p["label"]: p for p in expected if p["role"] in ("AXButton", "AXMenuButton")}
            for node in buttons + menus + rows:
                assert node["enabled"] == (node["name"] != "Copy"), (path, node)
            expected_focus = [p["label"] for p in mac["peers"] if p["focused"]]
            if windows:
                assert all(p["parent"] == "ToolBar" for p in buttons), path
                if mode == "fixed" and step == "access":
                    # UIA Invoke moves focus to the invoked inline action.
                    expected_focus = ["Share"]
            if mode == "custom" and step in ("access-row", "choose-row"):
                # Keyboard navigation is always enabled on the two guests.
                # The Mac recording used temporary menu capture instead.
                expected_focus = ["More"]
            assert focus == [(roles[2] if menus else roles[0], n) for n in expected_focus], (path, focus)
            with Image.open(path) as png:
                assert png.size == (640, 280)
                image = np.asarray(png.convert("RGB"), dtype=np.int16)
            try:
                if windows and menus:
                    # The toolbar remains painted at its pre-popup location.
                    buttons = visible[width]
                else:
                    visible[width] = buttons
                centers, hit, ink = check_buttons(image, buttons, target, mode == "flex")
                check_menu(image, menus, rows, expected)
            except AssertionError as error:
                raise AssertionError(f"{path}: {error}") from error
            if mode == "fixed" and step in ("back", "pressed", "picked"):
                x, y, w, h = next(n["bounds"] for n in buttons if n["name"] == "Pin")
                patch = image[y:y+h, x:x+w]
                if last_pin is not None:
                    change = float(np.abs(patch - last_pin).mean())
                    assert change > 1, (path, change)
                    report[step + "_mean_change"] = round(change, 3)
                last_pin = patch.copy()
            report["frames"] += 1
            report["menu_frames"] += int(bool(menus))
            report["max_hit_delta"] = max(report["max_hit_delta"], hit)
            report["max_ink_delta"] = max(report["max_ink_delta"], ink)
            if mode == "flex" and "Pin" in centers:
                midpoint = (centers["Previous"] + centers["Next"])/2
                error = abs(centers["Pin"] - midpoint)
                assert error <= 1, (path, error)
                report["max_midpoint_delta"] = max(report["max_midpoint_delta"], error)
            if mode == "native":
                icons = native["frames"][index]["icons"]
                assert centers.keys() == icons.keys(), path
                for label, center in centers.items():
                    x = width - center if direction == "rtl" else center
                    delta = abs(x - icons[label])
                    assert delta <= 3, (path, label, delta)
                    report["swiftui_centers"] += 1
                    report["max_swiftui_delta"] = max(report["max_swiftui_delta"], delta)
        report["actions"] += len(data[-1]["status"]["calls"])
    for report in reports.values():
        assert report["frames"] == 65 and report["actions"] == 10 and report["swiftui_centers"] == 38
    return dict(host=host, directions=reports)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the archives")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", type=Path)
    group.add_argument("--captures", type=Path)
    parser.add_argument("--windows", action="store_true", help="write a plan for Windows at 96 dpi")
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(list(plan(args.windows)), indent=2) + "\n")
    else:
        print(json.dumps(grade(args.captures), indent=2))
