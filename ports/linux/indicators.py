"""Drive the example through its host keys and read all four AT-SPI values."""
import json
import subprocess
import sys
import time
from atspi_fixture import descendants, eventually, example_application
from indicator_fixture import settled_bar

pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
names = ("Download", "Sync", "Capacity", "Reserve")
nodes = eventually(lambda: [n for n in descendants(app) if n.get_name() in names] or None, "No indicators")
assert len(nodes) == 4, [(n.get_name(), n.get_role_name()) for n in nodes]
rows = []
for index, (key, percent) in enumerate(zip(("Home", "1", "2", "3", "4", "5", "End", "6", "Home", "7", "8", "Home"),
                                           (0, 1, 25, 50, 73, 99, 100, 37, 0, 73, 25, 0), strict=True)):
    args = ["xdotool", "key", key] if backend == "x11" else ["wtype", "-s", "80", "-P", key, "-s", "60", "-p", key]
    subprocess.run(args, check=True)
    row = {}
    for node in nodes:
        value = node.get_value_iface()
        name = node.get_name()
        assert value, (name, node.get_role_name())
        eventually(lambda: abs(value.get_current_value()-percent/100) < 1e-6, f"{name} failed at {percent}")
        row[name] = dict(role=node.get_role_name(), value=value.get_current_value(),
                         min=value.get_minimum_value(), max=value.get_maximum_value())
    # Read the target first, then compare the settled 500 ms fill.
    time.sleep(.65)
    settled_bar(backend, geometry, f"{out}/frame-{index}.png", percent)
    rows.append(row)
print(json.dumps(dict(backend=backend, scale=int(scale), frames=rows), indent=2, sort_keys=True))
