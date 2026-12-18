"""Replay the library, sidebar or adaptive toolbar with Orca and record the disposable desktop's audio output."""
from array import array
from contextlib import ExitStack, contextmanager, nullcontext
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time
import wave

STEPS = [
    ("opened", None, ("Find places entry",)),
    ("filter", "p", ("p",)),
    ("list", "Tab", ("Places tree",)),
    ("selected", "Down", ("Pine",)),
    ("find", "ctrl+f", ("Find places entry", "p selected")),
    ("settings", "ctrl+comma", ("Library Settings", "Profile entry", "Home selected")),
]
# A 192 pt sidebar fits six lines. Prepare each disclosure before
# recording Down so the child's announcement has its own audio window.
SIDEBAR_STEPS = [
    ("inbox", "Tab", ("Inbox",)),
    ("shared", "Up", ("Shared",)),
    ("removed", "d", ("Inbox",)),
    ("saved", "Down", ("Saved",)),
    ("local", "Down", ("Local",)),
    ("recent", "Down", ("Recent",)),
    ("archive", "Down", ("Archive",)),
    ("projects", "Down", ("Projects",)),
    ("design", "Down", ("Design",)),
    ("icons", "Down", ("Icons",)),
    ("parent", "Left", ("Design",)),
]
PREPARE_SIDEBAR = {"shared": "i", "recent": "Right", "design": "Right", "icons": "Right"}
RETURN_STEPS = [
    ("closed", "ctrl+w", ("Place Library frame",)),
    ("refind", "ctrl+f", ("Find places entry", "p selected")),
]
# The GTK control stays in the same field until Settings. GTK exposes the
# accessible role as "text" and selecting the query need not repeat the label.
GTK_STEPS = [
    ("opened", None, ("Find places text",)),
    ("filter", "p", ("p",)),
    ("find", "ctrl+f", ("p selected",)),
    ("settings", "ctrl+comma", ("Library Settings", "Profile text", "Home selected")),
]
SEARCH = dict(role="entry", name="Find places")
FOCUS = {
    "opened": SEARCH, "filter": SEARCH, "find": SEARCH,
    "list": dict(role="tree", name="Places"),
    "selected": dict(role="tree item", name="Pine"),
    "settings": dict(role="entry", name="Profile"),
    "closed": dict(role="frame", name="Place Library"), "refind": SEARCH,
}
RATE = 16000


@contextmanager
def running(command, output, env=None):
    process = subprocess.Popen(command, stdout=output, env=env)
    try:
        yield process
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def stop_reader(reader, press):
    """Finish the debug log after the last recorded input, with the app still open."""
    reader.terminate()
    # Orca handles SIGTERM in Python. Wake its blocking Atspi.event_main()
    # after closing the last measurement window, without invoking a command.
    if press is not None:
        press("Tab")
    try:
        reader.wait(timeout=8)
    except subprocess.TimeoutExpired:
        reader.kill()
        reader.wait()


