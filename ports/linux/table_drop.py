"""Replay table gestures with real X11 events, AT-SPI and full client images."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application, read_snapshot
import grid_panel as panel


def send(wid, args):
    if not args:
        return
    if len(args) == 1:
        *mods, key = args[0].split("-")
        action = "Return" if key == "enter" else key.capitalize()
        panel.command("xdotool", "key", "--delay", 24, "+".join([*mods, panel.keycode(action)]))
        return
    if args[0] in ("release", "cancel-release"):
        if args[0] == "cancel-release":
            send(wid, ["escape"])
        panel.command("xdotool", "mouseup", 1)
        return

    hold = args[0] == "hold"
    x, y, *dest = map(int, args[int(hold):])
    events = ["mousemove", "--window", wid, x, y, "mousedown", 1, "sleep", .045]
    if dest:
        # Queue the release in the same X11 connection as the final motion.
        # Waiting here can drive edge scrolling before the quick drop.
        events.extend(["mousemove", "--window", wid, *dest])
    if not hold:
        events.extend(["mouseup", 1])
    panel.command("xdotool", *events)


def snapshot(app, step):
    table = next((n for n in descendants(app) if n.get_name() == "Releases"), None)
    if table is None:
        return None
    nodes = list(descendants(table))
    rows, focused = [], ""
    for node in nodes:
        states = node.get_state_set()
        if states.contains(Atspi.StateType.FOCUSED):
            focused = node.get_name()
        if node.get_role() == Atspi.Role.TABLE_ROW:
            box = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            rows.append(dict(label=node.get_name(), top=box.y, height=box.height,
                             selected=states.contains(Atspi.StateType.SELECTED)))
    if not rows or nodes != list(descendants(table)):
        return None
    return dict(step=step, focused=focused, rows=rows)


def first_paint(wid, folder):
    # AT-SPI can publish the table before software Vulkan presents its first frame.
    # Wait before dispatching any actions. Never retry a failing recorded step.
    from PIL import Image

    probe = folder / ".ready.png"

    def painted():
        panel.capture(wid, probe)
        with Image.open(probe) as frame:
            background = frame.convert("RGB").getpixel((8, 8))
        return all(abs(a - b) <= 3 for a, b in zip(background, (56, 143, 163)))

    try:
        eventually(painted, "No painted table background")
    finally:
        probe.unlink(missing_ok=True)


def replay(binary, folder, mode, actions):
    folder.mkdir()
    args = ["--study"]
    if mode not in ("core", "columns"):
        args.append("--manual-pair")
    history = []
    with panel.window(binary, folder, "app", *args, title="Glass table", width=560, height=328) as (pid, wid):
        app = example_application(pid)
        app.set_cache_mask(Atspi.Cache.NONE)
        eventually(lambda: read_snapshot(lambda: snapshot(app, "ready")), "No Releases table")
        first_paint(wid, folder)
        try:
            for step, args in actions:
                print(mode, step, args)
                send(wid, args)
                time.sleep(.19)
                state = eventually(lambda: read_snapshot(lambda: snapshot(app, step)), f"No rows at {step}")
                panel.capture(wid, folder / f"{step}.png")
                history.append(state)
                (folder / "states.json").write_text(json.dumps(history, indent=2) + "\n")
        finally:
            panel.command("xdotool", "mouseup", 1)


if __name__ == "__main__":
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        sys.exit("Use scripts/capture-table-drops-linux for an isolated display and bus")
    binary, output, steps = map(Path, sys.argv[1:])
    scenarios = {}
    for line in steps.read_text().splitlines():
        mode, step, *args = line.split(":")
        scenarios.setdefault(mode, []).append((step, args))
    panel.LEFT, panel.TOP, panel.WIDTH, panel.HEIGHT = 0, 0, 560, 328
    info = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                kernel=platform.release(), input="xdotool", backend="x11", display="Xvfb", scale=1,
                driver=os.environ["VK_DRIVER_FILES"])
    (output / "host.json").write_text(json.dumps(info, indent=2) + "\n")
    with ExitStack() as session:
        if shutil.which("openbox"):
            session.enter_context(panel.running(output / "wm.log", "openbox"))
        panel.accessibility(session, output)
        Atspi.set_timeout(15000, 20000)
        for mode, actions in scenarios.items():
            replay(binary, output / mode, mode, actions)
