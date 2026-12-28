"""Exercise actual children of GlassStack and GlassLayers in a disposable desktop."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from atspi_fixture import Atspi, GLib, descendants, eventually, example_application
from pointer_fixture import snapshot

pid, backend, scale, geometry, out, mode = sys.argv[1:]
assert mode in ("fields", "switches")
fields = mode == "fields"
app = example_application(int(pid))
context = GLib.MainContext.default()
states = []


def key(name, shift=False):
    if backend == "x11":
        command = ["xdotool", "key", ("shift+" if shift else "") + name]
    else:
        command = ["wtype", "-s", "100"]
        if shift:
            command += ["-M", "shift"]
        command += ["-P", name, "-s", "60", "-p", name]
        if shift:
            command += ["-m", "shift"]
    subprocess.run(command, check=True)


def controls():
    while context.pending():
        context.iteration(False)
    roles = (Atspi.Role.ENTRY, Atspi.Role.TEXT) if fields else (Atspi.Role.TOGGLE_BUTTON,)
    nodes = [node for node in descendants(app) if node.get_role() in roles]
    return nodes if len(nodes) == 2 else None


def snap(step):
    time.sleep(.32)
    rows = []
    for node in eventually(controls, "Missing stack children"):
        node.clear_cache()
        state = node.get_state_set().contains
        rect = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
        value = (Atspi.Text.get_text(node.get_text_iface(), 0, -1) or "" if fields
                 else str(int(state(Atspi.StateType.PRESSED))))
        assert value in ("", "a", "b", "1", "0")
        rows.append(dict(name=node.get_name(), role=node.get_role_name(), value=value,
                         enabled=state(Atspi.StateType.ENABLED), focused=state(Atspi.StateType.FOCUSED),
                         bounds=[rect.x, rect.y, rect.width, rect.height]))
    states.append(dict(step=step, controls=rows))
    snapshot(backend, geometry, Path(out)/(step+".png"))


snap("initial")
if fields:
    key("Tab")
    snap("focus-first")
    key("a")
    snap("type-first")
    key("Tab")
    snap("tab")
    key("b")
    snap("type-second")
    key("Tab", shift=True)
    snap("backtab")
else:
    for i in (0, 1):
        iface = controls()[i].get_action_iface()
        click, = [index for index in range(iface.get_n_actions()) if iface.get_action_name(index) == "click"]
        assert iface.do_action(click)
        snap("press-" + str(i))
    key("Tab")
    snap("tab")
    key("space")
    snap("space")
    key("Tab", shift=True)
    snap("backtab")
data = dict(backend=backend, scale=int(scale), fields=fields, states=states,
            appearance=os.environ["GLASS_APPEARANCE"], os=platform.freedesktop_os_release()["PRETTY_NAME"])
(Path(out)/"panel.json").write_text(json.dumps(data, indent=2)+"\n")
