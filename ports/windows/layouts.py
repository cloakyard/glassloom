"""Replay the same form coordinates and sidebar commands used by SwiftUI."""
import argparse
import time
from pathlib import Path

from desktop import desktop

REFERENCE = Path(__file__).resolve().parents[2] / "reference/interaction"
ARROWS = {"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}


def forms(executable, output):
    with desktop(executable, output, arguments=["--study"], inspect_controls=True) as (capture, key, click, pointer, _):
        def snap(name):
            return capture(name, "Glass forms", 1)

        hwnd = snap("wide")
        for state in ("compact", "mirrored", "settings"):
            key(hwnd, ord("C"))
            snap(state)
        key(hwnd, 0x09)
        snap("tab")
        for name in ("key-off", "key-on"):
            key(hwnd, 0x20)
            snap(name)
        for name in ("silent", "enabled"):
            click(hwnd, 204, 204)
            snap(name)
            # A DWM capture can still contain the click spring. Read again without sending input.
            time.sleep(1)
            snap(name + "-late")
        for side, start, end in (("left", 215, 184), ("right", 184, 215)):
            pointer(hwnd, start, 204, 2)
            try:
                pointer(hwnd, end, 204, 0)
                snap("held-" + side)
            finally:
                pointer(hwnd, end, 204, 4)
            snap("released-" + side)
        key(hwnd, ord("C"))
        snap("restored")
        for line in (REFERENCE / "forms.points").read_text().splitlines():
            x, y = map(int, line.split())
            click(hwnd, x, y)


def sidebar(executable, output, height):
    arguments = ["--study", f"--height={height}"]
    steps = REFERENCE / ("sidebar-scroll.steps" if height < 352 else "sidebar.steps")
    with desktop(executable, output, arguments=arguments, inspect_controls=True) as (capture, key, click, _, _):
        hwnd = None
        for line in steps.read_text().splitlines():
            name, *inputs = line.split(":")
            if len(inputs) == 2:
                click(hwnd, *map(int, inputs))
            elif inputs:
                command = inputs[0]
                key(hwnd, ARROWS[command] if command in ARROWS else ord(command.upper()))
            current = capture(name, "Glass sidebar", 1)
            assert hwnd is None or hwnd == current
            hwnd = current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=("forms", "sidebar", "sidebar-scroll", "sidebar-scroll-215"))
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.example == "forms":
        forms(args.executable, args.output)
    else:
        sidebar(args.executable, args.output, {"sidebar": 352, "sidebar-scroll": 192, "sidebar-scroll-215": 215}[args.example])
