"""Exercise switch gestures through the compositor and observe the host's AT-SPI value."""
import json
import os
import subprocess
import sys
import tempfile
import time

from atspi_fixture import Atspi, descendants, example_application
from gi.repository import GLib
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
context = GLib.MainContext.default()
rows = []


def capture_window():
    # The isolated Xvfb fixture never moves or resizes during a drag.
    # Launching ImageMagick for each frame can exhaust the 73 ms between
    # samples. Check the crop against the original window capture first.
    if backend == "x11":
        from PIL import Image, ImageGrab, features
        if features.check_feature("xcb"):
            info = subprocess.check_output(["xdotool", "getwindowgeometry", "--shell", geometry], text=True)
            rect = dict(line.split("=", 1) for line in info.splitlines())
            x, y, width, height = (int(rect[key]) for key in ("X", "Y", "WIDTH", "HEIGHT"))
            box = (x, y, x + width, y + height)

            def grab():
                return ImageGrab.grab(bbox=box, xdisplay="")

            with tempfile.TemporaryDirectory() as temp:
                path = f"{temp}/rest.png"
                snapshot(backend, geometry, path)
                with Image.open(path) as image:
                    if image.size == (width, height) and image.convert("RGB").tobytes() == grab().tobytes():
                        return lambda path: grab().save(path, compress_level=1)
    return lambda path: snapshot(backend, geometry, path)


capture = capture_window()


def record(name, start=None, delay=.32):
    if start is None:
        start = time.monotonic()
    time.sleep(max(0, start+delay-time.monotonic()))
    before = time.monotonic()
    capture(f"{out}/{name}.png")
    after = time.monotonic()
    while context.pending():
        context.iteration(False)
    nodes = [node for node in descendants(app) if node.get_name() == "Soundings"]
    assert len(nodes) == (0 if name == "remove" else 1), (name, len(nodes))
    row = dict(name=name, beginMs=round(1000*(before-start), 2), endMs=round(1000*(after-start), 2))
    if nodes:
        switch = nodes[0]
        assert switch.get_role() == Atspi.Role.TOGGLE_BUTTON
        actions = switch.get_action_iface()
        row.update(checked=switch.get_state_set().contains(Atspi.StateType.PRESSED),
                   click=bool(actions and actions.get_n_actions()))
    rows.append(row)


def key(name):
    cmd = ["xdotool", "key", name] if backend == "x11" else ["wtype", "-s", "50", "-P", name, "-s", "45", "-p", name]
    subprocess.run(cmd, check=True)


with fixture_pointer(backend, int(scale), geometry) as pointer:
    def press(x):
        pointer("move", x, 100)
        pointer("press")

    def drag(x, y=100):
        start = time.monotonic()
        pointer("move", x, y, delay=0)
        return start

    def release(name):
        pointer("release")
        record(name, delay=.78)

    if os.getenv("GLASS_SWITCH_SETTLE") == "1":
        # End over the destination thumb, including on clicks. Sway captures
        # the pointer, so comparisons must share the same final coordinate.
        for kind in ("click", "early", "turn", "late", "repeat"):
            for side, home, away in (("right", 170, 190), ("left", 190, 170)):
                click = kind in ("click", "repeat")
                press(away if click else home)
                time.sleep(.02 if click else .27)
                if not click:
                    drag(away)
                    time.sleep(.095 if kind == "early" else .23)
                if kind == "turn":
                    drag(home)
                    time.sleep(.065)
                start = time.monotonic()
                pointer("release", delay=0)
                for ms in (120, 600, 1000):
                    record(f"{kind}-{side}-{ms}", start, ms/1000)
                if kind == "turn":
                    press(away)
                    release("reset-"+side)
    else:
        # Travel in both directions while the binding remains off.
        press(172)
        record("lift", delay=.95)
        for name, x in [("right", 190), ("left", 170)]:
            start = drag(x)
            for i, offset in enumerate((.085, .158, .31, .76)):
                record(f"{name}-{i}", start, offset)
        release("returned")
        press(172)
        time.sleep(.32)
        record("early", drag(190), .115)
        record("reverse", drag(170), .75)
        release("canceled")
        press(172)
        record("vertical", drag(172, 50))
        release("outside")
        press(172)
        record("beyond", drag(225))
        release("drag-on")
        press(188)
        time.sleep(.31)
        record("early-off", drag(170), .10)
        release("off-again")
        for name, shortcut in [("strict", "d"), ("replaced", "r"), ("restore", "f"), ("finish", "f")]:
            press(172)
            record(name+"-drag", drag(190), .38)
            key(shortcut)
            record("remove" if shortcut == "r" else name+"-disabled")
            if name in ("restore", "replaced"):
                key("e")
                record(name+"-back")
            release(name+"-release")
            if name in ("strict", "finish"):
                key("e")
                record(name+"-back")
            if name in ("restore", "finish"):
                press(188)
                release(name+"-reset")
        key("s")
        press(172)
        record("still-held")
        record("still-on", drag(190))
        release("still-release")
        key("s")
        press(188)
        release("fresh")
        record("idle", delay=.5)
print(json.dumps(dict(backend=backend, scale=int(scale), events=rows), indent=2))
