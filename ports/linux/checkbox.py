"""Replay a mixed checkbox with real pointer, keyboard and AT-SPI input."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from gi.repository import GLib
from PIL import Image
from pointer_fixture import fixture_pointer, read_frame, snapshot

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


def wait_for_face(selected, start):
    # A mapped window can still be black, and the accessibility value
    # can change before Vulkan presents the first checkmark. Preserve
    # the first readback and bound the wait separately from the hold.
    x, y = (143, 100) if button else (180, 95)  # Clear of both label and mark.
    name = "first-selection" if selected else "first-paint"
    samples = []
    while time.monotonic() - start < 8:
        with Image.open(io.BytesIO(read_frame(backend, geometry))) as image:
            end = time.monotonic()
            rgb = image.convert("RGB").getpixel((x*int(scale), y*int(scale)))
            samples.append([round(1000*(end-start), 2), *rgb])
            if len(samples) == 1:
                image.save(Path(out)/f"{name}.png")
            # The system blue stands apart from the teal host and
            # unselected face in both light and dark appearances.
            if max(rgb) > 30 and (rgb[2] - rgb[1] > 60) == selected:
                (Path(out)/f"{name}.json").write_text(json.dumps(samples))
                return
        time.sleep(.02)
    raise AssertionError((name, samples[-3:]))


def key(name):
    args = ["xdotool", "key", name] if backend == "x11" else ["wtype", "-s", "80", "-P", name, "-s", "60", "-p", name]
    subprocess.run(args, check=True)


def read_state():
    while context.pending():
        context.iteration(False)
    node, = [n for n in descendants(app) if n.get_name() == "Soundings" and n.get_role() == role]
    node.clear_cache()
    has = node.get_state_set().contains
    actions = node.get_action_iface()
    state = dict(checked=has(Atspi.StateType.PRESSED if button else Atspi.StateType.CHECKED),
                 mixed=has(Atspi.StateType.INDETERMINATE), focused=has(Atspi.StateType.FOCUSED),
                 enabled=has(Atspi.StateType.ENABLED), click=bool(actions and actions.get_n_actions()))
    return state, actions


def record(name):
    time.sleep(.25)
    states[name], actions = read_state()
    snapshot(backend, geometry, f"{out}/{name}.png")
    return actions


eventually(lambda: any(n.get_role() == role for n in descendants(app)), "Missing checkbox")
with fixture_pointer(backend, int(scale), geometry) as pointer:
    def click():
        pointer("press")
        pointer("release")

    wait_for_face(False, time.monotonic())
    pointer("move", 180, 100)
    record("off")
    pointer("press")
    record("pressed")
    pointer("move", outside, 100)
    record("outside")
    pointer("release")
    record("cancel")
    pointer("move", 180, 100)
    pointer("press")
    release = time.monotonic()
    pointer("release", delay=0)
    wait_for_face(True, release)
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
    # A first text draw can block the compositor while input is queued.
    # Require the label click to reach the peer before grading its result.
    eventually(lambda: read_state()[0]["checked"], "Label did not activate the control")
    record("label-release")
print(json.dumps(dict(backend=backend, scale=int(scale), name="Soundings", role="toggle button" if button else "check box", states=states), indent=2))
