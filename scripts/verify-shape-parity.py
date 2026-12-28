#!/usr/bin/env python3
"""Regrade the decorative shape, color and bitmap fixtures and the interactive Web hosts."""
import argparse
import json
from pathlib import Path
import re
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REF = ROOT / "evidence/interaction"
PROOF = ROOT / "evidence/verification/shapes"
THEMES = ("light", "dark")
LABELS = ("Rectangle", "Rounded rectangle", "Uneven corners", "Circle", "Ellipse", "Capsule")
SHAPES = ("rectangle", "rounded", "circle", "capsule")
ART = {"gradients": "Six gradient fills and three color swatches", "images": "Coastal image crops and tints"}


def load(name):
    return runpy.run_path(str(HERE / f"verify-{name}.py"))


def read(file):
    return json.loads(file.read_bytes())


def check_decorations(text):
    # Catch an accidental second focus stop, semantic peer or event handler on
    # a painted child. This source invariant supplements host input captures.
    code = re.sub(r"//[^\n]*", "", text)
    assert not re.search(r"\b(?:FocusHandle|focus_handle|track_focus|tab_stop|role|Role|"
                         r"\w*accessibility\w*|WindowsAccessNode|(?:mac|windows)_access|on_\w+)\b", code)


def decorations():
    library = ROOT / "crates/glassloom"
    for name, start, end, token in (
        ("shape", "impl GlassShape {", "impl GlassSurface {", "outline.paint("),
        ("bitmap", "impl RenderOnce for GlassImage {", "pub struct GlassImageData", "w.paint_image("),
        ("gradient", "impl RenderOnce for GlassColor {", "fn finite(", ".bg(self.resolve(window))"),
    ):
        code = (library / "src" / (name + ".rs")).read_text().split(start, 1)[1].split(end, 1)[0]
        assert token in code
        check_decorations(code)
    native = ROOT / "reference/interaction"
    assert "Image(decorative: bitmap" in (native / "BitmapReference.swift").read_text()
    for study in ("shapes", *ART):
        source = (library / "examples" / (study + ".rs")).read_text()
        assert source.count("cx.focus_handle()") == 1 and "cx.focus_handle().tab_stop(false)" in source
        assert ".track_focus(&self.root).on_key_down(" in source and '"c"' in source


def summary(states, images, gradients):
    return {
        "fill": min(states[s][n]["overlap"] for s in ("wide", "tall") for n in SHAPES),
        "stroke": min(states["border"][n]["overlap"] for n in SHAPES),
        "glass": min(states[s][n]["overlap"] for s in ("wide", "tall") for n in ("glass_capsule", "glass_circle")),
        "bitmap_edge_pt": images["max_edge_error_pt"],
        "bitmap_mae": images["worst_tile_mae"],
        "swatch_mae": gradients["swatches"],
    }


def check_window(record, native, study):
    tree = record["tree"]
    w, h = (520, 352) if study == "shapes" else (560, 360)
    assert record["windowPt"] == [w, h + (0 if native else 33)]
    assert record["focusOnWindow"] and tree["role"] == "AXWindow" and tree["focused"]
    assert tree["actions"] == ["AXRaise"]
    # Check every child. A borderless SwiftUI window has a hosting view.
    # The GPUI title bar exposes three buttons, a title and an empty group.
    chrome = {
        "AXCloseButton": ["AXPress"],
        "AXMinimizeButton": ["AXPress"],
        "AXFullScreenButton": ["AXPress", "AXShowMenu", "AXZoomWindow"],
    }

    def visit(node):
        assert not node["focused"]
        if node["role"] == "AXButton":
            assert not native and node["subrole"] in chrome
            assert sorted(node["actions"]) == chrome.pop(node["subrole"])
        else:
            assert node["role"] in ("AXGroup", "AXStaticText") and not node["actions"]
        for child in node["children"]:
            visit(child)

    for node in tree["children"]:
        visit(node)
    if native:
        host, = tree["children"]
        assert host["subrole"] == "AXHostingView" and not host["children"]
    else:
        assert not chrome


def mac_access(folder):
    for study in ("shapes", *ART):
        reference = read(folder / f"{study}-swiftui.json")
        trial = read(folder / f"{study}-gpui.json")
        assert trial["os"] == reference["os"] and trial["os"].startswith("Version 27.")
        check_window(reference, True, study)
        check_window(trial, False, study)
    print("macOS · three paired AX trees, window focus, no interactive artwork")


