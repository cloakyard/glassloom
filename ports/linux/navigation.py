"""Drive the same navigation trace as AppKit and record each settled selection."""
import sys
from pathlib import Path

from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, directory = sys.argv[1:]
out = Path(directory)
steps = Path("/study/reference/interaction/navigation.steps")
states = []
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for line in steps.read_text().splitlines():
        name, *args = line.split()
        coords = list(map(int, args))
        if coords:
            pointer("move", *coords[:2])
            pointer("press", delay=.08)
            if len(coords) == 4:
                pointer("move", *coords[2:], delay=.08)
            pointer("release")
        pointer("move", 10, 390, delay=.45)
        snapshot(backend, geometry, out/(name+".png"))
        log = (out/"window.log").read_text().splitlines()
        initial, = [s.removeprefix("navigation initial ") for s in log if s.startswith("navigation initial ")]
        events = [s.removeprefix("navigation event ") for s in log if s.startswith("navigation event ")]
        states.append(name+" "+(events[-1] if events else initial))
(out/"events.txt").write_text("\n".join(events)+"\n")
(out/"states.txt").write_text("\n".join(states)+"\n")
