"""Direct vertical exits and fresh horizontal drags in the AppKit ranges fixture.

Each row identifies the input, expected upward scroll in points, and every
callback in order. All three AX bindings and positions are read on every row.
"""
import math


def sequence(control, x, y, boundary):
    yield ("initial",), 0
    toggle = control == "switch"
    # The thumb alone owns a fast vertical exit. Its bare rail can still pan.
    shift = 0 if control == "thumb" else 36
    if toggle and not boundary:
        yield ("down", x, y, 1, 220), 0
        yield ("move", x, y-36, 1, 155), 0
        yield ("cancel", x, y-36, 1, 175), 0
    for held in (True, False):
        if boundary:
            # Start both contacts identically and pause exactly at slop.
            # The first offer past slop falls on opposite sides of 150 ms.
            yield ("down", x, y, 1, 80), 0
            yield ("move", x, y-8, 1, 90 if held else 35), 0
            yield ("move", x, y-10, 1, 125), 10 if shift and not held else 0
        else:
            yield ("down", x, y, 1, 220 if held else 80), 0
        pan = 0 if held else shift
        yield ("move", x, y-36, 1, 155 if held or not boundary else 175), pan
        if toggle and held:
            yield ("up", x, y-36, 1, 175), 0, "switch change true"
            yield ("down", 76, 112, 1, 75), 0
            yield ("up", 76, 112, 1, 180), 0, "switch change false"
        else:
            yield ("up", x, y-36, 1, 175), pan
    if boundary:
        return
    y -= shift
    if control in ("rail", "thumb"):
        # Re-engage on the thumb in both cases, accounting for the page shift.
        for a, b, value in [(176, 302, 100), (302, 176, 50)]:
            yield ("down", a, y, 1, 225), shift
            yield ("move", b, y, 1, 155), shift, "edit true", f"slider {value}"
            yield ("up", b, y, 1, 175), shift, "edit false"
    else:
        end = 76 if toggle else 240
        forward, back = ("switch change true", "switch change false") if toggle else ("selection 2", "selection 1")
        for a, b, callback in [(x, end, forward), (end, x, back)]:
            yield ("down", a, y, 1, 225), shift
            yield ("move", b, y, 1, 155), shift
            yield ("up", b, y, 1, 175), shift, callback


def plans():
    return {name + ("-boundary" if boundary else ""): list(sequence(name, x, y, boundary))
            for name, x, y in [("switch", 58, 112), ("picker", 160, 182),
                               ("thumb", 176, 243), ("rail", 239, 243)]
            for boundary in (False, True)}


