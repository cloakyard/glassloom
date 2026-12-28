"""Regrade stepper input, external accessibility, arrow state and repeat timing."""
import argparse
import json
from pathlib import Path
from statistics import median

import numpy as np
from fixture import read_rgb

STATES = {
    "rest": (10, 0), "pressed": (12, 1), "released": (12, 1), "down": (10, 2),
    "minimum": (0, 2), "blocked-low": (0, 2), "blocked-high": (20, 2),
    "disabled": (10, 2), "blocked-disabled": (10, 2), "repeat-end": (20, 7),
    "outside": (8, 8), "cancelled": (8, 8), "restored": (10, 8), "accessible": (10, 12),
}
LINUX = {
    "rest": 10, "pressed": 12, "released": 12, "down": 10, "repeat-end": 20,
    "blocked-high": 20, "outside": 18, "snap": 12, "Up": 14, "Down": 12,
    "End": 20, "Home": 0, "blocked-low": 0, "restored": 10,
}


def timing(data, expected=STATES):
    assert data["states"] == {k: dict(value=v, actions=n) for k, (v, n) in expected.items()}
    samples = data["repeat"]
    assert [r["value"] for r in samples] == [12, 14, 16, 18, 20]
    times = [r["ms"] for r in samples]
    gaps = [b-a for a, b in zip(times, times[1:])]
    assert 0 <= times[0] < 120 and 400 <= gaps[0] <= 650, times
    assert all(55 <= gap <= 165 for gap in gaps[1:]), times
    assert 75 <= median(gaps[1:]) <= 135, gaps
    return dict(pressMs=times[0], firstRepeatMs=times[1], medianIntervalMs=median(gaps[1:]),
                finalMs=times[-1])


def interruption(folder, data):
    marks = data["interruption"]
    assert 0 < marks["disabledMs"] < marks["observedMs"] < data["repeat"][1]["ms"], marks
    assert marks["releasedMs"] - marks["observedMs"] >= 750, marks
    # SwiftUI 27.3.1 can finish a repeat despite AXEnabled already being
    # false. Record every such edit. Glassloom must stop on disable.
    held = data["states"]["disabled-held"]
    extra = held["actions"] - 13
    assert 0 <= extra <= 4 and (folder.name == "swiftui" or extra == 0), (folder, held)
    repeated = (12 + extra*2, 13 + extra)
    expected = {
        "disable-pressed": (12, 13), "disabled-early": (12, 13),
        "disabled-held": repeated, "disabled-released": repeated, "enabled-again": repeated,
        "fresh-down": (repeated[0]-2, repeated[1]+1),
    }
    snapshots = {}
    for phase, (value, _) in expected.items():
        if phase == "disabled-released":
            continue
        ax = json.loads((folder/(phase+".json")).read_text())
        assert ax == dict(value=value, enabled=not phase.startswith("disabled-"),
                          focused=False, focusedElementIsStepper=False, focusRole="AXWindow"), (folder, phase, ax)
        snapshots[phase] = ax
    return expected, dict(**marks, editsWhileDisabled=extra, accessibility=snapshots)


