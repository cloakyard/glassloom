"""Replay the SwiftUI search trace using the active compositor's input devices."""
import subprocess
import sys
from pathlib import Path

from pointer_fixture import fixture_pointer, snapshot, visible_snapshot

backend, scale, geometry, directory = sys.argv[1:]
out = Path(directory)
keys = {"down": "Down", "up": "Up", "enter": "Return", "backspace": "BackSpace", "escape": "Escape"}
states = []
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for line in Path("/study/reference/interaction/search.steps").read_text().splitlines():
        name, *args = line.split()
        if len(args) == 2:
            pointer("move", *map(int, args))
            pointer("press", delay=.075)
            pointer("release")
        elif args:
            key = keys.get(args[0], args[0])
            cmd = ["xdotool", "key", key] if backend == "x11" else ["wtype", "-s", "100", "-P", key, "-s", "55", "-p", key]
            subprocess.run(cmd, check=True)
        pointer("move", 5, 400, delay=.45)
        # A mapped X11 window can still be black during renderer startup.
        # Retain that frame and wait for the initial paint before the first
        # click. Never repeat a user input or resample an edited state.
        capture = visible_snapshot if name == "initial" else snapshot
        capture(backend, geometry, out/(name+".png"))
        log = (out/"window.log").read_text().splitlines()
        state = next(s.removeprefix("search state ") for s in reversed(log) if s.startswith("search state "))
        states.append(name+" "+state)
(out/"states.txt").write_text("\n".join(states)+"\n")
