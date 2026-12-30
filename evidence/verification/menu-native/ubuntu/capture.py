"""Replay the Linux port's AT-SPI menu tree on a private X11 screen."""
from contextlib import ExitStack, redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import subprocess
import sys

from PIL import ImageGrab

sys.path.insert(0, str(Path.cwd() / "ports/linux"))
import grid_panel as panel
import pointer_fixture

binary, location, mode = sys.argv[1:]
out = Path(location)
out.mkdir(parents=True)
scale = int(os.environ["GLASS_SCALE"])
width, height = 640 * scale, 340 * scale
vulkan = subprocess.check_output(["vulkaninfo", "--summary"], text=True)
driver = {k.strip(): v.strip() for line in vulkan.splitlines() if "=" in line
          for k, v in [line.split("=", 1)] if k.strip() in ("deviceName", "driverName", "driverInfo")}
(out / "vulkan.txt").write_text(json.dumps(driver))
host = dict(system=platform.freedesktop_os_release()["PRETTY_NAME"], arch=platform.machine(),
            kernel=platform.release(), binary=hashlib.sha256(Path(binary).read_bytes()).hexdigest(),
            driver=driver,
            dwell_ms=None if out.name == "hover" else int(os.environ["GLASS_MENU_DISABLED_DWELL_MS"]),
            scale=scale, side=os.environ["GLASS_MENU_TREE"], mode=mode,
            appearance=os.environ["GLASS_APPEARANCE"], input="Xvfb, xdotool and AT-SPI")
(out / "host.json").write_text(json.dumps(host, indent=2) + "\n")


def snapshot(backend, geometry, path):
    assert backend == "x11"
    x, y = panel.client_origin(geometry)
    ImageGrab.grab(bbox=(x, y, x + width, y + height),
                   xdisplay=os.environ["DISPLAY"]).convert("RGB").save(path)


pointer_fixture.snapshot = snapshot
args = ["--opaque"] if mode == "solid" else []
with ExitStack() as stack:
    stack.enter_context(panel.running(out / "wm.log", "openbox"))
    panel.accessibility(stack, out)
    with panel.window(binary, out, "window", *args, title="Glass menu", width=width,
                      height=height) as (pid, wid):
        sys.argv = [os.environ["GLASS_MENU_REPLAY"], str(pid), "x11", wid, str(out)]
        with (out / "tree.json").open("w") as report, redirect_stdout(report):
            runpy.run_path(sys.argv[0], run_name="__main__")
