"""Drive conditional GlassGroup children using real Windows focus and UI Automation."""
from pathlib import Path
import sys

from desktop import desktop

ACTIONS = [
    ("start", ""), ("first-on", "space"), ("next", "tab"), ("second-on", "space"),
    ("outside", "tab"), ("omit", "1"), ("back", "shift-tab"), ("out", "tab"),
    ("reinsert", "2"), ("empty", "0"), ("alone", "tab"), ("outside-on", "space"),
    ("restored", "2"), ("prev", "shift-tab"), ("reverse", "r"), ("normal", "n"),
    ("first", "shift-tab"), ("wrap-back", "shift-tab"), ("wrap-next", "tab")
]


def run(executable, output):
    if output.exists():
        raise ValueError("Use a fresh capture directory")
    with desktop(executable, output, inspect_controls=True) as (capture, key, *_):
        for step, action in ACTIONS:
            if action:
                mods, _, button = action.rpartition("-")
                vk = {"tab": 0x09, "space": 0x20}.get(button)
                key(window, vk or ord(button.upper()), shift=mods == "shift")
            window = capture(step, "Group probe", 1, witness_pixels=[((8, 20), (56, 143, 163))])


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
