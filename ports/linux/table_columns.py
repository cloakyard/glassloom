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
        info = {} if name == "initial" else eventually(
            lambda: read_snapshot(focus_state), f"Missing focus at {name}")
        frame = column_frame((out / "app.log").read_text().splitlines(), name)
        frame.update(info)
        history.append(frame)
        snapshot(backend, window, str(out / f"{name}.png"))
    verify_columns(out, history, check_focus=True)


if __name__ == "__main__":
    pid, scale, window, out, *display = sys.argv[1:]
    backend = display[0] if display else "x11"
    with fixture_pointer(backend, float(scale), window) as pointer:
        replay(int(pid), window, Path(out), backend, pointer)
