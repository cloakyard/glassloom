"""Route discrete X11 and Wayland wheel events through nested GPUI views."""
import json
from pathlib import Path
import sys
import time

from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, output = sys.argv[1:]
folder = Path(output)
plan = Path(__file__).resolve().parents[2] / "reference/interaction/nested-scroll-input.json"
moves = json.loads(plan.read_text())["notches"]
events = []
with fixture_pointer(backend, int(scale), geometry) as pointer:
    pointer("move", 8, 8)
    time.sleep(.35)
    snapshot(backend, geometry, folder/"start.png")
    for move in moves:
        stage, x = move["stage"], move["x"]
        dx, dy = move["dx"], move["dy"]
        assert (dx == 0) != (dy == 0) and abs(dx or dy) == 78
        axis, sign = ("h" if dx else "v"), (-1 if (dx or dy) > 0 else 1)
        pointer("move", x, 163)
        pointer("wheel", axis, sign)
        pointer("move", 8, 8)
        time.sleep(.35)
        snapshot(backend, geometry, folder/(stage+".png"))
        events.append(dict(stage=stage, x=x, y=163, axis=axis, sign=sign))
(folder/"input.json").write_text(json.dumps(dict(backend=backend, scale=int(scale), events=events), indent=2)+"\n")
