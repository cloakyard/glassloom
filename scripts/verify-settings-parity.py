#!/usr/bin/env python3
"""Check shared preferences and independent Library window state against SwiftUI."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
STUDY = EVIDENCE / "interaction/library-settings"
RETURN = STUDY.with_name("library-settings-return")
FAST = RETURN / "fast-close"
ARM = EVIDENCE / "windows/arm64/desktop"
PROOF = EVIDENCE / "verification/settings"
THEMES = ("light", "dark")
ENGINES = {"chromium", "webkit", "firefox"}
LINUX = {"x11-1", "x11-2", "wayland-1", "wayland-2"}
HOME = "Home · Previews on · Medium · 50%"


def read(path):
    return json.loads(path.read_text())


def regrade(supplemental):
    def run(script, *args):
        subprocess.run([sys.executable, HERE / f"verify-{script}.py", *args, "--check-recorded"], check=True)

    # check-preview replays the original navigation and preference captures.
    if not supplemental:
        run("library")
        run("library-settings")
        run("library-settings-access")
        run("library-settings", STUDY / "windows/light", "--windows")
        run("windows-library", "navigation", STUDY.with_name("library") / "windows/light")
        for theme in THEMES:
            run("library", STUDY.with_name("library") / f"linux/{theme}", "--linux", theme)
            run("library-settings", STUDY / f"linux/{theme}", "--linux", theme)
    run("library-settings-return")
    run("library-settings-return", RETURN / "windows/light", "--windows")
    for theme in THEMES:
        run("library-settings-return", RETURN / f"linux/{theme}", "--linux", theme)
    run("windows-library", "navigation", ARM / "navigation")
    run("library-settings", ARM / "library", "--windows")
    run("library-settings-access", ARM / "settings-access")


def mac_focus(pair, states):
    native, app = pair["swiftui"], pair["gpui"]
    for key in ("os", "keyboardUIMode", "increaseContrast", "reduceMotion", "reduceTransparency", "profileRouting"):
        assert native[key] == app[key], key
    assert native["os"] == "Version 27.3.1 (Build 26C91)"
    if len(states) == 13:
        assert app["profileRouting"] == dict(afterSwitch="AXTextField", afterPicker="AXTextField",
                                             afterEscape="AXTextField", typed="atlasx", restored="atlas")
    for name, ref, row in zip(states, native["frames"], app["frames"], strict=True):
        assert ref["state"] == row["state"] == name
        for field in ("windows", "focusedRole", "places", "summaries"):
            assert row[field] == ref[field], (name, field)
        assert row["focusedRole"] == ("AXWindow" if name in {
            "returned", "typed", "closed", "second-return", "second-typed", "first-return", "first-typed"
        } else "AXTextField")


def compare_returns(native, actual, entry, window):
    assert list(actual) == list(native)
    for name, row in actual.items():
        ref = native[name]
        assert (row["window"], row["visible"]) == (ref["window"], ref["visible"]), name
        assert row["focused_role"] == (entry if ref["focused_role"] == "AXTextField" else window), name


def check_tab_order(focus):
    assert [focus[f"tab-{key}"] for key in ("start", 1, 2, 3, 4)] == [
        ["Edit", "Profile"], ["Button", "Show previews"], ["RadioButton", "Large"],
        ["Slider", "Glass strength"], ["Edit", "Profile"]]


def desktop():
    fast = runpy.run_path(str(HERE / "verify-library-settings-fast-close.py"))["grade"]
    slider = runpy.run_path(str(HERE / "verify-library-settings.py"))
    apple = EVIDENCE / "interaction/apple-27/settings"
    tracking = read(apple / "tracking.json")
    visible = read(EVIDENCE / "macos/inspection/library/visible.json")
    returns = read(RETURN / "results.json")
    rapid = read(FAST / "macos/results.json")
    errors = []
    for theme in THEMES:
        native = returns[theme]["swiftui"]["states"]
        mac_focus(visible["settings"][theme], slider["STATES"])
        mac_focus(visible["settings-return"][theme], native)
        for app in ("swiftui", "gpui"):
            sample = tracking[theme][app]
            assert sample["profile_routing"] == visible["settings"][theme][app]["profileRouting"]
            with Image.open(apple / f"{theme}-{app}-tracking.png") as png:
                assert sample["held_lens_rgb"] == slider["held_lens"](png, 2)
            grade = fast(FAST / "macos" / theme / app, app, 2, theme)
            assert grade == rapid[theme][app]
            assert grade["summaryOffsetPt"] == 70 and grade["changedGlyphOverlap"] >= .95
        pair = tracking[theme]
        assert pair["gpui"]["body_rgb"] == pair["swiftui"]["body_rgb"]
        slider["compare_lenses"](pair["swiftui"]["held_lens_rgb"], pair["gpui"]["held_lens_rgb"])
        steps = read(RETURN / f"linux/{theme}/results.json")
        checks = read(FAST / theme / "results.json")
        assert steps.keys() == checks.keys() == LINUX
        captures = [(STUDY / theme / "gpui", 2)]
        for run in LINUX:
            backend, scale = run.split("-")
            assert fast(FAST / theme / run, backend, int(scale), theme) == checks[run]
            compare_returns(native, steps[run]["states"], "entry", "frame")
            captures.append((STUDY / "linux" / theme / run, int(scale)))
        if theme == "light":
            captures.extend([(STUDY / "windows/light", 1), (ARM / "library", 1)])
            compare_returns(native, read(RETURN / "windows/light/results.json")["states"], "Edit", "Window")
        with Image.open(STUDY / theme / "swiftui/tracking.png") as png:
            reference = slider["held_lens"](png, 2)
        for folder, scale in captures:
            with Image.open(folder / "tracking.png") as png:
                observed = slider["held_lens"](png, scale)
            slider["compare_lenses"](reference, observed)
            errors.append(max(abs(a-b) for a, b in zip(reference, observed, strict=True)))
    assert fast(ARM / "settings-fast-close", "windows", 1, "light") == read(ARM / "settings-fast-close/results.json")
    for folder in (ARM / "settings-access", STUDY.with_name("library-settings-access") / "windows/light"):
        result = read(folder / "results.json")
        assert result["shared_states"] == 21 and result["windows_states"] == 22
        check_tab_order(result["windows_focus"])
    speech = read(STUDY.with_name("library-speech") / "delivery/summary.json")["runs"]
    for route in ("native/wayland", "x11/x11"):
        for scale in (1, 2):
            run = speech[f"{route}-{scale}"]
            for step, name, role in (("settings", "Profile", "entry"), ("closed", "Place Library", "frame"),
                                     ("refind", "Find places", "entry")):
                assert run[step]["focus"] == dict(name=name, role=role)
                assert name in " ".join(run[step]["phrases"])
    print(f"{len(errors)} desktop held samples, largest channel error {max(errors)}/255")
    print("110 rapid-close candidate frames, 42 Mac AX pairs, 44 Windows UIA states, 12 Linux speech checks")


def settings(run):
    assert run["open"] == ["profile"] * 4 and run["close"] == ["opener"] * 4
    assert run["forward"] == ["previews", "Medium", "strength", "Done", "profile"]
    assert run["reverse"] == ["Done", "strength", "Medium", "previews", "profile"]
    assert run["conditional"] == ["strength", "profile"]
    assert run["delegated"] == dict(nested=True, modified=True, translated=True, composing=True)
    assert run["restored"] == "Atlas" and run["edited"] == HOME.replace("Home", "Shore")


def web_returns(native, rows):
    assert list(native) == list(rows)
    query = ["p", "la", "la", "la", "la", "lak", "p", "p"]
    target = ["Find places", "Find places", "profile", "listbox", "listbox", "Find places", "a", "a"]
    for idx, (name, row) in enumerate(rows.items()):
        ref = native[name]
        assert row == dict(open=name == "settings", query=query[idx], selected="Pine" if idx in (0, 6, 7) else "Lake",
                           visible=ref["visible"], target=target[idx], window=ref["window"],
                           summary=HOME if idx < 3 else HOME.replace("Home", "atlas")), (name, row)


def browser(runs, windows, opaque):
    before = read(PROOF / "before.json")
    speech = read(EVIDENCE / "web/access.json")["browsers"]
    native = read(RETURN / "results.json")
    assert runs.keys() == windows.keys() == opaque.keys() == ENGINES
    for engine in ENGINES:
        for theme in THEMES:
            settings(runs[engine][theme])
            old = before[engine][theme]
            assert old["open"] == ["profile", "opener"] * 2 and old["close"] == ["opener", "profile"] * 2
            assert old["restored"] == "未確定" and old["edited"].startswith("Atlas ·")
            row = windows[engine][theme]
            assert row["renderer"].startswith(("WebGL 2", "WebGPU"))
            web_returns(native[theme]["swiftui"]["states"], row["states"])
        for key, name in (("settings", "Profile"), ("previews", "Show previews"), ("close", "Pine")):
            step = speech[engine]["steps"][key]
            assert step["target"] == name and name in " ".join(step["utterances"])
        app = opaque[engine]
        assert app["surface"] == "opaque"
        assert app["sharedSettings"] == dict(strength=dict(isolated="50", remote="100", committed="0"),
                                             profile=dict(cancelled="Studio", saved="東京"))
        for theme in THEMES:
            swift = read(STUDY / theme / "swiftui/observations.json")["states"]
            for ref, (name, edit) in zip(swift, app["settings"].items(), strict=True):
                assert ref["state"] == name and edit["value"] in ref["labels"], name
                assert edit["open"] == (ref["title"] != "Place Library")
        assert app["navigation"]["pine"] == app["navigation"]["restored"] == dict(
            title="Pine", count="1 place", Previous=False, Next=False)
    print("48 Web window states, 36 blocked Return repeats, 72 Tab steps, 6 composition recoveries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplemental", action="store_true", help="Skip original checks in check-preview")
    parser.add_argument("--web", type=Path, default=PROOF / "web.json")
    parser.add_argument("--windows", type=Path, default=PROOF / "windows.json", help="Web dual-tab replay")
    parser.add_argument("--opaque", type=Path, default=PROOF / "opaque.json")
    args = parser.parse_args()
    regrade(args.supplemental)
    desktop()
    browser(read(args.web), read(args.windows), read(args.opaque))