def mac_run(folder, theme):
    data = json.loads((folder/"input.json").read_text())
    assert data["scale"] == 2 and not any(data[k] for k in
        ["increaseContrast", "reduceTransparency", "reduceMotion"]), folder
    ax = json.loads((folder/"accessibility.json").read_text())
    arrows = [
        dict(subrole="AXIncrementArrow", frame=[0, 0, 20, 12], value=12),
        dict(subrole="AXDecrementArrow", frame=[0, 12, 20, 12], value=10),
    ]
    assert ax == dict(role="AXIncrementor", label="Quantity", min=0, max=20,
                      values=[10, 12, 10], buttons=arrows), ax
    report = dict(os=data["os"], accessibility=ax, states=data["states"])
    expected = STATES
    if "interruption" in data:
        extra, report["interruption"] = interruption(folder, data)
        expected = STATES | extra
    report["timing"] = timing(data, expected)
    frames = {}
    for phase in data["states"]:
        image = read_rgb(folder, phase)
        # The GPUI content is centered in a window one point taller than SwiftUI.
        h = 680 if folder.name == "swiftui" else 682
        assert image.shape == (h, 720, 3), folder
        face = image[h//2-24:h//2+24, 340:380]
        assert np.max(abs(image[h//2, 320]-[80, 141, 161])) <= 2, folder
        frames[phase] = face
    idle = frames["rest"]
    sign = 1 if theme == "dark" else -1
    for name, face in frames.items():
        delta = (face-idle)*sign
        top, bottom = (half.mean() for half in np.split(delta, 2))
        if name in ("pressed", "disable-pressed"):
            assert top > 6 and abs(bottom) < 2, (folder, name, top, bottom)
        elif name in ("minimum", "blocked-low"):
            assert abs(top) < 1 and bottom < -8, name
        elif name in ("blocked-high", "repeat-end") or (name == "enabled-again" and expected[name][0] == 20):
            assert top < -8 and abs(bottom) < 1, name
        elif name in ("disabled", "blocked-disabled", "disabled-early", "disabled-held", "disabled-released"):
            assert max(top, bottom) < -8, name
        else:
            assert np.abs(delta).mean() < 1, (folder, name)
    return report, frames


def mac(root, require_interruption=False):
    results = {}
    for theme in ["light", "dark"]:
        native, a = mac_run(root/theme/"swiftui", theme)
        rust, b = mac_run(root/theme/"gpui", theme)
        assert native["os"] == rust["os"]
        assert a.keys() == b.keys() and (not require_interruption or "interruption" in native)
        errors = {k: round(float(np.abs(a[k]-b[k]).mean()), 3) for k in a}
        pair = dict(swiftui=native, gpui=rust, faceMAE=errors)
        if "interruption" in native:
            pair["differentStates"] = [k for k in a if native["states"][k] != rust["states"][k]]
            if native["states"]["enabled-again"]["value"] == 20:
                # Only SwiftUI is at its upper limit. Preserve the unmatched
                # difference and grade both faces against equal availability.
                pair["differentAvailabilityMAE"] = errors.pop("enabled-again")
                for key, left, right in [("enabled-native-limit", "enabled-again", "blocked-high"),
                                         ("enabled-rust-idle", "rest", "enabled-again")]:
                    errors[key] = round(float(np.abs(a[left]-b[right]).mean()), 3)
        assert max(errors.values()) < 3, errors
        results[theme] = pair
    return results


def linux(root, theme, *, archived=False):
    results = {}
    for backend in ["x11", "wayland"]:
        for s in [1, 2]:
            folder = root/f"{backend}-{s}"
            data = json.loads((folder/"input.json").read_text())
            expected = LINUX
            if not archived or "accessible" in data["states"]:
                expected = {**LINUX, "crossed-early": 12, "crossed-limit": 0,
                            "accessible": 6, "keyboard": 10, "escape": 12}
            assert data == dict(backend=backend, scale=s, name="Quantity", role="spin button",
                                focused=True, limits=[0, 20, 2], states=expected), folder
            gpu = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                       if line.strip().startswith("deviceName"))
            frames = []
            for phase in ("rest", "restored"):
                image = read_rgb(folder, phase)
                assert image.shape == (200*s, 360*s, 3), folder
                face = image[88*s:112*s, 170*s:190*s]
                for half in np.split(face, 2):
                    diff = (half-image[0, 0]) * (1 if theme == "dark" else -1)
                    assert (diff.mean(axis=2) > 58).sum() >= 10*s*s, (folder, phase)
                frames.append(image[84*s:116*s, 166*s:194*s])
            assert (np.abs(frames[1]-frames[0]).max(axis=2) > 20).sum() >= 120*s*s, folder
            if "accessible" in expected:
                # Both arrows remain enabled. Ignore the focus ring, value
                # label and the Wayland pointer over the right half.
                idle = frames[1][4*s:28*s, 4*s:14*s]
                for phase in ("accessible", "keyboard", "escape"):
                    face = read_rgb(folder, phase)[88*s:112*s, 170*s:180*s]
                    assert np.abs(face-idle).mean() <= 1, (folder, phase, "stuck press")
                for phase in ("crossed-early", "crossed-limit"):
                    lower = read_rgb(folder, phase)[100*s:112*s, 170*s:180*s]
                    assert np.abs(lower-idle[12*s:]).mean() > 3, (folder, phase, "no feedback")
            results[folder.name] = dict(**data, appearance=theme, adapter=gpu)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=["light", "dark"])
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = linux(args.root, args.linux, archived=args.check_recorded) if args.linux else mac(
        args.root, require_interruption=not args.check_recorded)
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, path
    else:
        path.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    if not args.linux:
        for theme, pair in report.items():
            if "differentStates" in pair:
                print(theme, "edits while disabled",
                      "SwiftUI", pair["swiftui"]["interruption"]["editsWhileDisabled"],
                      "Glassloom", pair["gpui"]["interruption"]["editsWhileDisabled"],
                      "differing states", pair["differentStates"])
    print("Stepper replay passed", args.linux or "macOS", args.root)
