"""Send window-relative logical pointer positions to isolated X11 and Sway fixtures."""
import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def fixture_pointer(backend, scale, geometry):
    if backend == "wayland":
        executable = os.environ.get("GLASS_FIXTURE_POINTER", "/build/debug/examples/fixture_pointer")
        device = subprocess.Popen([executable], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)

    def pointer(action, x=0, y=0, *, delay=.05):
        assert action in ("move", "press", "release", "right-press", "right-release", "wheel", "pixels")
        # The startup test connects the device before the window is mapped.
        target = geometry() if callable(geometry) else geometry
        if action == "pixels":
            assert backend == "wayland"
        if action == "wheel":
            assert x in ("h", "v") and y in (-1, 1)
        if backend == "x11":
            if action == "move":
                args = ["mousemove", "--window", target, str(round(x*scale)), str(round(y*scale))]
            elif action == "wheel":
                button = (6 if y < 0 else 7) if x == "h" else (4 if y < 0 else 5)
                args = ["click", str(button)]
            else:
                args = ["mousedown" if action.endswith("press") else "mouseup", "3" if action.startswith("right-") else "1"]
            subprocess.run(["xdotool", *args], check=True)
        else:
            cmd = action
            if action == "move":
                window = json.loads(target)
                cmd = f"move {window['x']+x} {window['y']+y}"
            elif action in ("wheel", "pixels"):
                cmd = f"{action} {x} {y}"
            print(cmd, file=device.stdin, flush=True)
            assert device.stdout.readline().strip() == "ok"
        time.sleep(delay)

    try:
        if backend == "wayland":
            assert device.stdout.readline().strip() == "ready"
            time.sleep(.2)
        yield pointer
    finally:
        if backend == "wayland":
            device.stdin.close()
            assert device.wait(timeout=3) == 0


def _capture(backend, geometry):
    if backend == "x11":
        return ["import", "-window", geometry, "+repage"]
    rect = "{x},{y} {width}x{height}".format(**json.loads(geometry))
    return ["grim", "-g", rect]


def snapshot(backend, geometry, path):
    options = ["-define", "png:exclude-chunk=time"] if backend == "x11" else []
    subprocess.run([*_capture(backend, geometry), *options, path], check=True)


def visible_snapshot(backend, geometry, path):
    """Keep a black first capture while waiting for an untimed window to appear."""
    from PIL import Image

    path = Path(path)
    first = path.with_name(path.stem + "-first.png")
    for attempt in range(16):
        snapshot(backend, geometry, str(path))
        with Image.open(path) as image:
            if image.convert("L").getextrema() != (0, 0):
                if attempt == 0:
                    first.unlink(missing_ok=True)
                return path
        if attempt == 0:
            path.rename(first)
        time.sleep(.15)
    raise AssertionError((geometry, path, "window stayed black"))


def read_frame(backend, geometry):
    """Get uncompressed RGB so PNG encoding can wait until after a timed replay."""
    options = ["-depth", "8", "ppm:-"] if backend == "x11" else ["-t", "ppm", "-"]
    return subprocess.check_output([*_capture(backend, geometry), *options])
