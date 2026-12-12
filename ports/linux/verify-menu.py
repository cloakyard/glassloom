#!/usr/bin/env python3
"""Open and operate the running GPUI action menu over AT-SPI."""
import json
import sys
from atspi_fixture import Atspi, click_state, descendants, eventually, example_application

app = example_application(int(sys.argv[1]))


def find(name):
    return next((node for node in descendants(app) if node.get_name() == name), None)


def click(node, observe=None):
    actions = node.get_action_iface()
    names = [actions.get_action_name(i) for i in range(actions.get_n_actions())]
    index = names.index("click")

    def invoke():
        assert actions.do_action(index), names

    if observe:
        return observe(invoke)
    invoke()


def first_open(invoke):
    """Bracket the first changed panel crop without waiting for tree updates."""
    from hashlib import sha256
    from io import BytesIO
    import os
    import time
    from PIL import Image
    from pointer_fixture import read_frame

    backend, geometry = sys.argv[3:]
    scale = int(os.environ["GLASS_SCALE"])
    box = tuple(n * scale for n in (136, 110, 256, 216))

    def sample():
        with Image.open(BytesIO(read_frame(backend, geometry))) as image:
            return image.crop(box).convert("RGB").tobytes()

    before = sample()
    start = time.monotonic()
    invoke()
    returned = time.monotonic()
    last = start
    count = 0
    while time.monotonic() - start < 5:
        reading = time.monotonic()
        pixels = sample()
        end = time.monotonic()
        count += 1
        if pixels != before:
            return dict(launch_to_action_ms=round((start-float(os.environ["GLASS_LAUNCH"]))*1000, 2),
                        action_ms=round((returned-start)*1000, 2), samples=count,
                        last_unchanged_ms=round((last-start)*1000, 2),
                        first_changed_ms=round((end-start)*1000, 2),
                        rest=sha256(before).hexdigest(), opened=sha256(pixels).hexdigest())
        last = reading
    raise AssertionError("Menu never reached the panel crop")


def status():
    for node in descendants(app):
        if node.get_role() == Atspi.Role.LABEL:
            text = node.get_text_iface()
            value = node.get_name() or (text and text.get_text(0, -1))
            if value:
                return value


if sys.argv[2] == "open":
    trigger = eventually(lambda: find("Layers"), "Missing Layers button")
    assert status() == "None / 0", status()
    timing = click(trigger, first_open if len(sys.argv) > 3 else None)
    eventually(lambda: find("Soundings"), "Menu did not open")
    items = [find(name) for name in ("Depth contours", "Currents", "Soundings", "Reset view")]
    roles = [node.get_role_name() for node in items]
    assert all(node.get_role() == Atspi.Role.MENU_ITEM for node in items), roles
    states = [click_state(node) for node in items]
    flags = {key: [state[key] for state in states] for key in ("enabled", "sensitive", "actions")}
    if timing:
        flags["timing"] = timing
    print(json.dumps(dict(roles=roles, **flags, labels=[node.get_name() for node in items], status=status())))
else:
    item = eventually(lambda: find("Soundings"), "Missing Soundings command")
    click(item)
    eventually(lambda: status() == "Soundings / 1" and not find("Soundings"), "Selection failed to close menu")
    print(json.dumps(dict(status=status(), closed=True)))