@contextmanager
def fixed_keyboard():
    """Give the reader and the application one unchanged layout for the whole session."""
    with subprocess.Popen(["/build/debug/examples/fixture_keyboard"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as device:
        def expect(message):
            if not select.select([device.stdout], [], [], 5)[0] or device.stdout.readline().strip() != message:
                raise RuntimeError(f"Wayland fixture keyboard did not reply {message}")

        def send(shortcut):
            print(shortcut, file=device.stdin, flush=True)
            expect("ok")

        try:
            expect("ready")
            yield send
        finally:
            device.stdin.close()
            try:
                device.wait(timeout=3)
            except subprocess.TimeoutExpired:
                device.kill()
                raise
        assert device.returncode == 0


def key(backend, shortcut):
    if backend == "x11":
        args = ["xdotool", "key", shortcut]
    else:
        modifier, _, name = shortcut.rpartition("+")
        args = ["wtype", "-M", modifier, "-k", name, "-m", modifier] if modifier else ["wtype", "-k", name]
    subprocess.run(args, check=True, timeout=10)


def events_in_window(lines, start, end):
    for line in lines:
        match = re.match(r"^(\d\d:\d\d:\d\d\.\d+) - (.*)", line)
        if match:
            clock = datetime.strptime(match[1], "%H:%M:%S.%f").time()
            when = datetime.combine(start.date(), clock)
            if end.date() != start.date() and clock < start.time():
                when += timedelta(days=1)
            if start <= when < end:
                yield match[2]


def speech_in_window(lines, start, end):
    phrases = []
    for event in events_in_window(lines, start, end):
        match = re.match(r"^SPEECH OUTPUT: '(.*?)' \{", event)
        if match:
            phrases.append(match[1])
    return phrases


def filter_diagnostics(lines, start, end):
    """Keep Orca's classification, never the raw input log."""
    events = list(events_in_window(lines, start, end))
    reasons = [match[1] for event in events if (match := re.search(
        r"Reason for object:text-changed:insert .*TextEventReason\.([A-Z_]+)", event))]
    return dict(reasons=reasons, skipped=any(
        "Not speaking inserted string due to lack of cause" in event for event in events))


def modifier_symbols(keymap):
    """Report which keys Orca can map, without retaining the full keyboard layout."""
    symbols = keymap.split("xkb_symbols", 1)[1].split("xkb_geometry", 1)[0]
    return [name for name in ("Insert", "KP_Insert", "Caps_Lock", "Control_L")
            if re.search(r"\b" + name + r"\b", symbols)]


def reader_keys(display):
    keymap = subprocess.check_output(["xkbcomp", "-w", "0", "-xkb", display, "-"],
                                     text=True, timeout=5)
    return modifier_symbols(keymap)


def toolbar_steps():
    table = Path(__file__).resolve().parents[2] / "crates/glassloom/examples/adaptive_toolbar/bidi.tsv"
    captions = {k: (ar, he) for k, ar, he in
                (line.split("\t") for line in table.read_text(encoding="utf-8").splitlines())}
    # Keep the full row names, including the disabled command in the parent.
    return [(step, shortcut, tuple(captions[k][lang] for k in keys)) for step, shortcut, lang, keys in (
        ("more", None, 0, ["More"]),
        ("navigation", "space", 0, ["Previous", "Next"]),
        ("tools", "Down", 0, ["Pin", "Copy", "Share"]),
        ("pin", "Left", 0, ["Pin"]),
        ("share", "Down", 0, ["Share"]),
        ("translated", "F1", 1, ["Share"]),
        ("hebrew-pin", "Up", 1, ["Pin"]),
        ("hebrew-share", "Down", 1, ["Share"]),
        ("return", "Return", 1, ["More"]),
    )]


# Type the query outside the speech window. Wayland key echo depends on
# compositor support and is graded separately in the library key study.
SEARCH_STEPS = [
    ("opened", None, ("Find places",)),
    ("water", "ctrl+Next", ("Water",)),
    ("all", "ctrl+Prior", ("All",)),
    ("last", "Up", ("Lyon",)),
    ("filter-water", "ctrl+Next", ("Water",)),
    ("first", "Down", ("Lake",)),
    ("second", "Down", ("Lagoon",)),
    ("previous", "Up", ("Lake",)),
    ("submit", "Return", ("Find places", "Lake")),
]


def checkpoints(client, delivery=False):
    if client == "search":
        return SEARCH_STEPS
    if client == "toolbar":
        return toolbar_steps()
    steps = {"gtk": GTK_STEPS, "glassloom": STEPS, "sidebar": SIDEBAR_STEPS}[client]
    return steps + RETURN_STEPS if delivery and client == "glassloom" else steps


def failures(report):
    """Check each step even if an earlier key echo was missing or the reader exited."""
    issues = {}
    client = report.get("client", "glassloom")
    for name, _, expected in checkpoints(client, "delivery" in report):
        state = report["states"].get(name)
        if state is None:
            issues[name] = ["missing checkpoint"]
            continue
        spoken = " ".join(state["phrases"]).casefold()
        problems = [f"missing {phrase}" for phrase in expected
                    if not re.search(r"\b" + re.escape(phrase.casefold()) + r"\b", spoken)]
        # A later selection announcement can include the query. It is not key echo.
        if name == "filter" and not problems and not any(
                phrase.casefold().strip() == "p" for phrase in state["phrases"]):
            problems.append("missing p")
        if state["active_audio_ms"] < 50:
            problems.append("insufficient audio")
        if client == "toolbar":
            target = dict(role="button" if name in ("more", "return") else "menu item",
                          name=" / ".join(expected))
        elif client == "search":
            if name in ("opened", "submit"):
                target = SEARCH
            else:
                role = "radio button" if name in ("water", "all", "filter-water") else "list item"
                target = dict(role=role, name=expected[0])
        elif client == "sidebar":
            target = dict(role="tree item", name=expected[0])
        else:
            target = dict(FOCUS[name], role="text") if client == "gtk" else FOCUS[name]
        if state.get("focus") is None:
            problems.append("focus unavailable")
        elif state["focus"] != target:
            problems.append("wrong focus")
        if report["interrupted"] and report["interrupted"]["state"] == name:
            problems.append("interrupted")
        if problems:
            issues[name] = problems
    if client in ("toolbar", "search") and "reader_exit" in report:
        # Orca can report the number of the signal it handled on a clean exit.
        if report["reader_exit"] not in (0, 15) or not report["shutdown_complete"]:
            issues["shutdown"] = ["Orca failed to finish shutdown"]
    # Older recordings predate the cache probe. A live probe must observe both
    # operations, each carrying exactly one structured D-Bus argument.
    delivery = report.get("delivery", {})
    if "cache" in delivery:
        for member, signature in (("AddAccessible", "((so)(so)(so)iiassusau)"), ("RemoveAccessible", "(so)")):
            counts = delivery["cache"].get(member, {})
            if set(counts) != {signature} or counts[signature] <= 0:
                issues.setdefault("cache", []).append(f"expected {member} with signature {signature}")
    return issues


def focused_control(application, client):
    from atspi_fixture import Atspi, descendants

    # GTK updates its state cache through the main loop. Disabling that cache
    # can block GetState on the application. Only the two fields receive focus.
    if client == "gtk":
        from gi.repository import GLib
        context = GLib.MainContext.default()
        while context.pending():
            context.iteration(False)
    for node in descendants(application):
        if client == "gtk":
            if node.get_role() != Atspi.Role.TEXT:
                continue
        else:
            node.clear_cache()
        if node.get_state_set().contains(Atspi.StateType.FOCUSED):
            return dict(role=node.get_role_name(), name=node.get_name())


def active_audio_ms(data):
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    return round(1000 * sum(abs(sample) > 180 for sample in samples) / RATE)


def replay(backend, out, binary):
    from atspi_fixture import Atspi, descendants, eventually, example_application

    fixed = os.environ.get("GLASS_ORCA_FIXED_KEYMAP") == "1"
    assert not fixed or backend == "wayland"
    client = os.environ.get("GLASS_ORCA_CLIENT", "glassloom")
    button = os.environ.get("GLASS_ORCA_BUTTON") == "1"
    assert not button or client == "glassloom"
    command = [sys.executable, str(Path(__file__).with_name("orca_gtk.py"))] if client == "gtk" else [binary]
    if client == "sidebar":
        command.extend(["--study", "--height=192"])
    elif client in ("toolbar", "search"):
        command.append("--search-study" if client == "search" else "--bidi-study")
    route = os.environ.get("GLASS_ORCA_DELIVERY")
    app_env = None
    debug = out / "orca.log"
    subprocess.run(["pulseaudio", "--start"], check=True)
    source = subprocess.check_output(["pactl", "get-default-source"], text=True).strip()
    assert source.endswith(".monitor"), source
    windows = {}
    focus = {}
    modifiers = {}
    interrupted = None
    with ExitStack() as stack:
        log = stack.enter_context((out / "processes.log").open("w"))
        reader_env = os.environ.copy()
        reader_display = "x11"
        if backend == "wayland":
            assert "DISPLAY" not in os.environ and os.environ["WAYLAND_DISPLAY"]
            reader_display = "xwayland"
            reader_env["DISPLAY"] = os.environ["GLASS_ORCA_DISPLAY"]
            reader_env["GDK_BACKEND"] = "x11"
            if os.environ.get("GLASS_ORCA_ISOLATED_KEYMAP") == "1":
                # Only the reader uses a separate XKB display. Both processes
                # still use the same accessibility bus.
                reader_display = "isolated-xvfb"
                reader_env["DISPLAY"] = ":88"
                stack.enter_context(running(["Xvfb", ":88", "-screen", "0", "1024x720x24",
                                            "-nolisten", "tcp"], log))
                eventually(lambda: subprocess.run(["xdotool", "getdisplaygeometry"], env=reader_env,
                                                   stdout=log, stderr=log).returncode == 0,
                           "Orca's isolated X display did not start")
        if route:
            import orca_delivery
            app_env = orca_delivery.configure(route, backend, client, command, reader_env, os.environ["GLASS_SCALE"])
            delivery = dict(route=route, reader_wayland=bool(reader_env.get("WAYLAND_DISPLAY")),
                            legacy=bool(reader_env.get("ATSPI_USE_LEGACY_DEVICE")))
        keyboard = stack.enter_context(fixed_keyboard()) if fixed else None
        reader = stack.enter_context(running(["orca", f"--debug-file={debug}"], log, reader_env))
        eventually(lambda: debug.exists() and "SPEECH OUTPUT:" in debug.read_text(errors="replace"),
                   "Orca did not start speech")
        time.sleep(2)  # Let its startup announcement finish before recording the app.

        def press(shortcut):
            if keyboard:
                keyboard(shortcut)
            else:
                key(backend, shortcut)

        sidebar = {}
        if client == "sidebar":
            app = stack.enter_context(running(command, log))
            application = example_application(app.pid)
            application.set_cache_mask(Atspi.Cache.NONE)
            time.sleep(3)
            before_tab = focused_control(application, client)
        for name, shortcut, _ in checkpoints(client, bool(route)):
            if client == "search" and name == "last":
                press("l")
                time.sleep(2)
            if client == "sidebar" and name in PREPARE_SIDEBAR:
                press(PREPARE_SIDEBAR[name])
                time.sleep(2)
            profile = orca_delivery.filter_headers(running) if route and name == "filter" else nullcontext()
            with profile as headers, (out / f"{name}.pcm").open("wb") as raw, running(
                ["parec", f"--device={source}", "--raw", "--format=s16le", f"--rate={RATE}", "--channels=1"], raw
            ):
                time.sleep(.25)
                start = datetime.now()
                if name == "settings" and button:
                    control, = [n for n in descendants(application) if n.get_role() == Atspi.Role.PUSH_BUTTON
                                and n.get_name() == "Open Settings"]
                    if not control.get_action_iface().do_action(0):
                        raise RuntimeError("Open Settings action was refused")
                elif shortcut:
                    press(shortcut)
                else:
                    app = stack.enter_context(running(command, log, app_env))
                    application = example_application(app.pid)
                    if client != "gtk":
                        application.set_cache_mask(Atspi.Cache.NONE)
                        if route:
                            delivery["cache"] = stack.enter_context(orca_delivery.cache_signatures(application.app.bus_name))
                time.sleep(4)
                windows[name] = (start, datetime.now())
            if route and name == "opened":
                delivery["surface"] = orca_delivery.focused_surface(backend, app.pid)
                assert delivery["surface"] == orca_delivery.ROUTES[route].surface, delivery
            if headers is not None:
                delivery["events"] = orca_delivery.delivery_events(headers, *windows[name])
            modifiers[name] = reader_keys(reader_env["DISPLAY"])
            if reader.poll() is not None or app.poll() is not None:
                interrupted = dict(state=name, orca_exit=reader.poll(), library_exit=app.poll())
                if app.poll() is not None:
                    break
            focus[name] = focused_control(application, client)
            if client == "sidebar":
                sidebar[name] = []
                for node in descendants(application):
                    if node.get_role() != Atspi.Role.TREE_ITEM:
                        continue
                    box = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
                    sidebar[name].append(dict(name=node.get_name(), y=box.y, height=box.height,
                        selected=node.get_state_set().contains(Atspi.StateType.SELECTED)))
            if interrupted:
                break

        if client in ("toolbar", "search") and reader.poll() is None:
            # Stop listening before the menu's accessibility objects disappear.
            # Tearing both processes down together can crash Orca in deregistration.
            stop_reader(reader, None if interrupted else press)

    lines = debug.read_text(errors="replace").splitlines()
    versions = subprocess.check_output(["dpkg-query", "-W", "orca", "speech-dispatcher",
                                        "speech-dispatcher-espeak-ng", "pulseaudio", "sway",
                                        "wtype", "xwayland", "libatspi2.0-0t64", "libgtk-3-0t64"], text=True)
    report = dict(backend=backend, scale=int(os.environ["GLASS_SCALE"]), appearance=os.environ["GLASS_APPEARANCE"],
                  packages=dict(line.split("\t") for line in versions.splitlines()), source=source,
                  client=client, settings_action="button" if button else "shortcut",
                  keyboard="evdev-us" if fixed else ("wtype" if backend == "wayland" else "xdotool"),
                  reader_display=reader_display, reader_keys=modifiers, interrupted=interrupted, states={})
    if route:
        report["delivery"] = delivery
    for name, window in windows.items():
        phrases = speech_in_window(lines, *window)
        if name == "filter":
            report["insertion"] = filter_diagnostics(lines, *window)
            if route:
                delivery["printable_key"] = any("INPUT EVENT MANAGER: Last event was printable key" in event
                                                for event in events_in_window(lines, *window))
        raw = out / f"{name}.pcm"
        data = raw.read_bytes()
        with wave.open(str(out / f"{name}.wav"), "wb") as audio:
            audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            audio.writeframes(data)
        raw.unlink()
        report["states"][name] = dict(phrases=phrases, active_audio_ms=active_audio_ms(data), focus=focus.get(name))
    if client == "sidebar":
        report["before_tab"] = before_tab
        report["rows"] = sidebar
    if client in ("toolbar", "search"):
        report["reader_exit"] = reader.returncode
        report["shutdown_complete"] = any("ORCA: Shutdown complete" in line for line in lines)
    if client in ("sidebar", "toolbar", "search"):
        del report["settings_action"]
    report["failures"] = failures(report)
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    assert not report["failures"], (report["failures"], interrupted)
    print(f"Orca emitted all expected announcements with audio on {backend}.")


if __name__ == "__main__":
    replay(sys.argv[1], Path(sys.argv[2]), sys.argv[3])
