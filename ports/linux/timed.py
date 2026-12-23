"""Drive real timed indicators, including a stepped bar without a redraw from its spinner."""
import json
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, example_application
from gi.repository import GLib
from indicator_fixture import settled_bar
from pointer_fixture import snapshot

pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
context = GLib.MainContext.default()
samples = {}


def press(key):
    args = ["xdotool", "key", key] if backend == "x11" else ["wtype", "-s", "60", "-P", key, "-s", "60", "-p", key]
    subprocess.run(args, check=True)
    return time.monotonic()


def capture(name, start, offset):
    time.sleep(max(0, start + offset - time.monotonic()))
    before = time.monotonic()
    path = f"{out}/{name}.png"
    if name == "known":
        settled_bar(backend, geometry, path, 25)
    else:
        snapshot(backend, geometry, path)
    while context.pending():
        context.iteration(False)
    row = {}
    for node in descendants(app):
        label = node.get_name()
        if label not in {"Download", "Sync", "Capacity", "Reserve"}:
            continue
        assert label not in row
        busy = node.get_state_set().contains(Atspi.StateType.INDETERMINATE)
        numeric = "Value" in node.get_interfaces()
        assert busy != numeric
        value = node.get_value_iface() if numeric else None
        row[label] = dict(role=node.get_role_name(), busy=busy,
                          value=value.get_current_value() if value else None)
    samples[name] = dict(nodes=row, seconds=before-start, readEnd=time.monotonic()-start)


capture("known", press("2"), .65)
for phase, key in [("up", "t"), ("down", "d"), ("stepped", "s")]:
    start = press(key)
    for i, offset in enumerate((.2, .7, 1.2, 1.7, 2.15, 2.7)):
        capture(f"{phase}-{i}", start, offset)
capture("restart", press("t"), .78)
start = press("3")
capture("interrupt", start, .25)
capture("idle", start, 2.1)
print(json.dumps(dict(backend=backend, scale=int(scale), samples=samples), indent=2, sort_keys=True))
