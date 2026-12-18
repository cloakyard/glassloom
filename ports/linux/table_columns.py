"""Check header order, keyboard focus and row identity over real desktop input."""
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
from table_replay import COLUMNS, column_frame, steps, verify_columns


def verify_speech(out, history):
    # Orca can announce a focus change in the following input window.
    # Require the full sequence, including unchanged widths after dismissal.
    report = json.loads((out / "utterances.json").read_text())
    assert report["shutdown_complete"]
    spoken = [line for window in report["states"].values() for line in window
              if "points wide" in line or " width, " in line]
    expected = [row["focus"] for row in history if row["state"] in {
        "header", "middle", "tracks", "first", "numeric", "width-title", "width-first",
        "width-open", "width-cancel", "width-again", "width-commit",
        "width-mouse", "width-escape", "width-genre", "width-apply",
    }]
    assert len(spoken) == len(expected) and all(
        name in line for name, line in zip(expected, spoken)
    ), (expected, spoken)


def replay(pid, window, out, backend, pointer):
    Atspi.set_timeout(15000, 20000)
    app = example_application(pid)
    app.set_cache_mask(Atspi.Cache.NONE)

    def focus_state():
        # Popovers paint after the table. Visit them first to avoid walking
        # every virtual row twice for each digit with the AT-SPI cache off.
        def controls(node):
            yield node
            for i in reversed(range(node.get_child_count())):
                child = node.get_child_at_index(i)
                if child:
                    yield from controls(child)

        focused = apply = None
        for node in controls(app):
            if node.get_state_set().contains(Atspi.StateType.FOCUSED):
                name = node.get_name()
                if name and name != "Glass table":
                    if " width, " not in name:
                        return {"focus": name}
                    focused = node
            elif node.get_name() == "Apply":
                apply = node
            if focused and apply:
                return dict(focus=focused.get_name(), enabled=click_state(apply)["enabled"],
                            draft=Atspi.Text.get_text(focused.get_text_iface(), 0, -1))

    def key(chord):
        *mods, code = chord.split("-")
        code = {"enter": "Return", ".": "period"}.get(code, code.capitalize())
        if backend == "x11":
            subprocess.run(["xdotool", "key", "+".join([*mods, code])], check=True)
        else:
            args = ["wtype", "-s", "80"]
            for mod in mods:
                args.extend(["-M", mod])
            args.extend(["-k", code])
            for mod in reversed(mods):
                args.extend(["-m", mod])
            subprocess.run([*args, "-s", "80"], check=True)

    def send(args):
        if len(args) == 1:
            key(args[0])
        elif args and args[0] == "right-click":
            pointer("move", *map(int, args[1:]))
            pointer("right-press")
            pointer("right-release")
        elif args and args[0] == "cancel-release":
            key("escape")
            pointer("release")
        elif args:
            hold = args[0] == "hold"
            x, y, *dest = map(int, args[int(hold):])
            pointer("move", x, y)
            pointer("press")
            if dest:
                pointer("move", *dest)
            if not hold:
                pointer("release")

    eventually(lambda: read_snapshot(lambda: any(n.get_name() == "Releases" for n in descendants(app))),
               "Table did not appear")
    history = []
    with announcements(backend, out, key, executable=os.environ.get("GLASS_TABLE_ORCA")) as starts:
        for name, args in steps(COLUMNS):
            if starts is not None:
                starts[name] = datetime.now()
            send(args)
            time.sleep(.32)
            info = {} if name == "initial" else eventually(
                lambda: read_snapshot(focus_state), f"Missing focus at {name}")
            frame = column_frame((out / "app.log").read_text().splitlines(), name)
            frame.update(info)
            history.append(frame)
            snapshot(backend, window, str(out / f"{name}.png"))
            if starts is not None and name in {"width-open", "width-again", "width-mouse", "width-genre"}:
                # Let the reader describe the selected value before replacing it.
                time.sleep(.7)
    verify_columns(out, history, check_focus=True)
    if starts is not None:
        verify_speech(out, history)


if __name__ == "__main__":
    pid, scale, window, out, *display = sys.argv[1:]
    backend = display[0] if display else "x11"
    with fixture_pointer(backend, float(scale), window) as pointer:
        replay(int(pid), window, Path(out), backend, pointer)
