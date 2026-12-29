"""Exercise desktop examples through X11 and AT-SPI."""
from contextlib import ExitStack
from unittest.mock import patch
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

from PIL import Image

from atspi_fixture import Atspi, descendants, eventually, example_application, read_snapshot
import grid_panel as panel


def nodes(app, sidebar=False, groups=False, table=False):
    peers = []
    for node in descendants(app):
        role = node.get_role_name()
        if role in ("frame", "application", "filler", "panel", "section", "scroll pane"):
            if not (groups and role in ("panel", "section") and node.get_name()):
                continue
        # A live status such as a committed divider value has no layout box.
        component = node.get_component_iface()
        if not component:
            peers.append(dict(role=role, name=node.get_name(), bounds=None))
            continue
        box = component.get_extents(Atspi.CoordType.WINDOW)
        states = node.get_state_set()
        name = node.get_name()
        peer = dict(role=role, name=name, bounds=[box.x, box.y, box.width, box.height],
                    focused=states.contains(Atspi.StateType.FOCUSED),
                    selected=states.contains(Atspi.StateType.SELECTED) or states.contains(Atspi.StateType.CHECKED)
                    or states.contains(Atspi.StateType.PRESSED),
                    enabled=states.contains(Atspi.StateType.ENABLED))
        if sidebar or table:
            peer["description"] = node.get_description()
            peer["expanded"] = (states.contains(Atspi.StateType.EXPANDED)
                                if states.contains(Atspi.StateType.EXPANDABLE) else None)
        if role in ("slider", "split pane", "separator") and (value := node.get_value_iface()):
            peer["value"] = value.get_current_value()
        elif node.get_text_iface():
            peer['value'] = Atspi.Text.get_text(node.get_text_iface(), 0, -1)
        peers.append(peer)
    return peers


