"""Check mixed text composition through Sway's text-input-v3 protocol."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time

from edit_input import TRIALS, observe, select
from atspi_fixture import eventually
from ime_fixture import committed, session
from pointer_fixture import fixture_pointer, visible_snapshot


def geometry():
    tree = subprocess.check_output(["swaymsg", "-t", "get_tree"])
    return subprocess.check_output(["jq", "-c", '.. | objects | select(.name? == "Trail notes") | .rect'],
                                   input=tree).decode().strip()


def trial(name, label, y, start, end):
    pointer("move", 74, y)
    pointer("press")
    pointer("release")

    pointer("move", 366, 27)  # Keep the cursor clear of both underlines.
    entry = select(app, label, start, end)
    for stage, action in (("selected", None), ("marked", "convert"), ("committed", "commit"),
                          ("undo", "z"), ("pre-cancel", "convert"), ("cancelled", "discard"),
                          ("redo", "y"), ("restored", "z")):
        if action in ("z", "y"):
            subprocess.run(["wtype", "-M", "ctrl", "-k", action, "-m", "ctrl"], check=True)
        elif action:
            send(action)
        time.sleep(.4)
        row = observe(entry, name, stage, start, "🌊東京湾")
        if stage == "marked":
            visible_snapshot("wayland", rect, folder / f"{name}.png")
        anchors = committed(folder)
        history.append(dict(row, rect=anchors[-1], commits=len(anchors)))
        (folder / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")


example, output = sys.argv[1:]
folder = Path(output)
history = []
with session(folder, example, "--study", "--mixed") as (app, send):
    rect = eventually(geometry, "Trail notes did not open")
    with fixture_pointer("wayland", int(os.environ["GLASS_SCALE"]), rect) as pointer:
        for args in TRIALS:
            trial(*args)

# Keep just the seat and input events needed to reproduce the hotplug check.
log = (folder / "window.log").read_text(errors="replace")
events = re.findall(r'(?:wl_seat[@#]\d+\.capabilities\(\d+\)|'
                    r'zwp_text_input_v3[@#]\d+\.(?:enter|destroy|preedit_string|commit_string)\(.*?\))', log)
(folder / "seat.txt").write_text("\n".join(events) + "\n")
