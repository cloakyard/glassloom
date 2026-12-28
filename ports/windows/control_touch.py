"""Drive calendars, menus, switches and both split axes through real Win32 touch injection."""
import argparse
import ctypes
from ctypes import wintypes as w
import json
from pathlib import Path
import time
import traceback

import comtypes.client

from range_automation import Ranges
from field_provider import FieldProvider
from desktop import desktop
from touch_checks import (COLUMN, MENU, PEN_SELECTIONS, ROW, calendar_touch, rows_touch, targets_touch, edit_touch,
                          check_split, check_switch, check_pen_selection, verify_pen, verify)
from touch_input import Finger, pen_device, DOWN, UPDATE, UP, IN_CONTACT, IN_RANGE
from window_pixels import client_image, frame_ready


def observe(hwnd, out, size, read, check, finger):
    def frame(stage):
        with finger.stationary():
            capture(stage)

    def capture(stage):
        # The compositor and retained UIA providers may publish independently.
        deadline = time.monotonic() + 3
        while True:
            nodes = read(stage)
            image = client_image(hwnd, *size)
            try:
                result = check(stage, image, nodes)
            except AssertionError:
                if time.monotonic() >= deadline:
                    image.save(out / (stage + ".png"))
                    print(stage, nodes, flush=True)
                    raise
                time.sleep(.05)
                continue
            image.save(out / (stage + ".png"))
            print(stage, result, flush=True)
            return
    return frame


def splits(exe, out):
    with desktop(exe, out, arguments=["--study"]) as (capture, key, _, _, _):
        hwnd = capture("opened", "Glass splits", 1, witness_pixels=[((8, 8), (255, 255, 255))])
        ranges = Ranges(hwnd, out, COLUMN, ROW)
        finger = Finger(hwnd)

        def read(stage):
            ranges.record(stage)
            return ranges.history[stage]

        frame = observe(hwnd, out, (448, 352), read, check_split, finger)
        try:
            frame("initial")
            finger.move(250, 60)  # 26 px from the rule, beyond the extended grip
            finger.move(280, 60)
            finger.release()
            frame("outside")
            finger.move(224, 60)
            finger.move(224, 90)
            finger.release()
            frame("parallel")

            # Start 18 px from the 1 px rule, outside its 7 px mouse target.
            finger.move(242, 60)
            finger.move(274, 60)
            frame("column-preview")
            finger.release(cancel=True)
            frame("column-cancel")
            finger.move(242, 60)
            finger.move(400, 60)
            frame("column-limit")
            finger.move(274, 60)
            frame("column-reverse")
            finger.release()
            frame("column-release")

            finger.move(224, 248)
            finger.move(224, 213)
            frame("row-preview")
            key(hwnd, 0x1B)
            finger.move(224, 270)
            finger.release()
            frame("row-escape")
            finger.move(224, 248)
            finger.move(224, 150)
            frame("row-limit")
            finger.move(224, 213)
            finger.release()
            frame("row-release")

            finger.move(256, 60)
            finger.move(216, 60)
            frame("second-preview")
            finger.move(300, 230, slot=1)
            frame("second-cancel")
            finger.release(slot=1)
            finger.move(280, 60)
            finger.release()
            frame("late-release")
            key(hwnd, 0x27)
            frame("keyboard")
        finally:
            finger.cancel_all()