def send(wid, app, args, label):
    if not args:
        return
    if args[0] == "edit":
        panel.command("xdotool", "key", "ctrl+a")
        panel.command("xdotool", "type", "--delay", 40, "--", args[1])
        return
    if args[0] in ("click", "invoke", "hold-item"):
        target = label if len(args) == 1 or args[1] == "action" else args[1].replace("_", " ")
        node = next(n for n in descendants(app) if n.get_name() == target and n.get_role_name() != "menu")
        if args[0] == "invoke":
            action = node.get_action_iface()
            index = next(i for i in range(action.get_n_actions()) if action.get_action_name(i) == "click")
            if not action.do_action(index):
                raise RuntimeError(f"Cannot invoke {target}")
            return
        box = node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)
        prefix = ["hold"] if args[0] == "hold-item" else []
        args = prefix + [box.x + box.width // 2, box.y + box.height // 2]
    if args[0] == "move":
        panel.command("xdotool", "mousemove", "--window", wid, *args[1:])
    elif args[0] == "wait":
        time.sleep(int(args[1]) / 1000)
    elif args[0] == "wheel":
        panel.command("xdotool", "mousemove", "--window", wid, 150, 80, "click", "--repeat", 9, "--delay", 22, 5)
    elif args[0] == "move":
        panel.command("xdotool", "mousemove", "--window", wid, *args[1:])
    elif args[0] == "release":
        panel.command("xdotool", "mouseup", 1)
    elif len(args) >= 2:
        hold = args[0] == "hold"
        panel.command("xdotool", "mousemove", "--window", wid, *args[int(hold):],
                      "mousedown", 1, "sleep", .045, *([] if hold else ["mouseup", 1]))
    else:
        names = {"enter": "Return", "backspace": "BackSpace", "escape": "Escape", "delete": "Delete",
                 "pageup": "Page_Up", "pagedown": "Page_Down", "home": "Home", "end": "End",
                 "down": "Down", "up": "Up", "left": "Left", "right": "Right", "tab": "Tab"}
        name = "+".join(names.get(key, key) for key in args[0].split("-"))
        panel.command("xdotool", "key", "--delay", 35, panel.keycode(name))


def rendered(wid, path, before):
    panel.capture(wid, path)
    # The first visible glass button can require a new Vulkan pipeline. AT-SPI
    # already reports the scrolled bounds while the old pixels are on screen.
    if before is not None and path.read_bytes() == before:
        return False
    with Image.open(path) as image:
        low, high = image.convert("L").getextrema()
        return high - low > 60


def study(binary, output, case):
    folder = output / case["mode"]
    folder.mkdir()
    label = None
    title = "Glass search"
    args = ["--water"] if case["mode"] == "water" else []
    if "toolbar" in case:
        title = "Toolbar overflow"
        args = ["--overflow-study", *case["toolbar"]]
    if case.get("palette"):
        title = "Tint studio"
        args = ["--palette-study"]
    sidebar = case.get("sidebar")
    groups = any(case.get(key) for key in ("dispatch", "atlas", "table", "quill"))
    named = ("almanac", "dispatch", "folio", "atlas", "table", "quill", "studio", "postcard", "shapes", "material", "desk")
    trace = any(case.get(key) for key in ("commands", "palette", "sidebar", "drawing", "daybreak", "inspector",
                                        *named))
    for flag in named:
        if case.get(flag):
            title = {"table": "Glass table", "studio": "Writing Desk", "material": "Materials", "desk": "Field Notes"}.get(flag, flag.title())
            args = [f"--{flag}-study"]
    if case.get("shapes") and case["mode"] == "inherited":
        args = ["--inherited-study"]
    if case.get("desk"):
        args.extend([str(case["width"]), "--layout", str((output / "toolbar.json").resolve())])
    if case.get("daybreak"):
        title = "Daybreak"
        args = ["--daybreak-study"]
        if case["mode"] == "elastic":
            args.append("--elastic")
    if case.get("inspector"):
        title = "Color samples"
        args = ["--inspector-study"]
    if sidebar:
        title = "Glass sidebar"
        args = ["--sidebar-study", f"--height={case['height']}"]
    if case.get("drawing") or case.get("contours"):
        title = "Glass paths"
        args = ["--drawing-study"] if case.get("drawing") else ["--study", "--guest"]
    if case.get("commands"):
        title = "Field Notes"
        args = ["--command-study"]
    if "form" in case:
        title = "Form comparison"
        args = ["--form-study", case["mode"], case["form"]]
    if "text" in case:
        labels = folder / "labels.json"
        labels.write_text(json.dumps(case["text"]))
        label = case["text"][2]
        title = "Glass recovery"
        args = ["--recovery", labels, str(case["width"])]
        if case["height"] == 142:
            args.append("--large")
    panel.LEFT = panel.TOP = 0
    panel.WIDTH, panel.HEIGHT = case["width"], case["height"]
    env = {"GLASS_FOLIO_DIR": str((folder / "files").resolve())} if case.get("folio") else {}
    if case.get("postcard"):
        env["GLASS_POSTCARD_REPORT"] = str((folder / "actions.tsv").resolve())
    with patch.dict(os.environ, env), panel.window(
        binary, folder, "app", *args, title=title, width=panel.WIDTH, height=panel.HEIGHT,
    ) as (pid, wid):
        app = example_application(pid)
        app.set_cache_mask(Atspi.Cache.NONE)
        # The box geometry probe has colored hit markers only.
        if case["mode"] != "boxes" and not case.get("contours") and not case.get("material"):
            eventually(lambda: read_snapshot(lambda: nodes(app, sidebar, groups, case.get("table"))), "Expected accessibility controls")
        history = []
        try:
            for line in case["steps"]:
                name, *action = line.split()
                print(case["mode"], name)
                if case.get("studio") and action == ["minimize"]:
                    panel.command("xdotool", "windowminimize", wid)
                elif case.get("studio") and action == ["native-close"]:
                    assert panel.command("xdotool", "getactivewindow") == wid
                    panel.command("xdotool", "key", "alt+F4")
                else:
                    send(wid, app, action, label)
                if case["mode"] == "inherited" and name == "clock":
                    time.sleep(1.65)
                elif trace:
                    time.sleep(.5)
                elif "toolbar" in case:
                    time.sleep(.50 if case["toolbar"][0] == "custom" else .21)
                else:
                    time.sleep(.27 if action else .65)
                if case.get("studio") or case.get("postcard") or case.get("shapes"):
                    expected = case["front"][name]
                    def foreground():
                        try:
                            active = panel.command("xdotool", "getactivewindow")
                            title = panel.command("xdotool", "getwindowname", active)
                            ids = panel.command("xdotool", "search", "--onlyvisible", "--name",
                                                "^(" + "|".join(case["titles"]) + ")$").splitlines()
                            if title != expected or active not in ids:
                                return None
                            return active, title, len(ids)
                        except subprocess.CalledProcessError:
                            return None
                    wid, title, count = eventually(foreground, f"Expected {expected} at {name}")
                    geometry = dict(l.split("=", 1) for l in panel.command(
                        "xdotool", "getwindowgeometry", "--shell", wid).splitlines())
                    panel.WIDTH, panel.HEIGHT = int(geometry["WIDTH"]), int(geometry["HEIGHT"])
                    time.sleep(.25)
                peers = read_snapshot(lambda: nodes(app, sidebar, groups, case.get("table")))
                # The first AT-SPI tree can arrive before Vulkan presents a frame.
                path = folder / f"{name}.png"
                before = (folder / "initial.png").read_bytes() if name == "below" and not trace else None
                eventually(lambda: rendered(wid, path, before), f"No new rendered content in {path}")
                log = (folder / "app.log").read_text().splitlines()
                if case.get("studio") or case.get("postcard") or case.get("shapes"):
                    state = dict(title=title, window=wid, windows=count)
                elif case.get("contours"):
                    state = dict(hits=[l.removeprefix("path hit ") for l in log if l.startswith("path hit ")])
                elif trace:
                    prefix = ("sidebar" if sidebar else "desk" if case.get("desk") else case["mode"]) + " state "
                    state = json.loads(next(l for l in reversed(log) if l.startswith(prefix))[len(prefix):])
                elif "form" in case:
                    width, rtl, large = next(l for l in reversed(log) if l.startswith("form pane ")).split()[2:]
                    state = dict(width=int(width), rtl=rtl == "true", large=large == "true",
                                 hits=[int(l.split()[-1]) for l in log if l.startswith("group hit ")])
                elif "toolbar" in case:
                    state = dict(width=float(next(l.split()[-1] for l in reversed(log) if l.startswith("toolbar pane "))),
                                 calls=[l.removeprefix("toolbar action ") for l in log if l.startswith("toolbar action ")])
                else:
                    state = next(l for l in reversed(log) if l.startswith(("search state ", "recovery calls ")))
                history.append(dict(step=name, status=state, peers=peers))
                (folder / "states.json").write_text(json.dumps(history, indent=2) + "\n")
        finally:
            panel.command("xdotool", "mouseup", 1)


if __name__ == "__main__":
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        sys.exit("Use scripts/capture-search-linux for an isolated display and accessibility session")
    binary, output, plan = map(Path, sys.argv[1:])
    info = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                kernel=platform.release(), input="xdotool", backend="x11", display="Xvfb", scale=1,
                driver=os.environ["VK_DRIVER_FILES"])
    (output / "host.json").write_text(json.dumps(info, indent=2) + "\n")
    os.environ["GLASS_TRACE_FIXTURE"] = "1"
    with ExitStack() as session:
        if shutil.which("openbox"):
            session.enter_context(panel.running(output / "wm.log", "openbox"))
        panel.accessibility(session, output)
        Atspi.set_timeout(15000, 20000)
        for case in json.loads(plan.read_text()):
            study(binary, output, case)
