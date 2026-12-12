"""Replay the native SwiftUI menu and sheet inputs on owned Windows example windows."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path

from PIL import Image, ImageChops

from appearance import dark_apps
from desktop import desktop
from library_workflows import operate


def record_state(folder, states, name, kind):
    lines = (folder / "app.log").read_text(encoding="utf-8").splitlines()
    prefix = kind + " state "
    states[name] = next(line.removeprefix(prefix) for line in reversed(lines) if line.startswith(prefix))
    (folder / "states.json").write_text(json.dumps(states, indent=2) + "\n")


def menu(executable, folder):
    states = {}
    with desktop(executable, folder, inspect_controls=True) as (capture, key, click, pointer, _):
        def snap(name):
            assert capture(name, "Glass menu", 1) == hwnd
            record_state(folder, states, name, "menu")

        hwnd = capture("initial", "Glass menu", 1)
        operate(hwnd, "focus", "Button", "Layers")
        snap("rest")
        click(hwnd, 180, 90)
        snap("opened")
        for name, vk in (("first", 0x28), ("skip", 0x28), ("last", 0x28), ("boundary", 0x28),
                         ("up", 0x26), ("return", 0x0D)):
            key(hwnd, vk)
            snap(name)
        click(hwnd, 180, 90)
        snap("reopen")
        pointer(hwnd, 180, 170, 0)
        snap("hover")
        click(hwnd, 180, 170)
        snap("selected")
        click(hwnd, 180, 90)
        snap("disabled-open")
        pointer(hwnd, 180, 146, 0)
        snap("disabled-hover")
        click(hwnd, 180, 146)
        snap("disabled-click")
        key(hwnd, 0x1B)
        snap("cancel")
        click(hwnd, 180, 90)
        snap("outside-open")
        click(hwnd, 40, 200)
        snap("outside")
        operate(hwnd, "focus", "Button", "Layers")
        snap("focus")
        for name, vk in (("space", 0x20), ("escape", 0x1B), ("again", 0x20),
                         ("again-down", 0x28), ("again-return", 0x0D)):
            key(hwnd, vk)
            snap(name)
        for first, moved, last, x, y in (("hold", "drag", "release", 180, 205),
                                         ("second-hold", "leave", "drop-outside", 75, 122)):
            click(hwnd, 180, 90)
            pointer(hwnd, 180, 122, 2)
            try:
                snap(first)
                pointer(hwnd, x, y, 0)
                snap(moved)
            finally:
                pointer(hwnd, x, y, 4)
            snap(last)
        key(hwnd, 0x1B)
        snap("finish")
        operate(hwnd, "invoke", "Button", "Layers")
        snap("client-open")
        operate(hwnd, "focus", "MenuItem", "Soundings")
        snap("client-focus")
        key(hwnd, 0x0D)
        snap("client-return")
        operate(hwnd, "invoke", "Button", "Layers")
        snap("client-reopen")
        operate(hwnd, "invoke", "MenuItem", "Depth contours")
        snap("client-choose")


def nested_menu(executable, folder):
    """Exercise the actual UIA menu tree, including all open ancestors."""
    states = {}
    with desktop(executable, folder, inspect_controls=True, arguments=("--submenus",)) as (capture, key, _, _, _):
        hwnd = capture("initial", "Glass menu", 1)

        def check(step, focus, menus, result="None / 0"):
            assert capture(step, "Glass menu", 1) == hwnd
            record_state(folder, states, step, "menu")
            assert states[step] == result, (step, states)
            snapshot = json.loads((folder / "observations.json").read_text())["states"][-1]["automation"]
            assert snapshot["focused"]["name"] == focus, (step, snapshot)
            nodes = snapshot["controls"]
            assert {n["name"] for n in nodes if n["role"] == "Menu"} == set(menus), step
            commands = [n for n in nodes if n["role"] == "MenuItem"]
            expected = set()
            if "Layers" in menus:
                expected.update(("Depth contours", "Currents", "Style", "Unavailable", "Soundings", "Reset view"))
            if "Style" in menus:
                expected.update(("No fill", "Ink", "Weight"))
            if "Weight" in menus:
                expected.update(("Fine", "Medium", "Heavy"))
            assert sorted(n["name"] for n in commands) == sorted(expected), (step, commands)
            for item in commands:
                enabled = item["name"] not in ("Currents", "No fill", "Unavailable", "Medium")
                assert item["enabled"] == item["invoke"] == enabled, (step, item)
            return snapshot

        operate(hwnd, "invoke", "Button", "Layers")
        # The screenshot precedes the UIA query. On a cold launch the image
        # can still show the closed trigger. Keep it and sample again before
        # requesting another command so the two panels cannot be confused.
        check("layers-first", "Layers", ["Layers"])
        opened = check("layers", "Layers", ["Layers"])
        panel, = [n for n in opened["controls"] if n["role"] == "Menu"]
        x, y, width, height = map(round, panel["rect"])
        box = (x, y, x+width, y+height)
        with Image.open(folder/"initial.png") as rest, Image.open(folder/"layers.png") as painted:
            change = ImageChops.difference(rest.crop(box).convert("RGB"), painted.crop(box).convert("RGB"))
            assert sum(change.convert("L").histogram()[12:]) > 250, "Root menu did not become visible"
        operate(hwnd, "invoke", "MenuItem", "Style")
        check("style", "Ink", ["Layers", "Style"])
        operate(hwnd, "invoke", "MenuItem", "Weight")
        check("weight", "Fine", ["Layers", "Style", "Weight"])
        key(hwnd, 0x25)  # Left returns to the command which opened this panel.
        check("back", "Weight", ["Layers", "Style"])
        key(hwnd, 0x27)
        key(hwnd, 0x28)
        check("skip", "Heavy", ["Layers", "Style", "Weight"])
        key(hwnd, 0x0D)
        check("return", "Layers", [], "Heavy / 1")


def sheet(executable, folder):
    states = {}
    with desktop(executable, folder, inspect_controls=True, arguments=["--study"]) as (capture, key, click, _, _):
        def snap(name):
            assert capture(name, "Glass sheet", 1) == hwnd
            record_state(folder, states, name, "sheet")

        hwnd = capture("initial", "Glass sheet", 1)
        operate(hwnd, "focus", "Button", "Map options")
        snap("rest")
        for name, action, value in (
            ("open", "click", (180, 284)), ("tab", "key", 9), ("wrap", "key", 9), ("back", "shift", 9),
            ("outside", "click", (180, 284)), ("escape", "key", 0x1B), ("reopen", "key", 0x20),
            ("return", "key", 0x0D), ("glass", "click", (180, 284)), ("cancel", "click", (200, 214)),
            ("again", "click", (180, 284)), ("reset", "click", (273, 214)), ("space-open", "key", 0x20),
            ("space-cancel", "key", 0x20), ("space-again", "key", 0x20), ("space-tab", "key", 9),
            ("space-reset", "key", 0x20),
        ):
            if action == "click":
                click(hwnd, *value)
            else:
                key(hwnd, value, shift=action == "shift")
            snap(name)
        for name, button in (("client-open", "Map options"), ("client-cancel", "Cancel"),
                             ("client-reopen", "Map options"), ("client-reset", "Reset")):
            operate(hwnd, "invoke", "Button", button)
            snap(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            for name, replay in (("menu", menu), ("sheet", sheet)):
                replay(args.bin / (name + ".exe"), args.output / f"{name}-{theme}")
            nested_menu(args.bin / "menu.exe", args.output / f"menu-tree-{theme}")
