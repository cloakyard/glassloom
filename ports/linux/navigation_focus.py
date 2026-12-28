"""Replay the first two stack pushes using AT-SPI and Space."""
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

from atspi_fixture import Atspi, GLib, descendants, eventually, example_application
from pointer_fixture import snapshot

pid, backend, scale, geometry, directory = sys.argv[1:]
out = Path(directory)
app = example_application(int(pid))
context = GLib.MainContext.default()
states = []


def controls():
    while context.pending():
        context.iteration(False)
    return [node for node in descendants(app) if node.get_role() == Atspi.Role.PUSH_BUTTON and node.get_name()]


def record(step):
    time.sleep(.34)
    values = []
    for node in eventually(controls, "Missing navigation buttons"):
        node.clear_cache()
        flags = node.get_state_set().contains
        values.append(dict(name=node.get_name(), role=node.get_role_name(),
                           enabled=flags(Atspi.StateType.ENABLED), focused=flags(Atspi.StateType.FOCUSED)))
    print(step, values, flush=True)
    states.append(dict(step=step, controls=values))
    snapshot(backend, geometry, out / (step + ".png"))


def focus(name):
    node, = [c for c in controls() if c.get_name() == name]
    assert node.get_component_iface().grab_focus(), name


def space():
    command = ["xdotool","key","space"] if backend == "x11" else ["wtype","-P","space","-s","80","-p","space"]
    subprocess.run(command, check=True)


# The AT-SPI tree can precede the first Vulkan presentation. Allow the
# desktop to finish opening before beginning the settled focus replay.
time.sleep(1)
record("root")
for target, heading, result in [("Open album", "focus-open", "opened"),
                                ("View photo", "focus-photo", "photo"),
                                ("Back", "focus-back", "back")]:
    focus(target)
    record(heading)
    space()
    record(result)
space()
record("closed")
log = (out/"window.log").read_text().splitlines()
events = [s.removeprefix("navigation event ") for s in log if s.startswith("navigation event ")]
report = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"],backend=backend,
              scale=int(scale),states=states,events=events)
(out/"access.json").write_text(json.dumps(report,indent=2)+"\n")
