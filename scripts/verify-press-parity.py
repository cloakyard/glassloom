#!/usr/bin/env python3
"""Check Button and the switch presentation of Toggle against paired SwiftUI recordings."""
import argparse
from itertools import product
from pathlib import Path
import runpy
from shutil import copytree
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from studio_capture import ROOT, load

HERE = ROOT / "scripts"
INTERACTION = ROOT / "evidence/interaction"
APPLE = INTERACTION / "apple-27"
PROOF = ROOT / "evidence/verification/press-parity"
THEMES = ("light", "dark")
LINUX = tuple(product(("x11", "wayland"), (1, 2)))
STAGES = ("rest", "held", "mid", "dragged", "released")


def script(name):
    return runpy.run_path(str(HERE / f"verify-{name}.py"))


def buttons():
    base = INTERACTION / "button"
    with TemporaryDirectory() as tmp:
        # This original comparator also builds contact sheets.
        copy = Path(tmp)
        for theme in THEMES:
            copytree(base / theme, copy / theme)
        assert script("button")["verify"](copy) == load(base / "results.json")
    focus = script("button-focus")
    variants = script("button-variants")
    root = base / "variants"
    for folder, navigation in ((root, False), (root / "navigation", True)):
        assert variants["grade"](folder, require_navigation=navigation) == load(folder / "results.json")
    for theme in THEMES:
        for nav in ("on", "off"):
            checks, _ = focus["mac_run"](base / "focus" / nav, theme, nav == "on")
            assert checks == load(base / "focus/results.json")[theme][nav]
        linux = base / "focus/linux" / theme
        assert focus["linux_run"](linux, theme) == load(linux / "results.json")
        linux = base / "variants/linux" / theme
        assert variants["grade"](linux, theme) == load(linux / "results.json")
    for backend in ("x11", "wayland"):
        assert load(base / "linux-atspi.json")[backend] == {
            "role": "button", "name": "Soundings", "action": "click",
            "before": "Actions 0", "after": "Actions 1"}
    # The Windows command is a GlassButton in the library toolbar.
    drag = script("library-toolbar-drag")
    capsule = INTERACTION / "library-toolbar-capsule"
    win = capsule / "windows/light"
    result = {"windows": drag["grade"](win, windows=True),
              "swiftui": drag["grade"](capsule / "mac/light/swiftui")}
    assert result == load(win / "results.json")
    for key, row in result["windows"]["states"].items():
        native = result["swiftui"]["states"][key]
        assert row["selected"] == native["selected"] and row["window_translation_pt"] == [0, 0]
    script("toolbar-parity")["desktop"]()
    toolbar = script("toolbar-focus")
    path = toolbar["ROOT"] / "windows"
    assert toolbar["verify"]("windows", path) == load(path / "results.json")
    script("button-ownership")["browser"]()
    print("Glass buttons, focus, interruption, command routing and pointer ownership passed")


def toggles():
    base = INTERACTION / "switch"
    switch = script("switch")
    drag = script("switch-drag")
    extras = script("checkbox")
    for theme in THEMES:
        assert switch["compare"](base, theme, False) == load(base / "results.json")[theme]
        current = load(APPLE / "ordered-input/controls/switch.json")[theme]
        assert current["phases"] == 36 and current["changes"] == 7
        assert len(current["motion"]) == 4
        for trial in current["motion"].values():
            assert trial["center_mae_pt"] < 1 and trial["span_mae_pt"] < .5
        linux = base / "travel/linux" / theme
        assert switch["linux"](linux, theme) == load(linux / "results.json")
        report = load(linux / "drag-results.json")["windows"]
        for backend, scale in LINUX:
            key = f"{backend}-{scale}"
            assert drag["grade"](linux / key, backend, scale) == report[key]
        for name in ("checkbox", "toggle-button"):
            folder = INTERACTION / name
            button = name == "toggle-button"
            for mac in (folder, folder / "navigation"):
                assert extras["mac"](mac / theme, theme, button) == load(mac / "results.json")[theme]
            linux = folder / "linux" / theme
            for backend, scale in LINUX:
                key = f"{backend}-{scale}"
                assert extras["linux"](linux / key, theme, backend, scale, button) == load(linux / "results.json")[key]
    # Use the original form observer to check keyboard, pointer and
    # assistive edits in addition to the independent optical measurements.
    form = script("form-parity")
    form["desktop"](form["reference"](form["PROOF"] / "swiftui.json"))
    windows = INTERACTION / "forms/windows/light"
    assert script("windows-switch-gesture")["measure"](windows) == load(windows / "drag-width.json")
    print("Switch movement, cancellation, enabled and disabled values, focus and assistive edits passed")


