"""Record popover focus and channel values on isolated X11 and Sway desktops."""
import json
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, visible_snapshot

pid, scale, window, out, *display = sys.argv[1:]
backend = display[0] if display else "x11"
out = Path(out)
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)
history = []


def controls():
    rows = []
    for node in descendants(app):
        name = node.get_name()
        if name not in ("Details", "Tint", "Reset", "Red", "Green", "Blue", "Opacity",
                         "Cancel", "Glass strength", "Done", "Tint details"):
            continue
        row = dict(name=name, role=node.get_role_name(),
                   focused=node.get_state_set().contains(Atspi.StateType.FOCUSED))
        if node.get_role_name() == "slider" and (v := node.get_value_iface()):
            row.update(value=v.get_current_value())
        rows.append(row)
    return rows


def sample(step):
    time.sleep(.4)
    path = out / f"{step}.png"
    if step == "below":
        # The first glass draw can still be compiling when AT-SPI has
        # already received focus. Wait for the swatch above the preview.
        def painted():
            visible_snapshot(backend, window, path)
            with Image.open(path) as image:
                point = (int(380 * float(scale)), int(182 * float(scale)))
                return max(abs(a - b) for a, b in zip(image.convert('RGB').getpixel(point), (34, 126, 146))) <= 2
        eventually(painted, "First popover did not reach the display")
    else:
        visible_snapshot(backend, window, path)
    history.append(dict(step=step, controls=controls()))
    (out / "tree.json").write_text(json.dumps(history, indent=2) + "\n")


def key(code):
    if code == "shift-tab":
        key_args = ["wtype", "-M", "shift", "-k", "Tab", "-m", "shift"] if backend == "wayland" else ["xdotool", "key", "shift+Tab"]
    else:
        name = code if len(code) == 1 else code.capitalize()
        key_args = ["wtype", "-k", name] if backend == "wayland" else ["xdotool", "key", name]
    subprocess.run(key_args, check=True)


eventually(controls, "No palette controls")
with fixture_pointer(backend, float(scale), window) as pointer:
    pointer("move", 710, 300)
    for line in (Path(__file__).parents[1] / "palette.steps").read_text().splitlines():
        step, *args = line.split(":")
        if len(args) == 1:
            key(args[0])
        elif args:
            pointer("move", *map(int, args[:2]))
            pointer("press")
            if len(args) == 4:
                pointer("move", *map(int, args[2:]))
            pointer("release")
            pointer("move", 710, 300)
        sample(step)
