#!/usr/bin/env python3
"""Check batch removal against SwiftUI, including a window with no remaining buttons."""
from button_frames import STOPS, frames, read, ring, run

# Starting focus, missing indices, focus after mutation, Shift-Tab, Tab after restoration.
CASES = {
    "pair": (4, [4, 5], 6, 3, 7),
    "wrap": (8, [0, 8, 9], 1, 7, 2),
    "host": (4, [4, 5], 2, 1, 3),
    "empty": (6, list(range(10)), None, None, 0),
}


def expected(navigation):
    def step(index, missing, space=False):
        target = STOPS[index] if navigation and index is not None else None
        focus = [target] if target else []
        return dict(removed=missing, focus=focus, ring=focus, action=target if space else None)

    steps = {"open": step(0, [])}
    for name, (start, missing, target, back, following) in CASES.items():
        steps[name+"-start"] = step(start, [])
        steps[name] = step(target, missing)
        steps[name+"-space"] = step(target, missing, True)
        steps[name+"-back"] = step(back, missing)
        steps[name+"-tab"] = step(target, missing)
        steps[name+"-restore"] = step(target, [])
        steps[name+"-restore-space"] = step(target, [], True)
        steps[name+"-next"] = step(following, [])
        steps[name+"-next-space"] = step(following, [], True)
    return steps


def visible(frame, scale, theme):
    # Sample the central label of every original slot. A removed control
    # exposes a uniform patch of the same teal as the gap between columns.
    background = frame[60*scale, 180*scale].astype(int)
    indices = []
    for i in range(len(STOPS)):
        x, y = 90+180*(i % 2), 46+62*(i // 2)
        text = frame[(y-4)*scale:(y+4)*scale, (x-13)*scale:(x+13)*scale]
        if abs(text-background).max() < 5:
            continue
        assert (text.min() < 35 if theme == "light" else text.max() > 220), (i, theme)
        indices.append(i)
    return indices


def record(path, theme, navigation, linux=False, previous=False):
    data = read(path)
    scale = data["scale"]
    if linux:
        assert path.name == f"{data['backend']}-{scale}"
    else:
        assert data["keyboardNavigation"] == navigation and data["dark"] == (theme == "dark")
        assert scale == 2 and not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    want = expected(navigation)
    assert [p["name"] for p in data["phases"]] == list(want)
    images = frames(path, list(want))
    steps, count = {}, 0
    for phase in data["phases"]:
        name = phase["name"]
        frame = images[name]
        assert frame.shape[1] == 360*scale and frame.shape[0] in (340*scale, 341*scale)
        shown = visible(frame, scale, theme)
        missing = [i for i in range(len(STOPS)) if i not in shown]
        if linux:
            assert phase["labels"] == [("Route", "Soundings")[i % 2] for i in shown], (path, phase)
            assert all(0 <= i < len(shown) for i in phase["focused"])
            focus = [shown[i] for i in phase["focused"]]
        else:
            assert -1 <= phase["focus"] < len(STOPS)
            focus = [] if phase["focus"] == -1 else [phase["focus"]]
        delta = phase["actions"] - count
        count = phase["actions"]
        assert delta == 0 or delta in [1 << i for i in shown], (path, phase)
        steps[name] = dict(removed=missing, focus=[STOPS[i] for i in focus],
                           ring=[STOPS[i] for i in ring(frame, scale)],
                           action=STOPS[delta.bit_length()-1] if delta else None)
    failed = [n for n in want if steps[n] != want[n]]
    assert previous or not failed, (path, [(n, steps[n], want[n]) for n in failed])
    return steps, failed, images


def linux_run(root, theme):
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            steps, _, _ = record(path, theme, True, linux=True)
            results[path.name] = len(steps)
    return dict(appearance=theme, checks=results, phases=steps, matched=sum(results.values()))


def mac_run(root, theme, navigation):
    native, actual, old = [root/theme/app for app in ("swiftui", "gpui", "previous")]
    os = read(native)["os"]
    assert read(actual)["os"] == os
    a, _, swift = record(native, theme, navigation)
    b, _, gpui = record(actual, theme, navigation)
    assert a == b
    result = dict(os=os, keyboard_navigation=navigation, matched=len(a), phases=a)
    if (old/"focus.json").exists():
        assert read(old)["os"] == os
        _, failed, _ = record(old, theme, navigation, previous=True)
        result.update(previous_matches=len(a)-len(failed), previous_mismatches=failed)
    return result, (swift, gpui)


ROWS = (
    ("on", "pair", 3, "Regular row removed · Large Route takes focus"),
    ("on", "wrap", 0, "Wrap past missing stops · Mini Soundings"),
    ("on", "host", 1, "App chooses Small Route"),
    ("on", "empty-restore", 0, "After an empty grid · no ring on return"),
    ("on", "empty-next", 0, "First Tab · Mini Route takes focus"),
)


if __name__ == "__main__":
    run(__doc__, mac_run, linux_run, ROWS)
