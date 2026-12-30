"""Record only the private Xvfb client. Run from the repository root via run.sh."""
import ctypes as c
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sys
import time

from PIL import Image

sys.path.insert(0, str(Path.cwd() / "ports/linux"))
import grid_panel as panel
from atspi_fixture import Atspi, descendants, example_application, read_snapshot
from search_panel import nodes, send


def command(*args):
    panel.command("xdotool", *args)


def key(name):
    command("key", "--delay", "8", name)


def hold(name):
    command("keydown", name)
    try:
        time.sleep(1.15)
    finally:
        command("keyup", name)


def text_input(program, output):
    with panel.window(program, output, "app", title="Glassloom X11 fixture", width=320, height=128):
        time.sleep(.5)
        hold("b")
        key("b")
        key("ctrl+a")
        key("c")
        command("key", "--delay", "8", "a", "a")
        hold("Escape")
        key("Escape")
        time.sleep(.35)


def peers(app):
    rows = read_snapshot(lambda: nodes(app))
    return {r["name"] + (" dialog" if r["role"] == "dialog" else ""):
            [r["role"], *r["bounds"], r["focused"], r["enabled"]] for r in rows
            if r["name"] in ("Calendar help", "Session help", "Done", "Back")}


def nested(wid, app, report):
    states = report["states"]

    def step(name, action):
        action()
        time.sleep(.42)
        states[name] = peers(app)

    def invoke(name):
        send(wid, app, ["invoke", name], None)

    step("click", lambda: send(wid, app, ["click", "Calendar_help"], None))
    step("single", lambda: key("Escape"))
    step("open", lambda: invoke("Calendar_help"))
    step("next", lambda: key("Tab"))
    step("previous", lambda: key("shift+Tab"))
    step("session", lambda: key("space"))
    step("blocked", lambda: key("Tab"))
    step("held", lambda: hold("Escape"))
    step("fresh", lambda: key("Escape"))
    step("reopen", lambda: invoke("Calendar_help"))
    step("invoke", lambda: invoke("Session_help"))
    step("back", lambda: invoke("Back"))
    step("done", lambda: invoke("Done"))
    step("keyboard", lambda: key("space"))
    step("child", lambda: key("space"))
    step("return", lambda: key("space"))
    step("last", lambda: key("Tab"))
    step("finished", lambda: key("space"))


class Client:
    """XGetImage of the 352 × 320 top right corner in a 688 × 484 client."""

    def __init__(self, lib, display, wid):
        self.lib, self.display, self.wid = lib, display, int(wid)
        lib.XGetImage.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_uint,
                                  c.c_uint, c.c_ulong, c.c_int]
        lib.XGetImage.restype = c.c_void_p
        lib.XDestroyImage.argtypes = [c.c_void_p]

    class Header(c.Structure):
        _fields_ = [(f, c.c_int) for f in ("width", "height", "xoffset", "format")]
        _fields_ += [("data", c.c_void_p)]
        _fields_ += [(f, c.c_int) for f in ("byte_order", "unit", "order", "pad",
                                              "depth", "stride", "bpp")]

    def read(self):
        ptr = self.lib.XGetImage(self.display, self.wid, 336, 0, 352, 320, 0xffffffff, 2)
        if not ptr:
            raise RuntimeError("Missing X11 readback")
        try:
            image = self.Header.from_address(ptr)
            if (image.byte_order, image.stride, image.bpp) != (0, 352 * 4, 32):
                raise RuntimeError("Expected little-endian BGRX pixels")
            raw = c.string_at(image.data, 352 * 320 * 4)
        finally:
            self.lib.XDestroyImage(ptr)
        return Image.frombytes("RGB", (352, 320), raw, "raw", "BGRX")


