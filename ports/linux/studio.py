"""Exercise desktop examples on a private X11 or Wayland display."""
import json
from contextlib import nullcontext
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, example_application
from gi.repository import GLib
from PIL import Image, ImageChops
from pointer_fixture import fixture_pointer, visible_snapshot

pid, backend, scale, out = sys.argv[1:]
pid, scale, out = int(pid), int(scale), Path(out)
app = example_application(pid)
app.set_cache_mask(Atspi.Cache.NONE)
study = "folio" if os.getenv("GLASS_FOLIO") == "1" else "studio"
if os.getenv("GLASS_DAYBREAK") == "1":
    study = "daybreak"
if os.getenv("GLASS_GROUPED_FORM") == "1":
    study = "preferences"
if os.getenv("GLASS_MATERIAL") == "1":
    study = "material"
if os.getenv("GLASS_LIGHTBOX") == "1":
    study = "lightbox"
if os.getenv("GLASS_POSTCARD") == "1":
    study = "postcard"
if os.getenv("GLASS_DISPATCH") == "1":
    study = "dispatch"
if os.getenv("GLASS_ATLAS") == "1":
    study = "atlas"
if os.getenv("GLASS_QUILL") == "1":
    study = "quill"
if os.getenv("GLASS_ALMANAC") == "1":
    study = "almanac"
preferences_focus = study == "preferences" and os.getenv("GLASS_PREFERENCES_FOCUS") == "1"
availability = preferences_focus and os.getenv("GLASS_PREFERENCES_AVAILABILITY") == "1"
trace = "preferences-focus" if preferences_focus else study
if availability:
    trace = "preferences-availability"
steps = [line.split(":") for line in (Path(__file__).parents[1] / (trace + ".steps")).read_text().splitlines()]
titles = {line[1] for line in steps}


def command(*args):
    return subprocess.check_output(args, text=True).strip()


urgent = set()


def windows():
    urgent.clear()
    visible = {}
    if backend == "x11":
        ids = command("xdotool", "search", "--onlyvisible", "--name", "^(" + "|".join(sorted(titles)) + ")$")
        for wid in ids.split():
            visible[wid] = (command("xdotool", "getwindowname", wid), wid)
        return command("xdotool", "getactivewindow"), visible
    active = None
    def visit(node):
        nonlocal active
        if node.get("pid") == pid and node.get("name") in titles:
            wid = str(node["id"])
            visible[wid] = (node["name"], json.dumps(node["rect"]))
            if node.get("urgent"):
                urgent.add(wid)
            if node["focused"]:
                active = wid
        for child in node["nodes"] + node["floating_nodes"]:
            visit(child)
    visit(json.loads(command("swaymsg", "-t", "get_tree")))
    return active, visible


def tree():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    controls = []
    for node in descendants(app):
        node.clear_cache()
        role = node.get_role_name()
        if not (study == "preferences" and role == "spin button") and not (study == "atlas" and role in ("page tab", "page tab list")) and role not in ("push button", "button", "toggle button", "check box", "radio button", "text", "entry", "slider", "dialog", "alert", "menu item") and not node.get_state_set().contains(Atspi.StateType.FOCUSED):
            continue
        state = node.get_state_set()
        row = dict(name=node.get_name(), role=role, focused=state.contains(Atspi.StateType.FOCUSED),
                   enabled=state.contains(Atspi.StateType.ENABLED))
        if study == "atlas" and role == "page tab":
            row["selected"] = state.contains(Atspi.StateType.SELECTED)
        if availability and role in ("toggle button", "radio button"):
            row.update(click_state(node))
        if role in ("toggle button", "check box", "radio button"):
            row["checked"] = state.contains(Atspi.StateType.PRESSED if role == "toggle button" else Atspi.StateType.CHECKED)
        if role in ("entry", "text") and (t := node.get_text_iface()):
            row["value"] = Atspi.Text.get_text(t, 0, -1)
            if Atspi.Text.get_n_selections(t):
                span = Atspi.Text.get_selection(t, 0)
                row["selection"] = [span.start_offset, span.end_offset]
        if (role == "slider" or (study == "preferences" and role == "spin button")) and (v := node.get_value_iface()):
            row["value"] = v.get_current_value()
        controls.append(row)
    return controls


def key(action):
    *mods, code = action.split("-")
    code = {"enter": "Return", "escape": "Escape", "home": "Home", "end": "End",
            "backspace": "BackSpace", "up": "Up", "down": "Down", "left": "Left", "right": "Right", "pageup": "Page_Up", "pagedown": "Page_Down", "tab": "Tab"}.get(code, code)
    if backend == "x11":
        command("xdotool", "key", "+".join(mods + [code]))
    else:
        args = ["wtype"]
        for mod in mods:
            args += ["-M", mod]
        args += ["-k", code]
        for mod in reversed(mods):
            args += ["-m", mod]
        command(*args)


