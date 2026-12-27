"""Repeat the native SwiftUI library navigation and row-action scenarios at 96 DPI."""
import json
import time
from pathlib import Path
import subprocess

from desktop import desktop


def navigation(executable, output):
    with desktop(executable, output, inspect_controls=True) as (capture, key, click, _, resize):
        def snap(name, count=1):
            return capture(name, "Place Library", count)

        window = snap("wide")
        click(window, 547, 26)
        snap("next")
        click(window, 60, 202)
        snap("row")
        key(window, 0x28)  # Down
        snap("down")
        click(window, 511, 26)
        snap("previous")
        resize(window, -180, 0)
        snap("narrow")
        key(window, ord("F"), ctrl=True)
        key(window, ord("P"))
        snap("filtered")
        key(window, 0x09)
        snap("tab")
        click(window, 367, 26)
        snap("pine")
        click(window, 442, 26)
        second = snap("second", 2)
        assert second != window
        click(second, 547, 26)
        click(second, 547, 26)
        snap("second-changed", 2)
        key(second, 0x73, alt=True)  # Alt-F4
        assert snap("restored") == window
        resize(window, 180, 0)
        snap("wide-again")


def actions(executable, output):
    with desktop(executable, output, inspect_controls=True) as (capture, key, click, pointer, _):
        window = capture("initial", "Place Library", 1)

        def snap(name, *, modal=False):
            assert capture(name, "Place Library", 1, modal=modal) == window

        def context_menu(y=202):
            pointer(window, 60, y, 8)   # secondary down
            pointer(window, 60, y, 16)  # secondary up

        def choose(index, y=202):
            context_menu(y)
            # Wait through the opening presentation before selecting a row,
            # just as the native replay waits for its menu item to appear.
            time.sleep(.45)
            click(window, 120, y + 17 + index * 24)
            time.sleep(.45)

        click(window, 60, 202)
        snap("selected")
        choose(0, 170)
        snap("other-alert", modal=True)
        key(window, 0x1B)
        snap("other-cancel")
        context_menu()
        snap("menu")
        key(window, 0x1B)
        snap("menu-cancel")
        key(window, 0x79, shift=True)  # Shift-F10
        snap("keyboard-menu")
        key(window, 0x28)
        key(window, 0x0D)
        snap("keyboard-result", modal=True)
        key(window, 0x1B)
        time.sleep(.45)
        choose(0)
        snap("alert", modal=True)
        key(window, 0x1B)
        snap("alert-cancel")
        choose(0)
        key(window, 0x0D)
        snap("reviewed")
        choose(1)
        snap("confirmation", modal=True)
        click(window, 60, 170)
        snap("outside", modal=True)
        key(window, 0x1B)
        snap("confirmation-cancel")
        choose(1)
        key(window, 0x0D)
        snap("confirmation-return", modal=True)
        key(window, 0x1B)
        time.sleep(.45)
        choose(1)
        click(window, 399, 240)
        snap("removed")
        key(window, 0x28)
        snap("navigate")


def toolbar_drag(executable, output):
    with desktop(executable, output, inspect_button="Next") as (capture, _, _, pointer, _):
        # The initial capture gives us an owned handle before moving the pointer.
        window = capture("initial", "Place Library", 1)
        def snap(name):
            assert capture(name, "Place Library", 1) == window
        initial = json.loads((output / "observations.json").read_text())["states"][0]
        next_button, = initial["automation"]["controls"]
        assert next_button["name"] == "Next" and next_button["enabled"] and initial["dpi"] == 96
        x, y, width, height = next_button["rect"]
        cx, cy = round(x + width/2), round(y + height/2)
        center = (cx, cy)
        inside = (cx+8, cy)
        outside = (cx, cy+60)
        pointer(window, *center, 0)
        snap("rest")
        pointer(window, *center, 2)
        try:
            snap("pressed")
            pointer(window, *inside, 0)
            snap("dragged")
            pointer(window, *outside, 0)
            snap("outside")
        finally:
            pointer(window, *outside, 4)
        # Compare both released faces with the initial hovered face.
        pointer(window, *center, 0)
        time.sleep(.5)
        snap("cancelled")
        pointer(window, *center, 2)
        try:
            pointer(window, *outside, 0)
            snap("outside-again")
            pointer(window, *inside, 0)
            snap("reentered")
        finally:
            pointer(window, *inside, 4)
        time.sleep(.5)
        snap("committed")


def accessibility(executable, output):
    """Operate through public UIA patterns; sample the resulting GPUI pixels separately."""

    with desktop(executable, output, inspect_controls=True) as (capture, key, _, pointer, _):
        window = capture("opened", "Place Library", 1)

        def snap(step, modal=False):
            assert capture(step, "Place Library", 1, modal=modal) == window

        def act(operation, role, name, *value):
            operate(window, operation, role, name, *value)

        act("focus", "Edit", "Find places")
        act("value", "Edit", "Find places", "p")
        snap("filtered")
        key(window, ord("Z"), ctrl=True)
        snap("undo-edit")
        key(window, ord("Y"), ctrl=True)
        snap("redo-edit")
        act("focus", "Tree", "Places")
        snap("list-focus")
        act("select", "TreeItem", "Pine")
        snap("selected")
        act("clear", "Edit", "Find places")
        act("select", "TreeItem", "Larch")
        snap("unfiltered")
        act("invoke", "Button", "Next")
        snap("advanced")
        pointer(window, 60, 202, 8)
        pointer(window, 60, 202, 16)
        snap("menu")
        act("invoke", "MenuItem", "Remove place…")
        snap("confirmation", modal=True)
        act("invoke", "Button", "Cancel")
        snap("cancelled")
        key(window, 0x26)
        snap("after-up")
        key(window, 0x79, shift=True)
        act("invoke", "MenuItem", "Mark for review…")
        act("invoke", "Button", "Mark reviewed")
        snap("reviewed")
        key(window, 0x79, shift=True)
        act("invoke", "MenuItem", "Remove place…")
        act("invoke", "Button", "Remove")
        snap("removed")
        key(window, 0x28)
        snap("navigated")


