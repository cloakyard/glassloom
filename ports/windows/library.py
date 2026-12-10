"""Replay the Glassloom library and surface examples on a Windows desktop."""
import argparse
import json
from pathlib import Path

from desktop import desktop
from library_workflows import accessibility, actions, navigation, operate, settings_access, settings_return, toolbar_drag


def replay(executable, output):
    with desktop(executable, output) as (capture, key, click, pointer, _):
        library = capture("library", "Place Library", 1)
        key(library, 0xBC, ctrl=True)
        settings = capture("opened", "Library Settings", 2)
        key(settings, 0xBC, ctrl=True)
        assert capture("reused", "Library Settings", 2) == settings
        key(settings, ord("A"), ctrl=True)
        for letter in "ATLAS":
            key(settings, ord(letter))
        click(settings, 139, 80)
        click(settings, 196, 110)
        pointer(settings, 220, 163, 2)
        try:
            pointer(settings, 314, 163, 0)
            capture("tracking", "Library Settings", 2)
            pointer(settings, 411, 163, 0)
        finally:
            pointer(settings, 411, 163, 4)
        capture("edited", "Library Settings", 2)
        key(settings, ord("W"), ctrl=True)
        assert capture("returned", "Place Library", 1) == library
        key(library, ord("P"))
        capture("typed", "Place Library", 1)
        key(library, ord("F"), ctrl=True)
        key(library, ord("P"))
        capture("refocused", "Place Library", 1)
        click(library, 435, 182)
        linked = capture("linked", "Library Settings", 2)
        key(linked, ord("W"), ctrl=True)
        assert capture("closed", "Place Library", 1) == library
        click(library, 622, 26)
        second = capture("second", "Place Library", 2)
        assert second != library
        click(second, 435, 182)
        linked = capture("second-link", "Library Settings", 3)
        key(linked, ord("W"), ctrl=True)
        assert capture("second-return", "Place Library", 2) == second


def slider(executable, output):
    with desktop(executable, output, inspect_controls=True) as (capture, key, _, _, _):
        def read(step, expected):
            hwnd = capture(step, "Glass slider", 1, witness_pixels=[((16, 16), (56, 143, 163))])
            last = json.loads((output / "observations.json").read_text())["states"][-1]
            control, = [node for node in last["automation"]["controls"]
                        if node["role"] == "Slider" and node["name"] == "Glass strength"]
            values = control["range"]
            assert (values["min"], values["max"], values["step"], values["value"]) == (0, 100, 5, expected), values
            return hwnd

        window = read("opened", 50)
        operate(window, "range", "Slider", "Glass strength", "73")
        read("rounded", 75)
        operate(window, "focus", "Slider", "Glass strength")
        key(window, 0x27)
        read("arrow-right", 80)


def surface(executable, output):
    with desktop(executable, output) as (capture, _, _, _, resize):
        hwnd = capture("initial", "Glassloom Surface", 1)
        resize(hwnd, 80, 40)
        assert capture("larger", "Glassloom Surface", 1) == hwnd
        resize(hwnd, -80, -40)
        assert capture("restored", "Glassloom Surface", 1) == hwnd


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--settings-return", dest="replay", action="store_const", const=settings_return)
    for flag, func in (("slider", slider), ("settings-access", settings_access), ("accessibility", accessibility), ("surface", surface), ("navigation", navigation), ("actions", actions), ("toolbar-drag", toolbar_drag)):
        mode.add_argument("--" + flag, dest="replay", action="store_const", const=func)
    parser.set_defaults(replay=replay)
    args = parser.parse_args()
    args.replay(args.executable, args.output)
