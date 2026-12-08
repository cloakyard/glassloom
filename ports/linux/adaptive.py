"""Replay the same proposal changes and four pointer probes as SwiftUI."""
import subprocess
import sys
import time
from pathlib import Path

from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, directory = sys.argv[1:]
steps = Path("/study/reference/interaction/adaptive.steps").read_text().splitlines()
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for i, line in enumerate(steps):
        if i:
            subprocess.run(["xdotool", "key", "c"] if backend == "x11" else
                           ["wtype", "-P", "c", "-s", "70", "-p", "c"], check=True)
        pointer("move", 6, 8)
        time.sleep(.32)
        snapshot(backend, geometry, Path(directory)/(line.split()[0]+".png"))
        for x, y in [(292, 66), (152, 156), (432, 156), (396, 66)]:
            pointer("move", x, y)
            pointer("press")
            pointer("release")
