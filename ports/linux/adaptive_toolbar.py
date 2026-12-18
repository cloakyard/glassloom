"""Replay width changes and commands through X11 or Wayland input devices."""
from pathlib import Path
import subprocess
import sys
import time

from pointer_fixture import fixture_pointer, visible_snapshot

steps = Path(__file__).parents[1] / "adaptive_toolbar.steps"
_, scale, window, out, *display = sys.argv[1:]
backend = display[0] if display else "x11"
out = Path(out)
for _ in range(150):
    if "icon 640 Add " in (out / "app.log").read_text():
        break
    time.sleep(.1)
else:
    raise RuntimeError("No toolbar paint")

with fixture_pointer(backend, float(scale), window) as pointer:
    for line in steps.read_text().splitlines():
        name, *args = line.split(":")
        if len(args) == 2:
            pointer("move", *map(int, args))
            pointer("press")
            pointer("release")
        elif args:
            key = "Return" if args[0] == "enter" else args[0].capitalize()
            cmd = ["wtype", "-k", key] if backend == "wayland" else ["xdotool", "key", key]
            subprocess.run(cmd, check=True)
        time.sleep(.25)
        visible_snapshot(backend, window, str(out / (name + ".png")))
