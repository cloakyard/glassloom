"""Check header order, keyboard focus and row identity over real desktop input."""
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, eventually, example_application, read_snapshot
from pointer_fixture import fixture_pointer, snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from table_replay import COLUMNS, column_frame, steps, verify_columns


def replay(pid, window, out, backend, pointer):
    Atspi.set_timeout(15000, 20000)
    app = example_application(pid)
    app.set_cache_mask(Atspi.Cache.NONE)

    def focused():
        return read_snapshot(lambda: next((node.get_name() for node in descendants(app)
                                           if node.get_state_set().contains(Atspi.StateType.FOCUSED)), None))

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

    eventually(lambda: read_snapshot(lambda: any(n.get_name() == "Releases" for n in descendants(app))),
               "Table did not appear")
    history = []
    for name, args in steps(COLUMNS):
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
        time.sleep(.32)
        focus = None if name == "initial" else eventually(
            lambda: (value if (value := focused()) and value != "Glass table" else None),
            f"Missing focus at {name}")
        frame = column_frame((out / "app.log").read_text().splitlines(), name)
        frame["focus"] = focus
        if focus and " width, " in focus:
            def field():
                nodes = {n.get_name(): n for n in descendants(app)}
                if focus not in nodes or "Apply" not in nodes:
                    return None
                text = Atspi.Text.get_text(nodes[focus].get_text_iface(), 0, -1)
                return text, click_state(nodes["Apply"])["enabled"]
            frame["draft"], frame["enabled"] = eventually(lambda: read_snapshot(field), name)
        history.append(frame)
        snapshot(backend, window, str(out / f"{name}.png"))
    verify_columns(out, history, check_focus=True)


if __name__ == "__main__":
    pid, scale, window, out, *display = sys.argv[1:]
    backend = display[0] if display else "x11"
    with fixture_pointer(backend, float(scale), window) as pointer:
        replay(int(pid), window, Path(out), backend, pointer)
