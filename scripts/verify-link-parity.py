#!/usr/bin/env python3
"""Regrade Link and Label motion, input, focus, names and painted geometry."""
import argparse
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
PROOF = HERE.parent / "evidence/verification/links"
links = runpy.run_path(str(HERE / "verify-links.py"))
windows = runpy.run_path(str(HERE / "verify-windows-links.py"))
ROOT = links["ROOT"]
THEMES = ("light", "dark")
STATES = ("rest", "hover", "held", "outside", "back", "release", "focus", "disabled")


def read(path):
    return json.loads(path.read_text())


def web(path, theme, reference):
    log = read(path / "events.json")
    assert log["theme"] == theme and log["engine"] == path.parent.name and log["scale"] == 2
    assert log["names"] == links["TITLES"][1:]
    assert log["destinations"] == [links["FIRST"], links["FIRST"], links["SECOND"]]
    assert log["activation"] == "Enter" and log["disabledFocus"] is False
    assert log["traversal"] in ("Shift+Tab", "Alt+Shift+Tab")
    assert log["tabStops"] == [None, "0", "-1", "3"]
    samples = {}
    for state in STATES:
        frame = links["read"](path, state, 2)
        tile = links["row"](frame, 2, 0)
        assert (tile[0, 0].mean() < 128) == (theme == "dark")
        box = links["bounds"](abs(tile - tile[0, 0]).max(2) > 22, 2)
        assert (box[3] - box[2] >= 18) == (state == "focus"), (path, state, box)
        if state == "focus":
            focus = box
        samples[state] = links["ink"](frame, 2)
        expected = "held" if state in ("held", "back") else "disabled" if state == "disabled" else "rest"
        assert links["peak"](samples[state], reference["sRGB"][expected]) <= 5, (path, state, samples)
    trial = dict(focusBoundsPt=focus, labelBoundsPt=links["labels"](links["read"](path, "rest", 2), 2),
                 sRGB={state: samples[state] for state in ("rest", "held", "disabled")})
    return links["errors"](reference, trial)


def stable_labels(path, scale):
    # SwiftUI labels have no independent animation. Require the same icon and
    # glyph positions during a link press, exit, re-entry, focus and disable.
    initial = links["labels"](links["read"](path, "rest", scale), scale)
    for state in STATES[1:]:
        actual = links["labels"](links["read"](path, state, scale), scale)
        assert actual == initial, (path, state, actual, initial)


def grade(web_root, mac_root):
    checked = {}
    for folder, navigation in ((ROOT, False), (mac_root, False), (ROOT/"navigation", True)):
        mac = links["grade"](folder, require_navigation=navigation)
        assert mac == read(folder/"results.json")
        for theme, row in mac.items():
            assert row["swiftui"]["keyboardNavigation"] is navigation
            for app in ("gpui", "swiftui"):
                stable_labels(folder/theme/app, 2)
    for theme in THEMES:
        reference = mac[theme]["swiftui"]
        win = ROOT/"windows"/theme
        replay = windows["grade"](win, theme)
        assert replay == read(win/"results.json")
        stable_labels(win, 1)
        linux = ROOT/"linux"/theme
        runs = links["grade"](linux, linux=theme)
        assert runs == read(linux/"results.json")
        for name in runs:
            stable_labels(linux/name, int(name[-1]))
        for engine in ("chromium", "webkit", "firefox"):
            path = web_root/engine/theme
            stable_labels(path, 2)
            checked[engine+"-"+theme] = web(path, theme, reference)
    return checked


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF/"web")
    parser.add_argument("--mac", type=Path, default=PROOF/"mac")
    args = parser.parse_args()
    result = grade(args.web, args.mac)
    print("Link and Label passed on desktop and three Web engines", json.dumps(result, sort_keys=True))