def switch(exe, out):
    with desktop(exe, out, arguments=["--study"]) as (capture, key, click, _, _):
        hwnd = capture("opened", "Glass switch", 1, witness_pixels=[((8, 8), (56, 143, 163))])
        ui = comtypes.client.GetModule("UIAutomationCore.dll")
        client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
        root = client.ElementFromHandle(hwnd)
        condition = client.CreatePropertyCondition(ui.UIA_NamePropertyId, "Soundings")
        node = root.FindFirst(ui.TreeScope_Descendants, condition)
        toggle = node.GetCurrentPattern(ui.UIA_TogglePatternId).QueryInterface(ui.IUIAutomationTogglePattern)
        finger = Finger(hwnd)
        history = {}

        def read(stage):
            box = node.CurrentBoundingRectangle
            history[stage] = dict(toggle=toggle.CurrentToggleState,
                                  enabled=bool(node.CurrentIsEnabled),
                                  focused=bool(node.CurrentHasKeyboardFocus),
                                  size=[box.right - box.left, box.bottom - box.top])
            (out / "toggle.json").write_text(json.dumps(history, indent=2) + "\n")
            return history[stage]

        def drag_right():
            finger.move(168, 100)
            finger.move(192, 100)

        frame = observe(hwnd, out, (360, 200), read, check_switch, finger)
        try:
            key(hwnd, ord("S"))  # reduced motion isolates preview position from spring timing
            frame("initial")
            finger.move(168, 100)
            finger.move(168, 150)
            finger.release()
            frame("vertical")
            drag_right()
            frame("preview")
            finger.move(168, 100)
            frame("reversed")
            finger.release()
            frame("unchanged")
            drag_right()
            frame("before-escape")
            key(hwnd, 0x1B)
            finger.release()
            frame("escape")
            drag_right()
            frame("before-second")
            finger.move(270, 125, slot=1)
            finger.release()
            finger.release(slot=1)
            frame("second-finger")
            drag_right()
            finger.release()
            frame("drag-on")
            key(hwnd, 0x20)
            frame("space-off")
            key(hwnd, 0x20)
            frame("space-on")
            finger.move(180, 100)
            finger.release()
            frame("tap-off")

            drag_right()
            frame("before-disable")
            key(hwnd, ord("D"))
            frame("disabled")
            finger.release()
            frame("blocked")
            key(hwnd, ord("E"))
            drag_right()
            key(hwnd, ord("F"))
            frame("finish-preview")
            finger.release()
            frame("finish-on")
            key(hwnd, ord("E"))
            click(hwnd, 180, 100)
            frame("mouse-off")
            # Disabling removed the keyboard target. A plain click leaves
            # existing focus alone, so restore it through the retained peer.
            node.SetFocus()
            frame("ax-focus")
            key(hwnd, 0x20)
            frame("keyboard-on")
        finally:
            finger.cancel_all()


def sequence(exe, out, events, title, witnesses=(), on_release=None, *, inspect_controls=True):
    with desktop(exe, out, inspect_controls=inspect_controls, arguments=["--study"]) as (capture, *_):
        hwnd = capture("initial", title, 1, witness_pixels=witnesses)
        finger = Finger(hwnd)
        try:
            for index, (event, *_) in enumerate(events[1:], 1):
                action, x, y, *contact = event
                slot = contact[0] - 1 if contact else 0
                if action in ("fling", "catch", "still"):
                    if action == "still":
                        time.sleep(.6)
                    else:
                        # The catch needs a moving table when the next contact
                        # arrives. Two 80 px jumps can coast all the way to
                        # the top during Win32 input delivery in a VM. Spread
                        # the same stroke over five frames for that gesture.
                        steps = 5 if action == "catch" else 2
                        distance = 2 * contact[0]
                        for i in range(steps + 1):
                            finger.move(x, y + round(i * distance / steps), delay=.016)
                        finger.release(delay=.016)
                        if action == "catch":
                            finger.move(115, 167)
                            finger.release()
                        else:
                            time.sleep(1.4)
                    if capture(f"release-{index}", title, 1, witness_pixels=witnesses) != hwnd:
                        raise RuntimeError("Touch target changed during replay")
                elif action == "hold":
                    # Keep the contact stationary across the 500 ms deadline.
                    for _ in range(5):
                        finger.move(x, y, slot=slot)
                elif action in ("down", "move"):
                    finger.move(x, y, slot=slot)
                else:
                    assert action in ("up", "cancel")
                    finger.release(cancel=action == "cancel", slot=slot)
                    if not finger.active:
                        if capture(f"release-{index}", title, 1, witness_pixels=witnesses) != hwnd:
                            raise RuntimeError("Touch target changed during replay")
                        if on_release:
                            on_release(hwnd, index)
        finally:
            finger.cancel_all()


def menu(exe, out):
    # Reuse the COM client across touches. Menu items are transient, so
    # query the current subtree on every frame instead of retaining peers.
    ui = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
    condition = client.CreatePropertyCondition(ui.UIA_ControlTypePropertyId, ui.UIA_MenuItemControlTypeId)

    def read_items(hwnd, origin):
        root = client.ElementFromHandle(hwnd)
        items = root.FindAll(ui.TreeScope_Descendants, condition)
        controls = []
        for index in range(items.Length):
            item = items.GetElement(index)
            rect = item.CurrentBoundingRectangle
            # Raw UIA descendants include the system menu on the title bar.
            # Only the client area belongs to the captured Glassloom frame.
            if rect.bottom <= origin.y:
                continue
            controls.append(dict(role="MenuItem", name=item.CurrentName, enabled=bool(item.CurrentIsEnabled),
                                 invoke=bool(item.GetCurrentPropertyValue(ui.UIA_IsInvokePatternAvailablePropertyId)),
                                 rect=[rect.left - origin.x, rect.top - origin.y,
                                       rect.right - rect.left, rect.bottom - rect.top]))
        return {"controls": controls}

    sequence(exe, out, MENU, "Glass menu", inspect_controls=read_items)


