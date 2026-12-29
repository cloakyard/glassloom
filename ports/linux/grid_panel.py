"""Collect grid pixels, X11 event delivery and AT-SPI fields for verify-grid-guests.py."""
import ast
import ctypes as c
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

from atspi_fixture import Atspi, GLib, descendants, eventually, example_application

# Keep the window decoration and corners outside the comparison.
LEFT, TOP, WIDTH, HEIGHT = 40, 34, 440, 312


def command(*args):
    return subprocess.check_output([str(a) for a in args], text=True, timeout=12).strip()


@contextmanager
def running(log, *args):
    with log.open("wb") as stream:
        process = subprocess.Popen(args, stdout=stream, stderr=stream)
        try:
            yield process
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def accessibility(stack, folder):
    # Only the temporary session bus launched by capture-grid-linux is modified.
    # Recent Ubuntu exposes IsEnabled while earlier images use ScreenReaderEnabled.
    bus = ("gdbus", "call", "--session", "--dest", "org.a11y.Bus",
           "--object-path", "/org/a11y/bus", "--method")
    for prop in ("IsEnabled", "ScreenReaderEnabled"):
        try:
            command(*bus, "org.freedesktop.DBus.Properties.Set", "org.a11y.Status", prop, "<true>")
            break
        except subprocess.CalledProcessError:
            if prop == "ScreenReaderEnabled":
                raise
    address, = ast.literal_eval(command(*bus, "org.a11y.Bus.GetAddress"))
    os.environ["AT_SPI_BUS_ADDRESS"] = address
    # Private sessions may not have a systemd instance to start the registry.
    files = command("dpkg-query", "-L", "at-spi2-core").splitlines()
    registry = next((f for f in files if f.endswith("/at-spi2-registryd")), None)
    if registry:
        stack.enter_context(running(folder / "registry.log", registry))
    command("gdbus", "wait", "--address", address, "--timeout", 8, "org.a11y.atspi.Registry")


@contextmanager
def window(binary, folder, label, *args, title="Glassloom intrinsic grid", height=380, width=520):
    with running(folder / (label + ".log"), binary, *args) as app:
        def find():
            if app.poll() is not None:
                raise RuntimeError(f"{label} window exited with {app.returncode}")
            try:
                return command("xdotool", "search", "--onlyvisible", "--name", f"^{title}$")
            except subprocess.CalledProcessError:
                return None

        # Cold software Vulkan startup can outlast an accessibility polling cycle.
        deadline = time.monotonic() + 40
        while not (wid := find()):
            if time.monotonic() >= deadline:
                raise RuntimeError(f"No {title} window")
            time.sleep(.2)
        time.sleep(.45)
        command("xdotool", "windowfocus", "--sync", wid)
        geometry = command("xdotool", "getwindowgeometry", "--shell", wid)
        print(label, wid, geometry)
        if f"WIDTH={width}" not in geometry.splitlines() or f"HEIGHT={height}" not in geometry.splitlines():
            raise RuntimeError(f"Expected a {width} by {height} window")
        yield app.pid, wid
    time.sleep(.1)


@contextmanager
def display():
    x = c.CDLL("libX11.so.6")
    x.XOpenDisplay.argtypes = [c.c_char_p]
    x.XOpenDisplay.restype = c.c_void_p
    x.XCloseDisplay.argtypes = [c.c_void_p]
    handle = x.XOpenDisplay(None)
    if not handle:
        raise RuntimeError("Cannot open the replay display")
    try:
        yield x, handle
    finally:
        x.XCloseDisplay(handle)


def keycode(name):
    # Some xdotool versions synthesize Alt+F6 for F6 on recent XKB maps.
    # Send the unmodified physical key on our private Xvfb display instead.
    if not (name.startswith("F") and name[1:].isdigit()):
        return name
    with display() as (x, handle):
        x.XStringToKeysym.argtypes = [c.c_char_p]
        x.XStringToKeysym.restype = c.c_ulong
        x.XKeysymToKeycode.argtypes = [c.c_void_p, c.c_ulong]
        x.XKeysymToKeycode.restype = c.c_ubyte
        code = x.XKeysymToKeycode(handle, x.XStringToKeysym(name.encode("ascii")))
        if not code:
            raise ValueError(f"No X11 keycode for {name}")
        return str(code)


def client_origin(wid):
    # xdotool can count a reparenting window manager's decoration twice.
    with display() as (x, handle):
        x.XDefaultRootWindow.argtypes = [c.c_void_p]
        x.XDefaultRootWindow.restype = c.c_ulong
        x.XTranslateCoordinates.argtypes = [
            c.c_void_p, c.c_ulong, c.c_ulong, c.c_int, c.c_int,
            c.POINTER(c.c_int), c.POINTER(c.c_int), c.POINTER(c.c_ulong),
        ]
        left, top, child = c.c_int(), c.c_int(), c.c_ulong()
        if not x.XTranslateCoordinates(handle, int(wid), x.XDefaultRootWindow(handle), 0, 0,
                                       c.byref(left), c.byref(top), c.byref(child)):
            raise RuntimeError("The client is on another X11 screen")
        return left.value, top.value


