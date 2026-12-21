"""Drive the linked range example in one HWND, retaining all three UIA elements."""
import argparse
from contextlib import nullcontext
from pathlib import Path
import sys
import time
import traceback

from comtypes import COMError
from appearance import dark_apps
from range_automation import Ranges
from desktop import desktop
from ranges_touch import replay_touch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linked_ranges import GAUGE, SLIDER, STEPPER, interruptions, reverse_drag


def replay(exe, out):
    with desktop(exe, out, arguments=["--study"]) as (capture, key, _, pointer, _):
        def frame(name):
            return capture(name, "Glass ranges", 1, witness_pixels=[((8, 8), (56, 143, 163))])

        hwnd = frame("initial")
        ranges = Ranges(hwnd, out, SLIDER, STEPPER, GAUGE)
        ranges.record("initial")

        factor = 1
        prefix = ""

        def record(name, image=True):
            state = prefix + name
            if image and frame(state) != hwnd:
                raise RuntimeError("Example window was replaced")
            ranges.record(state)

        def write(name, number, blocked=False):
            # A driver may decline a write or dispatch it to the read-only node.
            # In both cases the application must remain unchanged.
            try:
                ranges.set(name, number)
            except COMError:
                if not blocked:
                    raise
                time.sleep(.2)

        def press(name, settle=.12):
            key(hwnd, {"Tab": 9, "Up": 0x26, "Down": 0x28, "Escape": 0x1B, "d": ord("D"), "s": ord("S")}[name],
                settle=settle)

        def mouse(x, y, action):
            pointer(hwnd, round(x * factor), round(y * factor),
                    {"move": 0, "press": 2, "release": 4}[action])

        interruptions(press, mouse, record, write)
        # Only GPUI receives WM_DPICHANGED. The host stays at 96 DPI.
        for digit, dpi in [("2", 120), ("3", 144), ("4", 192), ("1", 96)]:
            key(hwnd, ord(digit), settle=.5)
            factor = dpi / 96
            prefix = f"{dpi}-"
            reverse_drag(mouse, record, write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    replay_touch(args.exe, args.out / "touch")
    errors = []
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            print(theme, flush=True)
            try:
                replay(args.exe, args.out / theme)
            except Exception:
                errors.append(theme)
                traceback.print_exc()
    if errors:
        raise RuntimeError(f"Failed native replays: {errors}")