def touch_edit(exe, out):
    history = {}

    def inspect(hwnd, index):
        history[index] = FieldProvider(hwnd, "Trail name", "Gate code").read()
        (out/"ranges.json").write_text(json.dumps(history, indent=2) + "\n")

    sequence(exe, out, list(edit_touch.samples()), "Trail notes", [((4, 4), (242, 244, 245))], inspect)


def touch_targets(exe, out):
    sequence(exe, out, list(targets_touch.samples()), "Playback settings", [((4, 4), (242, 244, 245))])
    frames = json.loads((out/"observations.json").read_text())["states"]
    history = {}
    for frame in frames:
        settings = {}
        for node in frame["automation"]["controls"]:
            if "toggle" in node or "range" in node or "selected" in node:
                name = node["name"]
                if name in settings:
                    raise ValueError(("duplicate setting", name))
                settings[name] = {k: v for k, v in node.items() if k not in ("name", "rect")}
        history[frame["state"]] = settings
    (out/"touch_targets.json").write_text(json.dumps(history, indent=2) + "\n")


def rows(exe, out):
    sequence(exe, out, list(rows_touch.samples(desktop=True)), "Field recordings", [((4, 4), (242, 244, 245))])
    save_rows(out)


def save_rows(out):
    frames = json.loads((out/"observations.json").read_text())["states"]
    history = {}
    for frame in frames:
        controls = frame["automation"]["controls"]
        commands = [n for n in controls if n["role"] == "MenuItem"]
        if commands:
            history[frame["state"]] = {n["name"]: dict(role=n["role"], height=n["rect"][3],
                                                         enabled=n["enabled"]) for n in commands}
            continue
        result = {}
        for key, prefix in (("Stations", "Station "), ("Clips", "Clip ")):
            # A cell can repeat a row's label. Only row providers expose
            # SelectionItem. A sliver above the first complete row can remain
            # visible through the table's five-point top inset after a pan.
            items = sorted((n for n in controls if n["role"] == "TreeItem"
                            and n["name"].startswith(prefix)), key=lambda n: n["rect"][1])
            height = max(n["rect"][3] for n in items)
            result[key] = dict(visible=[n["name"] for n in items if n["rect"][3] == height],
                               selected=[n["name"] for n in items if n["selected"]],
                               height=height)
        result["Clips"]["width"] = next(n["rect"][2] for n in controls if n["name"] == "Recording")
        history[frame["state"]] = result
    (out/"rows.json").write_text(json.dumps(history, indent=2) + "\n")


