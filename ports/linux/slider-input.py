"""Replay a stepped slider reversal, interruption and the next outside release."""
import json
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
slider = next(n for n in descendants(app) if n.get_role() == Atspi.Role.SLIDER
              and n.get_name() == "Glass strength")
value = slider.get_value_iface()
events = []


def record(name, expected, capture=False):
    eventually(lambda: value.get_current_value() == expected, f"{name} expected {expected}")
    time.sleep(.2)
    focused = slider.get_state_set().contains(Atspi.StateType.FOCUSED)
    actual = value.get_current_value()
    assert actual == expected and focused, (name, actual, focused)
    events.append(dict(event=name, value=actual, focused=focused))
    if capture:
        snapshot(backend, geometry, f"{out}/{name}.png")


with fixture_pointer(backend, int(scale), geometry) as pointer:
    pointer("move", 242, 90)
    pointer("press")
    record("press", 75, True)
    pointer("move", 130, 90)
    record("reverse", 30)
    pointer("move", 345, 90)
    record("past-right", 100)
    pointer("move", 15, 90)
    record("past-left", 0)
    pointer("move", 147, 90)
    record("return", 35, True)
    escape = ["xdotool", "key", "Escape"] if backend == "x11" else ["wtype", "-k", "Escape"]
    subprocess.run(escape, check=True)
    record("escape", 35, True)
    pointer("move", 255, 90)
    record("late-move", 35)
    pointer("release")
    record("late-up", 35, True)
    pointer("press")
    record("repress", 80)
    pointer("move", 205, 35)
    record("outside", 60)
    pointer("release")
    record("release", 60, True)
    pointer("move", 55, 90)
    record("idle-move", 60, True)

print(json.dumps(dict(backend=backend, scale=int(scale), events=events), indent=2))
