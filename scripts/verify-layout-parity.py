#!/usr/bin/env python3
"""Grade layout changes and the actual descendants of a regular glass panel."""
import argparse
import json
from pathlib import Path
import runpy

from PIL import Image

HERE = Path(__file__).resolve().parent
PROOF = HERE.parent / "evidence/verification/layout"
stacks = runpy.run_path(str(HERE / "verify-stacks.py"))
THEMES = ("light", "dark")
LINUX = ("x11-1", "x11-2", "wayland-1", "wayland-2")
PANELS = ("fields", "switches")
FIELD_STATES = [
    ("initial", -1, "", ""), ("focus-first", 0, "", ""), ("type-first", 0, "a", ""),
    ("tab", 1, "a", ""), ("type-second", 1, "a", "b"), ("backtab", 0, "a", "b"),
]
SWITCH_STATES = [
    ("initial", -1, "1", "0"), ("press-0", -1, "0", "0"), ("press-1", -1, "0", "1"),
]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_panel(record, mode, host, scale=1, pictures=None):
    fields = mode == "fields"
    names = ["Enter name", "Enter city"] if fields else ["Show previews", "Play sounds"]
    field_role, switch_role = {
        "mac": ("AXTextField", "AXCheckBox"), "linux": ("entry", "toggle button"),
        "windows": ("ControlType.Edit", "ControlType.Button"),
    }[host]
    role = field_role if fields else switch_role
    assert record["fields"] is fields
    if fields:
        expected = FIELD_STATES
    elif host == "windows":
        # TogglePattern moves focus to the invoked element on Windows.
        expected = [SWITCH_STATES[0], ("press-0", 0, "0", "0"), ("press-1", 1, "0", "1")]
    elif host == "linux":
        expected = SWITCH_STATES + [("tab", 0, "0", "1"), ("space", 0, "1", "1"), ("backtab", 1, "1", "1")]
    else:
        # With Keyboard Navigation off an ordinary Tab skips both switches.
        expected = SWITCH_STATES + [(step, -1, "0", "1") for step in ("tab", "space", "backtab")]
    baseline = None
    for row, (step, focus, first, second) in zip(record["states"], expected, strict=True):
        assert row["step"] == step
        controls = row["controls"]
        assert [c["name"] for c in controls] == names, (host, step, controls)
        assert all(c["enabled"] and c["role"] == role for c in controls)
        assert [c["value"] for c in controls] == [first, second], (host, step, controls)
        assert [c["focused"] for c in controls] == [focus == 0, focus == 1], (host, step, controls)
        if host == "mac":
            assert row["appFocus"] == focus
        # Compare centers and pitch across chrome offsets and the GPUI field's
        # one-point inset AX rectangle. Reported frames cannot drift on input.
        boxes = [tuple(v/scale for v in c["bounds"]) for c in controls]
        if baseline is None:
            baseline = boxes
        assert boxes == baseline, (host, step, boxes, baseline)
        assert boxes[1][1] - boxes[0][1] == 57
        for x, _, width, height in boxes:
            assert x + width/2 == (320 if fields else 377)
            assert (width, height) in ([(166, 22), (168, 24)] if fields else [(54, 24)])
        if pictures:
            # Focus color changes at the upper edge, clear of the glyphs, switch and caret.
            with Image.open(pictures/(step+".png")) as capture:
                assert capture.size == (520*scale, 352*scale)
                image = capture.convert("RGB")
                for i in (0, 1):
                    red, _, blue = image.getpixel(((328 if fields else 377)*scale, (134+57*i)*scale))
                    assert (blue-red > 120) == (focus == i), (pictures, step, i)


def mac(root):
    for mode in PANELS:
        native = read(root/("native-"+mode+".json"))
        gpui = read(root/("gpui-"+mode+".json"))
        for report in (native, gpui):
            assert report["os"] == native["os"] and report["keyboardUIMode"] == 0
            assert report["scale"] == 2 and report["appearance"] == "NSAppearanceNameAqua"
            assert not any(report[key] for key in ("reduceMotion", "increaseContrast", "reduceTransparency"))
            check_panel(report, mode, "mac")
        for left, right in zip(native["states"], gpui["states"], strict=True):
            assert left["appFocus"] == right["appFocus"]
            for a, b in zip(left["controls"], right["controls"], strict=True):
                assert all(a[k] == b[k] for k in ("role", "name", "enabled", "focused", "value"))
    print("macOS · 12 paired panel states passed with AX and keyboard input")


def linux(root):
    for run in LINUX:
        backend, scale = run.split("-")
        for panel in PANELS:
            folder = root/run/panel
            report = read(folder/"panel.json")
            assert report["backend"] == backend and report["scale"] == int(scale)
            assert report["appearance"] == "light"
            check_panel(report, panel, "linux", int(scale), folder)
    print("Linux · 48 AT-SPI states and 96 painted focus probes passed")


