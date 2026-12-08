"""Replay the same drawing changes and eight pointer probes as SwiftUI."""
import subprocess
import sys
import time
from pathlib import Path

from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, directory = sys.argv[1:]
steps = ("standard", "offset", "reversed", "restored")
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for i, line in enumerate(steps):
        if i:
            subprocess.run(["xdotool", "key", "c"] if backend == "x11" else
                           ["wtype", "-P", "c", "-s", "70", "-p", "c"], check=True)
        pointer("move", 6, 8)
        time.sleep(.32)
        snapshot(backend, geometry, Path(directory)/(line+".png"))
        for x in [32, 56, 104, 152, 208, 232, 280, 328]:
            pointer("move", x, 260)
            pointer("press")
            pointer("release")
