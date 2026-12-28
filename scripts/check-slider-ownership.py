#!/usr/bin/env python3
"""Regrade the two archived Web slider handoff recordings without a browser."""
import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/slider-web"
ENGINES = {"chromium": "161.0.8219.4", "webkit": "27.2", "firefox": "162.0.1"}
INTERRUPTIONS = ("limits", "restore", "disable", "panel", "remount")
ENDINGS = ("up", "cancel", "key", "queued")


def unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return record


def expect(where, actual, expected):
    # Compare JSON types too. A 1 in a focus flag must not pass as true.
    if type(actual) is not type(expected):
        raise ValueError(f"{where} expected {type(expected).__name__}, got {type(actual).__name__}")
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f"{where} unexpected or missing keys {actual.keys() ^ expected.keys()}")
        for key, value in expected.items():
            expect(f"{where}/{key}", actual[key], value)
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"{where} expected {len(expected)} entries, got {len(actual)}")
        for i, value in enumerate(expected):
            expect(f"{where}/{i}", actual[i], value)
    elif actual != expected:
        raise ValueError(f"{where} expected {expected!r}, got {actual!r}")


def replay(control, mode, end, revised):
    if mode == "value":
        cancelled = end == "cancel" and not revised
        events = [35, "end"]
        if cancelled:
            events.append("cancel")
        if control == "media":
            events.append(revised or cancelled)  # thumb aligned at 35
        return events
    if revised and mode in INTERRUPTIONS:
        return [100, "end"]
    return [50, "end", "cancel"] if end == "cancel" else [100, "end", 100]


def keyboard(changed, revised):
    # End can act on the unchanged maximum. A replacement must keep the
    # drag preview, even if both the AX text and the actions agree on 200.
    value = (85 if revised else 200) if changed else 100
    return dict(preview=85, value=value, actions=["end"] if changed and revised else ["end", value],
                focused=True, keyboard=True, ring=True, active=f'- slider "Level": "{value}"',
                disabled=f'- slider "Level" [disabled]: "{value}"')


def grade(path, revised):
    report = json.loads(path.read_text(), object_pairs_hook=unique)
    gestures = {}
    for control in ("range", "media"):
        gestures[control] = {mode: {end: replay(control, mode, end, revised) for end in ENDINGS}
                             for mode in (*INTERRUPTIONS, "same", "value")}
    routes = {mode: keyboard(mode == "limits", revised) for mode in ("limits", "same")}
    # Eight updates at each of 21 positions. The revised rail writes
    # progress once per position and sets or clears the end fill five times.
    playback = dict(samples=21 * 8, aligned=21, writes=21 + 5 if revised else 21 * 8 * 2)
    expected = {}
    for engine, version in ENGINES.items():
        layout = dict(playback=playback, replay=gestures, mouse=routes)
        if engine == "chromium":
            layout["touch"] = routes
        expected[engine] = dict(version=version, ltr=layout, rtl=layout)
    expect(path.name, report, expected)
    runs = [browser[direction] for browser in report.values() for direction in ("ltr", "rtl")]
    trials = [(mode, actions) for run in runs for cases in run["replay"].values()
              for mode, outcomes in cases.items() for actions in outcomes.values()]
    stale = sum(len(actions) > 2 for mode, actions in trials if mode in INTERRUPTIONS)
    keys = sum(len(run.get(device, {})) for run in runs for device in ("mouse", "touch"))
    writes = sum(run["playback"]["writes"] for run in runs)
    print(f"{path.name} verified {len(trials)} gestures and {keys} keyboard routes, "
          f"{stale} stale edits, {writes} CSS writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    try:
        grade(args.folder / "before.json", False)
        grade(args.folder / "after.json", True)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
