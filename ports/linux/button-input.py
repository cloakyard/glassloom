"""Replay pointer gestures inside the isolated X11 or Sway test session."""
import json
import os
import subprocess
import sys
import time

from pointer_fixture import fixture_pointer, snapshot
from atspi_fixture import Atspi, descendants, example_application

pid, backend, scale, geometry = sys.argv[1:5]
app = example_application(int(pid))
scale = int(scale)


def counter():
    return next(n.get_name() for n in descendants(app)
                if n.get_role() == Atspi.Role.LABEL and (n.get_name() or "").startswith("Actions "))


def focus_run(out):
    phases = []
    links = os.getenv("GLASS_BUTTON_LINKS") == "1"
    variants = os.getenv("GLASS_BUTTON_VARIANTS") == "1"
    recovery = os.getenv("GLASS_BUTTON_RECOVERY") == "1"
    traversal = os.getenv("GLASS_BUTTON_TRAVERSAL") == "1"
    tones = os.getenv("GLASS_BUTTON_TONES") == "1"
    detail = os.getenv("GLASS_BUTTON_DETAIL") == "1"
    if recovery or traversal or tones or detail or variants or links:
        # Cached nodes can retain the pre-disable click action.
        app.set_cache_mask(Atspi.Cache.NONE)

    def snap(name):
        time.sleep(.17)
        path = f"{out}/{name}.png"
        if (variants or links) and backend == "wayland" and name in ("Browse-held", "held", "disabled"):
            # Keep the early compositor frame even when it still shows the
            # previous state. Grade the settled image independently.
            snapshot(backend, geometry, f"{out}/early-{name}.png")
            time.sleep(.45)
        snapshot(backend, geometry, path)
        if links:
            nodes = [n for n in descendants(app) if n.get_name() in ("Field notes", "Bookmarks", "Downloads", "Favorites")]
            link = next(n for n in nodes if n.get_name() == "Field notes")
            phases.append(dict(name=name, actions=int(counter().split()[1]),
                               focused=link.get_state_set().contains(Atspi.StateType.FOCUSED),
                               roles=[(n.get_name(), n.get_role_name()) for n in nodes],
                               destination=link.get_description(), verbs=verbs(link)))
            return
        buttons = [n for n in descendants(app) if n.get_role() == Atspi.Role.PUSH_BUTTON]
        if variants:
            phases.append(dict(name=name, actions=int(counter().split()[1]),
                               names=[n.get_name() for n in buttons],
                               focused=[i for i, n in enumerate(buttons)
                                        if n.get_state_set().contains(Atspi.StateType.FOCUSED)],
                               clickable=[i for i, n in enumerate(buttons) if "click" in verbs(n)]))
            return
        if traversal:
            # Preserve the actual accessible order. The grader maps ordinals
            # back to the ten original positions using the captured pixels.
            phases.append(dict(name=name, actions=int(counter().split()[1]),
                               labels=[n.get_name() for n in buttons],
                               focused=[i for i, n in enumerate(buttons)
                                        if n.get_state_set().contains(Atspi.StateType.FOCUSED)]))
            return
        indices = list(range(10))
        if recovery and len(buttons) == 9:
            indices.remove(4)
        assert [n.get_name() for n in buttons] == [("Route", "Soundings")[i % 2] for i in indices]
        focused = [i for i, n in zip(indices, buttons) if n.get_state_set().contains(Atspi.StateType.FOCUSED)]
        step = dict(name=name, actions=int(counter().split()[1]), focused=focused)
        if tones or detail:
            step["clickable"] = []
            for i, button in enumerate(buttons):
                iface = button.get_action_iface()
                if iface and any(iface.get_action_name(j) == "click" for j in range(iface.get_n_actions())):
                    step["clickable"].append(i)
        if recovery:
            step["buttons"] = len(buttons)
            if 4 in indices:
                route = buttons[4]
                iface = route.get_action_iface()
                step["route_actions"] = ([iface.get_action_name(i) for i in range(iface.get_n_actions())]
                                         if iface else [])
                step["route_enabled"] = route.get_state_set().contains(Atspi.StateType.ENABLED)
        phases.append(step)

    def key(name, shift=False):
        if backend == "x11":
            args = ["xdotool", "key", ("shift+" if shift else "") + name]
        else:
            args = ["wtype", "-s", "100"]
            if shift:
                args += ["-M", "shift"]
            args += ["-P", name, "-s", "70", "-p", name]
            if shift:
                args += ["-m", "shift"]
        subprocess.run(args, check=True)
        time.sleep(.08)

    def verbs(node):
        iface = node.get_action_iface()
        return [iface.get_action_name(j) for j in range(iface.get_n_actions())] if iface else []

    if links:
        def activate():
            node = next(n for n in descendants(app) if n.get_name() == "Field notes")
            assert node.get_action_iface().do_action(verbs(node).index("click"))

        pointer("move", 12, 320)
        snap("rest")
        pointer("move", 198, 50)
        snap("hover")
        pointer("press")
        snap("held")
        pointer("move", 268, 50)
        snap("outside")
        pointer("release")
        snap("cancel")
        pointer("move", 198, 50)
        pointer("press")
        pointer("move", 268, 50)
        pointer("move", 198, 50)
        snap("back")
        pointer("release")
        snap("release")
        for y in (120, 260):
            pointer("move", 180, y)
            pointer("press")
            pointer("release")
        pointer("move", 12, 320)
        snap("labels")
        activate()
        snap("first-ax")
        key("Tab")
        snap("focus")
        key("space")
        snap("space")
        key("Return")
        snap("return")
        key("2")
        snap("disabled")
        pointer("move", 198, 50)
        pointer("press")
        pointer("release")
        snap("disabled-click")
        key("space")
        snap("disabled-space")
        key("7")
        snap("changed")
        activate()
        snap("changed-ax")
        pointer("move", 202, 50)
        pointer("press")
        pointer("release")
        snap("reopened")
        return dict(backend=backend, scale=scale, phases=phases)

    if variants:
        names = ("Browse", "Details", "Remove", "Save")
        pointer("move", 12, 320)
        snap("rest")
        key("Return")
        snap("return")
        key("Return", shift=True)
        snap("shift-return")
        for i, name in enumerate(names):
            y = 50 + 80*i
            pointer("move", 180, y)
            pointer("press")
            snap(name+"-held")
            pointer("move", 270, y)
            snap(name+"-outside")
            pointer("release")
            snap(name+"-cancel")
            pointer("move", 180, y)
            pointer("press")
            pointer("move", 270, y)
            pointer("move", 180, y)
            snap(name+"-back")
            pointer("release")
            pointer("move", 12, 320)
            snap(name+"-release")
            nodes = [n for n in descendants(app) if n.get_role() == Atspi.Role.PUSH_BUTTON]
            assert nodes[i].get_action_iface().do_action(verbs(nodes[i]).index("click"))
            snap(name+"-ax")
        for name in names:
            key("Tab")
            snap(name+"-focus")
            key("space")
            snap(name+"-space")
            key("Return")
            snap(name+"-return")
        key("2")
        snap("disabled")
        for i, name in enumerate(names):
            pointer("move", 180, 50+80*i)
            pointer("press")
            pointer("release")
            snap(name+"-blocked")
        key("Return")
        snap("disabled-return")
        key("7")
        pointer("move", 12, 320)
        snap("plum")
        key("Return")
        snap("restored-return")
        return dict(backend=backend, scale=scale, phases=phases)

    if detail:
        pointer("move", 12, 320)
        for scene in ("coffee", "rocket", "lines"):
            for state in ("enabled", "disabled"):
                for frame in range(5):
                    key("n")
                    snap(f"{scene}-{state}-{frame}")
        return dict(backend=backend, scale=scale, phases=phases)

    if tones:
        pointer("move", 12, 320)
        for i, backdrop in enumerate(("teal", "graphite", "ivory", "plum")):
            for j, state in enumerate(("enabled", "disabled")):
                key(str(1+2*i+j))
                snap(backdrop+"-"+state)
        if os.getenv("GLASS_BUTTON_PROMINENT") == "1":
            key("1")
            pointer("move", 300, 232)
            pointer("press")
            snap("held")
            pointer("move", 340, 232)
            snap("drag-out")
            pointer("move", 300, 232)
            snap("reentered")
            pointer("release")
            snap("released")
            pointer("press")
            pointer("move", 340, 232)
            pointer("release")
            snap("cancelled")
            key("Tab")
            snap("focused")
            key("space")
            snap("space")
            buttons = [n for n in descendants(app) if n.get_role() == Atspi.Role.PUSH_BUTTON]
            iface = buttons[7].get_action_iface()
            verbs = [iface.get_action_name(j) for j in range(iface.get_n_actions())]
            assert iface.do_action(verbs.index("click"))
            snap("accessible")
            key("2")
            pointer("move", 300, 232)
            pointer("press")
            pointer("release")
            key("space")
            snap("disabled-input")
        return dict(backend=backend, scale=scale, phases=phases)

    snap("open")
    if os.getenv("GLASS_BUTTON_INTERRUPTS") == "1":
        for case in ("escape", "disabled", "removed", "reenabled", "steady", "outside", "reinserted"):
            # Keep the compositor cursor clear of the center of the label.
            pointer("move", 108, 170)
            pointer("press")
            snap(case+"-held")
            key("Escape" if case == "escape" else ("r" if case in ("removed", "reinserted") else "d"))
            snap(case+"-interrupted")
            if case not in ("disabled", "removed"):
                if case != "escape":
                    key("e")
                if case != "steady":
                    pointer("move", 180 if case == "outside" else 113, 170)
                snap(case+"-before-up")
            pointer("release")
            snap(case+"-released")
            if case in ("disabled", "removed"):
                key("e")
            snap(case+"-restored")
            pointer("move", 108, 170)
            pointer("press")
            snap(case+"-fresh")
            pointer("release")
            snap(case+"-done")
        return dict(backend=backend, scale=scale, phases=phases)

    if traversal:
        # Each row starts where the preceding restored grid left focus.
        for case, change, tabs in (("pair", "p", 4), ("wrap", "w", 1),
                                   ("host", "h", 2), ("empty", "x", 3)):
            for _ in range(tabs):
                key("Tab")
            snap(case+"-start")
            key(change)
            snap(case)
            for suffix, name in (("space", "space"), ("back", "Tab"), ("tab", "Tab"),
                                 ("restore", "e"), ("restore-space", "space"),
                                 ("next", "Tab"), ("next-space", "space")):
                key(name, shift=suffix == "back")
                snap(case+"-"+suffix)
        return dict(backend=backend, scale=scale, phases=phases)

    if recovery:
        for case, change in (("disable", "d"), ("remove", "r")):
            for _ in range(5):
                key("Tab")
            snap(case+"-setup")
            key("Tab", shift=True)
            snap(case+"-route")
            key(change)
            snap(case)
            key("space")
            snap(case+"-space")
            pointer("move", 90, 170)
            pointer("press")
            pointer("release")
            # Keep the compositor cursor clear of the measured label.
            pointer("move", 180, 170)
            snap(case+"-click")
            for suffix, name in (("tab", "Tab"), ("tab-space", "space"), ("back", "Tab"),
                                 ("restore", "e"), ("next", "Tab"), ("next-space", "space")):
                key(name, shift=suffix == "back")
                snap(case+"-"+suffix)
        return dict(backend=backend, scale=scale, phases=phases)

    key("space")
    snap("initial-space")
    key("Tab")
    snap("initial-tab")
    # Reach the same Regular row through real Tab events on both desktops.
    for _ in range(3):
        key("Tab")
    snap("route")
    pointer("move", 270, 170)
    pointer("press")
    snap("hold-soundings")
    pointer("release")
    snap("click-soundings")
    key("space")
    snap("space")
    key("Tab")
    snap("tab")
    key("space")
    snap("tab-space")
    key("Tab", shift=True)
    snap("back-tab")
    pointer("move", 90, 170)
    pointer("press")
    snap("hold-route")
    pointer("move", 180, 170)
    snap("outside")
    pointer("release")
    snap("cancel")
    key("space")
    snap("cancel-space")
    pointer("press")
    pointer("release")
    snap("background")
    key("space")
    snap("background-space")
    key("Return")
    snap("return")
    return dict(backend=backend, scale=scale, phases=phases)