def windows(root):
    for mode in PANELS:
        panel = root/mode
        report = read(panel/"panel.json")
        assert report["dpi"] == 96 and report["build"]
        check_panel(report, mode, "windows", pictures=panel)
        native = read(PROOF/("native-"+mode+".json"))
        for row, ref in zip(report["states"], native["states"]):
            assert row["step"] == ref["step"]
            for a, b in zip(row["controls"], ref["controls"], strict=True):
                assert all(a[k] == b[k] for k in ("name", "enabled", "value"))
                if mode == "fields":
                    assert a["focused"] == b["focused"]
                for axis in (0, 1):
                    def center(c):
                        return c["bounds"][axis] + c["bounds"][axis+2]/2
                    assert abs(center(a)-center(b)) <= .5
    print("Windows · 9 UI Automation states and 18 painted focus probes passed")


def web(path):
    # The live replay grades pixels with verify-stacks.py --web. Its archive
    # retains the scores, wide dividers and interaction traces.
    report = read(path)
    reference = read(PROOF/"metal/results.json")
    assert report["scale"] == 2 and set(report["engines"]) == {"chromium", "webkit", "firefox"}
    traces = {}
    for key, mode, count in (("typing", "fields", len(FIELD_STATES)), ("switches", "switches", len(SWITCH_STATES))):
        panel = read(PROOF/("native-"+mode+".json"))
        assert report["reference"] == panel["os"]
        traces[key] = [dict(step=s["step"], focus=s["appFocus"], values=[c["value"] for c in s["controls"]])
                       for s in panel["states"][:count]]
    for engine, results in report["engines"].items():
        for theme in THEMES:
            row, native = results[theme], reference[theme]["swiftui"]
            assert row["hits"] == native["hits"]
            assert row["spacers_pt"] == {k: s["spacers_pt"] for k, s in native["states"].items()}
            score = row["score"]
            assert score["restored"] and 0 <= score["max_edge_error_pt"] <= 0.5
            assert 0 <= score["max_divider_error_pt"] <= 0.5 and 0 <= score["max_contrast_error"] <= 4
            for name, rule in native["states"]["wide"]["dividers"].items():
                actual = row["dividers"][name]
                assert actual["thickness_pt"] == rule["thickness_pt"]
                assert abs(actual["center_pt"] - rule["center_pt"]) <= score["max_divider_error_pt"]
                assert round(abs(actual["contrast"] - rule["contrast"]), 2) <= score["max_contrast_error"]
            assert row["tab"] in ("Tab", "Alt+Tab")
            assert [o["name"] for o in row["outlines"]] == ["Coral", "Blue", "Mint"]
            assert all(o["contrast"] >= 3 for o in row["outlines"])
            assert row["motion"] == [dict(reducedMotion=mode, state=state, matched=3, focus="Mint")
                                     for mode in ("no-preference", "reduce") for state in ("compact", "restored")]
            for key, trace in traces.items():
                assert row[key] == trace, (engine, theme, key)
    print("Web · 6 browser and appearance combinations passed with 72 reflow samples")


def displacement(sample, tile, start, end):
    a, b = [sample["states"][s]["tiles"][tile]["bounds"] for s in (start, end)]
    return [y-x for x, y in zip(a, b, strict=True)]


def layouts():
    metal = PROOF/"metal"
    for theme in THEMES:
        mac_run = stacks["mac"](metal, theme)
        assert mac_run == read(metal/"results.json")[theme]
        native = mac_run["swiftui"]
        linux_root = PROOF/"linux"/theme
        linux_runs = stacks["linux"](linux_root, theme, reference=metal)
        assert linux_runs == read(linux_root/"results.json")
        windows = stacks["REFERENCE"]/"windows"/theme
        win_run = stacks["windows"](windows, theme)
        assert win_run == read(windows/"results.json")
        assert stacks["compare"](native, win_run, 1) == win_run["score"]
        # These containers have no implicit spring. Compare each direction of
        # the explicit reflow exactly, even where 1x rendering snapped a
        # stationary edge by half a point.
        for run in [mac_run["gpui"], win_run, *linux_runs.values()]:
            assert run["hits"] == native["hits"] and run["restoration_max_rgb"] == 0
            for start, end in (("wide", "compact"), ("compact", "restored")):
                for tile in native["states"][start]["tiles"]:
                    assert displacement(run, tile, start, end) == displacement(native, tile, start, end), (theme, start, tile)
    print("Desktop · 36 GPUI frames regraded against 6 SwiftUI frames in light and dark")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac", type=Path, help="fresh AX observations")
    parser.add_argument("--linux", type=Path, help="fresh light AT-SPI and focus captures")
    parser.add_argument("--windows", type=Path, help="fresh UI Automation and focus captures")
    args = parser.parse_args()
    if not (args.mac or args.linux or args.windows):
        layouts()
        mac(PROOF)
        linux(PROOF/"linux/light")
        windows(PROOF/"windows")
        web(PROOF.parent/"web-layout/results.json")
    if args.windows:
        windows(args.windows)
    if args.mac:
        mac(args.mac)
    if args.linux:
        linux(args.linux)
