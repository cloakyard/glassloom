"""Read AT-SPI and capture the actual X11/Wayland window across changes of progress mode."""
import json
import subprocess
import sys
import time
from atspi_fixture import Atspi, descendants, example_application
from gi.repository import GLib
from indicator_fixture import settled_bar
from pointer_fixture import snapshot

app = example_application(int(sys.argv[1]))
names = {"Download", "Sync", "Capacity", "Reserve"}
rows = {}


def readings():
    row = {}
    for node in descendants(app):
        name = node.get_name()
        if name not in names:
            continue
        assert name not in row, name
        busy = node.get_state_set().contains(Atspi.StateType.INDETERMINATE)
        value = node.get_value_iface() if not busy else None
        row[name] = dict(role=node.get_role_name(), busy=busy, value=value.get_current_value() if value else None,
                         interfaces=sorted(node.get_interfaces()))
    return row


if len(sys.argv) == 2:
    print(json.dumps(readings()))
    sys.exit()

pid, backend, scale, geometry, out = sys.argv[1:]
for phase, key in [("known", "2"), ("waiting", "w"), ("reduced", "r"), ("resume", "w"),
                   ("half", "3"), ("restart", "w"), ("finished", "End")]:
    args = ["xdotool", "key", key] if backend == "x11" else ["wtype", "-s", "60", "-P", key, "-s", "60", "-p", key]
    subprocess.run(args, check=True)
    time.sleep(.65 if phase == "known" else .25)
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    row = json.loads(subprocess.check_output([sys.executable, __file__, pid]))
    # A long-lived client must see the same interfaces as a fresh connection.
    previous = readings()
    assert row == previous, (phase, row, previous)
    assert row.keys() == names, row
    rows[phase] = row
    for i in range(3):
        path = f"{out}/{phase}-{i}.png"
        if phase == "known" and i == 0:
            settled_bar(backend, geometry, path, 25)
        else:
            snapshot(backend, geometry, path)
        if i < 2:
            time.sleep(.18)
print(json.dumps(dict(backend=backend, scale=int(scale), clientsAgree=True, phases=rows), indent=2, sort_keys=True))