def pen_study(exe, out, title, *, editing=False):
    """Check real pen-tip drags, chords, finger overlap and fresh input in another control."""
    history = {}
    with desktop(exe, out, arguments=["--study"], inspect_controls=not editing) as (capture, *_):
        witnesses = [((4, 4), (242, 244, 245))]
        hwnd = capture("initial", title, 1, witness_pixels=witnesses)
        palm = Finger(hwnd)

        def read_selection(stage):
            label = "Route" if stage in ("line", "lines") else "Trail name"
            history[stage] = FieldProvider(hwnd, label, "Gate code").read()
            (out / "ranges.json").write_text(json.dumps(history, indent=2) + "\n")
            return history[stage]

        def check_selection(stage, image, frame):
            assert palm.user.GetForegroundWindow() == hwnd, "Pen target lost focus"
            assert frame_ready(image, [], witnesses), "Incomplete text frame"
            return check_pen_selection(stage, image, frame)

        # Like switches and dividers, read the editor's own DWM client
        # alongside UIA. Retry until both describe the same selection.
        if editing:
            # Leave room for system input UI below the focused editor.
            # Move only the study window, never the user's keyboard.
            move = palm.user.SetWindowPos
            move.argtypes = [w.HWND, w.HWND, w.INT, w.INT, w.INT, w.INT, w.UINT]
            if not move(hwnd, None, 32, 32, 0, 0, 0x15):  # NOSIZE | NOZORDER | NOACTIVATE
                raise ctypes.WinError(ctypes.get_last_error())
            if capture("positioned", title, 1, witness_pixels=witnesses) != hwnd:
                raise RuntimeError("Pen target changed after positioning")
            record = observe(hwnd, out, (396, 320), read_selection, check_selection, palm)
        else:
            def record(stage):
                if capture(stage, title, 1, witness_pixels=witnesses) != hwnd:
                    raise RuntimeError("Pen target changed")

        with pen_device(hwnd) as send:
            def stroke(x, y, *moves, preview=None, overlap=False, barrel=False):
                log = out / "app.log"
                start = log.stat().st_size if preview else None
                send(x, y, DOWN | IN_RANGE | IN_CONTACT)
                try:
                    for x, y in moves:
                        send(x, y, UPDATE | IN_RANGE | IN_CONTACT)
                    if preview:
                        # The 500 ms hold begins when GPUI processes the down.
                        # Keep the live pen stationary until the app renders
                        # this stroke's selection before lifting or cancelling.
                        field, a, b, _ = PEN_SELECTIONS[preview]
                        expected = f"selection {field} {a} {b}"
                        deadline = time.monotonic() + 3
                        while expected not in log.read_bytes()[start:].decode(errors="replace").splitlines():
                            if time.monotonic() >= deadline:
                                raise RuntimeError(f"Pen preview never appeared for {preview}")
                            send(x, y, UPDATE | IN_RANGE | IN_CONTACT, delay=.08)
                    if overlap:
                        palm.move(130, 121)
                        palm.release()
                    if barrel:
                        send(x+1, y, UPDATE | IN_RANGE | IN_CONTACT, barrel=True)
                        send(x, y, UPDATE | IN_RANGE | IN_CONTACT)
                    send(x, y, UP)
                finally:
                    palm.cancel_all()

            if editing:
                # Check protection before a plain field has accepted focus.
                stroke(36, 276, preview="protected")
                record("protected")
                stroke(38, 84, preview="word")
                record("word")
                stroke(60, 92, (340, 92), preview="title", barrel=True)
                record("restored")
                stroke(60, 92, (340, 92))
                record("title")
                stroke(42, 166, preview="line")
                record("line")
                stroke(76, 178, (340, 198))
                record("lines")
            else:
                stroke(270, 80)
                record("expanded")
                stroke(335, 125)
                record("child")
                stroke(535, 83, (535, 185), barrel=True)
                record("cancelled")
                stroke(535, 83, (535, 185), overlap=True)
                record("moved")
                stroke(443, 31, (467, 31), barrel=True)
                record("width-restored")
                stroke(443, 31, (467, 31))
                record("width")
                # A new finger tap must work after the pen has lifted.
                palm.move(130, 121)
                palm.release()
                record("station")
    if not editing:
        save_rows(out)


def calendar(exe, out):
    sequence(exe, out, list(calendar_touch.samples()), "Glass calendar", [((4, 4), (242, 244, 245))])
    frames = json.loads((out/"observations.json").read_text())["states"]
    history = {}
    for frame in frames:
        nodes = frame["automation"]
        focus = (nodes["focused"] or {}).get("name")
        history[frame["state"]] = calendar_touch.snapshot(
            (n["name"], n["enabled"], {"On": True, "Off": False}.get(n.get("toggle")), n["name"] == focus)
            for n in nodes["controls"])
    (out/"calendar.json").write_text(json.dumps(history, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pen", action="store_true", help="Run the pen and overlapping contact studies")
    args = parser.parse_args()
    if args.pen:
        pen_study(args.examples / "touch_edit.exe", args.out / "touch_edit", "Trail notes", editing=True)
        pen_study(args.examples / "rows.exe", args.out / "rows", "Field recordings")
        verify_pen(args.out)
        raise SystemExit(0)
    errors = []
    for name, replay in [("splits", splits), ("switch", switch), ("menu", menu), ("calendar", calendar),
                         ("rows", rows), ("touch_targets", touch_targets), ("touch_edit", touch_edit)]:
        try:
            replay(args.examples / (name + ".exe"), args.out / name)
        except Exception:
            traceback.print_exc()
            errors.append(name)
    if errors:
        raise RuntimeError(f"Touch replay failed for {errors}")
    verify(args.out)
