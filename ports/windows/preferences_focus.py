"""Drive a fresh Preferences window through keyboard input and UI Automation."""
import ctypes
import json
from pathlib import Path
import sys

from desktop import desktop
from library_workflows import operate

keys = {"space": 0x20, "tab": 0x09, "up": 0x26, "right": 0x27, "left": 0x25, "escape": 0x1B}
trace = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).resolve().parents[1] / "preferences-focus.steps"
output = Path(sys.argv[2])
with desktop(Path(sys.argv[1]), output, inspect_controls=True) as (capture, key, _, pointer, _):
    pressed = False
    try:
        for line in trace.read_text().splitlines():
            step, title, count, action = line.split(":")
            if action == "ax-switch":
                operate(window, "focus", "Button", "Show notification previews on the lock screen")
            elif action == "ax-volume":
                operate(window, "focus", "Slider", "Alert volume")
            elif action == "ax-set":
                operate(window, "range", "Slider", "Alert volume", "0.8")
            elif action.startswith(("press-", "release-", "click-")):
                kind, option = action.split("-")
                previous = json.loads((output / "observations.json").read_text())["states"][-1]
                choice, = [c for c in previous["automation"]["controls"] if c["name"] == option]
                x, y, width, height = choice["rect"]
                scale = previous["dpi"] / 96
                center = ((x + width / 2) / scale, (y + height / 2) / scale)
                if kind != "release":
                    pressed = True
                    pointer(window, *center, 2)
                if kind != "press":
                    pointer(window, *center, 4)
                    pressed = False
            elif action:
                *mods, name = action.split("-")
                key(window, keys[name] if name in keys else ord(name.upper()), shift="shift" in mods)
            window = capture(step, title, int(count), witness_pixels=[((4, 20), (242, 244, 245))])
    finally:
        if pressed:
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)
