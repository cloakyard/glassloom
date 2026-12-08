"""Replay synthetic text inside the disposable compositor, with its own system clipboard."""
import json
import secrets
import subprocess
import sys
from pathlib import Path

from atspi_fixture import Atspi, descendants, example_application
from gi.repository import GLib
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, directory = sys.argv[1:]
out = Path(directory)
keys = {"left": "Left", "right": "Right", "tab": "Tab", "enter": "Return", "backspace": "BackSpace"}


def send(action):
    modifier, _, key = action.rpartition("-")
    if modifier == "mod":
        modifier = "ctrl"
    if key == "digit":
        key = secrets.choice("1234")
    key = keys.get(key, key)
    if backend == "x11":
        cmd = ["xdotool", "key", (modifier+"+" if modifier else "")+key]
    else:
        cmd = ["wtype", "-s", "100"]
        if modifier:
            cmd.extend(["-M", modifier])
        cmd.extend(["-P", key, "-s", "60", "-p", key])
        if modifier:
            cmd.extend(["-m", modifier])
    subprocess.run(cmd, check=True)


app = example_application(int(pid))
context = GLib.MainContext.default()


def accessibility():
    while context.pending():
        context.iteration(False)
    result = {}
    for node in descendants(app):
        node.clear_cache()
        role = node.get_role()
        if role not in (Atspi.Role.ENTRY, Atspi.Role.PASSWORD_TEXT, Atspi.Role.TEXT):
            continue
        secure = role == Atspi.Role.PASSWORD_TEXT
        label = "Enter password" if secure else "Enter name"
        key = "password" if secure else "name"
        assert key not in result, "Duplicate field"
        # Keep raw accessibility values out of reports and failure messages.
        text = node.get_text_iface()
        if secure:
            assert not node.get_description(), "Unexpected password description"
            if text:
                assert set(text.get_text(0, -1) or "") <= set("•●*"), "Password visible over AT-SPI"
        result[key] = dict(role=node.get_role_name(), label_matches=node.get_name() == label,
                           focused=node.get_state_set().contains(Atspi.StateType.FOCUSED),
                           text_interface=bool(text))
    return result


tree = {}
states = []
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for line in Path("/study/reference/interaction/fields.steps").read_text().splitlines():
        name, *args = line.split()
        if len(args) == 2:
            pointer("move", *map(int, args))
            pointer("press", delay=.065)
            pointer("release")
        elif args:
            send(args[0])
        pointer("move", 6, 190, delay=.3)
        snapshot(backend, geometry, out/(name+".png"))
        tree[name] = accessibility()
        log = (out/"window.log").read_text().splitlines()
        state = next(s.removeprefix("fields state ") for s in reversed(log) if s.startswith("fields state "))
        states.append(name+" "+state)
(out/"states.txt").write_text("\n".join(states)+"\n")
(out/"accessibility.json").write_text(json.dumps(tree, indent=2)+"\n")
