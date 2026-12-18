"""Drive the public table and inspect the live AT-SPI rows after every edit."""
import os
from pathlib import Path
import subprocess
import sys
import time

from atspi_fixture import Atspi, click_state, descendants, eventually, example_application, read_snapshot
from pointer_fixture import fixture_pointer, snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from table_replay import EDITS, GROUPS, record, steps


def replay(pid, scale, window, out, backend, pointer):
    # A software-rendered frame can block the accessibility bus longer
    # than its default method timeout. Keep every state assertion intact.
    Atspi.set_timeout(15000, 20000)
    app = example_application(pid)
    table = eventually(lambda: next((n for n in descendants(app) if n.get_name() == "Releases"), None),
                       "Missing table")

    def background():
        if backend == "wayland":
            return any(line.startswith("table ") for line in (out / "app.log").read_text().splitlines())
        pixel = subprocess.check_output(["import", "-window", window, "-crop", "1x1+8+8",
                                         "-depth", "8", "rgb:-"])
        return len(pixel) == 3 and max(abs(a-b) for a,b in zip(pixel, (56, 143, 163))) <= 2

    eventually(background, "Missing painted table")

    def key(chord):
        keys = chord.replace("+", "-").split("-")
        keys[-1] = "Return" if keys[-1] == "enter" else keys[-1].capitalize()
        if backend == "wayland":
            args = ["wtype", "-s", "100"]
            for modifier in keys[:-1]:
                args.extend(["-M", modifier])
            args.extend(["-k", keys[-1]])
            for modifier in reversed(keys[:-1]):
                args.extend(["-m", modifier])
            subprocess.run([*args, "-s", "100"], check=True)
        else:
            subprocess.run(["xdotool", "key", "+".join(keys)], check=True)
        time.sleep(.08)

    def top(node):
        return node.get_component_iface().get_extents(Atspi.CoordType.WINDOW).y

    def rows():
        views = list(descendants(table))
        nodes, focus = [], []
        for node in views:
            label, state = node.get_name(), node.get_state_set()
            if label:
                nodes.append(dict(role=node.get_role_name(), label=label,
                                  selected=state.contains(Atspi.StateType.SELECTED)))
            if state.contains(Atspi.StateType.FOCUSED):
                focus.append(label)
        # A menu move can replace rows during traversal without invalidating
        # the old peers. Never combine two different viewport generations.
        if views != list(descendants(table)):
            return None
        return views, nodes, focus

    def check_interrupted_drag():
        # Harbor stays visible at both scroll limits. Track the same accessible
        # row through the scroll, the transfer of focus and the return.
        harbor = next(n for n in descendants(table)
                      if n.get_role_name() == "table row" and n.get_name() == "Harbor")
        origin = top(harbor)
        pointer("move", 100, 229)
        pointer("press")
        try:
            pointer("move", 100, 325)
            eventually(lambda: abs(origin - top(harbor) - 91 * scale) <= 1, "Drag did not reach the bottom")
            key("shift-f10")
            eventually(lambda: any(n.get_role_name() == "menu item" for n in descendants(app)),
                       "Menu did not interrupt the drag")
        finally:
            pointer("release")
        key("escape")
        eventually(lambda: top(harbor) == origin and harbor.get_state_set().contains(Atspi.StateType.FOCUSED),
                   "Dismissing the menu lost the drag origin or row focus")

    history = []
    # Exercise pointer capture outside the track and Shift selection separately
    # from the cross-platform reference sequence.
    extra = [("thumb-top", [551, 240, 551, 75]), ("thumb-bottom", [551, 150, 551, 320]),
             ("range", ["shift+Up"]), ("unextend", ["shift+Down"])]
    edits = []
    groups = []
    actions = dict([*steps(EDITS), *steps(GROUPS)])
    sequence = [*steps(), *extra, *actions.items()]
    if os.environ.get("GLASS_TABLE_GROUPS") == "1":
        # Recreate the state at the end of the single-row study with the
        # same UI, without recording that entire sequence at every scale.
        setup = [["100", "109"], ["right"], ["down"], ["shift-f10"], ["invoke", "Move to top"],
                 ["alt-down"], ["home"], ["alt-down"], ["alt-down"], ["90", "76"], ["100", "181"]]
        sequence = [*(("setup", args) for args in setup), *steps(GROUPS)]
    for name, args in sequence:
        if args and args[0] == "invoke":
            item = next(n for n in descendants(app) if n.get_role_name() == "menu item" and n.get_name() == args[1])
            action = item.get_action_iface()
            assert action.do_action(click_state(item)["actions"].index("click"))
        elif args and args[0] == "hold":
            x, y, u, v = map(int, args[1:])
            pointer("move", x, y)
            pointer("press")
            pointer("move", u, v)
            time.sleep(1.1)
        elif args and args[0] in ("release", "cancel-release"):
            if args[0] == "cancel-release":
                key("escape")
            pointer("release")
        elif len(args) == 1:
            key(args[0])
        elif args:
            right = args[0] == "right-click"
            cancel = args[0] == "cancel-drag"
            x, y, *end = map(int, args[1:] if right or cancel else args)
            pointer("move", x, y)
            pointer("right-press" if right else "press")
            try:
                if end:
                    pointer("move", *end)
                    if cancel:
                        key("escape")
            finally:
                pointer("right-release" if right else "release")
        # The first menu also initializes its glass backdrop. AT-SPI can see
        # both items before the compositor presents the first popup frame.
        time.sleep(.75 if name == "context" or args == ["shift-f10"] else .22)
        if name == "setup":
            time.sleep(.4)
            continue
        # Read accessibility first in the group study. A menu action can
        # update the host before the compositor presents the new selection.
        grouped = name.startswith("group-")
        if not grouped:
            snapshot(backend, window, str(out / (name + ".png")))
        if name == "group-home":
            # Home replaces the bottom viewport. Traversing AT-SPI across
            # that replacement can combine rows from two different frames.
            # Wait for the new focus event before reading the entire tree.
            eventually(lambda: any(n.get_role_name() == "table row" and n.get_name() == "Albums"
                                   and n.get_state_set().contains(Atspi.StateType.FOCUSED)
                                   for n in descendants(table)), "Home did not focus Albums")
        views, nodes, focus = eventually(lambda: read_snapshot(rows), f"Unstable table at {name}")
        details = {}
        if name == "next":
            selected = next(n for n in views if n.get_role_name() == "table row" and n.get_name() == "Cascade")
        if name in ("next", "numeric", "reverse", "restored"):
            details["retained"] = [selected.get_name(), top(selected) - top(table)]
        if name in actions:
            items = [n for n in descendants(app) if n.get_role_name() == "menu item"]
            if name.startswith("command-") and items:
                details["enabled"] = [click_state(n)["enabled"] for n in items]
            if grouped:
                snapshot(backend, window, str(out / (name + ".png")))
            record(out, groups if grouped else edits, name, edit=True, nodes=nodes, focus=focus,
                   menu=[n.get_name() for n in items], **details)
            if name == "menu-up":
                # The next recorded hold checks that no move was committed.
                check_interrupted_drag()
        else:
            record(out, history, name, nodes=nodes, focus=focus, **details)


if __name__ == "__main__":
    pid, scale, window, out, *display = sys.argv[1:]
    backend = display[0] if display else "x11"
    with fixture_pointer(backend, float(scale), window) as pointer:
        replay(int(pid), float(scale), window, Path(out), backend, pointer)
