"""Read Dispatch and Almanac from a private 1× X11 display with software Vulkan."""
import ctypes as c
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sys
import time

sys.path.insert(0, str(Path.cwd() / "ports/linux"))
import grid_panel as panel

ACTIONS = ("open", "maximum", "minimum", "stationary", "close", "catch390",
           "close390", "catch375", "close375", "reverse")
HOLDS = ("press", "aim40", "minimum", "aim55", "home", "aim70", "close")
HELP = ("open", "close", "keyboard", "outside", "reverse")


def trace(wid, action, help_panel):
    x0, y0 = panel.client_origin(wid)
    height = 214 if help_panel else 512
    x = 570 if help_panel else 352
    y = 60 if help_panel else 0
    with panel.display() as (lib, display):
        lib.XGetImage.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_uint,
                                  c.c_uint, c.c_ulong, c.c_int]
        lib.XGetImage.restype = c.c_void_p
        lib.XDestroyImage.argtypes = [c.c_void_p]

        class XImage(c.Structure):
            _fields_ = [(f, c.c_int) for f in ("width", "height", "xoffset", "format")]
            _fields_ += [("data", c.c_void_p)]
            _fields_ += [(f, c.c_int) for f in ("byte_order", "unit", "order", "pad",
                                                  "depth", "stride", "bpp")]

        def sample():
            ptr = lib.XGetImage(display, int(wid), x, y, 1, height, 0xffffffff, 2)
            if not ptr:
                raise RuntimeError("Missing X11 readback")
            try:
                image = XImage.from_address(ptr)
                if (image.byte_order, image.stride, image.bpp) != (0, 4, 32):
                    raise RuntimeError("Expected little-endian BGRX pixels")
                data = c.string_at(image.data, 4 * height)
            finally:
                lib.XDestroyImage(ptr)
            red = data[2::4]
            if help_panel:
                return red[15], sum(red)
            ys = [i for i in range(48, height) if abs(red[i] - 24) <= 24
                  and abs(data[i*4+1] - 126) <= 24 and abs(data[i*4] - 250) <= 24]
            grip = (ys[0] + ys[-1] + 1) // 2 if ys and 2 <= ys[-1] - ys[0] <= 5 else -1
            return grip, red[10]

        def pointer(x, y, *args):
            panel.command("xdotool", "mousemove", x0 + x, y0 + y, *args)

        def click(x, y):
            pointer(x, y, "mousedown", 1, "sleep", "0.025", "mouseup", 1)

        def key(name):
            panel.command("xdotool", "key", "--delay", "2", name)

        rows = [[0, *sample(), -1]]
        if action in ("open", "press", "reverse") or action.startswith("catch"):
            click(*((670, 26) if help_panel else (310, 153)))
        elif action == "outside":
            click(288, 456)
        elif action == "keyboard":
            key("space")
        elif action.startswith("close"):
            key("Escape")
        elif action in ("minimum", "home"):
            key("Home")
        else:
            key("End")

        trigger, held, dragged = -1, False, False
        start = time.monotonic()
        try:
            while True:
                time.sleep(.003)
                edge, red = sample()
                ms = round((time.monotonic() - start) * 1000)
                if trigger < 0:
                    if action == "press" and 350 < edge <= 390:
                        trigger, held = ms, True
                        pointer(352, edge, "mousedown", 1)
                    elif action.startswith("aim") and ms >= int(action[3:]):
                        trigger, held = ms, True
                        pointer(352, 145, "mousedown", 1)
                    elif action == "reverse" and (ms >= 85 if help_panel else 350 < edge <= 482):
                        trigger = ms
                        key("Escape")
                    elif action == "stationary" and 125 < edge < 180:
                        trigger, held = ms, True
                        pointer(352, edge - 8, "mousedown", 1)
                    elif action.startswith("catch") and 350 < edge <= int(action[5:]):
                        trigger, held = ms, True
                        pointer(352, edge, "mousedown", 1)
                if held and action.startswith("catch") and not dragged and ms >= trigger + 340:
                    pointer(352, 245)
                    dragged = True
                if held and ms >= trigger + 480:
                    panel.command("xdotool", "mouseup", 1)
                    held = False
                last = rows[-1]
                mark = (320, 650, 950, trigger + 315, trigger + 460)
                if last[1:] != [edge, red, trigger] or any(last[0] < t <= ms for t in mark):
                    rows.append([ms, edge, red, trigger])
                if ms >= 1000:
                    return rows
        finally:
            if held:
                panel.command("xdotool", "mouseup", 1)


def main():
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        raise RuntimeError("Use a private Vulkan session")
    binary, out = map(Path, sys.argv[1:3])
    out.mkdir()
    help_panel = binary.name == "almanac"
    title = binary.name.title()
    args = [f"--{binary.name}-study"]
    if help_panel:
        args.append("--help-motion")
    reduced = "--reduced" in sys.argv
    if reduced:
        args.append("--reduce-help-motion")
    width, height = (688, 484) if help_panel else (704, 512)
    report = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                  kernel=platform.release(), input="xdotool", display="Xvfb", scale=1,
                  driver=os.environ["VK_DRIVER_FILES"], sha256=sha256(binary.read_bytes()).hexdigest(),
                  reduced=reduced, steps={})
    os.environ["GLASS_TRACE_FIXTURE"] = "1"
    with ExitStack() as session:
        session.enter_context(panel.running(out / "wm.log", "openbox"))
        panel.accessibility(session, out)
        with panel.window(binary, out, "app", *args, title=title, width=width, height=height) as (_, wid):
            time.sleep(1.2)
            actions = HELP if help_panel else HOLDS if "--holds" in sys.argv else ACTIONS
            for action in actions:
                rows = trace(wid, action, help_panel)
                print(action, len(rows), rows[0], rows[-1], flush=True)
                report["steps"][action] = rows
                (out / "steps.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
