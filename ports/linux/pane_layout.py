"""Replay the public examples on an isolated X11 or Sway desktop."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, visible_snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from pane_replay import replay

pid, factor, window, path, *display = sys.argv[1:]
backend = display[0] if display else "x11"
scale = float(factor)
out = Path(path)
name = os.environ["GLASS_PANE_LAYOUT"]
phase = os.environ["GLASS_PANE_PHASE"]
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)
history = {}


def resize(w, h):
    global window
    if backend == "x11":
        subprocess.run(["xdotool", "windowsize", "--sync", window, str(round(w*scale)), str(round(h*scale))], check=True)
    else:
        subprocess.run(["swaymsg", f"[pid={pid}] resize set width {w} px height {h} px"],
                       check=True, stdout=subprocess.DEVNULL)

        def bounds():
            rect = subprocess.check_output(
                ["jq", "-c", "--argjson", "pid", pid, '.. | objects | select(.pid? == $pid) | .rect'],
                input=subprocess.check_output(["swaymsg", "-rt", "get_tree"])).decode().strip()
            if rect:
                box = json.loads(rect)
                if (box["width"], box["height"]) == (w, h):
                    return rect

        window = eventually(bounds, f"Expected {w} × {h} client")
    time.sleep(.15)


def key(code):
    subprocess.run(["xdotool", "key", code] if backend == "x11" else
                   ["wtype", "-s", "70", "-k", code, "-s", "70"], check=True)


def sample(stage, mirrored):
    time.sleep(.25)
    visible_snapshot(backend, window, out/(stage+".png"))
    values, focused = {}, []
    for node in descendants(app):
        node.clear_cache()
        label = node.get_name()
        if node.get_role_name() == "separator":
            v = node.get_value_iface()
            assert label not in values
            values[label] = [v.get_current_value(), v.get_minimum_value(), v.get_maximum_value()]
        if node.get_state_set().contains(Atspi.StateType.FOCUSED):
            focused.append(label)
    history[stage] = dict(values=values, focused=focused)
    (out/"states.json").write_text(json.dumps(history, indent=2)+"\n")


if backend == "x11":
    subprocess.run(["xdotool", "windowmove", window, "0", "0"], check=True)
resize(720, 480 if name == "splits" else 400)
with fixture_pointer(backend, scale, lambda: window) as pointer:
    @contextmanager
    def drag(x, y, end_x, end_y):
        pointer("move", x, y)
        pointer("press")
        try:
            pointer("move", end_x, end_y)
            yield
        finally:
            pointer("release")
            pointer("move", 8, 8)

    def click(x, y):
        pointer("move", x, y)
        pointer("press")
        pointer("release")
        pointer("move", 8, 8)

    replay(name, phase, drag=drag, resize=resize, key=key, click=click, sample=sample)