def edge_run():
    # Start after the ten Space activations. These are the Linux Soundings
    # widths measured from the fixture's 1× and 2× rings, with DejaVu Sans.
    count = 1023
    assert counter() == f"Actions {count}"
    checks = []
    for i, (width, height) in enumerate(zip((63, 78, 92, 96, 104), (13, 20, 24, 28, 36))):
        center = (270, 46+62*i)
        corner = (270-(width-1)//2, center[1]-(height-1)//2)
        outside = (270+width//2+8, center[1])
        for name, path, fires in [
            ("corner-in", [corner, center], False),
            ("center-corner", [center, corner], True),
            ("cancel", [center, outside], False),
            ("reenter", [center, outside, center], True),
        ]:
            pointer("move", *path[0])
            pointer("press")
            for point in path[1:]:
                pointer("move", *point)
            pointer("release")
            time.sleep(.1)
            count += (1 << (2*i+1)) if fires else 0
            actual = counter()
            assert actual == f"Actions {count}", (backend, scale, i, name, actual, count)
            checks.append(dict(row=i, gesture=name, path=path, status=actual))
    return dict(backend=backend, scale=scale, checks=checks)


with fixture_pointer(backend, scale, geometry) as pointer:
    result = focus_run(sys.argv[5]) if len(sys.argv) == 6 else edge_run()
    print(json.dumps(result, indent=2))
