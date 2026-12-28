#!/usr/bin/env python3
"""Regrade row commands against SwiftUI, surviving focus and isolated modal choices."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
ROOT = EVIDENCE / "interaction/library-actions"
PROOF = EVIDENCE / "verification/row-actions"
ACTIONS = runpy.run_path(str(HERE / "verify-library-actions.py"))
UIA = runpy.run_path(str(HERE / "verify-library-accessibility.py"))
WIN = UIA["WINDOWS"]
APPEARANCES = ("light", "dark")
BROWSERS = {"chromium", "firefox", "webkit"}


def read(path):
    return json.loads(path.read_text())


def reference(theme):
    # Read the SwiftUI panel and row from the original Vision text. The Mac
    # ignored Shift-F10, so compare that route to the same right-click commands.
    path = ROOT / theme / "swiftui"
    records = read(path / "readback.json")
    result = {name: WIN["action_outcome"](WIN["read_lines"](path, records, name))
              for name in ACTIONS["STATES"]}
    for shortcut, equivalent in (("keyboard-menu", "menu"), ("keyboard-result", "alert")):
        assert result[shortcut]["panel"] == "list"
        result[shortcut] = result[equivalent]
    return result


def windows(folder, nav, access, native):
    swift = ROOT / "light/swiftui"
    report = WIN["actions"](folder, swift, read(folder / "readback.json"), read(swift / "readback.json"))
    assert report == read(folder / "results.json")
    assert UIA["grade"](access, nav, folder) == read(access / "results.json")
    states = {s["state"]: s["automation"] for s in read(folder / "observations.json")["states"]}
    # UI Automation and AX use different role names. Read the actual bounds,
    # then apply the original Apple center and size gates to these same labels.
    buttons = {key: {c["name"]: c["rect"] for c in states[key]["controls"] if c["role"] == "Button"}
               for key in ("alert", "confirmation")}
    for key, labels in buttons.items():
        assert labels.keys() == native["controls_pt"][key].keys()
    return ACTIONS["compare"]({"controls_pt": buttons, "shadow_darkening": report["windows_shadow"]}, native)


def check_sheet_focus(states, reference):
    # The client walks both the window and the focused subtree, so a
    # single sheet can appear twice with identical names and bounds.
    for row in states:
        name = row["state"]
        role, labels = row["focusedRole"], row["focusedNames"]
        sheets = {(tuple(e["names"]), tuple(e["rect"])) for e in row["elements"] if e["role"] == "AXSheet"}
        panel = ACTIONS["panel_for"](name, True)
        if panel in ("alert", "confirmation"):
            expected = ("Remove Larch?" if panel == "confirmation" else
                        "Review Lagoon?" if name == "other-alert" else "Review Larch?")
            assert role == "AXSheet" and labels[0] == expected and len(labels) == 2 and labels[1], name
            (peer, bounds), = sheets
            assert peer == tuple(labels), name
            # Shift-F10 is specific to Glassloom. Its alert uses the same
            # layout as the corresponding pointer action on the same row.
            match = reference["alert" if name == "keyboard-result" else name]
            assert match["focusedRole"] == "AXSheet", name
            native, = {tuple(e["rect"]) for e in match["elements"] if e["role"] == "AXSheet"}
            assert len(bounds) == len(native) == 4 and max(abs(x-y) for x,y in zip(bounds, native)) <= .5, name
        else:
            assert not sheets, name
            if panel == "list":
                expected = ("AXOutline", "Places") if name == "removed" else ("AXRow", "Lake" if name == "navigate" else "Larch")
                assert (role, labels[0]) == expected, name


def command_colors(path, step, menu, index):
    # Use the original right-click command frames. The SwiftUI menu can
    # contain an additional system control above the application commands.
    file = path / f"focus-{step['phase']}.png"
    assert sha256(file.read_bytes()).hexdigest() == step["sha256"], file
    scale = menu["scale"]
    with Image.open(file) as image:
        assert image.size == tuple(value * scale for value in menu["size"])
        pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    for i, label in enumerate(ACTIONS["COMMANDS"]):
        (x, y, w, h), = {tuple(node["rect"]) for node in menu["elements"]
                         if node["role"] == "AXMenuItem" and label in node["names"]}
        assert h == 24 and w > 44
        a, b, c, d = [round(v * scale) for v in (x+8, y+2, x+w-8, y+h-2)]
        patch = pixels[b:d, a:c]
        # Sample the interior to avoid antialiasing at the rounded edge.
        r, g, blue = patch.transpose(2, 0, 1)
        ink = ((blue-r > 88) & (blue-g > 31) & (blue > 132)).mean()
        if i == index:
            assert ink > .65, (file, label, ink)
            color = np.median(patch, axis=(0, 1))
        else:
            assert ink < .35, (file, label, ink)
    return color


def check_menu_focus(path, report, native=False):
    states = {row["state"]: row for row in report["states"]}
    steps = report["menuTraversal"]
    phases = ["open", "first", "second", "back", "cancel"]
    if native and any(row["phase"] == "system-field" for row in steps):
        phases.insert(1, "system-field")
    if not native:
        phases.insert(4, "request-second")
        phases.extend(["stale-press", "stale-reopen"])
    assert [row["phase"] for row in steps] == phases
    for state, row in states.items():
        menus = {(tuple(node["names"]), tuple(node["rect"])) for node in row["elements"]
                 if node["role"] == "AXMenu"}
        if native:
            if state == "menu-cancel":
                assert row["focusedRole"] == "AXOutline" and not menus
        elif state in ("menu", "keyboard-menu"):
            assert (row["focusedRole"], row["focusedNames"]) == ("AXMenu", ["Larch"])
            (name, (x, y, w, h)), = menus
            assert name == ("Larch",) and h == 58
            for i, label in enumerate(ACTIONS["COMMANDS"]):
                matches = {tuple(node["rect"]) for node in row["elements"]
                           if node["role"] == "AXMenuItem" and label in node["names"]}
                assert matches == {(x+5, y+5+24*i, w-10, 24)}, (state, label)
        else:
            assert not menus, state
    colors = {}
    for row in steps:
        phase, items = row["phase"], row["items"]
        owner = (row["focusedRole"], row["focusedNames"])
        if phase in ("stale-press", "stale-reopen"):
            assert row["result"] == -25202  # kAXErrorInvalidUIElement
        if phase in ("cancel", "stale-press"):
            # AppKit can still be dismissing at 160 ms. Check the settled
            # native outline at menu-cancel, and the earlier return on GPUI.
            if not native:
                assert not items and owner == ("AXRow", ["Larch"])
            continue
        assert [it["name"] for it in items] == list(ACTIONS["COMMANDS"])
        assert all(it["enabled"] and it["parent"] == "AXMenu" for it in items)
        if not native:
            assert all(it["parentNames"] == ["Larch"] for it in items)
        index = {"first": 0, "second": 1, "back": 0, "request-second": 1}.get(phase)
        assert [it["selected"] for it in items] == [index == 0, index == 1], phase
        if native:
            assert owner[0] == ("AXTextField" if phase == "system-field" else "AXApplication")
        else:
            assert [it["focused"] for it in items] == [index == 0, index == 1], phase
            expected = ("AXMenu", ["Larch"]) if index is None else ("AXMenuItem", [ACTIONS["COMMANDS"][index]])
            assert owner == expected, phase
        if phase == "request-second":
            assert row["result"] == 0
        if index is not None:
            colors[phase] = command_colors(path, row, states["menu"], index)
    return colors


def check_menu_tree(lines):
    sequence = []
    for line in lines:
        panels, focus, selected, disabled = line.split(" • ")
        if not json.loads(panels):
            continue
        assert focus.startswith(("AXMenu ", "AXMenuItem ")), line
        commands = json.loads(selected)
        assert len(commands) <= 1 and not set(commands).intersection(json.loads(disabled)), line
        # Multiple AX reads can span a transition. Require an agreement
        # between the focus and selection observations for each checkpoint.
        if focus.startswith("AXMenuItem ") and commands != [focus.removeprefix("AXMenuItem ")]:
            continue
        if not sequence or focus != sequence[-1]:
            sequence.append(focus)
    assert sequence == [
        "AXMenu Layers", "AXMenuItem Depth contours", "AXMenuItem Style", "AXMenuItem Ink",
        "AXMenuItem Weight", "AXMenuItem Fine", "AXMenuItem Weight", "AXMenu Weight",
        "AXMenuItem Fine", "AXMenuItem Heavy", "AXMenu Layers", "AXMenuItem Style",
        "AXMenuItem Soundings",
    ], sequence


def mac_dialogs():
    root = PROOF / "mac"
    ACTIONS["report"](root, None, True)
    for theme in APPEARANCES:
        swift, rust = [read(root / theme / app / "observations.json") for app in ("swiftui", "gpui")]
        assert swift["os"] == rust["os"] and swift["keyboardUIMode"] == rust["keyboardUIMode"]
        assert swift["removalInput"] == swift["removalResult"] == "pointer"
        assert rust["removalInput"] == "AXPress" and rust["removalResult"] == "success"
        check_sheet_focus(rust["states"], {row["state"]: row for row in swift["states"]})
        tree = read(root / theme / "events.json")
        assert tree["os"] == swift["os"] and tree["dark"] == (theme == "dark")
        assert tree["events"][-1]["actions"] == 1 and tree["events"][-1]["selection"] == 7
        check_menu_tree((root / theme / "tree-focus.txt").read_text().splitlines())
        native = check_menu_focus(root / theme / "swiftui", swift, native=True)
        commands = check_menu_focus(root / theme / "gpui", rust)
        for phase, color in commands.items():
            delta = np.abs(color - native["second" if phase == "request-second" else phase])
            assert delta.max() <= 2, (theme, phase, delta)
    print("14 Mac command highlights, four focused menus and four rejected stale AXPress actions")
    print("64 fresh Mac frames, 12 focused sheets, named row restoration and two direct AXPress removals")


def desktop():
    ACTIONS["report"](ROOT, None, True)
    desktop_results = read(ROOT / "results.json")
    comparisons = []
    for theme in APPEARANCES:
        linux = ROOT / "linux" / theme
        ACTIONS["report"](linux, theme, True)
        comparisons.extend(run["comparison"] for run in read(linux / "results.json").values())
        mac = desktop_results[theme]
        comparisons.append(mac["gpui"]["comparison"])
        assert mac["swiftui"]["focus_in_confirmation"] == "AXSheet"
        assert mac["swiftui"]["focus_after_cancel"] == "AXOutline"
        # Keep this gap visible. New Mac recordings need a focus review.
        states = read(ROOT / theme / "gpui/observations.json")["states"]
        assert all(r["focusedRole"] == "AXWindow" and r["focusedNames"] == ["Place Library"] for r in states)
    desktop = EVIDENCE / "windows/arm64/desktop"
    native = desktop_results["light"]["swiftui"]
    comparisons.append(windows(ROOT / "windows/light", EVIDENCE / "interaction/library/windows/light",
                               EVIDENCE / "interaction/library-accessibility/windows/light", native))
    comparisons.append(windows(desktop / "actions", desktop / "navigation", desktop / "accessibility", native))
    assert len(comparisons) == 12
    for folder in sorted((ROOT / "settling").glob("*/*")):
        if folder.is_dir():
            ACTIONS["report_settling"](folder, True)
    print("192 desktop states. Largest button center difference",
          max(max(c["max_center_error_pt"]) for c in comparisons), "pt. Original Mac captures used window-level focus.")


def handoff():
    traces = read(EVIDENCE / "macos/inspection/context-interruptions/replays.json")
    assert len(traces["cases"]) == traces["runs"]["after"]["passed"] == 22
    for name, case in traces["cases"].items():
        records = list(case["after"].values())
        assert records[0]["changes"] == 0 and not records[0]["popupOpen"]
        assert any(r["popupOpen"] and r["menuLenses"] for r in records)
        assert not records[-1]["popupOpen"]
        cancelled = any(reason in name for reason in ("transfer", "escape", "deactivate"))
        assert records[-1]["changes"] == int(not cancelled), name
    # The desktop dialogs share GlassSheet's motion. Check its reference
    # measurements separately from the settled library geometry.
    sheet = runpy.run_path(str(HERE / "verify-sheet-motion.py"))
    path = EVIDENCE / "interaction/sheet/motion"
    saved = read(path / "results.json")
    for theme in APPEARANCES:
        for mode in ("standard", "reduced"):
            result, _ = sheet["verify"](path / mode, theme, mode == "reduced", None)
            assert saved[theme][mode] == result
    print("22 point-menu interruptions. 24 paired sheet transitions in standard and reduced motion.")


def check_view(view, expected, name):
    for field in ("panel", "selection", "places"):
        assert view[field] == expected[field], (name, field, view)
    panel = view["panel"]
    if panel == "menu":
        assert view["target"] == view["selection"] and view["focus"] == "menuitem"
    elif panel == "list":
        assert view["target"] is None and view["focus"] == "listbox"
    else:
        review = panel == "alert"
        assert view["target"] == ("Review " if review else "Remove ") + expected["command_target"] + "?"
        assert view["focus"] == ("button" if review else "dialog" if name == "outside" else "h2")
    assert view["receipts"] == (expected["receipts"] or [0, 0]), (name, view)


def check_interruption(data, reduced):
    assert data["opener"] == {"tap": True, "held": True, "mouse": False, "keyboard": False, "delayed": False}
    slide, interrupt = data["slide"], data["interrupt"]
    reveal = slide["reveal"]
    assert reveal["duration"] == (0 if reduced else 400) and reveal["point"]
    assert len(reveal["heights"]) == 2 and min(reveal["heights"]) >= 44
    assert interrupt["entrance"] == ([] if reduced else [400])
    for state, target, panel, focus in (
        (slide["lift"], "Remove Pine?", "confirmation", "h2"),
        (slide["restored"], None, "list", "listbox"),
        (interrupt["late"], "Remove Lagoon?", "confirmation", "h2"),
        (interrupt["held"], "Review Larch?", "alert", "button"),
    ):
        assert state["places"] == 4 and state["receipts"] == [0, 0]
        assert (state["target"], state["panel"], state["focus"]) == (target, panel, focus)
    assert data["closed"] == slide["restored"]
    assert slide["lift"]["selection"] == slide["restored"]["selection"] == "Lake"
    assert interrupt["late"]["selection"] == interrupt["held"]["selection"] == "Larch"


def web(report):
    before = read(PROOF / "before.json")
    speech = read(EVIDENCE / "web/access.json")["browsers"]
    assert report.keys() == speech.keys() == before.keys() == BROWSERS
    for engine, run in report.items():
        for name in ("menu", "review", "return", "remove", "question", "cancel", "confirm"):
            step = speech[engine]["steps"][name]
            assert any(step["target"] in utterance for utterance in step["utterances"])
        for theme in APPEARANCES:
            prior = before[engine][theme]["interrupt"]
            assert prior["late"]["receipts"] == [0, 1] and prior["held"]["receipts"] == [1, 1]
            assert before[engine][theme]["closed"]["receipts"] == [0, 1]
            expected = reference(theme)
            assert list(run[theme]["views"]) == list(expected)
            for name, frame in expected.items():
                check_view(run[theme]["views"][name], frame, name)
            check_interruption(run[theme], theme == "dark")
    print("96 browser states, 21 Orca utterance checks, 30 tablet inputs, 6 held slides and 18 stale actions blocked.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF / "web.json")
    args = parser.parse_args()
    desktop()
    mac_dialogs()
    handoff()
    web(read(args.web))
