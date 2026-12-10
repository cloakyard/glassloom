"""Play the same sidebar edits, clicks and arrows in a disposable Linux window."""
from pathlib import Path
import json
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from gi.repository import GLib
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, directory = sys.argv[1:]
app = example_application(int(pid))
if backend == "wayland":
    # Keep pointer coordinates intact but let Sway hide its sprite before each still.
    subprocess.run(["swaymsg", "seat", "seat0", "hide_cursor", "100"],
                   check=True, stdout=subprocess.DEVNULL)
output = Path(directory)
steps = Path("/study/reference/interaction/sidebar.steps").read_text().splitlines()
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for step in steps:
        name, *args = step.split(":")
        if len(args) == 2:
            pointer("move", int(args[0]), int(args[1]))
            pointer("press")
            pointer("release")
        elif len(args) == 1:
            key = args[0].capitalize() if len(args[0]) > 1 else args[0]
            if backend == "x11":
                subprocess.run(["xdotool", "key", key], check=True)
            else:
                subprocess.run(["wtype", "-P", key, "-s", "70", "-p", key], check=True)
        time.sleep(.28)
        snapshot(backend, geometry, str(output/(name+".png")))


def nodes():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    for item in descendants(app):
        item.clear_cache()
        if item.get_name() in ("Design", "Icons", "Expand Design", "Collapse Design"):
            yield item


def describe(item):
    has = item.get_state_set().contains
    return dict(name=item.get_name(), role=item.get_role_name(), selected=has(Atspi.StateType.SELECTED),
                expanded=has(Atspi.StateType.EXPANDED), focused=has(Atspi.StateType.FOCUSED))


report = {"before": [describe(n) for n in nodes()]}
print("Sidebar accessibility", report, flush=True)
for label, name in [("Design", "ax-open"), ("Icons", "ax-select")]:
    def target():
        for node in nodes():
            if node.get_name() not in (label, "Expand "+label):
                continue
            if label == "Design" and node.get_role() != Atspi.Role.PUSH_BUTTON:
                continue
            actions = node.get_action_iface()
            if actions and actions.get_n_actions():
                return actions
    action = eventually(target, "Missing accessible action for "+label)
    assert action.do_action(0)
    time.sleep(.35)
    snapshot(backend, geometry, str(output/(name+".png")))
    report[name] = [describe(n) for n in nodes()]
(output/"access.json").write_text(json.dumps(report, indent=2)+"\n")
