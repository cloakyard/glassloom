"""Replay discrete wheel steps and two-axis Wayland pixel input through nested GPUI views."""
import json
import os
from pathlib import Path
import sys
import time

from pointer_fixture import fixture_pointer, snapshot

backend, scale, geometry, output = sys.argv[1:]
folder = Path(output)
plan = Path(__file__).resolve().parents[2] / "reference/interaction/nested-scroll-input.json"
plans = json.loads(plan.read_text())
page = os.environ.get("GLASS_NESTED_PAGE") or "vertical"
continuous = bool(os.environ.get("GLASS_NESTED_PAGE")) and backend == "wayland"
moves = plans["precise"] + plans["diagonals"] if continuous else plans["notches"]
events = []
seen = 0
with fixture_pointer(backend, int(scale), geometry) as pointer:
    pointer("move", 8, 8)
    time.sleep(.35)
    snapshot(backend, geometry, folder/"start.png")
    for move in moves:
        stage, x = move["stage"], move["x"]
        dx, dy = move["dx"], move["dy"]
        if page == "horizontal":
            x = {100: 330, 330: 100}.get(x, x)
            dx, dy = dy, dx
        pointer("move", x, 163)
        if continuous:
            pointer("pixels", dx, dy)
            event = dict(dx=dx, dy=dy)
        else:
            assert (dx == 0) != (dy == 0) and abs(dx or dy) == 78
            axis, sign = ("h" if dx else "v"), (-1 if (dx or dy) > 0 else 1)
            pointer("wheel", axis, sign)
            event = dict(axis=axis, sign=sign)
        pointer("move", 8, 8)
        time.sleep(.35)
        snapshot(backend, geometry, folder/(stage+".png"))
        if continuous:
            lines = [line for line in (folder/"window.log").read_text().splitlines() if line.startswith("wheel-pixels ")]
            event["delivered"] = [list(map(float, line.split()[1:])) for line in lines[seen:]]
            seen = len(lines)
        events.append(dict(stage=stage, x=x, y=163, **event))
(folder/"input.json").write_text(json.dumps(dict(backend=backend, scale=int(scale), page=page, events=events), indent=2)+"\n")
