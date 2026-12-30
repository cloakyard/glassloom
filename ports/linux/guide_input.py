"""Exercise route changes only inside scripts/check-guides-linux's private X11 or Wayland session."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import grid_panel as panel
from pointer_fixture import fixture_pointer
from atspi_fixture import Atspi, descendants, eventually, example_application


WAYLAND = os.environ.get("XDG_SESSION_TYPE") == "wayland"
TITLE = "Glass button sizes"


def start_sway(session, out, executable):
    assert os.environ["WLR_BACKENDS"] == "headless" and "DISPLAY" not in os.environ
    home = Path(os.environ["XDG_RUNTIME_DIR"])
    config = home / "sway.conf"
    config.write_text("""output * resolution 1024x720 scale 1
xwayland disable
seat seat0 fallback true
default_border none
for_window [title="^Glass button sizes$"] floating enable, border none, resize set width 360 px height 340 px
""")
    session.enter_context(panel.running(out / "wm.log", "sway", "--unsupported-gpu", "-c", config))

    def socket(pattern):
        return eventually(lambda: next((p for p in home.glob(pattern) if p.is_socket()), None),
                          f"No {pattern} socket")

    os.environ["SWAYSOCK"] = str(socket("sway-ipc.*.sock"))
    os.environ["WAYLAND_DISPLAY"] = socket("wayland-*").name
    keyboard = session.enter_context(subprocess.Popen(
        [Path(executable).with_name("fixture_keyboard")], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, text=True))
    assert keyboard.stdout.readline().strip() == "ready"
    return keyboard


def focused_view(pid):
    def find(node):
        if node.get("pid") == pid and node["focused"] and node["name"] == TITLE:
            assert node["shell"] == "xdg_shell", node["shell"]
            return node["rect"]
        for child in node["nodes"] + node["floating_nodes"]:
            if match := find(child):
                return match

    return find(json.loads(panel.command("swaymsg", "-rt", "get_tree")))


@contextmanager
def window(executable, out, host, *flags):
    if WAYLAND:
        with panel.running(out / (host + ".log"), executable, *flags) as proc:
            rect = eventually(lambda: focused_view(proc.pid), "No focused guide window")
            print(host, "xdg_shell", rect)
            assert (rect["width"], rect["height"]) == (360, 340), rect
            yield proc.pid, rect
    else:
        with panel.window(executable, out, host, *flags, title=TITLE, width=360, height=340) as target:
            yield target


def replay(executable, out, host, args, keyboard):
    log = out / f"{host}.log"
    backend = os.environ["XDG_SESSION_TYPE"]
    with ExitStack() as stack:
        pid, wid = stack.enter_context(window(executable, out, host, "--links", *args))
        pointer = stack.enter_context(fixture_pointer(backend, 1, json.dumps(wid) if WAYLAND else wid))
        app = example_application(pid)
        app.set_cache_mask(Atspi.Cache.NONE)

        def field():
            return next((n for n in descendants(app) if n.get_name() == "Field notes"), None)

        target = eventually(field, "missing Field notes")
        role = target.get_role_name()
        box = target.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
        steps = []
        focused = []

        def check_focus():
            if WAYLAND:
                assert focused_view(pid) == wid
            else:
                assert panel.command("xdotool", "getwindowfocus") == wid

        def key(code):
            check_focus()
            if WAYLAND:
                print(code, file=keyboard.stdin, flush=True)
                assert keyboard.stdout.readline().strip() == "ok"
            else:
                action = {"space-down": "keydown", "space-up": "keyup"}.get(code, "key")
                panel.command("xdotool", action, code.split("-")[0])
            time.sleep(.24)

        def actions(node):
            iface = node.get_action_iface()
            return [iface.get_action_name(i) for i in range(iface.get_n_actions())] if iface else []

        def record(step):
            node = field()
            assert node.get_role_name() == role
            lines = log.read_text().splitlines()
            steps.append(dict(step=step, enabled="click" in actions(node), url=node.get_description() or "",
                              opens=sum(x.startswith("link opened ") for x in lines),
                              samples=sum(x.startswith("link sample ") for x in lines)))
            if node.get_state_set().contains(Atspi.StateType.FOCUSED):
                focused.append(step)
            print(host, steps[-1], "focused", step in focused)

        def invoke():
            node = field()
            assert node.get_action_iface().do_action(actions(node).index("click"))
            time.sleep(.24)

        def click(step, *changes, ax=False):
            check_focus()
            pointer("press", delay=.24)
            try:
                for code, checkpoint in changes:
                    key(code)
                    record(checkpoint)
                if ax:
                    invoke()
                    record("press-during-hold")
            finally:
                pointer("release", delay=.24)
            record(step)

        print("Client bounds", box.x, box.y, box.width, box.height)
        check_focus()
        pointer("move", box.x + box.width // 2, box.y + box.height // 2, delay=.24)
        record("start")
        click("changed-release", ("7", "second"))
        click("second-click")
        click("restored-release", ("1", "first"), ("7", "restored"))
        click("enabled-release", ("8", "disabled"), ("7", "enabled"))
        click("repaint-release", ("7", "repaint"))
        click("press-release", ax=True)
        key("1")
        invoke()
        record("first-press")
        key("Tab")
        key("space-down")
        try:
            record("space")
            time.sleep(.8)
            record("repeat")
            key("7")
            record("replaced-repeat")
        finally:
            key("space-up")
        key("space")
        record("fresh-space")
        report = dict(name=target.get_name(), role=role, size=[box.width, box.height], steps=steps,
                      backend=backend, binary=digest, focused=focused)
        if WAYLAND:
            report["wayland"] = dict(shell="xdg_shell", client=wid)
        (out / f"{host}.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    with ExitStack() as session:
        out = Path(sys.argv[2])
        with open(sys.argv[1], "rb") as binary:
            digest = hashlib.file_digest(binary, "sha256").hexdigest()
        keyboard = None
        if WAYLAND:
            keyboard = start_sway(session, out, sys.argv[1])
        else:
            session.enter_context(panel.running(out / "wm.log", "openbox", "--sm-disable"))
        panel.accessibility(session, out)
        Atspi.set_timeout(12000, 12000)
        time.sleep(.5)
        for kind, flags in (("link", []), ("desktop", ["--guide"]), ("touch", ["--guide", "--touch"])):
            replay(sys.argv[1], out, "guide-" + kind, flags, keyboard)
