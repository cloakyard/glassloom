"""Measure settled pane edges, divider values and keyboard input on isolated desktops."""
import json
import subprocess
import sys
import time
from pathlib import Path

from atspi_fixture import Atspi, descendants, example_application
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, directory = sys.argv[1:]
out = Path(directory)
app = example_application(int(pid))
states = {}


def capture(name):
    time.sleep(.24)
    snapshot(backend, geometry, out/(name+".png"))
    nodes = {}
    for node in descendants(app):
        node.clear_cache()
        if node.get_name() in ("Column width", "Row height"):
            value = node.get_value_iface()
            nodes[node.get_name()] = dict(role=node.get_role_name(),
                focused=node.get_state_set().contains(Atspi.StateType.FOCUSED),
                limits=[value.get_minimum_value(), value.get_maximum_value(), value.get_minimum_increment()] if value else None,
                value=value.get_current_value() if value else None)
    states[name] = nodes
    (out/"accessibility.json").write_text(json.dumps(states, indent=2)+"\n")


with fixture_pointer(backend, int(scale), geometry) as pointer:
    for line in Path("/study/reference/interaction/splits.steps").read_text().splitlines():
        name, *args = line.split()
        if args:
            x, y, u, v = map(int, args)
            pointer("move", x, y)
            pointer("press")
            pointer("move", (x+u)//2, (y+v)//2)
            pointer("move", u, v)
            pointer("release")
        pointer("move", 6, 8)
        capture(name)
    for name, key in (("up", "Up"), ("wrong-axis", "Right"), ("end", "End"), ("home", "Home"),
                      ("tab", "Tab"), ("left", "Left"), ("right", "Right")):
        cmd = (["xdotool", "key", key] if backend == "x11" else
               ["wtype", "-s", "100", "-P", key, "-s", "70", "-p", key])
        subprocess.run(cmd, check=True)
        capture(name)
    for name, label, value in (("ax-column", "Column width", 156), ("ax-row", "Row height", 120)):
        node, = [n for n in descendants(app) if n.get_name() == label]
        assert node.get_value_iface().set_current_value(value), label
        capture(name)
