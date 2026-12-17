"""Exercise both Waypoints dividers and observe recovery on isolated X11 and Sway desktops."""
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, snapshot
from preferences_orca import announcements
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from waypoints_replay import replay

pid, scale, window, directory, *display = sys.argv[1:]
backend = display[0] if display else "x11"
out = Path(directory)
app = example_application(int(pid))
scale = float(scale)
records = {}
last_row = None
last_layout = None


def pane_layout(strip):
    # Measure the midpoints between broad flat fills. A focus highlight
    # grows equally on both sides and must not count as a resize.
    fills = [color for count, color in strip.getcolors(strip.width) if count > 80*scale]
    pixels = [strip.getpixel((x, 0)) for x in range(strip.width)]
    fills.sort(key=pixels.index)
    edges = [(len(pixels)-pixels[::-1].index(left)+pixels.index(right))/2
             for left, right in zip(fills, fills[1:])]
    return strip.width, fills, edges


def changed(layout):
    if not last_layout or layout[:2] != last_layout[:2]:
        return True
    return any(abs(a-b) > 1 for a, b in zip(layout[2], last_layout[2], strict=True))


def sample(stage):
    global last_row, last_layout
    layout = None
    path = out / (stage + ".png")
    initial = out / (stage + "-first.png")
    previous = None
    first = None
    reason = None

    def painted():
        nonlocal previous, first, reason, layout
        snapshot(backend, window, path)
        with Image.open(path) as frame:
            y = round(90*scale)
            strip = frame.crop((0, y, frame.width, y+1)).convert("RGB")
            row = strip.tobytes()
            layout = pane_layout(strip)
        # An AT-SPI value can lead presentation by a frame. Every action
        # except a stale release changes the pane strip. Wait for two
        # identical samples without assuming where any divider should land.
        if first is None:
            first = row
            if row[-3:] == bytes(3):
                reason = "black edge"
            elif row == last_row and stage != "late-release":
                reason = "previous layout"
            initial.write_bytes(path.read_bytes())
        stable = row == previous and row[-3:] != bytes(3)
        previous = row
        return stable and (changed(layout) or stage == "late-release")

    eventually(painted, "Window did not settle after " + stage)
    last_row = previous
    last_layout = layout
    if first == last_row:
        initial.unlink()
    elif not reason:
        reason = "intermediate layout"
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
    records[stage] = dict(values=values, buttons=buttons, focused=focused, earlyFrame=reason)


def key(name):
    if backend == "x11":
        subprocess.run(["xdotool", "key", name], check=True)
    else:
        subprocess.run(["wtype", "-s", "100", "-k", name, "-s", "100"], check=True)
    time.sleep(.1)


def size(width):
    global window
    if backend == "x11":
        subprocess.run(["xdotool", "windowsize", "--sync", window,
                        str(round(width*scale)), str(round(440*scale))], check=True)
    else:
        # A floating Sway window can move when resized. Wait for the new
        # client rectangle before mapping pointer and screenshot coordinates.
        subprocess.run(["swaymsg", f"[pid={pid}] resize set width {width} px height 440 px"],
                       stdout=subprocess.DEVNULL, check=True)

        def resized():
            tree = subprocess.check_output(["swaymsg", "-rt", "get_tree"])
            rect = subprocess.check_output(
                ["jq", "-c", "--argjson", "pid", pid,
                 '.. | objects | select(.pid? == $pid and .name == "Waypoints") | .rect'],
                input=tree).decode().strip()
            if rect:
                bounds = json.loads(rect)
                if (bounds["width"], bounds["height"]) == (width, 440):
                    return rect

        window = eventually(resized, f"Missing Waypoints surface at {width} × 440")
    time.sleep(.1)


@contextmanager
def drag(start, end):
    with fixture_pointer(backend, scale, window) as pointer:
        pointer("move", start, 140)
        pointer("press")
        try:
            pointer("move", end, 140, delay=.2)
            yield
        finally:
            pointer("release")
            pointer("move", 10, 10)


def tap(x, y):
    with fixture_pointer(backend, scale, window) as pointer:
        pointer("move", x, y)
        pointer("press")
        pointer("release")
        pointer("move", 10, 10)


def set_pages(value):
    pages, = [n for n in descendants(app) if n.get_name() == "Resize pages"]
    assert pages.get_value_iface().set_current_value(value)


def visible():
    path = out / "ready.png"
    snapshot(backend, window, path)
    with Image.open(path) as image:
        return image.convert("L").getextrema() != (0, 0)


# Without a window manager X11 can center the client partly off the 2× screen.
if backend == "x11":
    subprocess.run(["xdotool", "windowmove", window, "0", "0"], check=True)
size(840)
eventually(visible, "The window did not paint before the first drag")
with announcements(backend, out, key, executable=os.getenv("GLASS_WAYPOINTS_ORCA")) as starts:
    # Attribute each reader utterance to the action that preceded the
    # corresponding observation, including focus deferred until layout.
    start = datetime.now()

    def record(stage):
        global start
        if starts is not None:
            starts[stage] = start
        sample(stage)
        if starts is not None:
            time.sleep(.4)
            start = datetime.now()

    replay(size, key, drag, tap, set_pages, record)
(out/"states.json").write_text(json.dumps(records, indent=2)+"\n")
print("Recorded", len(records), "navigation states at", scale)
