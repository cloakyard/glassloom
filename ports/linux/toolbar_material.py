"""Adjust the shared toolbar, disable transparency and repeat after a window resize."""
import json
from pathlib import Path
import subprocess
import sys
import time

from pointer_fixture import fixture_pointer, visible_snapshot


def run(scale, window, folder, backend):
    def key(*keys):
        for k in keys:
            args = ["xdotool", "key", k] if backend == "x11" else ["wtype", "-k", k]
            subprocess.run(args, check=True)
            time.sleep(.15)

    def frame(name):
        time.sleep(.5)
        visible_snapshot(backend, window, folder / (name + ".png"))

    def compact():
        nonlocal window
        if backend == "x11":
            subprocess.run(["xdotool", "windowsize", "--sync", window, str(round(300*scale)),
                            str(round(380*scale))], check=True)
        else:
            subprocess.run(["swaymsg", '[title="^Glass sampler$"]', "resize", "set", "width",
                            "300", "px", "height", "380", "px"], check=True)
            # Sway can move a floating window during resize. Use the new origin
            # for both the virtual pointer and the compositor capture.
            for _ in range(50):
                tree = subprocess.check_output(["swaymsg", "-t", "get_tree"], text=True)
                window = subprocess.check_output(["jq", "-cer", '..|objects|select(.name?=="Glass sampler")|.rect'],
                                                 input=tree, text=True)
                if json.loads(window)["width"] == 300:
                    break
                time.sleep(.05)
            else:
                raise AssertionError(window)
        time.sleep(.5)

    with fixture_pointer(backend, scale, lambda: window) as pointer:
        def click(x, y):
            pointer("move", x, y)
            pointer("press")
            pointer("release")
            pointer("move", 6, 360, delay=.25)

        def sweep(width, prefix=""):
            # The slider has 20 pt margins and 15 pt thumb travel insets.
            for i, name in enumerate(("clear", "quarter", "regular", "three-quarter", "frosted")):
                click(round(35 + (width-70)*i/4), 296)
                frame(prefix + name)
            click(width-43, 335)
            frame(prefix + "opaque")
            click(35, 296)
            frame(prefix + "disabled")
            click(width-43, 335)
            frame(prefix + "restored")

        # A mapped X11 window can still show the inactive material until
        # the first focused redraw. Keep cold-start samples in --activation.
        for _ in range(200):
            if any(line.endswith(" render true") for line in (folder / "app.log").read_text().splitlines()):
                break
            time.sleep(.05)
        else:
            raise RuntimeError("No active toolbar render")
        frame("start")
        click(77, 63)
        key("s", "Down", "Down", "Return")
        frame("sunrise")
        sweep(520)
        click(494, 63)
        frame("inline")
        compact()
        sweep(300, "compact-")
        click(270, 63)
        frame("menu")
        key("Down", "Right", "Down", "Return")
        frame("overflow")


if __name__ == "__main__":
    _, scale, window, folder, *display = sys.argv[1:]
    run(float(scale), window, Path(folder), display[0] if display else "x11")
