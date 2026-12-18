"""Observe keyboard focus from a separate AT-SPI client during toolbar reflow."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, visible_snapshot

pid, scale, window, out, *display = sys.argv[1:]
backend = display[0] if display else "x11"
out = Path(out)
app = example_application(int(pid))


def controls():
    nodes = []
    for node in descendants(app):
        role = node.get_role_name()
        if role not in ("entry", "text", "label", "static", "push button", "button", "menu item", "menu", "radio button", "list item"):
            continue
        states = node.get_state_set()
        nodes.append(dict(label=node.get_name(), role=role,
                          enabled=states.contains(Atspi.StateType.ENABLED),
                          focused=states.contains(Atspi.StateType.FOCUSED)))
        if role in ("radio button", "list item"):
            state = Atspi.StateType.CHECKED if role == "radio button" else Atspi.StateType.SELECTED
            nodes[-1]["chosen"] = states.contains(state)
        if role in ("entry", "text") and node.get_name() == "Find places":
            text = node.get_text_iface()
            nodes[-1].update(value=Atspi.Text.get_text(text, 0, -1),
                             caret=Atspi.Text.get_caret_offset(text),
                             selections=[[r.start_offset, r.end_offset]
                                         for i in range(Atspi.Text.get_n_selections(text))
                                         for r in [Atspi.Text.get_selection(text, i)]])
    return nodes


eventually(controls, "No toolbar controls")
history = []
study = next((s for s in ("search", "direction", "bidi", "captions") if os.getenv(f"GLASS_TOOLBAR_{s.upper()}") == "1"), "focus")
steps = f"toolbar_{study}.steps"
with fixture_pointer(backend, float(scale), window) if study in ("direction", "search") else nullcontext() as pointer:
    for line in (Path(__file__).parents[1] / steps).read_text().splitlines():
        step, *keys = line.split(":")
        if step.startswith("act-"):
            label = {"act-all": "All", "act-lake": "Lake"}[step]
            node, = [n for n in descendants(app) if n.get_name() == label
                     and n.get_role_name() in ("radio button", "list item")]
            assert node.get_action_iface().do_action(0), label
        elif len(keys) == 2:
            pointer("move", *map(int, keys))
            pointer("press")
            pointer("release")
        elif keys and keys[0].startswith("ctrl-"):
            key = {"ctrl-pageup": "Prior", "ctrl-pagedown": "Next"}[keys[0]]
            command = (["wtype", "-M", "ctrl", "-k", key, "-m", "ctrl"] if backend == "wayland"
                       else ["xdotool", "key", f"ctrl+{key}"])
            subprocess.run(command, check=True)
        elif keys and keys[0].startswith("shift-"):
            key = keys[0].removeprefix("shift-").capitalize()
            command = (["wtype", "-M", "shift", "-k", key, "-m", "shift"] if backend == "wayland"
                       else ["xdotool", "key", f"shift+{key}"])
            subprocess.run(command, check=True)
        elif keys:
            key = keys[0]
            key = {"space": "space", "enter": "Return"}.get(key, key if len(key) == 1 else key.capitalize())
            command = ["wtype", "-k", key] if backend == "wayland" else ["xdotool", "key", key]
            subprocess.run(command, check=True)
        time.sleep(.32)
        state = dict(step=step)
        if step in ("start", "all"):
            # First activation and first popup may include shader compilation.
            # Retain both observations without another input or forced repaint.
            visible_snapshot(backend, window, str(out / f"{step}-early.png"))
            state["early"] = controls()
            time.sleep(1)
        visible_snapshot(backend, window, str(out / f"{step}.png"))
        state["controls"] = controls()
        history.append(state)
        (out / "tree.json").write_text(json.dumps(history, indent=2) + "\n")