def animated(wid, app, client, out, report):
    states = report["states"]
    _, x, y, w, h, *_ = states["start"]["Calendar help"]
    x += w // 2
    y += h // 2
    command("mousemove", "--window", wid, x, y)
    time.sleep(.3)
    images, faces = [], []
    times = report["times"] = {}

    def snapshot(name):
        frame = client.read()
        faces.append(frame.crop((x-336-35, y-36, x-336+35, y+36)))
        states[name] = peers(app)

    def record(name, action, duration=.54, reverse=False, resume=None):
        samples = times[name] = []
        previous = None

        def sample(ms):
            nonlocal previous
            frame = client.read().resize((88, 80), Image.Resampling.NEAREST).tobytes()
            if ms == 0 or frame != previous or ms >= duration * 1000:
                images.append(frame)
                samples.append(round(ms, 3))
                previous = frame

        sample(0)
        action()
        start = time.monotonic()
        while True:
            time.sleep(.004)
            ms = (time.monotonic() - start) * 1000
            sample(ms)
            if reverse and ms >= 85:
                report["interruptMs"] = round(ms, 3)
                key("Escape")
                reverse = False
            if resume is not None and ms >= 54:
                report["resumeMs"] = round(ms, 3)
                resume()
                resume = None
            if ms >= duration * 1000:
                break

    if "--startup" in sys.argv:
        for trial in ("first", "second"):
            record(trial + "-down", lambda: command("mousedown", 1), .24)
            record(trial, lambda: command("mouseup", 1), .68)
            record(trial + "-escape", lambda: key("Escape"))
        Image.frombytes("RGB", (88 * 80, len(images)), b"".join(images)).save(out / "samples.png")
        return
    snapshot("rest")
    started = time.monotonic()
    record("down", lambda: command("mousedown", 1), .235)
    snapshot("held")
    report["heldMs"] = round((time.monotonic() - started) * 1000, 3)
    record("lift", lambda: command("mouseup", 1), .72)
    snapshot("opened")
    record("escape", lambda: key("Escape"))
    states["closed"] = peers(app)
    record("keyboard", lambda: key("space"))
    states["keyboard"] = peers(app)
    record("outside", lambda: send(wid, app, ["288", "456"], None))
    states["outside"] = peers(app)
    command("mousemove", "--window", wid, x, y)
    time.sleep(.25)
    click = lambda: command("mousedown", 1, "sleep", ".025", "mouseup", 1)
    record("warm", click)
    states["warm"] = peers(app)
    record("done", lambda: key("space"))
    states["done"] = peers(app)
    record("reverse", click, reverse=True)
    states["interrupted"] = peers(app)
    record("accessible", lambda: send(wid, app, ["invoke", "Calendar_help"], None))
    states["accessible"] = peers(app)
    if report["profile"] != "reduced":
        opener = next(n for n in descendants(app)
                      if n.get_name() == "Calendar help" and n.get_role_name() == "button")
        action = opener.get_action_iface()
        index = next(i for i in range(action.get_n_actions()) if action.get_action_name(i) == "click")
        record("resume", lambda: key("Escape"), resume=lambda: action.do_action(index))
        states["resumed"] = peers(app)
    if "Done" in list(states.values())[-1]:
        record("action", lambda: send(wid, app, ["invoke", "Done"], None))
    states["finished"] = peers(app)
    strip = Image.new("RGB", (210, 72))
    for index, frame in enumerate(faces):
        strip.paste(frame, (index * 70, 0))
    strip.save(out / "faces.png")
    Image.frombytes("RGB", (88 * 80, len(images)), b"".join(images)).save(out / "samples.png")


def main():
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        raise RuntimeError("Use a private Vulkan session")
    program, out = map(Path, sys.argv[1:3])
    out.mkdir()
    profile = sys.argv[3]
    report = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                  kernel=platform.release(), input="xdotool", display="Xvfb", scale=1,
                  driver=os.environ["VK_DRIVER_FILES"], sha256=sha256(program.read_bytes()).hexdigest(),
                  profile=profile, states={})
    os.environ["GLASS_TRACE_FIXTURE"] = "1"
    with ExitStack() as session:
        session.enter_context(panel.running(out / "wm.log", "openbox"))
        panel.accessibility(session, out)
        if "--dark" in sys.argv:
            setting = panel.command("gdbus", "call", "--session", "--dest",
                                    "org.freedesktop.portal.Desktop", "--object-path",
                                    "/org/freedesktop/portal/desktop", "--method",
                                    "org.freedesktop.portal.Settings.ReadOne",
                                    "org.freedesktop.appearance", "color-scheme")
            report["appearance"] = setting
        if profile == "keys":
            text_input(program, out)
        else:
            args = ["--almanac-study", "--help-motion"]
            if profile == "touch":
                args.append("--touch")
            if profile == "reduced":
                args.append("--reduce-help-motion")
            if "--nested" in sys.argv:
                args.append("--nested-help")
            with panel.window(program, out, "app", *args, title="Almanac", width=688, height=484) as (pid, wid):
                app = example_application(pid)
                app.set_cache_mask(Atspi.Cache.NONE)
                time.sleep(.6)
                report["states"]["start"] = peers(app)
                if "--nested" in sys.argv:
                    nested(wid, app, report)
                else:
                    with panel.display() as (lib, display):
                        animated(wid, app, Client(lib, display, wid), out, report)
    log = (out / "app.log").read_text().splitlines()
    report["actions"] = [line for line in log if line.startswith(
        ("Calendar help", "Session help", "Dismiss ", "down ", "up "))]
    (out / "events.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