def guests():
    # Read existing guest captures without controlling either VM.
    desktop = ROOT / "evidence/windows/arm64/desktop"
    library = script("windows-library")
    native = library["NAV"]["ARCHIVE"] / "light/swiftui"
    win = desktop / "navigation"
    result = library["navigation"](win, native, load(win / "readback.json"), load(native / "readback.json"))
    assert result == load(win / "results.json")
    switch = runpy.run_path(str(ROOT / "ports/windows/touch_checks.py"))
    path = desktop / "contacts/switch"
    records = load(path / "toggle.json")
    assert list(records) == list(switch["SWITCH"])
    for stage, state in records.items():
        with Image.open(path / f"{stage}.png") as im:
            switch["check_switch"](stage, im, state)
    calls = [s for s in (path / "app.log").read_text().splitlines() if s.startswith("switch change ")]
    assert calls == ["switch change true", "switch change false"]*3 + ["switch change true"]
    ubuntu = INTERACTION / "ubuntu-arm"
    assert script("ubuntu-atspi")["verify"](ubuntu / "atspi.json")["switchCallbacks"] == 4
    for client in ("wayland", "xwayland"):
        assert load(ubuntu / f"{client}.json")["switch_changes"] == [True, False, True, False]
    print("Windows 11 ARM switch and navigation, Ubuntu ARM AT-SPI and switch callbacks passed")


def keyboard(run, key):
    button = key == "button"
    on = key == "switch-on"
    for step in ("start", "commit", "disabled"):
        actual = run[step]
        edits = [] if button else [on]
        checked = on
        if step != "start":
            edits.append("action" if button else not on)
            checked = not on
        name = '- button "Soundings"' if button else '- switch "Depth alerts"'
        if not button and checked:
            name += " [checked]"
        if step == "disabled":
            name += " [disabled]"
        else:
            assert actual["focus"]
        assert actual["tree"] == name and actual["edits"] == edits, (key, step, actual)


section = script("interaction")["cross_section"]
contacts = runpy.run_path(str(HERE / "sample-touch.py"))["contacts"]


def pixels(path, scale, key, stage, solid):
    with Image.open(path) as image:
        assert image.size == (320*scale, 78*scale)
        rgb = np.asarray(image.convert("RGB"), dtype=float)
        if key == "button":
            # The broad band in the original native reader can hit
            # browser glyphs. Start outside the last letter on both sides.
            rim = section(image, scale, (160, 39), 8, (47, 82))
            label = rgb[31*scale:47*scale, 120*scale:200*scale, 1]
            assert np.percentile(label, 5) < 70, (path, "missing dark label")
            return rim["centerX"]-160, rim["width"], rgb[12*scale:66*scale, 89*scale:231*scale]
    row = rgb[39*scale-1:39*scale+2].mean(axis=0)
    core = np.flatnonzero(row.min(axis=1) > 230)
    if solid:
        assert 35 <= len(core)/scale <= 39 and np.all(np.diff(core) == 1), path
        left, right = core[0], core[-1]+1
    else:
        assert not len(core), path
        # Held and fully dragged edges are separately visible. During the
        # actual crossing a rail edge can win, so compare that crop and
        # the instrumented geometry instead of inventing a rim position.
        patch = rgb[16*scale:62*scale, 114*scale:206*scale]
        if stage == "mid":
            return None, None, patch
        gradient = np.linalg.norm(np.diff(row, axis=0), axis=1)
        start = -11 if key == "switch-on" else 11
        x = 160 + (start if stage == "held" else -start)
        edges = []
        for sign in (-1, 1):
            a, b = sorted((x+sign*d)*scale for d in (22, 36))
            i = a + gradient[a:b].argmax()
            assert gradient[i] > 5, (path, "missing rim")
            edges.append(i+1)
        left, right = edges
    return (left+right)/(2*scale)-160, (right-left)/scale, rgb[16*scale:62*scale, 114*scale:206*scale]


