"""Drive the SwiftUI search and single-detent scroll fixtures on a Windows desktop."""
import argparse
from contextlib import nullcontext
import ctypes
from ctypes import wintypes
import json
from pathlib import Path

from appearance import dark_apps
from desktop import desktop

REFERENCE = Path(__file__).resolve().parents[2] / "reference/interaction"
KEYS = dict(down=0x28, up=0x26, enter=0x0D, backspace=0x08, escape=0x1B)


def search(executable, output):
    states = []
    with desktop(executable, output, inspect_controls=True) as (capture, key, click, pointer, _):
        for line in (REFERENCE / "search.steps").read_text().splitlines():
            name, *args = line.split()
            if len(args) == 2:
                click(hwnd, *map(int, args))
            elif args:
                action, = args
                key(hwnd, KEYS[action] if action in KEYS else ord(action.upper()))
            if args:
                pointer(hwnd, 5, 400, 0)
            hwnd = capture(name, "Glass search", 1)
            logs = (output / "app.log").read_text().splitlines()
            status = next(s.removeprefix("search state ") for s in reversed(logs) if s.startswith("search state "))
            states.append(f"{name} {status}")
            (output / "states.txt").write_text("\n".join(states) + "\n")


def wheel_setting(action):
    result = wintypes.UINT()
    if not ctypes.windll.user32.SystemParametersInfoW(action, 0, ctypes.byref(result), 0):
        raise ctypes.WinError()
    return result.value


def scroll(executable, output, page):
    trace = json.loads((REFERENCE / "nested-scroll-input.json").read_text())["notches"]
    info = dict(page=page, lines=wheel_setting(0x68), chars=wheel_setting(0x6C), events=[])
    args = ["--study", "--horizontal-page" if page == "horizontal" else "--nested"]
    with desktop(executable, output, arguments=args) as (capture, _, _, pointer, _):
        hwnd = capture("start", "Glass scroll views", 1)
        for step in trace:
            name, x, dx, dy = (step[k] for k in ("stage", "x", "dx", "dy"))
            if page == "horizontal":
                x, dx, dy = {100: 330, 330: 100}.get(x, x), dy, dx
            assert bool(dx) != bool(dy)
            delta = 120 if (dx < 0 or dy > 0) else -120
            pointer(hwnd, x, 163, 0x1000 if dx else 0x0800, delta)
            pointer(hwnd, 8, 8, 0)
            capture(name, "Glass scroll views", 1)
            info["events"].append(dict(stage=name, x=x, y=163, axis="h" if dx else "v", delta=delta))
    (output / "input.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("bin", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with dark_apps() if args.theme == "dark" else nullcontext():
        search(args.bin / "search.exe", args.output / f"search-{args.theme}")
        for page in ("vertical", "horizontal"):
            scroll(args.bin / "scroll_glass.exe", args.output / f"scroll-{page}-{args.theme}", page)
