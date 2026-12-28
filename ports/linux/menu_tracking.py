"""Replay the 30 SwiftUI Layers stops plus AT-SPI activation in one Linux window."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, example_application, read_snapshot
from gi.repository import GLib
from pointer_fixture import fixture_pointer, snapshot


pid, backend, geometry, output = sys.argv[1:]
out = Path(output)
scale = int(os.environ["GLASS_SCALE"])
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)
steps = {}


def nodes():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    for node in descendants(app):
        node.clear_cache()
        yield node


def observe():
    controls = []
    status = None
    for node in nodes():
        role = node.get_role()
        if role == Atspi.Role.LABEL:
            text = node.get_text_iface()
            status = node.get_name() or (text and text.get_text(0, -1))
        if role in (Atspi.Role.BUTTON, Atspi.Role.MENU, Atspi.Role.MENU_ITEM):
            r = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            flags = node.get_state_set()
            control = dict(role=node.get_role_name(), name=node.get_name(),
                           rect=[v/scale for v in (r.x, r.y, r.width, r.height)],
                           focused=flags.contains(Atspi.StateType.FOCUSED),
                           selected=flags.contains(Atspi.StateType.SELECTED))
            if role != Atspi.Role.MENU:
                control.update(click_state(node))
            controls.append(control)
    return dict(status=status, controls=controls)


def record(name):
    time.sleep(.24)
    row = read_snapshot(observe)
    snapshot(backend, geometry, str(out/f"{name}.png"))
    steps[name] = row
    print(name, row["status"], [c["name"] for c in row["controls"] if c["focused"]],
          file=sys.stderr, flush=True)


def key(name):
    cmd = ["xdotool", "key", name] if backend == "x11" else ["wtype", "-P", name, "-s", "45", "-p", name]
    subprocess.run(cmd, check=True)


def focus_trigger():
    trigger = next(n for n in nodes() if n.get_role() == Atspi.Role.BUTTON and n.get_name() == "Layers")
    assert trigger.get_component_iface().grab_focus()


def invoke(label):
    item = next(n for n in nodes() if n.get_name() == label)
    iface = item.get_action_iface()
    index = next(i for i in range(iface.get_n_actions()) if iface.get_action_name(i) == "click")
    assert iface.do_action(index), label


with fixture_pointer(backend, scale, geometry) as pointer:
    def click(x=180, y=90):
        pointer("move", x, y)
        pointer("press", delay=.07)
        pointer("release")

    pointer("move", 20, 300, delay=1)
    focus_trigger()
    record("rest")
    click()
    record("opened")
    for name, action in (("first", "Down"), ("skip", "Down"), ("last", "Down"),
                         ("boundary", "Down"), ("up", "Up"), ("return", "Return")):
        key(action)
        record(name)
    click()
    record("reopen")
    pointer("move", 180, 170)
    record("hover")
    click(180, 170)
    record("selected")
    click()
    record("disabled-open")
    pointer("move", 180, 146)
    record("disabled-hover")
    click(180, 146)
    record("disabled-click")
    key("Escape")
    record("cancel")
    click()
    record("outside-open")
    click(40, 200)
    record("outside")
    focus_trigger()
    record("focus")
    for name, action in (("space", "space"), ("escape", "Escape"), ("again", "space"),
                         ("again-down", "Down"), ("again-return", "Return")):
        key(action)
        record(name)
    for leave in (False, True):
        click()
        time.sleep(.3)
        pointer("move", 180, 122)
        pointer("press")
        record("second-hold" if leave else "hold")
        if leave:
            for x in range(175, 74, -10):
                pointer("move", x, 122, delay=.018)
        else:
            for y in range(125, 206, 10):
                pointer("move", 180, y, delay=.018)
        record("leave" if leave else "drag")
        pointer("release")
        record("drop-outside" if leave else "release")
    key("Escape")
    record("finish")
    invoke("Layers")
    record("client-open")
    key("Down")
    key("Down")
    record("client-focus")
    key("Return")
    record("client-return")
    invoke("Layers")
    record("client-reopen")
    invoke("Depth contours")
    record("client-choose")

print(json.dumps(dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                      backend=backend, scale=scale, appearance=os.environ["GLASS_APPEARANCE"],
                      steps=steps)))