def check_atspi(trace, backend, study, theme, scale):
    assert trace["os"] and trace["architecture"]
    assert trace["backend"] == backend and trace["example"] == study
    assert trace["appearance"] == theme and trace["scale"] == scale
    assert [row["step"] for row in trace["states"]] == ["initial", "tab", "changed"]
    for row in trace["states"]:
        app = row["tree"]
        assert app["role"] == "application" and app["name"] == study
        assert not app["focused"] and not app["focusable"] and not app["actions"]
        assert len(app["children"]) == 1
        window = app["children"][0]
        assert window["role"] == "frame" and window["name"] == "Glass " + study
        assert window["active"] and window["focusable"] and window["focused"]
        assert not window["actions"] and not window["children"]


def linux_frames(path, backend, study, theme, scale, suite):
    check_atspi(read(path / "tree.json"), backend, study, theme, scale)
    assert "llvmpipe" in (path / "vulkan.txt").read_text()
    archive = REF / study / "linux" / theme
    run = f"{backend}-{scale}"
    before, after = suite["STATES"][:2]
    initial, tab, changed = [suite["read"](path / (step + ".png"), scale)
                             for step in ("initial", "tab", "changed")]
    assert np.array_equal(initial, tab), (path, "Tab altered artwork")
    assert not np.array_equal(initial, changed), (path, "C did not change the artwork")
    rims = {}
    for state, image in ((before, initial), (after, changed)):
        old = suite["read"](archive / run / (state + ".png"), scale)
        if study == "images" and theme == "dark":
            # Only the first logical point of the full-strength template
            # changed. Grade its edge and whole tile against SwiftUI.
            x, y, w, h = suite["TILES"]["template"]
            native = suite["read"](REF / study / theme / "swiftui" / (state + ".png"), 2)
            for width in (1, w):
                box = x, y, width, h
                error = suite["crop"](abs(image - native), box).mean()
                assert error <= suite["crop"](abs(old - native), box).mean(), (path, state, error)
                assert error <= (33 if width == 1 else (3 if scale == 1 else 2)), (path, state, error)
            delta = np.any(old != image, axis=2)
            delta[2*y:2*(y+h), 2*x:2*(x+1)] = False
            assert not delta.any(), (path, state, "changed outside template edge")
            continue
        if study != "shapes":
            assert np.array_equal(image, old), (path, state)
            continue
        # Glass highlights changed since the archived run. Keep the painted
        # fills and implicit capsule exact, grade the two glass tiles anew.
        assert np.array_equal(image[:448], old[:448]), (path, state, "fills")
        assert np.array_equal(image[448:, :360], old[448:, :360]), (path, state, "default")
        native = suite["read"](REF / study / theme / "swiftui" / (state + ".png"), 2)
        scores = suite["compare"](suite["tiles"](native, theme, state),
                                  suite["tiles"](image, theme, state), scale, state)
        baseline = read(archive / "results.json")[run]["states"][state]
        for name in ("glass_capsule", "glass_circle"):
            current, previous = scores[name], baseline[name]
            rims[state, name] = (previous["rim_mae"], current["rim_mae"])
            assert current["rim_mae"] <= previous["rim_mae"], (path, state, name, current)
            assert current["interior_mae"] <= previous["interior_mae"] + .15, (path, state, name, current)
        if state == "wide":
            suite["check_regular_rim"](scores["glass_capsule"], theme, scale)
    return rims


def linux_access(folder):
    suites = {name: load(name) for name in ("shapes", *ART)}
    for theme in THEMES:
        for scale in (1, 2):
            for backend in ("x11", "wayland"):
                for study, suite in suites.items():
                    path = folder / theme / f"{backend}-{scale}" / study
                    rims = linux_frames(path, backend, study, theme, scale, suite)
                    if rims:
                        print(backend, theme, scale, "rim errors (archived, current)", rims)
    print("Linux · 72 AT-SPI trees and matching frames, 24 Tab and C sequences")


def desktop():
    windows = load("windows-drawing")
    scores = {}
    for name in ("shapes", *ART):
        suite = load(name)
        folder = REF / name
        for theme in THEMES:
            if name == "images":
                mac = suite["grade"](folder, theme, False, folder)
                rows = suite["grade"](folder / "linux" / theme, theme, True, folder)
            else:
                mac = suite["mac"](folder, theme)
                rows = suite["linux"](folder / "linux" / theme, theme)
            assert mac == read(folder / "results.json")[theme]
            assert rows == read(folder / "linux" / theme / "results.json")
            archive = folder / "windows" / theme
            win = windows["verify"](name, archive, theme)
            assert win == read(archive / "results.json")
            if name == "shapes":
                print("Windows", theme, "outside sample", win["open_differences"])
            for target, result in {"mac": mac, **rows, "windows": win}.items():
                scores.setdefault((target, theme), {})[name] = result
    for (target, theme), row in scores.items():
        assert len(row["shapes"]["hits"]) == 21 and row["gradients"]["score"]["restored"]
        print(target, theme, summary(row["shapes"]["states"], row["images"], row["gradients"]["score"]))
    motion, folder = load("shape-motion"), REF / "shapes/motion"
    assert motion["compare"](folder / "mac") == read(folder / "mac/results.json")
    for theme in THEMES:
        linux = folder / "linux" / theme
        assert motion["linux"](linux, theme, folder / "mac") == read(linux / "results.json")
    # This host uses the adaptive fill behind editable channel controls and
    # records the focus owner and channel names through AT-SPI during edits.
    palette = REF / "palette/linux"
    assert load("palette")["verify"](palette, "linux") == read(palette / "results.json")


