"""Move once into a revealing submenu and hold position until the accessibility check."""
from pathlib import Path
import json
import subprocess
import sys
import time

from atspi_fixture import Atspi, GLib, descendants, eventually, example_application
from grid_panel import client_origin
from pointer_fixture import visible_snapshot

pid, _, window, location = sys.argv[1:]
out = Path(location)
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)


def state():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    menus, selected, focused, rects = [], [], [], {}
    status = None
    for node in descendants(app):
        node.clear_cache()
        role = node.get_role()
        label = node.get_name()
        if role == Atspi.Role.LABEL:
            status = label or node.get_text_iface().get_text(0, -1)
        elif role == Atspi.Role.MENU:
            menus.append(label)
        elif role in (Atspi.Role.BUTTON, Atspi.Role.MENU_ITEM):
            bounds = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            rects[label] = [bounds.x, bounds.y, bounds.width, bounds.height]
            flags = node.get_state_set()
            if flags.contains(Atspi.StateType.SELECTED):
                selected.append(label)
            if flags.contains(Atspi.StateType.FOCUSED):
                focused.append(label)
    return dict(menus=menus, selected=selected, focused=focused, rects=rects, status=status)


def center(name):
    x, y, width, height = eventually(lambda: state()["rects"].get(name), "Missing " + name)
    return [round(x + width/2), round(y + height/2)]


def move(point):
    subprocess.run(["xdotool", "mousemove", "--window", window, *map(str, point)], check=True)


def position():
    lines = subprocess.check_output(["xdotool", "getmouselocation", "--shell"], text=True)
    location = dict(line.split("=", 1) for line in lines.splitlines())
    x, y = client_origin(window)
    return [int(location["X"])-x, int(location["Y"])-y]


def click(point):
    move(point)
    time.sleep(.05)
    subprocess.run(["xdotool", "click", "1"], check=True)
    time.sleep(.17)


outside = [20, 300]
trigger = center("Layers")
# Calibrate the target from this actual popup, before the timed gesture.
click(trigger)
style = center("Style")
sibling = center("Soundings")
move(style)
time.sleep(.48)
weight = center("Weight")
click(outside)
records = []
for name, dwell in (("fast", 75), ("edge", 150), ("settled", 470), ("leave", 75)):
    click(trigger)
    assert center("Style") == style
    move(style)
    start = time.perf_counter()
    time.sleep(dwell / 1000)
    move(weight)
    arrival = time.perf_counter()
    if name == "leave":
        # A stale target must not displace a newer root hover.
        time.sleep(.025)
        move(sibling)
    hold = time.perf_counter()
    initial = position()
    time.sleep(.85)
    final = position()
    end = time.perf_counter()
    observed = state()
    visible_snapshot("x11", window, out / (name + ".png"))
    click(outside)
    closed = state()
    records.append(dict(name=name, target_ms=dwell, measured_ms=round((arrival-start)*1000, 2),
                        hold_ms=round((end-hold)*1000, 2), initial=initial, final=final,
                        observed=observed, closed=closed))
print(json.dumps(dict(style=style, weight=weight, sibling=sibling, trigger=trigger, records=records)))
