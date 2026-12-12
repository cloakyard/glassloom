"""Exercise both controls in one window, keeping the pointer out of the menu crop."""
from io import BytesIO
import json
import os
from pathlib import Path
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


def open_menu(pointer):
    pointer("move", 180, 90)
    before = panel()
    start = time.monotonic()
    pointer("press", delay=.025)
    pointer("release", delay=0)
    while time.monotonic() - start < 5:
        if panel() != before:
            elapsed = round((time.monotonic()-start)*1000, 2)
            break
    else:
        raise AssertionError("No visible menu")
    time.sleep(.18)
    snapshot(backend, geometry, str(folder/"opened.png"))
    pointer("move", 175, 122)
    pointer("press")
    pointer("release")
    pointer("move", 18, 300)
    time.sleep(.38)
    assert panel() == before, "menu did not close"
    return elapsed


def lift_switch(pointer):
    pointer("move", 172, 270)
    pointer("press", delay=1.05)
    snapshot(backend, geometry, str(folder/"held.png"))
    pointer("release")
    pointer("move", 18, 300)
    time.sleep(.75)


with fixture_pointer(backend, scale, geometry) as pointer:
    pointer("move", 18, 300)
    visible_snapshot(backend, geometry, folder/"initial.png")
    # This comparison gives both variants time to prepare before input.
    time.sleep(1.35)
    snapshot(backend, geometry, str(folder/"rest.png"))
    if case != "excluded":
        if case == "reverse":
            lift_switch(pointer)
        elapsed = open_menu(pointer)
        if case != "reverse":
            lift_switch(pointer)
        snapshot(backend, geometry, str(folder/"end.png"))
        print(json.dumps({"menu_ms": elapsed}))
