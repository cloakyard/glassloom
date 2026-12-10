"""Test the public example through the compositor and AT-SPI."""
import json
import subprocess
import sys
import time
from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
node = eventually(lambda: next((n for n in descendants(app) if n.get_role() == Atspi.Role.SPIN_BUTTON
                              and n.get_name() == "Quantity"), None), "Missing Quantity spin button")
value = node.get_value_iface()
limits = [value.get_minimum_value(), value.get_maximum_value(), value.get_minimum_increment()]
assert limits == [0, 20, 2], limits
states = {}


def check(name, expected, frame=False):
    time.sleep(.12)
    eventually(lambda: value.get_current_value() == expected, f"{name} saw {value.get_current_value()}")
    states[name] = value.get_current_value()
    if frame:
        snapshot(backend, geometry, f"{out}/{name}.png")


def key(name):
    args = ["xdotool", "key", name] if backend == "x11" else ["wtype", "-s", "100", "-P", name, "-s", "70", "-p", name]
    subprocess.run(args, check=True)


with fixture_pointer(backend, int(scale), geometry) as pointer:
    pointer("move", 50, 50)
    check("rest", 10, True)
    pointer("move", 180, 94)
    pointer("press")
    check("pressed", 12)
    pointer("release")
    check("released", 12)
    pointer("move", 180, 106)
    pointer("press")
    pointer("release")
    check("down", 10)
    pointer("move", 180, 94)
    pointer("press")
    time.sleep(1.1)
    pointer("release")
    check("repeat-end", 20)
    pointer("press")
    pointer("release")
    check("blocked-high", 20)
    pointer("move", 180, 106)
    pointer("press")
    pointer("move", 230, 106)
    time.sleep(.65)
    pointer("release")
    check("outside", 18)
    assert value.set_current_value(11)
    check("snap", 12)
    key("Tab")
    eventually(lambda: node.get_state_set().contains(Atspi.StateType.FOCUSED), "Tab did not focus stepper")
    for name, expected in [("Up", 14), ("Down", 12), ("End", 20), ("Home", 0), ("Down", 0)]:
        key(name)
        check("blocked-low" if expected == 0 and name == "Down" else name, expected)
    assert value.set_current_value(10)
    check("restored", 10, True)
print(json.dumps(dict(backend=backend, scale=int(scale), name=node.get_name(), role=node.get_role_name(),
                      focused=node.get_state_set().contains(Atspi.StateType.FOCUSED), limits=limits, states=states), indent=2))
