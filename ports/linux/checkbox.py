"""Replay a mixed checkbox with real pointer, keyboard and AT-SPI input."""
import json
import os
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from gi.repository import GLib
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, out = sys.argv[1:]
if backend == "wayland":
    # Keep the pointer stationary during holds without recording its sprite.
    subprocess.run(["swaymsg", "seat seat0 hide_cursor 100"], check=True, stdout=subprocess.DEVNULL)
button = os.environ.get("GLASS_CHECKBOX_BUTTON") == "1"
role = Atspi.Role.TOGGLE_BUTTON if button else Atspi.Role.CHECK_BOX
outside = 270 if button else 220
app = example_application(int(pid))
context = GLib.MainContext.default()
states = {}


def key(name):
    args = ["xdotool", "key", name] if backend == "x11" else ["wtype", "-s", "80", "-P", name, "-s", "60", "-p", name]
    subprocess.run(args, check=True)


def record(name):
    time.sleep(.25)
    while context.pending():
        context.iteration(False)
    node, = [n for n in descendants(app) if n.get_name() == "Soundings" and n.get_role() == role]
    node.clear_cache()
    has = node.get_state_set().contains
    actions = node.get_action_iface()
    states[name] = dict(checked=has(Atspi.StateType.PRESSED if button else Atspi.StateType.CHECKED), mixed=has(Atspi.StateType.INDETERMINATE),
                        focused=has(Atspi.StateType.FOCUSED), enabled=has(Atspi.StateType.ENABLED),
                        click=bool(actions and actions.get_n_actions()))
    snapshot(backend, geometry, f"{out}/{name}.png")
    return actions


eventually(lambda: any(n.get_role() == role for n in descendants(app)), "Missing checkbox")
with fixture_pointer(backend, int(scale), geometry) as pointer:
    def click():
        pointer("press")
        pointer("release")

    pointer("move", 180, 100)
    record("off")
    pointer("press")
    record("pressed")
    pointer("move", outside, 100)
    record("outside")
    pointer("release")
    record("cancel")
    pointer("move", 180, 100)
    click()
    record("on")
    if button:
        pointer("press")
        record("on-down")
        pointer("move", outside, 100)
        record("on-out")
        pointer("move", 180, 100)
        record("on-back")
        pointer("release")
    else:
        click()
    record("off-again")
    key("m")
    record("mixed")
    pointer("press")
    record("mixed-down")
    pointer("move", outside, 100)
    record("mixed-out")
    pointer("move", 180, 100)
    record("mixed-back")
    pointer("release")
    record("mixed-release")
    key("r")
    record("reverse")
    click()
    record("reverse-release")
    key("m")
    actions = record("ax")
    assert actions.do_action(0)
    record("ax-release")
    key("r")
    key("Tab")
    record("focus")
    key("space")
    record("space")
    key("m")
    key("d")
    record("disabled")
    click()
    key("space")
    record("blocked")
    if button:
        key("n")
        record("disabled-off")
        key("a")
        record("disabled-on")
        key("m")
    key("e")
    if not button:
        key("l")
    record("label")
    pointer("move", 202, 100)
    click()
    record("label-release")
print(json.dumps(dict(backend=backend, scale=int(scale), name="Soundings", role="toggle button" if button else "check box", states=states), indent=2))
