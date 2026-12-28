"""Inspect all AT-SPI peers while the keyboard changes decorative artwork."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from atspi_fixture import Atspi, GLib, eventually, example_application, read_snapshot
from pointer_fixture import visible_snapshot


def tree(node):
    node.clear_cache()
    states = node.get_state_set()
    actions = node.get_action_iface()
    return dict(role=node.get_role_name(), name=node.get_name(),
                focusable=states.contains(Atspi.StateType.FOCUSABLE),
                focused=states.contains(Atspi.StateType.FOCUSED),
                active=states.contains(Atspi.StateType.ACTIVE),
                actions=[actions.get_action_name(i) for i in range(actions.get_n_actions())] if actions else [],
                children=[tree(node.get_child_at_index(i)) for i in range(node.get_child_count())])


def key(name):
    cmd = (["xdotool", "key", name] if backend == "x11" else
           ["wtype", "-s", "100", "-P", name, "-s", "60", "-p", name])
    subprocess.run(cmd, check=True)
    time.sleep(.45)


def read_tree():
    while context.pending():
        context.iteration(False)
    root = read_snapshot(lambda: tree(application))
    return root if root["children"] else None


pid, backend, geometry, out, example = sys.argv[1:]
application = example_application(int(pid))
context = GLib.MainContext.default()
frames = []
for step, symbol in (("initial", None), ("tab", "Tab"), ("changed", "c")):
    if symbol:
        key(symbol)
    visible_snapshot(backend, geometry, Path(out) / f"{step}.png")
    frames.append(dict(step=step, tree=eventually(read_tree, "AT-SPI application lacks a window")))
data = dict(backend=backend, example=example, appearance=os.environ["GLASS_APPEARANCE"],
            scale=int(os.environ["GLASS_SCALE"]), os=platform.freedesktop_os_release()["PRETTY_NAME"],
            architecture=platform.machine(), states=frames)
(Path(out)/"tree.json").write_text(json.dumps(data, indent=2)+"\n")
