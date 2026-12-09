"""Repeat the native SwiftUI library navigation and row-action scenarios at 96 DPI."""
import time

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
    with desktop(executable, output) as (capture, _, _, pointer, _):
        # The initial capture gives us an owned handle before moving the pointer.
        window = capture("initial", "Place Library", 1)
        def snap(name):
            assert capture(name, "Place Library", 1) == window
        center = (547, 26)
        inside = (555, 26)
        outside = (547, 86)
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
        snap("cancelled")
        pointer(window, *center, 2)
        try:
            pointer(window, *outside, 0)
            snap("outside-again")
            pointer(window, *inside, 0)
            snap("reentered")
        finally:
            pointer(window, *inside, 4)
        snap("committed")


def accessibility(executable, output):
    """Operate through public UIA patterns; sample the resulting GPUI pixels separately."""
    from pathlib import Path
    import subprocess

    with desktop(executable, output, inspect_controls=True) as (capture, key, _, pointer, _):
        window = capture("opened", "Place Library", 1)

        def snap(step, modal=False):
            assert capture(step, "Place Library", 1, modal=modal) == window

        def act(operation, role, name, *value):
            probe = Path(__file__).with_name("read-controls.ps1")
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(probe),
                            str(window), operation, role, name, *value], check=True, timeout=20)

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
