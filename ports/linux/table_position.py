"""Drive exact positions through the public table, its AT-SPI peers and optional Orca."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, eventually, example_application, read_snapshot
from pointer_fixture import fixture_pointer, snapshot
from preferences_orca import announcements

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from table_replay import read_state


def verify_speech(out, backend):
    report = json.loads((out / "utterances.json").read_text())
    assert report["shutdown_complete"]
    # Check the entire session so that cancellation and invalid submissions
    # cannot silently generate duplicate or spurious confirmations.
    spoken = [line for window in report["states"].values() for line in window
              if line.startswith(("Rows ", "Position "))]
    expected = ["Rows 12–13 of 13", "Rows 2–3 of 13", "Position 5 of 13", "Position 2 of 2"]
    if backend == "x11":
        expected.append("Rows 3–4 of 13")
    assert spoken == expected, (spoken, expected)


def replay(pid, scale, window, out, backend, pointer):
    Atspi.set_timeout(15000, 20000)
    app = example_application(pid)
    # The Move button gains an Action interface when its draft becomes valid.
    app.set_cache_mask(Atspi.Cache.NONE)
    history = []

    def find(name, focused=False):
        def lookup():
            for node in descendants(app):
                if node.get_name() == name:
                    if not focused or node.get_state_set().contains(Atspi.StateType.FOCUSED):
                        return node
            return None

        return read_snapshot(lookup)

    def wait(name, focused=False):
        return eventually(lambda: find(name, focused), f"Missing {name!r}, focused={focused}")

    def click(x, y):
        pointer("move", x, y)
        pointer("press")
        pointer("release")
        time.sleep(.14)

    def key(chord):
        if backend == "x11":
            subprocess.run(["xdotool", "key", chord], check=True)
        else:
            *mods, code = chord.split("+")
            args = ["wtype", "-s", "80"]
            for mod in mods:
                args.extend(["-M", mod])
            args.extend(["-k", code])
            for mod in reversed(mods):
                args.extend(["-m", mod])
            subprocess.run([*args, "-s", "80"], check=True)
        time.sleep(.15)

    def mark(name):
        if starts is not None:
            time.sleep(.4)
            starts[name] = datetime.now()

    def state(name, focus, requests, *, position=None, draft=None, enabled=None):
        node = wait(focus, True)
        lines = (out / "app.log").read_text().splitlines()
        row = read_state(next(s for s in reversed(lines) if s.startswith("table ")))
        moves = [s for s in lines if s.startswith(("move ", "move_rows "))]
        members = json.loads(next(s[8:] for s in reversed(lines) if s.startswith("members ")))
        assert moves == requests, (name, moves, requests)
        if draft is not None:
            text = Atspi.Text.get_text(node.get_text_iface(), 0, -1)
            assert text == draft, (name, text)
        if enabled is not None:
            button = wait("Move")
            eventually(lambda: click_state(button)["enabled"] == enabled, f"Move at {name}")
        if position:
            wait(position)
            assert not find("Cancel"), name
            bounds = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            table = wait("Releases").get_component_iface().get_extents(Atspi.CoordType.WINDOW)
            assert table.y <= bounds.y < table.y + table.height, (name, bounds.y, table.y)
            if name in ("end", "escape", "back"):
                for title in ("Cascade", "Dawn"):
                    rect = wait(title).get_component_iface().get_extents(Atspi.CoordType.WINDOW)
                    assert rect.y >= table.y + round(28 * scale) - 1, (name, title, rect.y)
                    assert rect.y + rect.height <= table.y + table.height + 1, (name, title, rect.y)
                    assert abs(rect.height - 24 * scale) <= 1, (name, title, rect.height)
        if name in ("open", "invalid", "ready", "end", "escape", "back", "single", "scattered"):
            time.sleep(.35)
            snapshot(backend, window, str(out / (name + ".png")))
        history.append(dict(state=name, focus=focus, requests=moves, members=members, position=position,
                            draft=draft, enabled=enabled, **row))
        (out / "positions.json").write_text(json.dumps(history, indent=2) + "\n")
        return row

    def wake_reader(code):
        # After the last measurement Wayland ends on a mixed selection.
        # Move… is disabled, so Tab has no other stop and may generate no
        # AT-SPI event. Home moves focus without invoking a command.
        key("Home" if backend == "wayland" else code)

    wait("Manual order")
    with announcements(backend, out, wake_reader, executable=os.environ.get("GLASS_TABLE_ORCA")) as starts:
        mark("selection")
        click(100, 133)
        wait("Cascade", True)
        key("shift+Down")
        wait("Dawn", True)
        click(455, 32)
        wait("Move…")
        field = "Starting position, 1 to 12"
        mark("edit")
        key("Return")
        state("open", field, [], draft="2", enabled=False)
        key("1")
        key("3")
        key("Return")
        state("invalid", field, [], draft="13", enabled=False)
        key("shift+Tab")
        state("skip", "Cancel", [], enabled=False)
        key("Return")
        state("cancel", "Dawn", [], position="Rows 2–3 of 13")
        mark("toolbar")
        click(455, 32)
        wait(field, True)
        key("1")
        key("2")
        state("ready", field, [], draft="12", enabled=True)
        key("shift+Tab")
        state("confirm", "Move", [], enabled=True)
        mark("end")
        key("Return")
        requests = ["move_rows [2, 3] None None"]
        row = state("end", "Dawn", requests, position="Rows 12–13 of 13")
        assert row["ids"] == [1, *range(4, 14), 2, 3] and history[-1]["members"] == [2, 3]
        mark("escape")
        key("Return")
        wait(field, True)
        key("1")
        key("Escape")
        state("escape", "Dawn", requests, position="Rows 12–13 of 13")
        mark("back")
        key("Return")
        wait(field, True)
        key("2")
        key("Return")
        requests.append("move_rows [2, 3] None Some(4)")
        row = state("back", "Dawn", requests, position="Rows 2–3 of 13")
        assert row["ids"] == list(range(1, 14))
        mark("single")
        key("Home")
        wait("Albums", True)
        key("Return")
        wait("Starting position, 1 to 13", True)
        key("5")
        key("Return")
        requests.append("move 1 None Some(6)")
        row = state("single", "Albums", requests, position="Position 5 of 13")
        assert row["ids"] == [2, 3, 4, 5, 1, *range(6, 14)]
        mark("child")
        key("Right")
        key("Down")
        wait("Blue Hour", True)
        key("Return")
        state("child", "Starting position, 1 to 2", requests, draft="1", enabled=False)
        key("2")
        key("Return")
        requests.append("move 14 Some(1) None")
        row = state("nested", "Blue Hour", requests, position="Position 2 of 2")
        assert row["ids"][4:7] == [1, 15, 14]
        mark("mixed")
        key("Home")
        wait("Cascade", True)
        for _ in range(5):
            key("shift+Down")
        wait("Echo", True)
        assert not click_state(wait("Move…"))["enabled"]
        key("Return")
        state("mixed", "Echo", requests)
        assert not find("Cancel")

        if backend == "x11":
            mark("scattered")
            key("Home")
            wait("Cascade", True)
            subprocess.run(["xdotool", "keydown", "ctrl"], check=True)
            try:
                click(100, 157)
            finally:
                subprocess.run(["xdotool", "keyup", "ctrl"], check=True)
            wait("Fields", True)
            key("Return")
            state("scattered", field, requests, draft="", enabled=False)
            key("3")
            wait("Move")
            # Dismiss outside the panel without selecting the underlying row.
            click(60, 230)
            state("outside", "Fields", requests)
            assert not find("Cancel") and history[-1]["members"] == [2, 4]
            key("Return")
            wait(field, True)
            key("3")
            confirm = wait("Move")
            eventually(lambda: click_state(confirm)["enabled"], "Disabled after gathering")
            click(375, 248)
            requests.append("move_rows [2, 4] None Some(1)")
            row = state("gather", "Fields", requests, position="Rows 3–4 of 13")
            assert row["ids"][:7] == [3, 5, 2, 4, 1, 15, 14]


    if starts is not None:
        verify_speech(out, backend)


if __name__ == "__main__":
    pid, scale, window, out, *display = sys.argv[1:]
    backend = display[0] if display else "x11"
    with fixture_pointer(backend, float(scale), window) as pointer:
        try:
            replay(int(pid), float(scale), window, Path(out), backend, pointer)
        except Exception:
            snapshot(backend, window, str(Path(out) / "failure.png"))
            raise