def origins(toggle, right):
    """One side of the control per window. Use point endpoints, not a velocity model."""
    yield ("initial",), 0
    side = 1 if right else -1
    # Both controls are centred at x=160. Use quarter points on the
    # switch and the middle of Near/Far on the 3 × 80 pt picker.
    x = 160 + (13.5 if toggle else 80) * side
    home = 160 - 13.5 * side if toggle else 160
    end = 320 - x
    y = 212 if toggle else 282
    change = "switch change true" if right else "switch change false"
    reset = "switch change false" if right else "switch change true"
    if toggle and not right:
        yield ("down", x, y, 1, 75), 0
        yield ("up", x, y, 1, 550), 0, reset

    # Neither cancellation nor a second finger may deliver a late edit.
    for interrupt in ("cancel", "second"):
        yield ("down", x, y, 1, 220), 0
        yield ("move", end, y, 1, 125), 0
        if interrupt == "cancel":
            yield ("cancel", end, y, 1, 350), 0
        else:
            yield ("down", 320, 390, 2, 100), 0
            yield ("up", end, y, 1, 100), 0
            yield ("up", 320, 390, 2, 350), 0

    # The early vertical drag pans. Restore via the empty leading gutter.
    yield ("down", x, y, 1, 80), 0
    yield ("move", x, y-148, 1, 550), 148
    yield ("up", x, y-148, 1, 175), 148
    yield ("down", 32, 165, 1, 100), 148
    yield ("move", 32, 373, 1, 350), 0
    yield ("up", 32, 373, 1, 175), 0

    # Held vertical exit, diagonal from the selected side, and quick and
    # held crossovers. Check every pre-lift callback and restore via taps.
    paths = [(x, x, y-148, 720), (home, home+96*side, y-148, 450),
             (x, end, y, 80), (x, end, y, 450)]
    if toggle:
        paths.extend([(x, x-0.7*54*side, y, 450), (x, x-96*side, y, 450)])
    else:
        paths.extend((x, x-20*side, y, hold) for hold in (80, 450))
    for start, finish, top, hold in paths:
        yield ("down", start, y, 1, hold), 0
        yield ("move", finish, top, 1, 550), 0
        if toggle:
            yield ("up", finish, top, 1, 350), 0, change
            yield ("down", x, y, 1, 75), 0
            yield ("up", x, y, 1, 550), 0, reset
        elif top == y or start == home:
            yield ("up", finish, top, 1, 175), 0, f"selection {2 if finish > home else 0}"
            yield ("down", home, y, 1, 75), 0
            yield ("up", home, y, 1, 175), 0, "selection 1"
        else:
            yield ("up", finish, top, 1, 175), 0
    if not toggle:
        yield ("down", x, y, 1, 75), 0
        yield ("up", x, y, 1, 175), 0, f"selection {2 if right else 0}"
        yield ("down", home, y, 1, 75), 0
        yield ("up", home, y, 1, 175), 0, "selection 1"


def origin_plans():
    return {"origin-" + name: list(origins(toggle, right)) for name, toggle, right in [
        ("off", True, True), ("on", True, False), ("near", False, False), ("far", False, True)
    ]}


def verify(name, frames, steps):
    checked, selected, level = 0, 1, 50
    offset = 100 if name.startswith("scroll-origin-") else 0
    origin = None
    for i, (frame, (action, shift, *callbacks)) in enumerate(zip(frames, steps, strict=True)):
        if frame["action"] != list(action) or frame["callbacks"] != callbacks:
            raise ValueError((name, i, action, callbacks, frame))
        if i:
            dt = frame["elapsedMs"]
            if not math.isfinite(dt) or not action[4]-1 <= dt <= action[4]+150:
                raise ValueError((name, i, "stalled input", dt))
            if action[0] == "down":
                elapsed, requested = dt, action[4]
                origin = action[1:3] if action[3] == 1 else None
            elif action[0] == "move" and origin:
                if math.dist(origin, action[1:3]) <= 8:
                    elapsed += dt
                    requested += action[4]
                else:
                    if (elapsed >= 150) != (requested >= 150):
                        raise ValueError((name, i, "missed first movement window", elapsed))
                    origin = None
        for event in callbacks:
            if event.startswith("switch change "):
                checked = int(event.endswith("true"))
            elif event.startswith("selection "):
                selected = int(event.split()[-1])
            elif event.startswith("slider "):
                level = int(event.split()[-1])
        nodes = frame["accessibility"]
        for label, role, top in (("Alerts", "AXCheckBox", 100), ("Range", "AXRadioGroup", 170),
                                 ("Level", "AXSlider", 230)):
            node = nodes[label]
            if node["role"] != role or not abs(node["top"] + shift - top - offset) <= 0.5:
                raise ValueError((name, i, label, "incorrect scroll or role", node))
        choices = [[label, True, j == selected] for j, label in enumerate(("Near", "Mid", "Far"))]
        if (nodes["Alerts"]["value"] != checked or nodes["Level"]["value"] != level
                or nodes["Range"]["choices"] != choices):
            raise ValueError((name, i, "unexpected binding", nodes))
    print(name, len(frames), "frames,", sum(len(f["callbacks"]) for f in frames), "callbacks")
