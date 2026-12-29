"""Run only in the disposable X11 session made by scripts/check-share-linux."""

import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import grid_panel as panel
from atspi_fixture import (
    Atspi,
    descendants,
    eventually,
    example_application,
    read_snapshot,
)

command = panel.command


def active():
    try:
        return command("xdotool", "getactivewindow", "getwindowname")
    except subprocess.CalledProcessError:
        return None


def dump():
    print("Active", active())
    for item in descendants(Atspi.get_desktop(0)):
        print(item.get_role_name(), item.get_name()[:90])
    from PIL import ImageGrab

    ImageGrab.grab().save(folder / "debug.png")


def node_named(root, name):
    def target():
        return next(
            (item for item in descendants(root) if item.get_name() == name), None
        )

    return eventually(lambda: read_snapshot(target), name)


def share_state():
    button = node_named(app, "Share")
    state = button.get_state_set()
    return {
        "focused": state.contains(Atspi.StateType.FOCUSED),
        "enabled": state.contains(Atspi.StateType.ENABLED),
        "role": button.get_role_name(),
    }


def click(name):
    node = node_named(app, name)
    box = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
    assert active() == "Postcard"
    print(name, box.x, box.y, box.width, box.height)
    command(
        "xdotool",
        "mousemove",
        "--window",
        wid,
        box.x + box.width // 2,
        box.y + box.height // 2,
        "mousedown",
        1,
        "sleep",
        0.05,
        "mouseup",
        1,
    )
    time.sleep(0.65)


def key(name):
    command("xdotool", "key", "--delay", "30", name)
    time.sleep(0.35)


def trace():
    return [
        line
        for line in (folder / "app.log").read_text().splitlines()
        if line.startswith("postcard ")
    ]


def drafts():
    path = Path.home() / "drafts.jsonl"
    return (
        [json.loads(line) for line in path.read_text().splitlines()]
        if path.exists()
        else []
    )


def check():
    rows = []
    assert not drafts()
    plan = (
        [("t", None), ("t", "A"), ("l", "B"), ("l", None)]
        if test == "normal"
        else [("t", None), ("l", None)]
    )
    for index, (item, handler) in enumerate(plan):
        assert active() == "Postcard"
        key(item)
        if index:
            key("space")
        else:
            click("Share")
        click("Email draft…")
        result = {"item": item, "handler": handler}
        print("Review", index, active())
        if test == "normal":
            eventually(lambda: active() == "Open With…", "chooser not shown")
            chooser = node_named(Atspi.get_desktop(0), "Open With…")
            result["waiting"] = share_state()
            result["choices"] = [
                a.get_name()
                for a in descendants(chooser)
                if a.get_name().startswith("Glassloom Draft ")
            ]
            assert sorted(result["choices"]) == [
                "Glassloom Draft A",
                "Glassloom Draft B",
            ]
            owner = command(
                "xprop",
                "-id",
                command("xdotool", "getactivewindow"),
                "WM_TRANSIENT_FOR",
            )
            result["transient"] = owner.split()[-1] == hex(int(wid))
            if handler:
                target = node_named(chooser, "Glassloom Draft " + handler)
                box = target.get_component_iface().get_extents(Atspi.CoordType.SCREEN)
                assert box.width > 0 and box.height > 0
                command(
                    "xdotool",
                    "mousemove",
                    box.x + box.width // 2,
                    box.y + box.height // 2,
                    "click",
                    1,
                )
                time.sleep(0.3)
                assert active() == "Open With…"
                selected = [
                    entry
                    for entry in descendants(chooser)
                    if entry.get_role_name() == "list item"
                    and entry.get_state_set().contains(Atspi.StateType.SELECTED)
                ]
                assert len(selected) == 1
                assert any(
                    n.get_name() == "Glassloom Draft " + handler
                    for n in descendants(selected[0])
                )
                key("Return")
                eventually(
                    lambda handler=handler: active() == "Local draft " + handler,
                    "no local handler",
                )
                result["external"] = active()
                key("Escape")
            else:
                key("Escape")
        eventually(
            lambda index=index: active() == "Postcard" and len(trace()) == index + 1,
            "return",
        )
        time.sleep(0.35)
        result.update(
            active=active(),
            outcome=trace()[-1],
            returned=share_state(),
            received=drafts(),
        )
        print("Result", result["outcome"], result["returned"])
        assert result["returned"] == {
            "focused": True,
            "enabled": True,
            "role": "button",
        }
        if test == "normal":
            assert result["transient"] and not result["waiting"]["enabled"]
        expected = (
            "Unavailable"
            if test == "denied"
            else ("HandedOff" if handler else "Cancelled")
        )
        assert result["outcome"] == f"postcard {2 if item == 't' else 3} {expected}"
        assert len(result["received"]) == sum(bool(h) for _, h in plan[: index + 1])
        rows.append(result)
        (folder / "result.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    binary, output, test = sys.argv[1:]
    folder = Path(output)
    assert Path.home().resolve() == Path(os.environ["XDG_RUNTIME_DIR"]).resolve()
    assert (Path.home() / "share_receiver.py").is_file() and os.environ.get(
        "GLASS_POSTCARD_TRACE"
    ) == "1"
    with open(binary, "rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    host = {
        "binary": checksum,
        "os": platform.freedesktop_os_release()["PRETTY_NAME"],
        "machine": platform.machine(),
        "backend": "X11",
        "display": "Xvfb",
        "input": "xdotool",
        "accessibility": "AT-SPI",
        "driver": os.environ["VK_DRIVER_FILES"],
        "portal": command("dpkg-query", "-W", "-f", "${Version}", "xdg-desktop-portal"),
        "gtk": command(
            "dpkg-query", "-W", "-f", "${Version}", "xdg-desktop-portal-gtk"
        ),
    }
    (folder / "host.json").write_text(json.dumps(host, indent=2) + "\n")
    with ExitStack() as session:
        session.enter_context(panel.running(folder / "wm.log", "openbox"))
        panel.accessibility(session, folder)
        Atspi.set_timeout(12000, 12000)
        session.enter_context(
            panel.running(
                folder / "gtk.log", "/usr/libexec/xdg-desktop-portal-gtk", "-v"
            )
        )
        time.sleep(0.45)
        session.enter_context(
            panel.running(
                folder / "portal.log", "/usr/libexec/xdg-desktop-portal", "-v"
            )
        )
        time.sleep(1)
        pid, wid = session.enter_context(
            panel.window(binary, folder, "app", title="Postcard", width=640, height=480)
        )
        app = example_application(pid)
        app.set_cache_mask(Atspi.Cache.NONE)
        try:
            check()
        except Exception:
            dump()
            raise