def compare(run, folder, device, mode, key):
    fixture = PROOF / device / mode / key
    c = load(APPLE / f"{device}-motion.json")[mode]["conditions"]
    scale = c["scale"]
    button = key == "button"
    reduced = mode == "reduced"
    assert reduced == c["reduceMotion"] and c["os"] == "Version 27.3 (Build 24C64)"
    points = load(fixture / "input.json")
    trace = contacts(points)
    assert abs(trace["travelPt"] - (18 if button else 42)) <= .5
    assert all(abs(p["y"]-c["height"]/2-(-80 if button else 195)) < 1 for p in points)
    assert run["backend"] == "WebGL 2" and tuple(run["frames"]) == STAGES
    keyboard(run, key)
    if reduced and not button:
        # The extra reversal uses viewport pixels on a 2× parent. Inspect
        # both the uncommitted rail tint and the binding across a quiet frame.
        on = key == "switch-on"
        assert len(run["scaled"]) == 4
        for sample, travel in zip(run["scaled"], (34, 16, 16, 0)):
            assert abs(sample["travel"]-travel) < .1, (folder, sample)
            assert sample["pressure"] == 0 and not sample["mixing"]
            assert sample["on"] == (not on if travel > 22 else on)
            assert sample["checked"] == on and sample["edits"] == [on]
    errors = []
    for stage, state in run["frames"].items():
        count = 0 if stage == "rest" else sum(p["seconds"]*1000 <= state["ms"]+.001 for p in points)
        assert state["contacts"] == count
        held = 0 < count < len(points)
        solid = reduced or not held
        assert state["pressure"] == int(held and (button or not reduced))
        assert abs(state["width"] - ((122 if solid else 138) if button else (37 if solid else 58))) < .1
        if button:
            assert not state["edits"]
        else:
            on = key == "switch-on"
            assert (count == len(points)) == (stage == "released")
            assert state["edits"] == ([on] if stage == "released" else [])
            assert state["checked"] == (on if stage == "released" else not on)
        args = (scale, key, stage, solid)
        x, width, ref = pixels(fixture / f"{stage}.png", *args)
        y, span, trial = pixels(folder / f"{stage}.png", *args)
        rgb = float(np.abs(trial-ref).mean())
        if x is None:
            assert stage == "mid" and not solid and not button
            assert 0 < state["center"] * (-1 if on else 1) < 10
            assert rgb <= 10, (folder, stage, rgb)
            errors.append(("raised transit", 0, 0, rgb))
            continue
        assert abs(state["center"] - y) <= .6
        delta, gap = abs(x-y), abs(width-span)
        if button:
            assert delta <= .5 and gap <= 3, (folder, stage, delta, gap)
            label = "button"
        elif stage == "mid":
            # SwiftUI's opaque cap lags under Reduce Motion. Glassloom
            # follows the finger directly. Track this as an open discrepancy.
            target = points[count-1]["x"] - points[0]["x"] + (-11 if on else 11)
            assert gap <= 1 and abs(state["center"]-target) < .1
            label = "reduced transit"
        else:
            assert delta <= (4 if stage == "dragged" else 1.5) and gap <= 1.5, (folder, stage)
            assert rgb <= 10, (folder, stage, rgb)
            label = "switch stops"
        errors.append((label, delta, gap, rgb))
    return errors


def web(folder):
    errors, versions = [], set()
    for engine in ("chromium", "firefox", "webkit"):
        record = load(folder / f"{engine}.json")
        versions.add(record["version"])
        expected = product(("iPhone", "iPad"), ("standard", "reduced"), ("button", "switch-on", "switch-off"))
        assert set(record["runs"]) == {"/".join(k) for k in expected}
        for key, run in record["runs"].items():
            errors.extend(compare(run, folder / engine / key, *key.split("/")))
    assert len(versions) == 1 and len(errors) == 180
    print(next(iter(versions)), "180 frames. Maximum center, width and RGB mean errors")
    for label in ("button", "switch stops", "raised transit", "reduced transit"):
        rows = [v for name, *v in errors if name == label]
        print(label, len(rows), np.max(rows, axis=0).round(2).tolist() if label != "raised transit"
              else f"RGB only {max(v[2] for v in rows):.2f}")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF / "web")
    parser.add_argument("--web-only", action="store_true")
    args = parser.parse_args()
    web(args.web)
    if not args.web_only:
        buttons()
        toggles()
        guests()
