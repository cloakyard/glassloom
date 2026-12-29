"""Measure bar positions and inspector accessibility on isolated X11 and Sway desktops."""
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
app.set_cache_mask(Atspi.Cache.NONE)
history = []
profile = os.environ.get("GLASS_EDGE_PROFILE")
labels = ({f"{k}{side}" for k in range(4) for side in ("Start", "End")} if profile else
          {"Details", "Top", "Resize inspector", "Glass strength", "Done", "Opaque"})


def controls():
    rows = []
    for node in descendants(app):
        name = node.get_name()
        if name not in labels:
            continue
        row = dict(name=name, role=node.get_role_name(),
                   focused=node.get_state_set().contains(Atspi.StateType.FOCUSED))
        if name == "Glass strength" and (v := node.get_value_iface()):
            row.update(value=v.get_current_value())
        if name == "Resize inspector" and (v := node.get_value_iface()):
            row.update(width=v.get_current_value(), minimum=v.get_minimum_value(),
                       maximum=v.get_maximum_value(), step=v.get_minimum_increment())
        rows.append(row)
    return rows


def sample(step, settle=.6):
    time.sleep(settle)
    visible_snapshot(backend, window, out / f"{step}.png")
    history.append(dict(step=step, controls=controls()))
    (out / "tree.json").write_text(json.dumps(history, indent=2) + "\n")


def key(code):
    name = code if len(code) == 1 or code == "space" else code.capitalize()
    subprocess.run(["wtype", "-k", name] if backend == "wayland" else ["xdotool", "key", name], check=True)


eventually(controls, "No bar controls")
with fixture_pointer(backend, float(scale), window) as pointer:
    pointer("move", 710, 300)
    if profile:
        for i in range(54):
            if i:
                key("n")
            if i % 27 in (0, 14, 20):
                time.sleep(.15)
                for x, y in ((64, 22), (64, 298), (192, 28), (192, 284),
                             (320, 36), (320, 292), (406, 64), (682, 64)):
                    pointer("move", 704-x if profile == "rtl" else x, y)
                    pointer("press")
                    pointer("release")
                pointer("move", 710, 300)
                key("f")
                for j in range(8):
                    if j:
                        key("tab")
                    key("space")
            sample(i, .18)
        sys.exit(0)
    insets = os.environ.get("GLASS_SAFE_AREA") == "1"
    sequence = "safe_area.steps" if insets else "scroll_bars.steps"
    for line in (Path(__file__).parents[1] / sequence).read_text().splitlines():
        step, *args = line.split(":")
        if len(args) == 1:
            key(args[0])
        elif args:
            pointer("move", *map(int, args[:2]))
            pointer("press")
            if len(args) == 4:
                pointer("move", *map(int, args[2:]))
            pointer("release")
            pointer("move", 710, 300)
        sample(step)
        if step == "inspect":
            # Change the actual slider, switch and edge-style control while
            # retaining the same scroll position and sample selection.
            for state, x, y in (("faint", 567, 153), ("dense", 673, 153),
                                ("opaque", 686, 190), ("transparent", 686, 190),
                                ("bounded", 620, 231), ("bare", 620, 231),
                                ("fade", 620, 231), ("reset", 620, 153)):
                pointer("move", x, y)
                pointer("press")
                pointer("release")
                pointer("move", 710, 300)
                sample(state)

    if insets:
        sys.exit(0)

    # The fixed bar must admit wheel movement while blocking clicks on
    # covered rows. Repeat with a variable-sized subtree and both axes.
    for step, axis in (("lazy", "v"), ("eager", "v"), ("eager-across", "h")):
        if step != "lazy":
            key("g" if step == "eager" else "a")
            sample(step+"-start")
        pointer("move", 30, 28)
        pointer("wheel", axis, 1)
        sample(step+"-wheel")
        pointer("wheel", axis, -1)
        sample(step+"-return")
