"""Change real GTK portal settings in an isolated desktop while a lens is on screen."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, example_application
from pointer_fixture import fixture_pointer, snapshot, visible_snapshot


def setting(name, enabled):
    schema = "org.gnome.desktop.interface"
    namespace = schema
    key = name
    expected = str(enabled).lower()
    if name == "high-contrast":
        schema = "org.gnome.desktop.a11y.interface"
        namespace, key = "org.freedesktop.appearance", "contrast"
        expected = f"uint32 {int(enabled)}"
    subprocess.run(["gsettings", "set", schema, name, str(enabled).lower()], check=True)
    for _ in range(60):
        value = subprocess.check_output([
            "gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop",
            "--object-path", "/org/freedesktop/portal/desktop",
            "--method", "org.freedesktop.portal.Settings.ReadOne", namespace, key,
        ], text=True).strip()
        if value == f"(<{expected}>,)":
            return
        time.sleep(.05)
    raise RuntimeError((name, expected, value))


study = os.environ["GLASS_PREFERENCES"]
if sys.argv[1] == "contrast":
    setting("high-contrast", sys.argv[2] == "high")
    sys.exit()
if sys.argv[1] == "prepare":
    setting("high-contrast", study == "material")
    setting("enable-animations", True)
    sys.exit()

pid, backend, scale, geometry, output = sys.argv[1:]
out = Path(output)
events = []


def record(name, delay=.45):
    time.sleep(delay)
    snapshot(backend, geometry, str(out / f"{name}.png"))
    if study != "material":
        nodes = [n for n in descendants(app) if n.get_role() == role and n.get_name() == label]
        node, = nodes
        node.clear_cache()
        state = node.get_state_set()
        value = (state.contains(Atspi.StateType.PRESSED) if switch
                 else node.get_value_iface().get_current_value())
        events.append(dict(frame=name, value=value, focused=state.contains(Atspi.StateType.FOCUSED)))


def key(name):
    cmd = (["xdotool", "key", name] if backend == "x11"
           else ["wtype", "-s", "60", "-P", name, "-s", "50", "-p", name])
    subprocess.run(cmd, check=True)


visible_snapshot(backend, geometry, out / "launch.png")
if study == "material":
    key("l")
    key("t")
    for strength, shortcut in (("clear", "1"), ("frosted", "5"), ("regular", "3")):
        key(shortcut)
        record(strength)
    key("k")
    record("edited-high")
    setting("high-contrast", False)
    record("edited")
    key("k")
    record("standard")
    setting("high-contrast", True)
    record("restored")
else:
    app = example_application(int(pid))
    app.set_cache_mask(Atspi.Cache.NONE)
    switch = study == "switch"
    if switch:
        role, label = Atspi.Role.TOGGLE_BUTTON, "Soundings"
        start, target, reverse, y = 170, 190, 170, 100
    else:
        role, label = Atspi.Role.SLIDER, "Glass strength"
        start, target, reverse, y = 180, 242, 130, 90
    with fixture_pointer(backend, int(scale), geometry) as pointer:
        pointer("move", start, y)
        pointer("press", delay=.25)
        pointer("move", target, y)
        record("held", .8)
        setting("high-contrast", True)
        record("contrast")
        key("k")
        record("edited-high")
        setting("high-contrast", False)
        record("edited")
        setting("high-contrast", True)
        record("again")
        setting("enable-animations", False)
        record("still")
        pointer("move", reverse, y)
        record("reverse")
        pointer("move", target, y)
        record("returned")
        setting("enable-animations", True)
        record("resumed", .8)
        setting("high-contrast", False)
        record("edited-restored")
        key("k")
        record("restored")
        pointer("move", target, 40)
        pointer("release")
        pointer("move", start, 40)
        record("released", .8)

print(json.dumps(events))