def operate(window, operation, role, name, *value):
    probe = Path(__file__).with_name("read-controls.ps1")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(probe),
                    str(window), operation, role, name, *value], check=True, timeout=20)


def settings_fast_close(executable, output):
    """Exercise the same two unpaced edit/close bursts as the Linux replay."""
    with desktop(executable, output, inspect_controls=True) as (capture, key, _, _, resize):
        owner = capture("initial", "Place Library", 1)

        def library(stage):
            if capture(stage, "Place Library", 1) != owner:
                raise RuntimeError(f"{stage}: wrong Library window")

        key(owner, ord("F"), ctrl=True)
        key(owner, ord("P"))
        operate(owner, "invoke", "Button", "Next")
        key(owner, ord("F"), ctrl=True)
        library("selected")
        resize(owner, -100, 0)
        library("compact")
        for index, profile in enumerate(("ATLAS", "SHORE")):
            if index == 0:
                key(owner, 0xBC, ctrl=True)
            else:
                operate(owner, "invoke", "Button", "Open Settings")
            panel = capture(("opened", "reopened")[index], "Library Settings", 2)
            key(panel, ord("A"), ctrl=True, settle=0)
            for letter in profile:
                key(panel, ord(letter), settle=0)
            key(panel, ord("W"), ctrl=True, settle=0)
            library(("returned", "restored")[index])
            key(owner, ord("Z"))
            library(("guard", "second-guard")[index])
            if index == 0:
                resize(owner, 100, 0)
                library("expanded")
        key(owner, ord("F"), ctrl=True)
        key(owner, ord("A"), ctrl=True)
        key(owner, ord("K"))
        library("refocused")


def settings_return(executable, output):
    with desktop(executable, output, inspect_controls=True) as (capture, key, _, _, _):
        def library(state, count):
            return capture(state, "Place Library", count)

        first = library("first", 1)
        key(first, ord("F"), ctrl=True)
        key(first, ord("P"))
        assert library("first-filtered", 1) == first
        operate(first, "invoke", "Button", "New Window")
        second = library("second", 2)
        assert first != second
        key(second, ord("F"), ctrl=True)
        key(second, ord("L"))
        key(second, ord("A"))
        assert library("second-filtered", 2) == second
        key(second, 0xBC, ctrl=True)
        panel = capture("settings", "Library Settings", 3)
        key(panel, ord("W"), ctrl=True)
        assert library("second-return", 2) == second
        key(second, ord("Z"))
        assert library("second-typed", 2) == second
        key(second, ord("F"), ctrl=True)
        key(second, ord("A"), ctrl=True)
        key(second, ord("K"))
        assert library("second-refocused", 2) == second
        key(second, ord("W"), ctrl=True)
        assert library("first-return", 1) == first
        key(first, ord("Z"))
        assert library("first-typed", 1) == first


def settings_access(executable, output):
    """Change shared preferences with both library windows already open."""
    with desktop(executable, output, inspect_controls=True) as (capture, key, _, _, _):
        first = capture("first", "Place Library", 1)
        key(first, ord("F"), ctrl=True)
        key(first, ord("P"))
        capture("filtered", "Place Library", 1)
        operate(first, "invoke", "Button", "New Window")
        second = capture("second", "Place Library", 2)
        assert second != first
        key(second, 0xBC, ctrl=True)
        panel = capture("opened", "Library Settings", 3)

        def snap(state):
            assert capture(state, "Library Settings", 3) == panel

        key(panel, 0xBC, ctrl=True)
        snap("reused")
        operate(panel, "value", "Edit", "Profile", "Atlas")
        snap("profile")
        operate(panel, "toggle", "Button", "Show previews")
        snap("previews")
        operate(panel, "select", "RadioButton", "Large")
        snap("large")
        operate(panel, "focus", "RadioButton", "Large")
        key(panel, 0x25)  # Left moves the segment focus without committing.
        snap("picker-left")
        key(panel, 0x20)
        snap("medium")
        operate(panel, "select", "RadioButton", "Large")
        operate(panel, "range", "Slider", "Glass strength", "0.75")
        snap("strength")
        operate(panel, "focus", "Slider", "Glass strength")
        key(panel, 0x27)
        snap("slider-right")
        operate(panel, "range", "Slider", "Glass strength", "1")
        snap("edited")
        operate(panel, "focus", "Edit", "Profile")
        snap("tab-start")
        for i in range(1, 5):
            key(panel, 0x09)
            snap(f"tab-{i}")
        key(panel, ord("W"), ctrl=True)
        assert capture("second-return", "Place Library", 2) == second
        operate(second, "invoke", "Button", "Open Settings")
        reopened = capture("reopened", "Library Settings", 3)
        key(reopened, ord("W"), ctrl=True)
        assert capture("second-close", "Place Library", 2) == second
        key(second, 0x73, alt=True)
        assert capture("first-return", "Place Library", 1) == first
