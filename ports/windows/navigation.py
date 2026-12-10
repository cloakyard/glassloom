"""Replay pointer navigation, then start a fresh window for keyboard and assistive actions."""
import argparse
from contextlib import nullcontext
from pathlib import Path

from appearance import dark_apps
from desktop import desktop
from library_workflows import operate

REFERENCE = Path(__file__).resolve().parents[2] / "reference/interaction"
TITLE = "Glass navigation"


def replay(executable, output, keyboard=False):
    trace = "navigation-focus.steps" if keyboard else "navigation.steps"
    states = []
    with desktop(executable, output, inspect_controls=True) as (capture, key, click, pointer, _):
        for line in (REFERENCE / trace).read_text().splitlines():
            name, *args = line.split()
            if args:
                if keyboard:
                    action, *value = args
                    if action == "focus":
                        operate(hwnd, "focus", "Button", " ".join(value))
                    elif action == "select":
                        operate(hwnd, "select", "TabItem", " ".join(value))
                    elif action == "key" and value == ["space"]:
                        key(hwnd, 0x20)
                    elif action == "click":
                        click(hwnd, *map(int, value))
                    else:
                        raise ValueError(line)
                else:
                    x, y, *end = map(int, args)
                    pointer(hwnd, x, y, 2)
                    try:
                        if end:
                            pointer(hwnd, *end, 0)
                    finally:
                        pointer(hwnd, *(end or [x, y]), 4)
                pointer(hwnd, 10, 390, 0)
            hwnd = capture(name, TITLE, 1)
            lines = (output / "app.log").read_text().splitlines()
            initial, = [s.removeprefix("navigation initial ") for s in lines if s.startswith("navigation initial ")]
            events = [s.removeprefix("navigation event ") for s in lines if s.startswith("navigation event ")]
            states.append(name + " " + (events[-1] if events else initial))
    (output / "states.txt").write_text("\n".join(states) + "\n")
    (output / "events.txt").write_text("\n".join(events) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args()
    with dark_apps() if args.dark else nullcontext():
        replay(args.executable, args.output)
        replay(args.executable, args.output / "focus", keyboard=True)
