#!/usr/bin/env python3
"""Check focus, visible rings and the recipient of each action independently."""
from button_frames import STOPS, frames, read, ring, run

PHASES = """open initial-space initial-tab request-route hold-soundings click-soundings
space-down space-up tab tab-space back-tab hold-route outside cancel cancel-space
background background-space return""".split()
LINUX = [p.replace("request-route", "route").replace("space-down", "space")
         for p in PHASES if p != "space-up"]


def expected(phase, navigation):
    # Indices in row-major order. Click and Space deliberately name different
    # recipients. A release, Return or cancelled drag must never fire again.
    focus = {"open": 0, "initial-space": 0, "initial-tab": 1, "tab": 5, "tab-space": 5}.get(phase, 4)
    action = {"initial-space": 0, "space-down": 4, "space": 4, "tab-space": 5,
              "cancel-space": 4, "background-space": 4}.get(phase)
    if not navigation:
        focus, action = None, None
    if phase == "click-soundings":
        action = 5
    return focus, action


def check(path, theme, navigation, linux=False, previous=False):
    data = read(path)
    scale = data["scale"]
    names = LINUX if linux else PHASES
    assert [p["name"] for p in data["phases"]] == names
    if linux:
        assert path.name == f"{data['backend']}-{scale}"
    else:
        assert data["keyboardNavigation"] == navigation and data["dark"] == (theme == "dark")
        assert scale == 2 and not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    images = frames(path, names)
    steps, failed = {}, []
    count = 0
    for phase in data["phases"]:
        name = phase["name"]
        frame = images[name]
        assert frame.shape[1] == 360*scale and frame.shape[0] in (340*scale, 341*scale)
        text = frame[165*scale:175*scale, 80*scale:100*scale]
        assert (text.min() < 15 if theme == "light" else text.max() > 235), (path, name)
        rings = ring(frame, scale)
        delta = phase["actions"]-count
        count = phase["actions"]
        assert delta == 0 or delta in [1 << i for i in range(10)], (path, phase)
        action = delta.bit_length()-1 if delta else None
        target, fired = expected(name, navigation)
        want = [] if target is None else [target]
        focus = phase["focused"] if linux else ([] if phase["focus"] == -1 else [phase["focus"]])
        steps[name] = dict(focus=[STOPS[i] for i in focus], ring=[STOPS[i] for i in rings],
                           action=None if action is None else STOPS[action])
        if focus != want or rings != want or action != fired:
            failed.append(name)
    assert previous or not failed, (path, [(n, steps[n]) for n in failed])
    return steps, failed, images


def linux_run(root, theme):
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            steps, _, _ = check(path, theme, True, linux=True)
            if results:
                assert steps == first
            else:
                first = steps
            results[path.name] = len(steps)
    return dict(appearance=theme, checks=results, phases=first, matched=sum(results.values()))


def mac_run(root, theme, navigation):
    native, actual, old = [root/theme/app for app in ("swiftui", "gpui", "previous")]
    os = read(native)["os"]
    assert read(actual)["os"] == os
    a, _, swift = check(native, theme, navigation)
    b, _, gpui = check(actual, theme, navigation)
    assert a == b
    result = dict(os=os, keyboard_navigation=navigation, matched=len(a), phases=a)
    if (old/"focus.json").exists():
        assert read(old)["os"] == os
        _, failed, _ = check(old, theme, navigation, previous=True)
        result.update(previous_matches=len(a)-len(failed), previous_mismatches=failed)
        assert failed
    return result, (swift, gpui)


ROWS = (
    ("on", "hold-soundings", 2, "Hold Soundings · Route keeps focus"),
    ("on", "space-up", 2, "After the click, Space activates Route"),
    ("on", "tab-space", 2, "Tab, then Space activates Soundings"),
    ("on", "back-tab", 2, "Shift-Tab returns to Route"),
    ("off", "space-up", 2, "Navigation off · Space does nothing"),
)


if __name__ == "__main__":
    run(__doc__, mac_run, linux_run, ROWS)
