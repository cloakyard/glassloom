"""Exercise the visible conditional Group with desktop keys and a live AT-SPI client."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, example_application, read_snapshot
from gi.repository import GLib
from pointer_fixture import snapshot


pid, backend, geometry, output = sys.argv[1:]
out = Path(output)
scale = int(os.environ["GLASS_SCALE"])
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)


def observe():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    tree = []
    for node in descendants(app):
        node.clear_cache()
        item = dict(role=node.get_role_name(), name=node.get_name(), children=node.get_child_count())
        if node.get_role() == Atspi.Role.CHECK_BOX:
            r = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            flags = node.get_state_set()
            item.update(rect=[v/scale for v in (r.x, r.y, r.width, r.height)],
                        focused=flags.contains(Atspi.StateType.FOCUSED),
                        checked=flags.contains(Atspi.StateType.CHECKED),
                        enabled=flags.contains(Atspi.StateType.ENABLED))
            item.update(click_state(node))
        tree.append(item)
    return tree


def key(name):
    if backend == "x11":
        cmd = ["xdotool", "key", name]
    elif name == "shift+Tab":
        cmd = ["wtype", "-M", "shift", "-k", "Tab", "-m", "shift"]
    else:
        cmd = ["wtype", "-P", name, "-s", "45", "-p", name]
    subprocess.run(cmd, check=True)


steps = []
names = ("start first-on next second-on outside omit back out reinsert empty alone "
         "outside-on restored prev reverse normal first wrap-back wrap-next").split()
keys = [None, *"space Tab space Tab 1 shift+Tab Tab 2 0 Tab space 2 shift+Tab r n shift+Tab shift+Tab Tab".split()]
time.sleep(1)
for name, action in zip(names, keys, strict=True):
    if action:
        key(action)
    time.sleep(.2)
    tree = read_snapshot(observe)
    snapshot(backend, geometry, str(out / f"{name}.png"))
    steps.append(dict(step=name, key=action, tree=tree))
    print(name, [c["name"] for c in tree if c.get("focused")], file=sys.stderr, flush=True)

print(json.dumps(dict(backend=backend, scale=scale, theme=os.environ["GLASS_APPEARANCE"],
                      os=platform.freedesktop_os_release()["PRETTY_NAME"],
                      arch=platform.machine(), steps=steps)))
