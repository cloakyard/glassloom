"""Replay synthetic text inside the disposable compositor, with its own system clipboard."""
import json
import secrets
import subprocess
import sys
from pathlib import Path

from atspi_fixture import Atspi, descendants, example_application
from gi.repository import GLib
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, directory, study = sys.argv[1:]
out = Path(directory)
keys = {"left": "Left", "right": "Right", "tab": "Tab", "enter": "Return", "backspace": "BackSpace"}


def send(action):
    *modifiers, key = action.split("-")
    modifiers = ["ctrl" if m in ("mod", "alt") else m for m in modifiers]
    if key == "delete":
        key = "Delete"
    if key == "digit":
        key = secrets.choice("1234")
    key = keys.get(key, key)
    if backend == "x11":
        cmd = ["xdotool", "key", "+".join([*modifiers, key])]
    else:
        cmd = ["wtype", "-s", "100"]
        for modifier in modifiers:
            cmd.extend(["-M", modifier])
        cmd.extend(["-P", key, "-s", "60", "-p", key])
        for modifier in reversed(modifiers):
            cmd.extend(["-m", modifier])
    subprocess.run(cmd, check=True)


app = example_application(int(pid))
context = GLib.MainContext.default()


def accessibility(sample=None):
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
                assert set(Atspi.Text.get_text(text, 0, -1) or "") <= set("•●*"), "Password visible over AT-SPI"
        result[key] = dict(role=node.get_role_name(), label_matches=node.get_name() == label,
                           focused=node.get_state_set().contains(Atspi.StateType.FOCUSED),
                           text_interface=bool(text))
        if not secure and text:
            value = Atspi.Text.get_text(text, 0, -1)
            assert value in ("", "l", "la", "lak", "lake", "lakek", "lakeke",
                             "lake ", "lake l", "lake la", "lake lak", "lake lake", "lake k") or value == sample
            result[key].update(value=value, caret=Atspi.Text.get_caret_offset(text), selections=[
                [r.start_offset, r.end_offset] for i in range(Atspi.Text.get_n_selections(text))
                for r in [Atspi.Text.get_selection(text, i)]])
    return result


if study == "typography":
    family, = [line.removeprefix("fields family ") for line in (out/"window.log").read_text().splitlines()
               if line.startswith("fields family ")]
    (out/"font.txt").write_text(family+"\n")

tree = {}
states = []
with fixture_pointer(backend, int(scale), geometry) as pointer:
    for line in Path(f"/study/reference/interaction/{study}.steps").read_text().splitlines():
        name, *args = line.split()
        sample = None
        if args and args[0] == "sample":
            sample = args[1].replace("_", " ")
            send("mod-a")
            if backend == "x11":
                subprocess.run(["xdotool", "type", "--delay", "24", "--", sample], check=True)
            else:
                subprocess.run(["wtype", "-d", "24", "--", sample], check=True)
            send("mod-a")
        elif len(args) == 3:
            action, x, end = args[0], int(args[1]), int(args[2])
            if action == "drag":
                pointer("move", x, 83)
                pointer("press")
                pointer("move", (x+end)//2, 83)
                pointer("move", end, 83)
                pointer("release")
            else:
                pointer("move", x, end)
                for _ in range({"double": 2, "triple": 3}[action]):
                    pointer("press")
                    pointer("release")
        elif len(args) == 2:
            pointer("move", *map(int, args))
            pointer("press", delay=.065)
            pointer("release")
        elif args:
            send(args[0])
        pointer("move", 6, 190, delay=.3)
        snapshot(backend, geometry, out/(name+".png"))
        tree[name] = accessibility(sample)
        log = (out/"window.log").read_text().splitlines()
        state = next(s.removeprefix("fields state ") for s in reversed(log) if s.startswith("fields state "))
        states.append(name+" "+state)
        if study == "fields" and name == "two-words":
            node, = [n for n in descendants(app) if n.get_role() == Atspi.Role.ENTRY]
            text = node.get_text_iface()
            for step, action in [("ax-select", lambda: Atspi.Text.add_selection(text, 0, 4)),
                                 ("ax-caret", lambda: Atspi.Text.set_caret_offset(text, 9))]:
                assert action(), step
                pointer("move", 6, 190, delay=.3)
                snapshot(backend, geometry, out/(step+".png"))
                tree[step] = accessibility()
(out/"states.txt").write_text("\n".join(states)+"\n")
(out/"accessibility.json").write_text(json.dumps(tree, indent=2)+"\n")
