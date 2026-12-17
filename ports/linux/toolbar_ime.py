"""Send preedit and commits through Sway and read the app's text-input-v3 requests."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import visible_snapshot

example, root = sys.argv[1:]
assert os.environ["WLR_BACKENDS"] == "headless"
root = Path(root)
binary = os.environ["GLASS_FIXTURE_IME"]
history = []
title = '[title="^Adaptive toolbar$"]'


def geometry():
    tree = subprocess.check_output(["swaymsg", "-t", "get_tree"])
    return subprocess.check_output(["jq", "-c", '.. | objects | select(.name? == "Adaptive toolbar") | .rect'],
                                   input=tree).decode().strip()


def committed():
    # A set_cursor_rectangle request only takes effect at the next commit.
    log = (root / "window.log").read_text(errors="replace")
    events = re.findall(r'zwp_text_input_v3[@#]\d+\.(set_cursor_rectangle|commit)\(([-\d, ]*)\)', log)
    pending = None
    anchors = []
    for action, args in events:
        if action == "set_cursor_rectangle":
            pending = [int(x) for x in args.split(",")]
        elif pending:
            anchors.append(pending)
            pending = None
    return anchors


def sample(name):
    time.sleep(.5)
    rect = geometry()
    # Each step changes the text or the window dimensions. The compositor
    # may still show the previous frame after the text client has replied.
    path = root / f"{name}.png"
    previous = (root / (history[-1]["step"] + ".png")).read_bytes() if history else None
    for attempt in range(8):
        visible_snapshot("wayland", rect, path)
        if path.read_bytes() != previous:
            break
        if attempt == 0:
            path.rename(root / f"{name}-stale.png")
        time.sleep(.15)
    else:
        raise AssertionError(f"No new frame after {name}")
    nodes = list(descendants(app))
    entry, = [n for n in nodes if n.get_name() == "Find places" and n.get_role_name() == "entry"]
    text = entry.get_text_iface()
    anchors = committed()
    assert anchors, "Missing committed text-input-v3 cursor rectangle"
    time.sleep(.2)
    assert anchors == committed(), (name, "extra cursor commit while idle")
    history.append(dict(step=name, width=json.loads(rect)["width"],
                        text=Atspi.Text.get_text(text, 0, -1), caret=Atspi.Text.get_caret_offset(text),
                        focused=entry.get_state_set().contains(Atspi.StateType.FOCUSED),
                        options=[n.get_name() for n in nodes if n.get_role_name() == "list item"],
                        rect=anchors[-1], commits=len(anchors)))
    (root / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")


with subprocess.Popen([binary], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as ime:
    assert ime.stdout.readline().strip() == "ready"
    # Register the input method before Sway assigns keyboard focus.
    with (root / "window.log").open("w") as log, subprocess.Popen(
        [example, "--search-study"], env={**os.environ, "WAYLAND_DEBUG": "client"},
        stdout=log, stderr=subprocess.STDOUT
    ) as process:
        try:
            app = example_application(process.pid)
            app.set_cache_mask(Atspi.Cache.NONE)
            eventually(geometry, "Toolbar window did not open")
            subprocess.run(["swaymsg", title, "focus"], check=True)
            for step in ("seed", "mark", "compact", "narrow", "restore", "convert", "commit", "cancel", "discard", "undo", "redo"):
                width = {"compact": 240, "narrow": 180, "restore": 640}.get(step)
                if width:
                    subprocess.run(["swaymsg", title, "resize", "set", "width", str(width), "px"], check=True)
                elif step in ("undo", "redo"):
                    subprocess.run(["wtype", "-M", "ctrl", "-k", "z" if step == "undo" else "y", "-m", "ctrl"], check=True)
                else:
                    print(step, file=ime.stdin, flush=True)
                    assert ime.stdout.readline().strip() == "ok", step
                sample(step)
        finally:
            process.terminate()
    ime.stdin.close()
    assert ime.wait(timeout=3) == 0
