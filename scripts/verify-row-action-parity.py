#!/usr/bin/env python3
"""Regrade row commands against SwiftUI, surviving focus and isolated modal choices."""
import argparse
import json
from pathlib import Path
import runpy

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


def mac_dialogs():
    root = PROOF / "mac"
    ACTIONS["report"](root, None, True)
    for theme in APPEARANCES:
        swift, rust = [read(root / theme / app / "observations.json") for app in ("swiftui", "gpui")]
        assert swift["os"] == rust["os"] and swift["keyboardUIMode"] == rust["keyboardUIMode"]
        assert swift["removalInput"] == swift["removalResult"] == "pointer"
        assert rust["removalInput"] == "AXPress" and rust["removalResult"] == "success"
        check_sheet_focus(rust["states"], {row["state"]: row for row in swift["states"]})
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
