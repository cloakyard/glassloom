"""Compare actual desktop slider windows and accessibility traces to SwiftUI 27."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

from fixture import read_rgb

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
INTERACTION = EVIDENCE / "interaction"
ROOT = EVIDENCE / "verification/slider-desktop"
THEMES = ("light", "dark")
STAGES = ("rest", "focus", "right", "disabled", "blocked", "blocked-ax",
          "restored", "refocus", "retry", "increment")


def grader(name):
    return runpy.run_path(str(HERE / f"verify-{name}.py"))


def read(path):
    return json.loads(path.read_text())


def recorded(folder, report):
    assert report == read(folder / "results.json"), folder
    return report


def focus_run(folder, theme, engine):
    info = read(folder / "input.json")
    assert "Version 27." in info["os"] and info["scale"] == 2 and info["dark"] == (theme == "dark")
    assert not any(info[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    # With system Keyboard Navigation off the native fixture accepts AX focus
    # requests but leaves the window focused. Never count these as key edits.
    gpui = engine == "gpui"
    values = [6000, 6000] + [6500] * 6 + [7000, 7500] if gpui else [6000] * 9 + [6500]
    frames = {}
    for name, value, state in zip(STAGES, values, info["states"], strict=True):
        assert state == dict(stage=name, value=value, key=True, changes=(value - 6000) // 500), state
        ax = read(folder / f"{name}.json")
        assert ax["role"] == "AXSlider" and ax["label"] == "Distance"
        assert ax["enabled"] == (name not in ("disabled", "blocked", "blocked-ax")), ax
        focused = gpui and name in ("focus", "right", "refocus", "retry", "increment")
        assert ax["focusIsSlider"] == focused and bool(ax["focused"]) == focused, ax
        assert ax["focusRole"] == ("AXSlider" if focused else "AXWindow"), ax
        assert ax["actionStatus"] == (0 if name in ("focus", "refocus", "blocked-ax", "increment") else None)
        assert ax["min"] == 0 and ax["max"] == (10000 if gpui else 1)
        assert round(10000 * ax["value"] / ax["max"]) == value
        frame = frames[name] = read_rgb(folder, name)[-380:-300]
        assert frame.shape == (80, 720, 3)
        white = np.flatnonzero(frame[40].min(axis=1) > 215)
        assert len(white) and abs((white[0] + white[-1] + 1) / 4 - (54 + 252 * value / 10000)) <= .5, name
    for stage in ("blocked", "blocked-ax"):
        assert np.array_equal(frames["disabled"], frames[stage]), (folder, stage)
    if gpui:
        for a, b in (("rest", "focus"), ("restored", "refocus")):
            assert np.count_nonzero(np.abs(frames[a] - frames[b]).max(axis=2) > 15) > 3500
    return frames, info


def patches(frame, center):
    return {"fill": frame[36:44, 150:250], "track": frame[36:44, 510:610],
            "thumb": frame[34:46, center-12:center+12]}


def check_focus(root, theme, *, baseline):
    native, apple = focus_run(root / theme / "swiftui", theme, "swiftui")
    current, report = focus_run(root / theme / "gpui", theme, "gpui")
    assert apple["os"] == report["os"]
    # The enabled Right key changed only the GPUI value. Sample the flat
    # sections on either side of both thumbs and align their white interiors.
    reference = patches(native["disabled"], 410)

    def errors(frame):
        return {k: round(float(np.abs(a - reference[k]).mean()), 3)
                for k, a in patches(frame, 435).items()}

    result = dict(os=apple["os"], states_per_engine=len(STAGES), disabled_mae=errors(current["disabled"]))
    assert max(result["disabled_mae"].values()) <= 2, result
    if baseline:
        before = root / "before" / theme
        assert report == read(before / "input.json")
        for stage in ("rest", "focus", "right", "restored"):
            assert np.array_equal(current[stage], read_rgb(before, stage)[-380:-300])
        old = result["previous_disabled_mae"] = errors(read_rgb(before, "disabled")[-380:-300])
        assert all(old[k] > v for k, v in result["disabled_mae"].items())
    return result


def position(caps, value, center):
    # All portable fixtures place the same 280 pt control at x = 40.
    return abs(float(np.interp(value, [0, 25, 50, 75, 100], caps)) - (center - 40))


def windows_caps(folder, caps, widths):
    errors, shapes = [], []
    for dpi in (96, 120, 144, 192):
        scale = dpi / 96
        for name, value in (("high", 80), ("low", 20), ("restored", 50)):
            px = read_rgb(folder, f"{dpi}-{name}")
            start = round(56 * scale)
            row = px[round(72 * scale), start:round(305 * scale)]
            xs = np.flatnonzero(abs(row - px[5, 5]).max(axis=-1) > 16) + start
            center = (xs[0] + xs[-1] + 1) * .5 / scale
            width = (xs[-1] + 1 - xs[0]) / scale
            errors.append(position(caps, value, center))
            shapes.append(abs(width - widths["held" if name == "high" else "released"]["width"]))
    return errors, shapes


def deviations(errors, shapes, limit):
    assert max(errors) <= limit and max(shapes) <= 2, (errors, shapes)
    return dict(centers=len(errors), max_error_pt=round(float(max(errors)), 3),
                widths=len(shapes), max_width_error_pt=round(float(max(shapes)), 3))


def portable(geometry, widths):
    ranges = grader("ranges")
    old = ranges["ROOT"]
    current = EVIDENCE / "windows/arm64/desktop"
    linux, windows = {}, {}
    for theme in THEMES:
        caps = next(row["caps"] for row in geometry[theme]["swiftui"]
                    if row["width"] == 280 and row["mode"] == "stepped")
        folder = INTERACTION / "slider/linux/0.3" / theme
        data = recorded(folder, grader("slider-linux")["verify"](folder, theme))
        errors, shapes = [], []
        for run in data["runs"].values():
            errors.extend(position(caps, step["value"], step["center_x_pt"]) for step in run["steps"].values())
            motion = run["motion"]
            shapes.extend(abs(drag["width_pt"][-1] - widths["held"]["width"]) for drag in motion["drags"].values())
            shapes.append(abs(motion["released_width_pt"] - widths["released"]["width"]))
        linux[theme] = deviations(errors, shapes, 5)
        folder = INTERACTION / "slider/windows" / theme
        recorded(folder, grader("windows-components")["verify"]("slider", folder, theme))
        folder = old / "windows" / theme
        data = recorded(folder, ranges["verify"](folder, dark=theme == "dark", archived=True))
        windows[theme] = dict(uia=data["observations"], **deviations(*windows_caps(folder, caps, widths), 3.5))
        if theme == "light":
            data = ranges["verify"](current / "ranges")
            windows["arm64"] = dict(uia=data["observations"],
                                    touch=ranges["verify_touch"](current / "touch"),
                                    pen=ranges["verify_pen"](current / "pen"),
                                    **deviations(*windows_caps(current / "ranges", caps, widths), 3.5))
    linux["linked_at_spi"] = 0
    for scale in ranges["SCALES"]:
        folder = old / "x11" / str(scale)
        data = recorded(folder, ranges["verify"](folder, x11_scale=scale, archived=True))
        linux["linked_at_spi"] += data["observations"]
    return dict(linux=linux, windows=windows)


def verify():
    focus = {theme: check_focus(ROOT, theme, baseline=True) for theme in THEMES}
    ax = read(ROOT / "ax.json")
    assert ax == dict(role="AXSlider", focused=True, minimum=0, maximum=100, name="Glass strength",
                      values=dict(initial=50, AXDecrement=50, AXIncrement=55, set_73=75, set_110=100,
                                  **{"set_-5": 0}))
    pointer = ROOT / "pointer"
    grader("slider")["verify"](pointer, True)
    widths = read(pointer / "results.json")["swiftui"]["slider"]
    mac = INTERACTION / "apple-27"
    geom = grader("slider-geometry")
    pairs = geom["compare"](mac / "slider-geometry")
    metrics = dict(geom["differences"](pairs))
    assert dict(summary=metrics, captures=pairs) == read(mac / "slider-geometry/geometry.json")
    assert all(item["max_pt"] <= .5 for item in metrics.values())
    stepped = mac / "slider-stepped"
    motion = recorded(stepped, grader("stepped-swiftui")["verify"](stepped))
    return dict(macOS=dict(focus=focus, geometry=metrics, motion=motion["summary"],
                           pointer=read(pointer / "slider.json")), **portable(pairs, widths))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--focus", type=Path, help="Check a fresh Keyboard Navigation off pair")
    mode.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.focus:
        print({theme: check_focus(args.focus, theme, baseline=False) for theme in THEMES})
    else:
        result = verify()
        if args.check_recorded:
            recorded(ROOT, result)
        else:
            (ROOT / "results.json").write_text(json.dumps(result, indent=2) + "\n")
        print("Verified desktop slider focus, drag, range, accessibility, positions and held/released widths")
