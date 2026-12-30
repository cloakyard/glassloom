"""Drive Lightbox through its real tray service on a private X11/D-Bus session."""
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from gi.repository import Gio, GLib
from PIL import Image, ImageGrab

sys.path.insert(0, str(Path.cwd() / "ports/linux"))
from atspi_fixture import Atspi, eventually, example_application, read_snapshot
import grid_panel as panel
from search_panel import nodes, send

ITEM = "org.kde.StatusNotifierItem"
DBUS = "org.freedesktop.DBus"
NAMES = ("Capture", "Take Photo", "Scan Document", "Add Sketch", "Next device", "Done")


def command(*args):
    return panel.command("xdotool", *args)


def key(name):
    command("key", "--delay", 8, name)


def peers(app):
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    app.clear_cache()
    rows = read_snapshot(lambda: nodes(app))
    return {row["role"] + "/" + row["name"]:
            [*row["bounds"], row["focused"], row["enabled"]] for row in rows
            if row["name"] in NAMES and row["role"] in ("button", "menu", "menu item", "dialog")}


def signals(wid, app, service, out, record):
    # Capture only the top right of this 680 x 456 client. A private Xvfb
    # session has no third-party windows, notifications or physical pointer.
    x, y = panel.client_origin(wid)
    box = (x + 344, y + 44, x + 680, y + 244)
    times, states, samples = record["times"], record["states"], []

    def image():
        return ImageGrab.grab(bbox=box, xdisplay=os.environ["DISPLAY"]).convert("RGB")

    def snapshot(stage, save=False):
        states[stage] = peers(app)
        if save:
            image().save(out / (stage + ".png"))
        (out / "events.json").write_text(json.dumps(record, indent=2))
        print(stage, *[k for k, row in states[stage].items() if row[4]], flush=True)

    def step(stage, action, save=False):
        action()
        time.sleep(.38)
        snapshot(stage, save)

    def transition(label, action, save=False, interrupt=False):
        clock = times[label] = []

        def read():
            return image().resize((84, 50), Image.Resampling.NEAREST).tobytes()

        previous = read()
        samples.append(previous)
        clock.append(0)
        start = time.monotonic()
        action()
        while True:
            frame = read()
            ms = (time.monotonic() - start) * 1000
            if frame != previous or ms >= 580:
                samples.append(frame)
                clock.append(round(ms, 3))
                previous = frame
            if interrupt and ms >= 85:
                record["interruptMs"] = round(ms, 3)
                key("Escape")
                interrupt = False
            if ms >= 580:
                break
            time.sleep(.004)
        snapshot(label, save)
        Image.frombytes("RGB", (84 * 50, len(samples)), b"".join(samples)).save(out / "samples.png")

    def activate(method="Activate"):
        record.setdefault("calls", []).append(method)
        service(ITEM, method, GLib.Variant("(ii)", (12, 10)))

    def invoke(title):
        send(wid, app, ["invoke", title.replace(" ", "_")], None)

    def move(stage, title):
        left, top, width, height, *_ = states[stage][title]
        command("mousemove", "--window", wid, left + width // 2, top + height // 2)

    scan = "menu item/Scan Document"

    def replace():
        command("mousemove", "--window", wid, 75, 320)
        step("replace", activate)
        move("replace", scan)
        step("old-command", lambda: command("mousedown", 1))
        step("offline", lambda: invoke("Offline"))
        step("scanner", lambda: invoke("Scanner"))
        step("stale", lambda: command("mouseup", 1))
        command("mousemove", "--window", wid, 75, 320)
        if "--baseline" not in sys.argv:
            snapshot("fresh")
            move("fresh", scan)
            step("fresh-armed", lambda: command("mousedown", 1))
            step("fresh-import", lambda: command("mouseup", 1))
            command("mousemove", "--window", wid, 75, 320)
        step("finished", lambda: key("Escape"))
        step("closing", activate)

    command("mousemove", "--window", wid, 75, 320)
    snapshot("rest", True)
    for mode in ("menu", "panel"):
        if mode == "panel":
            step("switch", lambda: key("v"))
        transition(mode + "-cold", activate)
        step(mode + "-ready", lambda: key("Escape"))
        transition(mode + "-open", activate, True)
        if mode == "menu":
            step("skip", lambda: key("Down"), True)
        else:
            step("done", lambda: key("Tab"))
            step("wrap", lambda: key("Tab"))
            step("reverse", lambda: key("shift+Tab"))
        transition(mode + "-escape", lambda: key("Escape"))
        transition(mode + "-context", lambda: activate("ContextMenu"), True)
        transition(mode + "-exit", lambda: key("Escape"))
        if "--baseline" in sys.argv:
            return replace()
        step(mode + "-secondary", lambda: activate("SecondaryActivate"))
        step(mode + "-toggle", activate)
    transition("interrupt", activate, interrupt=True)
    step("panel-atspi", lambda: invoke("Capture"))
    step("done-atspi", lambda: invoke("Done"))
    step("outside-open", activate)
    step("outside", lambda: send(wid, app, [75, 320], None))
    command("windowminimize", wid)
    time.sleep(.55)

    def active():
        try:
            return command("getactivewindow") == str(wid)
        except subprocess.CalledProcessError:
            return False

    record["minimized"] = not active()
    step("restore", activate)
    record["restored"] = active()
    if not record["restored"]:
        command("windowactivate", "--sync", wid)
        time.sleep(.5)
    step("restore-exit", lambda: key("Escape"))
    step("switch-back", lambda: key("v"))
    step("menu-atspi", lambda: invoke("Capture"))
    step("scan-atspi", lambda: invoke("Scan Document"))
    transition("keyboard", lambda: key("space"))
    step("down", lambda: key("Down"))
    step("enter", lambda: key("Return"))
    step("pointer", activate)
    move("pointer", scan)
    step("held", lambda: command("mousedown", 1), True)
    move("pointer", "menu item/Add Sketch")
    step("miss", lambda: command("mouseup", 1))
    step("miss-exit", lambda: key("Escape"))
    command("mousemove", "--window", wid, 75, 320)
    step("again", activate)
    move("again", scan)
    step("armed", lambda: command("mousedown", 1))
    step("import", lambda: command("mouseup", 1))
    replace()


def main():
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        raise RuntimeError("Use the isolated run.sh wrapper")
    binary, out = map(Path, sys.argv[1:3])
    out.mkdir()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    record = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                  kernel=platform.release(), input="xdotool", display="Xvfb", scale=1,
                  driver=os.environ["VK_DRIVER_FILES"], sha256=sha256(binary.read_bytes()).hexdigest(),
                  states={}, times={})

    def call(dest, path, interface, method, args):
        return bus.call_sync(dest, path, interface, method, args, None,
                             Gio.DBusCallFlags.NONE, 3000, None).unpack()

    def query(method):
        return call(DBUS, "/org/freedesktop/DBus", DBUS, method, GLib.Variant("(s)", (name,)))[0]

    with ExitStack() as session:
        session.enter_context(panel.running(out / "wm.log", "openbox"))
        panel.accessibility(session, out)
        # No watcher yet. The same command menu remains available in the app.
        os.environ["GLASS_LIGHTBOX_REPORT"] = str(out / "fallback.tsv")
        with panel.window(binary, out, "fallback", title="Lightbox", width=680, height=456) as (pid, wid):
            app = example_application(pid)
            app.set_cache_mask(Atspi.Cache.NONE)
            time.sleep(.5)
            record["fallbackStart"] = peers(app)
            send(wid, app, ["click", "Capture"], None)
            def fallback_menu():
                state = peers(app)
                return state if "menu/Capture" in state else None

            record["fallback"] = eventually(fallback_menu, "in-app fallback was unavailable")
            key("Escape")
            time.sleep(.4)
            record["fallbackExit"] = peers(app)
        os.environ["GLASS_LIGHTBOX_REPORT"] = str(out / "actions.tsv")
        def watcher(folder):
            return session.enter_context(panel.running(folder / "watcher.log", sys.executable, "-B",
                                                       "ports/linux/status_watcher.py", folder))

        first = watcher(out)
        eventually(lambda: (out / "watcher-ready").is_file(), "watcher did not start")
        appearance, = call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                           "org.freedesktop.portal.Settings", "ReadOne",
                           GLib.Variant("(ss)", ("org.freedesktop.appearance", "color-scheme")))
        record["appearance"] = appearance
        with panel.window(binary, out, "app", title="Lightbox", width=680, height=456) as (pid, wid):
            app = example_application(pid)
            app.set_cache_mask(Atspi.Cache.NONE)
            eventually(lambda: (out / "status-name").is_file(), "item did not register")
            name = (out / "status-name").read_text()
            record["ownerMatches"] = query("GetConnectionUnixProcessID") == pid

            def service(interface, method, args):
                return call(name, "/StatusNotifierItem", interface, method, args)

            record["properties"], = service("org.freedesktop.DBus.Properties", "GetAll",
                                            GLib.Variant("(s)", (ITEM,)))
            if "--baseline" in sys.argv:
                signals(wid, app, service, out, record)
            first.terminate()
            first.wait(timeout=5)
            second = out / "second"
            second.mkdir()
            watcher(second)
            eventually(lambda: (second / "watcher-ready").is_file(), "replacement watcher")
            time.sleep(.5)
            registration = second / "status-name"
            record["registeredAgain"] = registration.is_file() and registration.read_text() == name
            if "--baseline" not in sys.argv:
                signals(wid, app, service, out, record)
            key("alt+F4")
            time.sleep(.8)
            record["ownerClosed"] = not query("NameHasOwner")
        record["removed"] = eventually(lambda: not query("NameHasOwner"), "stale registration")
    (out / "events.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
