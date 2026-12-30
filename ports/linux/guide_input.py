"""Exercise route changes only inside scripts/check-guides-linux's isolated X11 session."""
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
import time

import grid_panel as panel
from atspi_fixture import Atspi, descendants, eventually, example_application


def replay(executable, out, host, args):
    log = out / f"{host}.log"
    with panel.window(executable, out, host, "--links", *args,
                      title="Glass button sizes", width=360, height=340) as (pid, wid):
        app = example_application(pid)
        app.set_cache_mask(Atspi.Cache.NONE)

        def field():
            return next((n for n in descendants(app) if n.get_name() == "Field notes"), None)

        target = eventually(field, "missing Field notes")
        role = target.get_role_name()
        box = target.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
        steps = []

        def send(*events):
            assert panel.command("xdotool", "getwindowfocus") == wid
            subprocess.run(["xdotool", *events], timeout=5, check=True)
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
            print(host, steps[-1])

        def invoke():
            node = field()
            assert node.get_action_iface().do_action(actions(node).index("click"))
            time.sleep(.24)

        def click(step, *changes, ax=False):
            send("mousedown", "1")
            try:
                for code, checkpoint in changes:
                    send("key", code)
                    record(checkpoint)
                if ax:
                    invoke()
                    record("press-during-hold")
            finally:
                send("mouseup", "1")
            record(step)

        print("Client bounds", box.x, box.y, box.width, box.height)
        send("mousemove", "--window", wid, str(box.x + box.width // 2), str(box.y + box.height // 2))
        record("start")
        click("changed-release", ("7", "second"))
        click("second-click")
        click("restored-release", ("1", "first"), ("7", "restored"))
        click("enabled-release", ("8", "disabled"), ("7", "enabled"))
        click("repaint-release", ("7", "repaint"))
        click("press-release", ax=True)
        send("key", "1")
        invoke()
        record("first-press")
        send("key", "Tab")
        send("keydown", "space")
        try:
            record("space")
            time.sleep(.8)
            record("repeat")
            send("key", "7")
            record("replaced-repeat")
        finally:
            send("keyup", "space")
        send("key", "space")
        record("fresh-space")
        report = dict(name=target.get_name(), role=role, size=[box.width, box.height], steps=steps)
        (out / f"{host}.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    with ExitStack() as session:
        out = Path(sys.argv[2])
        session.enter_context(panel.running(out / "wm.log", "openbox", "--sm-disable"))
        panel.accessibility(session, out)
        Atspi.set_timeout(12000, 12000)
        time.sleep(.5)
        for kind, flags in (("link", []), ("desktop", ["--guide"]), ("touch", ["--guide", "--touch"])):
            replay(sys.argv[1], Path(sys.argv[2]), "guide-" + kind, flags)