def activate_status(step):
    from gi.repository import Gio
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    name = (out / "status-name").read_text()

    def call(dest, path, interface, method, args):
        return bus.call_sync(dest, path, interface, method, args, None, Gio.DBusCallFlags.NONE, 3000, None).unpack()

    owner, = call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                  "GetConnectionUnixProcessID", GLib.Variant("(s)", (name,)))
    assert owner == pid
    interface = "org.kde.StatusNotifierItem"
    properties, = call(name, "/StatusNotifierItem", "org.freedesktop.DBus.Properties", "GetAll",
                       GLib.Variant("(s)", (interface,)))
    assert properties["Status"] == "Active" and properties["Title"] == "Capture"
    method = "ContextMenu" if step == "reopen" else "Activate"
    call(name, "/StatusNotifierItem", interface, method, GLib.Variant("(ii)", (12, 10)))
    with (out / "status.tsv").open("a") as log:
        print(step, properties["Title"], properties["Status"], method, sep="\t", file=log)


if preferences_focus:
    from preferences_orca import announcements
    events = []

    def changed(event, *_):
        if event.type == "object:state-changed:focused" and not event.detail1:
            return  # a removed blur target may no longer be queryable
        source = event.source
        if source and source.get_process_id() == pid:
            events.append(dict(name=source.get_name(), role=source.get_role_name(),
                               event=event.type, detail=event.detail1))

    listener = Atspi.EventListener.new(changed)
    for signal in ("object:state-changed:focused", "object:property-change:accessible-value",
                   "object:state-changed:checked", "object:state-changed:pressed"):
        assert listener.register(signal), signal


history = []
previous_windows = set()
geometry = None
reader = (announcements(backend, out, key, executable=os.getenv("GLASS_PREFERENCES_ORCA"))
          if preferences_focus else nullcontext())
