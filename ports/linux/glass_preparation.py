"""Exercise both controls in one window, keeping the pointer out of the menu crop."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image
from pointer_fixture import fixture_pointer, read_frame, snapshot, visible_snapshot


backend, geometry, output = sys.argv[1:]
case = os.environ["GLASS_PREPARATION"]
scale = int(os.environ["GLASS_SCALE"])
folder = Path(output)


def panel():
    # Sway includes the cursor at (180, 90), extending below the trigger.
    with Image.open(BytesIO(read_frame(backend, geometry))) as image:
        return image.crop(tuple(x*scale for x in (136, 122, 238, 176))).convert("RGB").tobytes()


def open_menu(pointer, observed=None):
    pointer("move", 180, 90, delay=0 if observed else .05)
    before = panel()
    events = {}
    if observed:
        log = (folder/"window.log").read_text()
        events["workers_before_press"] = log.count("glass-worker ")
        events["prepared_before_press"] = log.count("glass-prepared ")
    timed = observed and os.getenv("GLASS_PREPARATION_TIMING") == "1"
    start = time.monotonic()
    if timed:
        press = time.time_ns() // 1000
        pointer("press", delay=0)
        events["press_us"] = [press, time.time_ns() // 1000]
        time.sleep(.025)
        release = time.time_ns() // 1000
    else:
        pointer("press", delay=.025)
    pointer("release", delay=0)
    if timed:
        events["release_us"] = [release, time.time_ns() // 1000]
    while time.monotonic() - start < 5:
        current = panel()
        if current != before:
            if timed:
                events["visible_us"] = time.time_ns() // 1000
            elapsed = round((time.monotonic()-start)*1000, 2)
            break
    else:
        raise AssertionError("No visible menu")
    if timed:
        events["first_panel"] = sha256(current).hexdigest()
    time.sleep(.18)
    snapshot(backend, geometry, str(folder/"opened.png"))
    pointer("move", 175, 122)
    pointer("press")
    pointer("release")
    pointer("move", 18, 300)
    time.sleep(.38)
    assert panel() == before, "menu did not close"
    events["menu_ms"] = elapsed
    if observed:
        events["visible_to_press_ms"] = round((start-observed)*1000, 2)
    return events


def lift_switch(pointer):
    pointer("move", 172, 270)
    pointer("press", delay=1.05)
    snapshot(backend, geometry, str(folder/"held.png"))
    pointer("release")
    pointer("move", 18, 300)
    time.sleep(.75)


def toggle_control(stage=None):
    command = ["xdotool", "key", "r"] if backend == "x11" else ["wtype", "-P", "r", "-s", "50", "-p", "r"]
    subprocess.run(command, check=True)
    if stage is None:
        # The empty trigger area is solid teal. Start input on the first
        # labeled frame, keeping PNG encoding outside the timed interval.
        end = time.monotonic() + 5
        while time.monotonic() < end:
            with Image.open(BytesIO(read_frame(backend, geometry))) as image:
                trigger = image.crop(tuple(x*scale for x in (134, 78, 226, 102)))
                low, high = trigger.convert("L").getextrema()
                if high - low > 60:
                    return image.convert("RGB")
        raise AssertionError("No visible trigger")
    # Wait for the new control to settle before measuring its first use.
    time.sleep(1.1 if stage == "added" else .35)
    snapshot(backend, geometry, str(folder/f"{stage}.png"))


with fixture_pointer(backend, scale, geometry) as pointer:
    pointer("move", 18, 300)
    visible_snapshot(backend, geometry, folder/"initial.png")
    # This comparison gives both variants time to prepare before input.
    time.sleep(1.35)
    snapshot(backend, geometry, str(folder/"rest.png"))
    if os.getenv("GLASS_PREPARATION_QUICK") == "1":
        assert case == "after-switch"
        lift_switch(pointer)
        added = toggle_control()
        events = open_menu(pointer, time.monotonic())
        added.save(folder/"added.png")
    elif case in ("reveal", "after-switch", "after-menu"):
        if case == "after-switch":
            lift_switch(pointer)
        if case == "after-menu":
            events = open_menu(pointer)
        for stage in ("added", "removed", "again"):
            toggle_control(stage)
        if case != "after-menu":
            events = open_menu(pointer)
        if case != "after-switch":
            lift_switch(pointer)
    elif case != "excluded":
        if case == "reverse":
            lift_switch(pointer)
        events = open_menu(pointer)
        if case != "reverse":
            lift_switch(pointer)
    if case != "excluded":
        snapshot(backend, geometry, str(folder/"end.png"))
        print(json.dumps(events))
