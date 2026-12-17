"""Check for missed paints while growing Waypoints on a private 24-bit Xvfb screen."""
import ctypes as c
import json
import subprocess
import sys
import time
from pathlib import Path

from atspi_fixture import example_application

pid, scale, window, directory = sys.argv[1:]
example_application(int(pid))
scale = float(scale)
wid = int(window)
out = Path(directory) / "repaint.json"
x = c.CDLL("libX11.so.6")


def bind(name, result, *args):
    function = getattr(x, name)
    function.argtypes = args
    function.restype = result
    return function


# Read just one scan line. Running 'import' and encoding a PNG for every
# observation would hide the very frames that we want to detect.
open_display = bind("XOpenDisplay", c.c_void_p, c.c_char_p)
close_display = bind("XCloseDisplay", c.c_int, c.c_void_p)
resize = bind("XResizeWindow", c.c_int, c.c_void_p, c.c_ulong, c.c_uint, c.c_uint)
get_image = bind("XGetImage", c.c_void_p, c.c_void_p, c.c_ulong, c.c_int, c.c_int,
                 c.c_uint, c.c_uint, c.c_ulong, c.c_int)
pixel = bind("XGetPixel", c.c_ulong, c.c_void_p, c.c_int, c.c_int)
destroy = bind("XDestroyImage", c.c_int, c.c_void_p)
expected = {480: ["e3ecf5", "fff8ed"], 840: ["d1e7e6", "e3ecf5", "fff8ed"]}


def observe(width):
    # XGetImage is a round trip on the same connection as the resize.
    # A successful read covers the requested width even when GPUI has
    # yet to submit the replacement frame.
    image = get_image(display, wid, 0, round(90*scale), round(width*scale), 1, 0xffffff, 2)
    if not image:
        raise RuntimeError("Cannot read Waypoints on Xvfb")
    try:
        return [f"{pixel(image, round(pos*scale), 0):06x}"
                for pos in (20, 280, 830) if pos < width]
    finally:
        destroy(image)


def transition(width):
    start = time.perf_counter()
    resize(display, wid, round(width*scale), round(440*scale))
    samples = []
    while True:
        colors = observe(width)
        elapsed = time.perf_counter() - start
        if not samples or samples[-1]["rgb"] != colors:
            samples.append(dict(ms=round(elapsed*1000, 2), rgb=colors))
        if colors == expected[width]:
            return dict(width=width, samples=samples)
        if elapsed > 5:
            raise RuntimeError(f"Paint stalled at {width} × 440, observations {samples}")
        time.sleep(.004)


display = open_display(None)
if not display:
    raise RuntimeError("Missing Xvfb display")
try:
    subprocess.run(["xdotool", "windowmove", window, "0", "0", "key", "3"], check=True)
    transition(840)
    # Do not inject pointer or keyboard events between resize and paint.
    records = [transition(width) for _ in range(10) for width in (480, 840)]
    out.write_text(json.dumps(dict(scale=scale, transitions=records), indent=2)+"\n")
    growth = records[1::2]
    black = sum(row["samples"][0]["rgb"][-1] == "000000" for row in growth)
    print(scale, "×", black, "of", len(growth), "initially black at right,",
          "last complete sample by", max(row["samples"][-1]["ms"] for row in growth), "ms")
finally:
    close_display(display)