def capture(wid, filename):
    if shutil.which("import"):
        command("import", "-window", wid, "+repage", "-crop", f"{WIDTH}x{HEIGHT}+{LEFT}+{TOP}",
                "+repage", "-define", "png:exclude-chunk=time", "png24:" + str(filename))
    else:
        from PIL import ImageGrab
        left, top = client_origin(wid)
        x, y = left + LEFT, top + TOP
        ImageGrab.grab(bbox=(x, y, x + WIDTH, y + HEIGHT), xdisplay=os.environ["DISPLAY"]).convert("RGB").save(filename)


def tiles(binary, folder, reader=False):
    poses = json.loads((folder / "points.json").read_text())
    log = folder / "tiles.log"
    options = dict(title="Glassloom variable tracks", height=480) if reader else {}
    with window(binary, folder, "tiles", **options) as (_, wid):
        # Wait for each pose to be acknowledged before sampling its pixels.
        for index, pose in enumerate(poses):
            if index:
                command("xdotool", "key", "--delay", 35, "space")
                if reader:
                    if pose["kind"] == "interrupt":
                        time.sleep(.085)
                        command("xdotool", "key", keycode("F3"))
                    if pose["name"].endswith("-animated"):
                        time.sleep(.55)
                else:
                    eventually(lambda: f"pose {index}" in log.read_text().splitlines(),
                               f"No acknowledgement of pose {index}")
            time.sleep(.18 if index else .5)
            capture(wid, folder / f"{index}.png")
            for x, y, _ in pose["points"]:
                command("xdotool", "mousemove", "--window", wid, LEFT + round(x), TOP + round(y),
                        "mousedown", 1, "sleep", .012, "mouseup", 1)
                time.sleep(.025)
            print(index, pose["name"])
        if reader:
            command("xdotool", "key", "space")
            time.sleep(.2)


def fields(binary, folder, title, case=None):
    if case:
        folder = folder / case
        folder.mkdir()
    with window(binary, folder, "fields", "--focus-study", *([case] if case else []),
                title=title, height=480 if case else 380) as (pid, wid):
        app = example_application(pid)
        context = GLib.MainContext.default()

        def controls():
            while context.pending():
                context.iteration(False)
            rows = []
            for node in descendants(app):
                if node.get_role() not in (Atspi.Role.ENTRY, Atspi.Role.TEXT):
                    continue
                node.clear_cache()
                check = node.get_state_set().contains
                box = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
                value = Atspi.Text.get_text(node.get_text_iface(), 0, -1) or ""
                rows.append(dict(name=node.get_name(), role=node.get_role_name(), value=value,
                                 enabled=check(Atspi.StateType.ENABLED), focused=check(Atspi.StateType.FOCUSED),
                                 bounds=[box.x - LEFT, box.y - TOP, box.width, box.height]))
            return rows if len(rows) == 2 else None

        sequence = [(None, "initial"), ("Tab", "focus-first"), ("F2", "touch"), ("a", "type-first"),
                    ("Tab", "tab"), ("F2", "desktop"), ("b", "type-second"), ("shift+Tab", "backtab")]
        states = []
        report = dict(backend="x11", display="Xvfb", scale=1, os=platform.freedesktop_os_release()["PRETTY_NAME"],
                      machine=platform.machine(), kernel=platform.release(), driver=os.environ["VK_DRIVER_FILES"],
                      input="xdotool", crop=[LEFT, TOP, WIDTH, HEIGHT], fields=True, states=states)
        for key, step in sequence:
            if key:
                command("xdotool", "key", "--delay", 35, keycode(key))
            time.sleep(.33)
            states.append(dict(step=step, controls=eventually(controls, "Expected two AT-SPI fields")))
            (folder / "fields.json").write_text(json.dumps(report, indent=2) + "\n")
            capture(wid, folder / f"field-{step}.png")


if __name__ == "__main__":
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        sys.exit("Run scripts/capture-grid-linux to isolate the display and accessibility session")
    executable, output = map(Path, sys.argv[1:3])
    adaptive = sys.argv[3:] == ["adaptive"]
    with ExitStack() as session:
        if shutil.which("openbox"):
            session.enter_context(running(output / "wm.log", "openbox"))
        accessibility(session, output)
        if sys.argv[3:] == ["stack_reader"]:
            HEIGHT = 408
            tiles(executable, output, reader=True)
            for case in ("vertical-stack", "horizontal-stack", "vertical-grid", "horizontal-grid"):
                fields(executable, output, "Glassloom variable tracks", case)
        else:
            if not adaptive:
                tiles(executable, output)
            fields(executable, output, "Glassloom adaptive editors" if adaptive else "Glassloom intrinsic grid")
