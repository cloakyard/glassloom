"""Drive two windows of the public library example on the isolated compositor."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from gi.repository import GLib
from PIL import Image
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, output = sys.argv[1:]
scale, out = int(scale), Path(output)
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)

def nodes(root):
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    for node in descendants(root):
        node.clear_cache()
        yield node


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def windows():
    if backend == "x11":
        return {wid: wid for wid in command("xdotool", "search", "--onlyvisible", "--name", "^Place Library$").split()}
    tree = json.loads(command("swaymsg", "-t", "get_tree"))
    def visit(node):
        if node.get("pid") == int(pid) and node.get("name") == "Place Library":
            yield str(node["id"]), json.dumps(node["rect"])
        for child in node["nodes"] + node["floating_nodes"]:
            yield from visit(child)
    return dict(visit(tree))


def resize(wid, width):
    if backend == "x11":
        command("xdotool", "windowsize", "--sync", wid, str(width*scale), str(400*scale))
    else:
        command("swaymsg", f"[con_id={wid}] resize set width {width} px height 400 px")
    time.sleep(.3)


def key(name):
    if backend == "x11":
        command("xdotool", "key", name)
    elif name == "shift+F10":
        command("wtype", "-M", "shift", "-k", "F10", "-m", "shift")
    elif name == "ctrl+f":
        command("wtype", "-s", "100", "-M", "ctrl", "-k", "f", "-m", "ctrl", "-s", "100")
    else:
        command("wtype", "-s", "100", "-k", name, "-s", "100")


def ax_windows():
    return [app.get_child_at_index(i) for i in range(app.get_child_count())]


def text(node):
    interface = node.get_text_iface()
    return node.get_name() or (interface.get_text(0, -1) if interface else "")


def button(root, name):
    return next(n for n in nodes(root) if n.get_role() == Atspi.Role.PUSH_BUTTON and n.get_name() == name)


def press(root, name):
    action = button(root, name).get_action_iface()
    assert action.do_action(0), name
    time.sleep(.24)


def rect(node):
    r = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
    return [r.x/scale, r.y/scale, r.width/scale, r.height/scale]


states = []
def snap(state, wid, root):
    time.sleep(.25)
    geometry = windows()[wid]
    path = out/(state+".png")
    first = out/(state+"-first.png")
    for attempt in range(16):
        snapshot(backend, geometry, str(path))
        with Image.open(path) as image:
            if image.convert("L").getextrema() != (0, 0):
                if attempt == 0:
                    first.unlink(missing_ok=True)
                break
        if attempt == 0:
            path.rename(first)
        time.sleep(.15)
    else:
        raise AssertionError((wid, state, "window stayed black"))
    with Image.open(path) as image:
        size = [n/scale for n in image.size]
    entries = list(nodes(root))
    texts = [dict(names=[text(n)], rect=rect(n)) for n in entries if n.get_role() == Atspi.Role.LABEL]
    buttons = {}
    for name in ("Previous", "Next", "New Window"):
        b = button(root, name)
        actions = b.get_action_iface()
        buttons[name] = dict(rect=rect(b), enabled=b.get_state_set().contains(Atspi.StateType.ENABLED),
                             actions=[actions.get_action_name(i) for i in range(actions.get_n_actions())] if actions else [])
    focus = next((n for n in entries if n.get_state_set().contains(Atspi.StateType.FOCUSED)), None)
    states.append(dict(state=state, windows=len(windows()), window=wid, size=size, scale=scale, buttons=buttons,
                       text=texts, focusedRole=focus.get_role_name() if focus else "", focusedName=[focus.get_name()] if focus else []))


original, = windows()
root, = eventually(ax_windows, "No accessible library window")
resize(original, 680)
if os.environ.get("GLASS_LIBRARY_ACTIONS") == "1":
    def record(name):
        time.sleep(.45)
        path = out/(name+".png")
        snapshot(backend, windows()[original], str(path))
        with Image.open(path) as image:
            size = [v/scale for v in image.size]
        entries = list(nodes(root))
        elements = [dict(role=n.get_role_name(), names=[text(n)], rect=rect(n))
                    for n in entries if n.get_component_iface()]
        focus = next((n for n in entries if n.get_state_set().contains(Atspi.StateType.FOCUSED)), None)
        states.append(dict(state=name, elements=elements, size=size, scale=scale,
                           focusedRole=focus.get_role_name() if focus else "",
                           focusedNames=[text(focus)] if focus else []))
        (out/"observations.json").write_text(json.dumps(dict(backend=backend,
            appearance=os.environ["GLASS_APPEARANCE"], states=states), indent=2)+"\n")

    with fixture_pointer(backend, scale, windows()[original]) as pointer:
        def click_row(right=False, y=202):
            pointer("move", 60, y)
            pointer("right-press" if right else "press")
            pointer("right-release" if right else "release")
            time.sleep(.25)

        def open_item(label, y=202):
            click_row(True,y)
            item = eventually(lambda: next((n for n in nodes(root) if n.get_role() == Atspi.Role.MENU_ITEM
                                            and n.get_name() == label), None), "Missing " + label)
            assert item.get_action_iface().do_action(0)
            time.sleep(.45)

        click_row()
        record("selected")
        open_item("Mark for review…", 170)
        record("other-alert")
        key("Escape")
        record("other-cancel")
        click_row(True)
        record("menu")
        key("Escape")
        record("menu-cancel")
        key("shift+F10")
        record("keyboard-menu")
        key("Down")
        key("Return")
        record("keyboard-result")
        key("Escape")
        time.sleep(.45)
        open_item("Mark for review…")
        record("alert")
        key("Escape")
        record("alert-cancel")
        open_item("Mark for review…")
        key("Return")
        record("reviewed")
        open_item("Remove place…")
        record("confirmation")
        click_row(False,170)
        record("outside")
        key("Escape")
        record("confirmation-cancel")
        open_item("Remove place…")
        key("Return")
        record("confirmation-return")
        key("Escape")
        time.sleep(.45)
        open_item("Remove place…")
        x,y,width,height = rect(button(root,"Remove"))
        pointer("move", round(x+width/2), round(y+height/2))
        pointer("press")
        pointer("release")
        record("removed")
        key("Down")
        record("navigate")
    sys.exit(0)

snap("wide", original, root)
press(root, "Next")
snap("next", original, root)
with fixture_pointer(backend, scale, windows()[original]) as pointer:
    pointer("move", 60, 202)
    pointer("press")
    pointer("release")
snap("row", original, root)
key("Down")
snap("down", original, root)
press(root, "Previous")
snap("previous", original, root)
resize(original, 500)
snap("narrow", original, root)
key("ctrl+f")
key("p")
snap("filtered", original, root)
key("Tab")
snap("tab", original, root)
press(root, "Next")
snap("pine", original, root)
press(root, "New Window")
second, = eventually(lambda: set(windows())-{original}, "New window did not open")
other = eventually(lambda: next((w for w in ax_windows() if w != root), None), "Missing second accessible window")
snap("second", second, other)
press(other, "Next")
press(other, "Next")
snap("second-changed", second, other)
if backend == "x11":
    command("xdotool", "windowactivate", "--sync", second, "key", "alt+F4")
else:
    command("swaymsg", f"[con_id={second}] kill")
eventually(lambda: set(windows()) == {original}, "Second window did not close")
snap("restored", original, root)
resize(original, 680)
snap("wide-again", original, root)
(out/"observations.json").write_text(json.dumps(dict(backend=backend, appearance=os.environ["GLASS_APPEARANCE"], states=states), indent=2)+"\n")
