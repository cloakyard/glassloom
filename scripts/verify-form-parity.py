#!/usr/bin/env python3
"""Compare form layout, hit ownership and reflow with native SwiftUI control values."""
import argparse
from pathlib import Path
import runpy

from preferences_access import CHOICES, GROUP, SLIDER, STEPPER, SWITCH, check_values, observations
from studio_capture import ROOT, load

HERE = ROOT / "scripts"
PROOF = ROOT / "evidence/verification/forms"
forms = runpy.run_path(str(HERE / "verify-forms.py"))
windows = runpy.run_path(str(HERE / "verify-windows-layouts.py"))
focus = runpy.run_path(str(HERE / "verify-preferences-focus.py"))
BASE = forms["REFERENCE"]
STEPS = "wide off twice drop louder compact restored".split()


def reference(path):
    data = load(path)
    assert data["os"].startswith("Version 27.")
    results = {}
    for key, state in zip(STEPS, data["states"], strict=True):
        assert state["step"] == key
        assert state["names"] == [SWITCH, STEPPER, GROUP, *CHOICES, SLIDER]
        assert state["roles"] == ["AXCheckBox", "AXIncrementor", *(["AXRadioButton"]*3), "AXSlider"]
        values = state["values"]
        # The SwiftUI slider advances by one tenth with binary floating point.
        assert abs(values[-1] - round(values[-1], 1)) < 1e-12
        results[key] = [*values[:-1], round(values[-1], 1)]
    assert list(results.values()) == [[1, 1, 1, 0, 0, .5], [0, 1, 1, 0, 0, .5],
                                     [0, 2, 1, 0, 0, .5], [0, 2, 0, 1, 0, .5],
                                     *([[0, 2, 0, 1, 0, .6]] * 3)]
    return results


def desktop(native):
    for theme in ("light", "dark"):
        mac = forms["mac"](BASE, theme)
        assert mac == load(BASE / "results.json")[theme]
        linux = BASE / "linux" / theme
        assert forms["linux"](linux, theme) == load(linux / "results.json")
    win = BASE / "windows/light"
    reference = BASE / "light/swiftui"
    report = windows["form"](win, reference)
    report.update(windows_frames=windows["hashes"](win), swiftui_frames=windows["hashes"](reference))
    assert report == load(win / "results.json")

    # Grouped settings are recorded separately. Compare the same four edits
    # before focus is moved explicitly and the slider is set to 0.8.
    for host in ("mac", "windows", "linux"):
        root = focus["ARCHIVE"] / host
        result = focus["verify"](root, host)
        assert result == load(root / "results.json")
        for path in ([root / key for key in result] if host == "linux" else [root]):
            for row in observations(path, host, focus["STEPS"]):
                key = "wide" if row["state"] == "start" else row["state"]
                if key not in STEPS[:5]:
                    continue
                switch, repeats, *choices, volume = native[key]
                check_values(host, key, row.get("automation", row)["controls"],
                             previews=bool(switch), repeats=repeats,
                             selected=CHOICES[choices.index(1)], volume=volume)
    return load(focus["ARCHIVE"] / "mac/results.json")["focus"]


def web(path, native, expected_focus):
    data = load(path)
    assert set(data["engines"]) == {"chromium", "webkit", "firefox"}
    order = "wide off repeat twice sound next drop volume louder compact restored reverse previous return".split()
    for browser, run in data["engines"].items():
        for theme in ("light", "dark"):
            row = run[theme]
            columns = row["columns"]
            assert columns["hits"] == forms["HITS"][2:] and columns["restored"]
            assert columns["max_edge_error_pt"] == 0 and 0 <= columns["max_fill_error"] <= 2
            assert row["tab"] in ("Tab", "Alt+Tab")
            expected = native["wide"]
            for step, state in zip(order, row["snapshots"], strict=True):
                assert state["step"] == step
                key = {"wide": "start", "restored": "compact"}.get(step, step)
                assert state["focus"] == expected_focus[key], (browser, theme, step)
                if step in native:
                    expected = native[step]
                assert state["values"] == expected, (browser, theme, step)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--swiftui", type=Path, default=PROOF / "swiftui.json")
    parser.add_argument("--web", type=Path, default=PROOF / "web.json")
    args = parser.parse_args()
    native = reference(args.swiftui)
    web(args.web, native, desktop(native))
    print("Form · column geometry and hit tests, 168 desktop and 84 Web focus and edit states passed")
