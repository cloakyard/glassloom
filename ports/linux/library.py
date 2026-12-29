"""Drive two windows of the public library example on the isolated compositor."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, eventually, example_application
from gi.repository import GLib
from PIL import Image
from pointer_fixture import fixture_pointer, snapshot, visible_snapshot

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


def windows(title="Place Library"):
    if backend == "x11":
        result = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^" + title + "$"], text=True, stdout=subprocess.PIPE)
        if result.returncode not in (0, 1):
            result.check_returncode()
        return {wid: wid for wid in result.stdout.split()}
    tree = json.loads(command("swaymsg", "-t", "get_tree"))
    def visit(node):
        if node.get("pid") == int(pid) and node.get("name") == title:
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
    elif name.startswith("ctrl+"):
        letter = name.split("+")[1]
        command("wtype", "-s", "100", "-M", "ctrl", "-k", letter, "-m", "ctrl", "-s", "100")
    else:
        command("wtype", "-s", "100", "-k", name, "-s", "100")


def ax_windows():
    return [app.get_child_at_index(i) for i in range(app.get_child_count())]


def text(node):
    interface = node.get_text_iface()
    return node.get_name() or (Atspi.Text.get_text(interface, 0, -1) if interface else "")


def button(root, name):
    return next(n for n in nodes(root) if n.get_role() == Atspi.Role.PUSH_BUTTON and n.get_name() == name)


def press(root, name):
    action = button(root, name).get_action_iface()
    assert action.do_action(0), name
    time.sleep(.24)


def rect(node):
    r = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
    return [r.x/scale, r.y/scale, r.width/scale, r.height/scale]


def capture_window(state, geometry):
    path = out / (state + ".png")
    if backend == "x11" and os.environ.get("GLASS_LIBRARY_SETTINGS") == "link":
        # Use the client rectangle so a window manager's frame is excluded.
        from grid_panel import client_origin
        from PIL import ImageGrab
        x, y = client_origin(geometry)
        sizes = dict(row.split("=", 1) for row in command("xdotool", "getwindowgeometry",
                                                        "--shell", geometry).splitlines())
        bbox = x, y, x + int(sizes["WIDTH"]), y + int(sizes["HEIGHT"])
        ImageGrab.grab(bbox=bbox, xdisplay=os.environ["DISPLAY"]).convert("RGB").save(path)
        return path
    if state != "second" or backend != "x11":
        return visible_snapshot(backend, geometry, path)
    # X11 may initially expose part of the first window surrounded by black
    # in the second client's buffer. Wait for paint at the far detail edge,
    # keeping the original frame for diagnosis. This replay is untimed.
    for attempt in range(16):
        snapshot(backend, geometry, str(path))
        with Image.open(path) as image:
            if image.convert("L").getpixel((image.width-40*scale, image.height-40*scale)):
                return path
        if not attempt:
            path.rename(out / "second-unpainted.png")
        time.sleep(.15)
    raise AssertionError("Second library window never presented the detail area")


states = []
def snap(state, wid, root):
    time.sleep(.25)
    path = capture_window(state, windows()[wid])
    with Image.open(path) as image:
        size = [n/scale for n in image.size]
    entries = list(nodes(root))
    texts = [dict(names=[text(n)], rect=rect(n)) for n in entries if n.get_role() == Atspi.Role.LABEL]
    buttons = {}
    for name in ("Previous", "Next", "New Window"):
        b = button(root, name)
        buttons[name] = dict(rect=rect(b), **click_state(b))
    focus = next((n for n in entries if n.get_state_set().contains(Atspi.StateType.FOCUSED)), None)
    states.append(dict(state=state, windows=len(windows()), window=wid, size=size, scale=scale, buttons=buttons,
                       text=texts, focusedRole=focus.get_role_name() if focus else "", focusedName=[focus.get_name()] if focus else []))


def replay_settings(original, root):
    title = "Library Settings"
    states = []

    libraries = [root]

    def opened():
        wid, = eventually(lambda: windows(title), "Settings did not open")
        panel = eventually(lambda: next((w for w in ax_windows() if w not in libraries), None), "No accessible Settings window")
        return wid, panel

    def active():
        if backend == "x11":
            return subprocess.check_output(["xdotool", "getactivewindow"], text=True).strip()
        tree = json.loads(subprocess.check_output(["swaymsg", "-t", "get_tree"]))
        def visit(node):
            if node.get("focused"):
                return str(node["id"])
            return next((wid for child in node["nodes"] + node["floating_nodes"] if (wid := visit(child))), None)
        return visit(tree)

    def record(state, wid, window, name):
        time.sleep(.45)
        assert active() == wid, (state, active(), wid)
        capture_window(state, windows(name)[wid])
        entries = list(nodes(window))
        focus = next((n.get_role_name() for n in entries if n.get_state_set().contains(Atspi.StateType.FOCUSED)), "")
        states.append(dict(state=state, title=name, window=wid, windows=len(windows()) + len(windows(title)),
                           labels=[text(n) for n in entries], focusedRole=focus, scale=scale))
        if os.environ.get("GLASS_LIBRARY_SETTINGS") in ("fast-close", "link"):
            entry, = [n for n in entries if n.get_role_name() == "entry"]
            states[-1]["entry"] = Atspi.Text.get_text(entry.get_text_iface(), 0, -1)
            if os.environ["GLASS_LIBRARY_SETTINGS"] == "link" and name == "Place Library":
                link = button(window, "Open Settings")
                states[-1]["link"] = dict(role=link.get_role_name(), rect=rect(link), **click_state(link))
            with Image.open(out / (state + ".png")) as image:
                states[-1]["size"] = [n / scale for n in image.size]
        (out/"observations.json").write_text(json.dumps(dict(backend=backend, appearance=os.environ["GLASS_APPEARANCE"],
                                                             states=states), indent=2) + "\n")

    def new_library():
        press(root, "New Window")
        second, = eventually(lambda: set(windows()) - {original}, "No second library")
        other = eventually(lambda: next((w for w in ax_windows() if w != root), None), "No accessible second library")
        libraries.append(other)
        return second, other

    if os.environ.get("GLASS_LIBRARY_SETTINGS") == "link":
        key("ctrl+f")
        time.sleep(.2)
        key("p")
        record("filtered", original, root, "Place Library")
        press(root, "Open Settings")
        wid, panel = opened()
        record("linked", wid, panel, title)
        key("ctrl+a")
        for letter in "atlas":
            key(letter)
        record("edited", wid, panel, title)
        if backend == "x11":
            command("xdotool", "windowactivate", "--sync", original)
        else:
            command("swaymsg", f"[con_id={original}] focus")
        record("owner", original, root, "Place Library")
        press(root, "Open Settings")
        record("reused", wid, panel, title)
        key("ctrl+w")
        eventually(lambda: not windows(title), "Settings did not close")
        record("returned", original, root, "Place Library")
        key("z")
        record("guard", original, root, "Place Library")
        press(root, "Open Settings")
        wid, panel = opened()
        record("reopened", wid, panel, title)
        key("ctrl+w")
        eventually(lambda: not windows(title), "Reopened Settings did not close")
        record("closed", original, root, "Place Library")
        return

    if os.environ.get("GLASS_LIBRARY_SETTINGS") == "fast-close":
        # X11 can expose accessible controls before the initial Lake frame.
        # Wait for that presentation before sending input. Do not retry any
        # post-input frame until it matches the state we hope to see.
        capture_window("initial", windows()[original])
        key("ctrl+f")
        key("p")
        eventually(lambda: any(text(n) == "1 place" for n in nodes(root)), "Filter did not settle")
        press(root, "Next")
        record("selected", original, root, "Place Library")
        resize(original, 580)
        record("compact", original, root, "Place Library")
        for index, profile in enumerate(("atlas", "shore")):
            if index == 0:
                key("ctrl+comma")
            else:
                press(root, "Open Settings")
            wid, panel = opened()
            record(("opened", "reopened")[index], wid, panel, title)
            # One invocation and no sleeps between the last letter and close.
            # The compositor can still split delivery across dispatch turns.
            if backend == "x11":
                command("xdotool", "key", "--delay", "0", "ctrl+a", *profile, "ctrl+w")
            else:
                command("wtype", "-M", "ctrl", "-k", "a", "-m", "ctrl", profile,
                        "-M", "ctrl", "-k", "w", "-m", "ctrl")
            eventually(lambda: not windows(title), "Settings did not close")
            record(("returned", "restored")[index], original, root, "Place Library")
            key("z")
            record(("guard", "second-guard")[index], original, root, "Place Library")
            if index == 0:
                resize(original, 680)
                record("expanded", original, root, "Place Library")
        key("ctrl+f")
        key("ctrl+a")
        key("k")
        record("refocused", original, root, "Place Library")
        return

    if os.environ.get("GLASS_LIBRARY_SETTINGS") == "return":
        key("ctrl+f")
        key("p")
        record("first-filtered", original, root, "Place Library")
        second, other = new_library()
        key("ctrl+f")
        key("l")
        key("a")
        record("second-filtered", second, other, "Place Library")
        key("ctrl+comma")
        wid, panel = opened()
        record("settings", wid, panel, title)
        key("ctrl+w")
        eventually(lambda: not windows(title), "Settings did not close")
        record("second-return", second, other, "Place Library")
        key("z")
        record("second-typed", second, other, "Place Library")
        key("ctrl+f")
        key("ctrl+a")
        key("k")
        record("second-refocused", second, other, "Place Library")
        key("ctrl+w")
        eventually(lambda: second not in windows(), "Second library did not close")
        record("first-return", original, root, "Place Library")
        key("z")
        record("first-typed", original, root, "Place Library")
        return

    key("ctrl+f")
    record("library", original, root, "Place Library")
    key("ctrl+comma")
    wid, panel = opened()
    record("opened", wid, panel, title)
    key("ctrl+comma")
    key("ctrl+comma")
    record("reused", wid, panel, title)
    key("ctrl+a")
    for letter in "atlas":
        key(letter)
    with fixture_pointer(backend, scale, windows(title)[wid]) as pointer:
        def bounds(label, roles):
            entries = list(nodes(panel))
            return rect(next(n for n in entries if n.get_name() == label and n.get_role_name() in roles))
        for label, roles in [("Show previews", ("toggle button", "check box", "switch")), ("Large", ("radio button",))]:
            x, y, width, height = bounds(label, roles)
            pointer("move", round(x + width/2), round(y + height/2))
            pointer("press")
            pointer("release")
        x, y, width, height = bounds("Glass strength", ("slider",))
        pointer("move", round(x + width/2), round(y + height/2))
        pointer("press")
        for i in range(1, 7):
            pointer("move", round(x + width/2 + (width/2 - 2)*i/6), round(y + height/2))
            if i == 3:
                record("tracking", wid, panel, title)
        pointer("release")
    record("edited", wid, panel, title)
    key("ctrl+w")
    eventually(lambda: not windows(title), "Settings did not close")
    record("returned", original, root, "Place Library")
    key("p")
    record("typed", original, root, "Place Library")
    key("ctrl+f")
    key("p")
    record("refocused", original, root, "Place Library")
    press(root, "Open Settings")
    wid, panel = opened()
    record("linked", wid, panel, title)
    key("ctrl+w")
    eventually(lambda: not windows(title), "Reopened Settings did not close")
    record("closed", original, root, "Place Library")
    second, other = new_library()
    record("second", second, other, "Place Library")
    press(other, "Open Settings")
    wid, panel = opened()
    record("second-link", wid, panel, title)
    key("ctrl+w")
    eventually(lambda: not windows(title), "Settings did not close from second library")
    record("second-return", second, other, "Place Library")


original, = windows()
root, = eventually(ax_windows, "No accessible library window")
resize(original, 680)
if os.environ.get("GLASS_LIBRARY_TOOLBAR_MOTION") == "1":
    from toolbar_motion import record
    record(backend, scale, lambda: windows()[original], rect(button(root, "Next")),
           rect(button(root, "Previous")), out, os.environ["GLASS_APPEARANCE"])
    sys.exit(0)

if os.environ.get("GLASS_LIBRARY_SETTINGS") in ("1", "return", "fast-close", "link"):
    replay_settings(original, root)
    sys.exit(0)

if os.environ.get("GLASS_LIBRARY_ACTIONS") == "1":
    settling = []
    def record(name):
        started = time.monotonic()
        time.sleep(.45)
        path = out/(name+".png")
        snapshot(backend, windows()[original], str(path))
        if os.environ.get("GLASS_LIBRARY_SETTLING") and name in ("reviewed", "removed", "navigate"):
            for deadline in (0, 1, 2):
                sample = name if not deadline else f"{name}-{deadline}s"
                if deadline:
                    time.sleep(max(0, started + deadline - time.monotonic()))
                    snapshot(backend, windows()[original], str(out/(sample + ".png")))
                settling.append(dict(state=sample, elapsed_ms=round(1000 * (time.monotonic()-started))))
            (out/"settling.json").write_text(json.dumps(dict(backend=backend, scale=scale, appearance=os.environ["GLASS_APPEARANCE"],
                cpu_quota=os.environ["GLASS_LIBRARY_SETTLING"], states=settling), indent=2)+"\n")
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

    # X11 can expose the tree and accept the resize before the first
    # presentation. Preserve a black initial frame and start the row replay
    # on a visible window. Keep every post-input checkpoint at its usual time.
    capture_window("initial", windows()[original])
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
