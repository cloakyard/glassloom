"""Drive nested GlassMenu panels in a fresh Linux window."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, eventually, example_application
from gi.repository import GLib
from pointer_fixture import fixture_pointer, visible_snapshot

pid, backend, geometry, output = sys.argv[1:]
out = Path(output)
scale = int(os.environ["GLASS_SCALE"])
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)
steps = {}


def wait_for_appearance():
    # The portal can have the requested theme before GPUI receives it.
    # Only gate the untimed resting capture. Never retry a command or test
    # the expected trigger pixels to decide when a frame is ready.
    expected = "menu appearance " + os.environ.get("GLASS_APPEARANCE", "light")
    for attempt in range(20):
        lines = (out/"window.log").read_text().splitlines()
        latest = next((line for line in reversed(lines) if line.startswith("menu appearance ")), None)
        if latest == expected:
            return
        if attempt == 0:
            visible_snapshot(backend, geometry, out/"rest-before-appearance.png")
        time.sleep(.1)
    raise AssertionError(("menu appearance did not settle", expected, latest))


def nodes():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    for node in descendants(app):
        node.clear_cache()
        yield node


def find(name):
    return next((n for n in nodes() if n.get_name() == name and
                 n.get_role() in (Atspi.Role.BUTTON, Atspi.Role.MENU_ITEM)), None)


def control(name):
    return eventually(lambda: find(name), f"missing {name}")


def click(name):
    iface = control(name).get_action_iface()
    index = next(i for i in range(iface.get_n_actions()) if iface.get_action_name(i) == "click")
    assert iface.do_action(index), name
    time.sleep(.16)


def key(name):
    args = ["xdotool", "key", name] if backend == "x11" else ["wtype", "-P", name, "-s", "45", "-p", name]
    subprocess.run(args, check=True)
    time.sleep(.13)


def rect(node):
    r = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
    return [v/scale for v in (r.x, r.y, r.width, r.height)]


def record(stage, last, result, image=False):
    def observed():
        items, menus, status, trigger = {}, [], None, False
        for node in nodes():
            role = node.get_role()
            if role == Atspi.Role.BUTTON and node.get_name() == "Layers":
                trigger = node.get_state_set().contains(Atspi.StateType.FOCUSED)
            elif role == Atspi.Role.LABEL:
                text = node.get_text_iface()
                status = node.get_name() or (text and text.get_text(0, -1))
            elif role == Atspi.Role.MENU:
                menus.append(node.get_name())
            elif role == Atspi.Role.MENU_ITEM:
                flags = node.get_state_set()
                items[node.get_name()] = dict(rect=rect(node),
                    description=node.get_description(),
                    focused=flags.contains(Atspi.StateType.FOCUSED),
                    expanded=flags.contains(Atspi.StateType.EXPANDED),
                    selected=flags.contains(Atspi.StateType.SELECTED), **click_state(node))
        return dict(items=items, menus=menus, status=status, trigger_focused=trigger)

    focus = {"parent": "Style", "child": "Ink", "grandchild": "Fine", "back": "Weight",
             "past": "Soundings", "preview": "Weight", "root": "Style", "prefix": "Soundings", "first": "Depth contours", "last": "Reset view",
             "cycle": "Soundings", "held": "Fine", "accessible": "Fine", "sibling": "Soundings", "dwell": "Soundings"}.get(stage)
    for attempt in range(18):
        data = observed()
        if attempt == 0:
            first = data
        if ((last is None and not data["items"] or last in data["items"]) and data["status"] == result
                and (not focus or data["items"].get(focus, {}).get("focused"))):
            break
        time.sleep(.1)
    else:
        raise AssertionError((stage, result, last, list(data["items"]), data["status"]))
    if first != data:
        data["early"] = first
    steps[stage] = data
    if image:
        time.sleep(.14)
        visible_snapshot(backend, geometry, out/f"{stage}.png")
    print(stage, data["menus"], [k for k, v in data["items"].items() if v["selected"]],
          data["status"], file=sys.stderr, flush=True)


with fixture_pointer(backend, scale, geometry) as pointer:
    def center(name):
        x, y, w, h = rect(control(name))
        return round(x+w/2), round(y+h/2)

    def move(name):
        pointer("move", *center(name), delay=.15)

    def cross(sibling):
        # Head toward the lower rows of the open Style panel. Send a real
        # intermediate motion event inside another root command.
        x, y, width, _ = rect(control("Style"))
        _, top, _, height = rect(control(sibling))
        dx = 1 if rect(control("Ink"))[0] > x else -1
        point = (round(x+width/2+dx*50), round(top+height/2))
        pointer("move", *point, delay=.08)
        return point

    control("Layers")
    pointer("move", 20, 300)
    time.sleep(.85)
    wait_for_appearance()
    record("rest", None, "None / 0", True)
    click("Layers")
    control("Style")
    key("Down")
    key("Down")
    record("parent", "Ink", "None / 0", True)
    key("Down")
    record("past", "Soundings", "None / 0", True)
    key("Up")
    key("Right")
    record("child", "Ink", "None / 0", True)
    key("Down")
    record("preview", "Fine", "None / 0", True)
    key("Right")
    record("grandchild", "Fine", "None / 0", True)
    if os.environ.get("GLASS_MENU_APPEARANCE"):
        print(json.dumps(steps))
        sys.exit(0)
    key("Escape")
    record("back", "Weight", "None / 0", True)
    key("Left")
    record("root", "Style", "None / 0", True)
    key("Return")
    key("Down")
    key("Right")
    key("Down")
    key("Return")
    record("keyboard", None, "Heavy / 1", True)
    key("space")
    control("Style")
    key("s")
    key("o")
    record("prefix", "Soundings", "Heavy / 1")
    key("Home")
    record("first", "Style", "Heavy / 1")
    key("End")
    record("last", "Style", "Heavy / 1")
    key("s")
    key("s")
    record("cycle", "Style", "Heavy / 1")
    key("Escape")
    move("Layers")
    pointer("press")
    move("Style")
    # Resolve both positions before the gesture. AT-SPI round trips must
    # not turn a drag into an unintentional pause on the intervening row.
    destination = center("Weight")
    crossing = cross("Unavailable")
    pointer("move", *destination, delay=.15)
    time.sleep(.32)
    record("diagonal", "Fine", "Heavy / 1")
    steps["diagonal"]["crossing"] = crossing
    move("Fine")
    record("held", "Fine", "Heavy / 1", True)
    pointer("release")
    record("drag", None, "Fine / 2", True)
    click("Layers")
    click("Style")
    click("Weight")
    record("accessible", "Fine", "Fine / 2")
    click("Heavy")
    record("invoked", None, "Heavy / 3")
    move("Layers")
    pointer("press")
    pointer("release")
    move("Style")
    move("Weight")
    move("Medium")
    pointer("press")
    pointer("release")
    record("disabled", "Medium", "Heavy / 3")
    move("Soundings")
    record("sibling", "Soundings", "Heavy / 3", True)
    move("Style")
    dwelling = cross("Soundings")
    time.sleep(.4)
    record("dwell", "Soundings", "Heavy / 3", True)
    steps["dwell"]["crossing"] = dwelling
    move("Style")
    control("Ink")
    pointer("move", 20, 300)
    pointer("press")
    pointer("release")
    record("outside", None, "Heavy / 3", True)

print(json.dumps(steps))