with fixture_pointer(backend, scale, lambda: geometry) as pointer, reader as starts:
    for step, expected, count, action in steps:
        if starts is not None:
            starts[step] = datetime.now()
        if preferences_focus and action.startswith("ax-"):
            role = "toggle button" if action == "ax-switch" else "slider"
            target, = [n for n in descendants(app) if n.get_role_name() == role]
            if action == "ax-set":
                assert target.get_value_iface().set_current_value(0.8), step
            else:
                assert target.get_component_iface().grab_focus(), step
        elif availability and action.startswith(("press-", "release-", "click-")):
            kind, name = action.split("-")
            target, = [n for n in descendants(app) if n.get_role_name() == "radio button" and n.get_name() == name]
            r = target.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            pointer("move", round((r.x + r.width / 2) / scale), round((r.y + r.height / 2) / scale))
            if kind != "release":
                pointer("press")
            if kind != "press":
                pointer("release")
        elif study == "lightbox" and action == "a":
            activate_status(step)
        elif action.startswith("wait,"):
            time.sleep(int(action.split(",")[1]) / 1000)
        elif action in ("wheel-up", "wheel-down"):
            pointer("move", 480, 241)
            pointer("wheel", "v", -1 if action == "wheel-up" else 1)
        elif action.count(",") == 2:
            kind, x, y = action.split(",")
            pointer("move", int(x), int(y))
            if kind != "move":
                pointer({"down": "press", "up": "release"}[kind])
        elif "," in action:
            pointer("move", *map(int, action.split(",")))
            pointer("press")
            pointer("release")
        elif action:
            key(action)
        # A 2× software compositor can present a fractional, in-flight position
        # after a release, even when the app has committed its final detent.
        settling = study == "dispatch" and step in ("middle", "small", "snap", "raise", "shrink")
        modal = step in ("review", "destructive", "prompt", "cancel", "confirm", "escape")
        time.sleep(.85 if not action or settling or modal or starts is not None else .38)
        assisted = None
        for attempt in range(50):
            active, found = windows()
            if len(found) == int(count) and found.get(active, ("",))[0] == expected:
                break
            # On a default Sway desktop activation only raises the urgency
            # flag. An explicit user switch may then grant keyboard focus.
            if study == "studio" and backend == "wayland" and attempt == 4:
                requests = [wid for wid in urgent if found[wid][0] == expected]
                if len(requests) == 1:
                    assisted = dict(previous=found[active][0], requested=expected)
                    command("swaymsg", "[con_id=" + requests[0] + "] focus")
            time.sleep(.12)
        print(step, active, found, flush=True)
        assert len(found) == int(count) and found.get(active, ("",))[0] == expected, (step, active, found)
        title, geometry = found[active]
        # Focus can precede a child window's first paint. Xvfb may still show
        # the parent through a new XID, which a black-frame test cannot detect.
        # Keep the mapped sample and wait once, independently of the expected pixels.
        if backend == "x11" and previous_windows and active not in previous_windows:
            visible_snapshot(backend, geometry, out / (step + "-mapped.png"))
            time.sleep(.75)
            assert windows()[0] == active, step
        elif backend == "wayland":
            time.sleep(.35)
            assert windows()[0] == active, step
        previous_windows = set(found)
        frame = out / (step + ".png")
        for retry in range(10):
            visible_snapshot(backend, geometry, frame)
            if study == "lightbox" and step == "panel":
                # A new popover may still be compiling on the software GPU.
                with Image.open(frame) as image:
                    if image.getpixel((575 * scale, 109 * scale))[0] > 80:
                        break
                if not retry:
                    frame.rename(out / "panel-opening.png")
                time.sleep(.15)
                continue
            if study == "atlas" and step == "route":
                # The first chart can still be compiling while the tab is focused.
                with Image.open(frame) as image:
                    if image.getpixel((245 * scale, 470 * scale))[0] < 60:
                        break
                if not retry:
                    frame.rename(out / "route-opening.png")
                time.sleep(.2)
                continue
            if study == "preferences" and step == "material":
                # The first material can still be compiling on software Vulkan.
                # Wait for the section above the slider to change, and leave
                # the initial frame available for diagnosing a timeout.
                box = tuple(scale * n for n in (205, 113, 433, 371))
                with Image.open(frame) as image, Image.open(out / "louder.png") as before:
                    if ImageChops.difference(image.crop(box).convert("RGB"), before.crop(box).convert("RGB")).getbbox():
                        break
                if not retry:
                    frame.rename(out / "material-opening.png")
                time.sleep(.2)
                continue
            if study == "almanac" and step in ("help", "keyboard"):
                # The dialog can be focused before its first paint. Wait for
                # the calendar under its body to change, preserving a stale frame.
                box = tuple(scale * n for n in (390, 68, 658, 230))
                with Image.open(frame) as image, Image.open(out / "frost.png") as before:
                    delta = ImageChops.difference(image.crop(box).convert("L"), before.crop(box).convert("L"))
                    if sum(delta.histogram()[13:]) > 2000 * scale**2:
                        break
                if not retry:
                    frame.rename(out / (step + "-opening.png"))
                time.sleep(.2)
                continue
            if study == "daybreak" and step in ("coast", "retry", "replaced", "pulled"):
                # A worker can publish its result between AT-SPI and the compositor.
                # Retain the first still when a request hasn't finished yet.
                with Image.open(frame) as image:
                    if image.getpixel((8 * scale, 440 * scale))[0] == 32:
                        break
                if not retry:
                    frame.rename(out / (step + "-loading.png"))
                time.sleep(.25)
                continue
            if expected == "Folio Reader":
                with Image.open(frame) as image:
                    body = image.convert("RGB").crop(tuple(int(scale*v) for v in (16, 72, 440, 132)))
                    # The new window can be mapped before its worker reads the file.
                    if sum(body.getchannel(0).histogram()[:120]) > 80 * scale**2:
                        if retry:
                            print(f"Reader settled on attempt {retry+1}", flush=True)
                        break
                if not retry:
                    frame.rename(out / "reader-loading.png")
                time.sleep(.25)
                continue
            if expected not in ("Review drafts", "Clear reviews"):
                break
            with Image.open(frame) as image:
                if abs(image.getpixel((10 * scale, 10 * scale))[0] - 137) <= 2:
                    break
            time.sleep(.2)
        else:
            raise RuntimeError("Unsettled foreground at " + step)
        assert windows()[0] == active, step
        history.append(dict(state=step, window=active, title=title, windows=len(found), assisted=assisted, controls=tree()))
        if preferences_focus:
            history[-1]["events"] = events.copy()
            events.clear()
        (out / "observations.json").write_text(json.dumps(history, indent=2) + "\n")
        if study in ("atlas", "quill"):
            with (out / "edits.tsv").open("a") as trace:
                print(step, (out / "latest.tsv").read_text(), sep="\t", file=trace)
        if study == "folio":
            from folio_disk import record_files
            record_files(out, step)
