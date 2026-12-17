"""Exercise both Waypoints dividers and observe recovery in an isolated X11 window."""
import json
import subprocess
import sys
import time
from pathlib import Path

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, snapshot
from PIL import Image

pid, scale, window, directory = sys.argv[1:]
out = Path(directory)
app = example_application(int(pid))
scale = float(scale)
records = {}


def sample(stage):
    time.sleep(.32)
    path = out / (stage + ".png")
    incomplete = out / (stage + "-before-paint.png")

    def painted():
        # A larger X11 surface can briefly contain the old frame and a
        # black extension. Preserve the first sample. Never send another
        # event to prompt a redraw, or wait for a particular layout to pass.
        snapshot("x11", window, path)
        with Image.open(path) as frame:
            rgb = frame.convert("RGB")
            if rgb.getpixel((frame.width-1, round(90*scale))) != (0, 0, 0):
                return True
        if not incomplete.exists():
            path.rename(incomplete)
        return False

    eventually(painted, "Unpainted window edge after " + stage)
    values, buttons, focused = {}, [], []
    for node in descendants(app):
        node.clear_cache()
        name = node.get_name()
        role = node.get_role_name()
        if role == "separator":
            v = node.get_value_iface()
            values[name] = [v.get_current_value(), v.get_minimum_value(), v.get_maximum_value()]
        elif role == "button":
            buttons.append(name)
        if node.get_state_set().contains(Atspi.StateType.FOCUSED):
            focused.append(name)
    records[stage] = dict(values=values, buttons=buttons, focused=focused)


def send(*args):
    subprocess.run(["xdotool", *args], check=True)
    time.sleep(.1)


def size(width):
    send("windowsize", "--sync", window, str(round(width*scale)), str(round(440*scale)))


def drag(start, end, cancel=False):
    with fixture_pointer("x11", scale, window) as pointer:
        pointer("move", start, 140)
        pointer("press")
        pointer("move", end, 140, delay=.2)
        if cancel:
            sample("dragging")
            send("key", "Escape")
        pointer("release")
        pointer("move", 10, 10)


def visible():
    path = out / "ready.png"
    snapshot("x11", window, path)
    with Image.open(path) as image:
        return image.convert("L").getextrema() != (0, 0)


# Without a window manager X11 can center the client partly off the 2× screen.
send("windowmove", window, "0", "0")
size(840)
eventually(visible, "The window did not paint before the first drag")
sample("initial")
drag(181, 205)
sample("widen")
drag(445, 497, True)
sample("cancelled")
send("key", "Right")
sample("step")
size(320)
sample("compact")
send("key", "2")
sample("pages")
send("key", "3")
sample("note")
send("key", "1")
with fixture_pointer("x11", scale, window) as pointer:
    for stage in ("journal", "entry"):
        pointer("move", 160, 271)
        pointer("press")
        pointer("release")
        pointer("move", 10, 10)
        sample(stage)
size(480)
sample("pair")
size(840)
sample("restored")
send("key", "r")
sample("mirrored")
drag(634, 634)
send("key", "Left")
sample("rtl-step")
(out/"states.json").write_text(json.dumps(records,indent=2)+"\n")
print("Recorded", len(records), "navigation states at", scale)