def check_trace(trace, engine, suite):
    assert trace["system"] and trace["version"] and trace["tab"] in ("Tab", "Alt+Tab")
    shape, board = trace["geometry"], trace["artwork"]
    assert shape["mode"] == board["mode"] and shape["mode"].startswith(("WebGPU", "WebGL 2"))
    assert shape["hits"] == suite["HITS"]
    assert shape["tree"].splitlines() == [f'- button "{name}"' for name in LABELS]
    assert shape["taps"] == [name + " pressed" for name in LABELS]
    assert shape["keyboard"] == [[name, ("Space", "Enter")[i % 2], name + " pressed"]
                                 for i, name in enumerate(LABELS)]
    assert shape["backward"] == "Ellipse"
    assert board["focus"] == ["stops", "alignment"] and board["reset"]
    assert board["trees"] == {study: f'- img "{name}"' for study, name in ART.items()}
    if engine == "chromium":
        assert shape["ax"] == [["button", name, True] for name in LABELS]
        assert board["ax"] == {study: [["image", name, False]] for study, name in ART.items()}
    for state in suite["STATES"]:
        tall = state == "tall"
        for i, (key, bounds) in enumerate(zip(suite["SHAPES"], shape["groups"][state], strict=True)):
            w, h = (64, 88) if tall else (128, 64)
            if key == "circle":
                w = h = min(w, h)
            x, y = 100 + 160*(i % 3), 64 + 100*(i // 3)
            assert bounds == [key, x - w/2, y - h/2, w, h, "rtl" if tall else "ltr"], (state, key, bounds)


def ring(rest, focused, bounds):
    """A high-contrast outline on all four sides of exactly one filled tile."""
    key, x, y, w, h, _ = bounds
    mask = (np.abs(focused - rest).max(axis=2) > 125)[:448]
    yy, xx = np.where(mask)
    assert len(xx), key
    edges = [xx.min(), yy.min(), xx.max()+1, yy.max()+1]
    expected = [x-5, y-5, x+w+5, y+h+5]
    assert np.max(abs(np.array(edges)/2 - expected)) <= .5, (key, edges)
    mid_y, mid_x = 2*y+h, 2*x+w
    for line, start, end in ((mask[mid_y], 2*x, 2*(x+w)), (mask[:, mid_x], 2*y, 2*(y+h))):
        assert line[start-10:start].sum() >= 5 and line[end:end+10].sum() >= 5
        assert not line[start:end].any(), key


def web(folder):
    suite, drawing = load("shapes"), load("web-drawing")
    for browser in ("chromium", "firefox", "webkit"):
        for theme in THEMES:
            path = folder / browser / theme
            trace = read(path / "trace.json")
            check_trace(trace, browser, suite)
            frames, reference = path / "shapes", REF / "shapes" / theme / "swiftui"
            states, _ = suite["silhouettes"](reference, frames, 2, theme, False, trace["geometry"]["hits"])
            rest = suite["read"](frames / "wide.png", 2)
            for bounds in trace["geometry"]["groups"]["wide"]:
                if bounds[0] in SHAPES:
                    ring(rest, suite["read"](frames / f"focus-{bounds[0]}.png", 2), bounds)
            images, gradients = [drawing["grade"](study, path, theme) for study in ("images", "gradients")]
            print(browser, theme, summary(states, images, gradients))


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so all comparisons execute")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-dir", type=Path, default=PROOF / "web")
    parser.add_argument("--mac-ax-dir", type=Path, default=PROOF / "mac")
    parser.add_argument("--linux-dir", type=Path, default=PROOF / "linux")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--supplemental", action="store_true", help="skip archived desktop suites graded by check-preview")
    mode.add_argument("--web-only", action="store_true")
    mode.add_argument("--mac-ax-only", action="store_true")
    mode.add_argument("--linux-only", action="store_true")
    args = parser.parse_args()
    if args.web_only:
        web(args.web_dir)
    elif args.mac_ax_only:
        mac_access(args.mac_ax_dir)
    elif args.linux_only:
        linux_access(args.linux_dir)
    else:
        decorations()
        mac_access(args.mac_ax_dir)
        linux_access(args.linux_dir)
        if not args.supplemental:
            desktop()
        web(args.web_dir)
