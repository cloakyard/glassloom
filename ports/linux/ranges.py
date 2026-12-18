"""Read the same AT-SPI nodes through interrupted edits and a reverse drag on X11."""
import json
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linked_ranges import GAUGE, SLIDER, STEPPER, interruptions, reverse_drag


def replay(pid, scale, window, out):
    app = example_application(pid)
    names = (SLIDER, STEPPER, GAUGE)

    def find():
        matches = [n for n in descendants(app) if n.get_name() in names and n.get_value_iface()]
        if len(matches) < len(names):
            return None
        assert len(matches) == len(names)
        return {n.get_name(): n for n in matches}

    nodes = eventually(find, "Missing linked ranges")
    values = {name: node.get_value_iface() for name, node in nodes.items()}
    history = {}

    def record(state, image=True):
        if image:
            time.sleep(.4)
            snapshot("x11", window, str(out / (state + ".png")))
        rows = {}
        for name, node in nodes.items():
            flags = node.get_state_set()
            value = values[name]
            rows[name] = dict(role=node.get_role_name(), value=value.get_current_value(),
                              limits=[value.get_minimum_value(), value.get_maximum_value(),
                                      value.get_minimum_increment()],
                              **{key.lower(): flags.contains(getattr(Atspi.StateType, key))
                                 for key in ("FOCUSED", "FOCUSABLE", "ENABLED", "EDITABLE", "SENSITIVE")})
        history[state] = rows
        (out / "ranges.json").write_text(json.dumps(history, indent=2) + "\n")

    def write(name, number, blocked=False):
        accepted = values[name].set_current_value(number)
        assert accepted or blocked, name
        time.sleep(.2)

    def key(name, settle=.15):
        subprocess.run(["xdotool", "key", name], check=True)
        time.sleep(settle)

    def pointer(x, y, action):
        args = ["xdotool", "mousemove", "--window", window, str(round(x * scale)), str(round(y * scale))]
        if action != "move":
            args.extend(["mousedown" if action == "press" else "mouseup", "1"])
        subprocess.run(args, check=True)
        time.sleep(.12)

    # On software Vulkan the accessibility tree can be ready while the
    # compositor still has a blank client area. Wait for the background.
    def painted():
        pixel = subprocess.check_output(["import", "-window", window, "-crop", "1x1+8+8",
                                         "-depth", "8", "rgb:-"])
        return len(pixel) == 3 and max(abs(a-b) for a, b in zip(pixel, (56, 143, 163))) <= 2

    eventually(painted, "No visible range window")
    record("initial")
    interruptions(key, pointer, record, write)
    reverse_drag(pointer, record, write)


if __name__ == "__main__":
    pid, scale, window, out = sys.argv[1:]
    replay(int(pid), float(scale), window, Path(out))
