#!/usr/bin/env python3
"""Check keyboard routing, external focus queries, event targets and Orca output."""
from functools import partial
import os

from preferences_access import (ORDER, SLIDER, SOUND, STEPPER, SWITCH, check_events, check_focus,
                                check_values, observations)
from studio_capture import ROOT, changes_at, load, run, step_list

ARCHIVE = ROOT / "evidence/interaction/preferences-focus"
STEPS = step_list("preferences-focus")
until = partial(changes_at, STEPS)


def replay(folder, host):
    rows = observations(folder, host, STEPS)
    focus, moves = {}, 0
    previous = None
    for row in rows:
        step = row["state"]
        expected = until(step, ("open", "Preferences"), ("start", SWITCH), ("repeat", STEPPER),
                         ("sound", "Bell"), ("next", "Drop"), ("volume", SLIDER), ("wrap", SWITCH),
                         ("back", SLIDER), ("focus-switch", SWITCH), ("focus-volume", SLIDER),
                         ("first", SWITCH), ("second", STEPPER), ("third", "Drop"), ("fourth", SLIDER),
                         ("reverse", "Drop"), ("previous", STEPPER), ("return", SWITCH))
        snapshot = row.get("automation", row)
        controls = snapshot["controls"]
        # AX and UIA remove fully clipped controls. Tab reveals the next row
        # while the preceding or following one can remain partially visible.
        visible = until(step, ("open", ORDER), ("pane", (*SOUND, SLIDER)),
                        ("first", (SWITCH, STEPPER)), ("third", SOUND), ("fourth", (*SOUND, SLIDER)),
                        ("reverse", SOUND), ("previous", (STEPPER,)), ("return", (SWITCH, STEPPER)))
        pane = until(step, ("open", None), ("pane", (64, 256)), ("short", (64, 172)))
        previews = until(step, ("open", True), ("off", False), ("on", True))
        peers = check_values(host, step, controls, visible=visible, previews=previews,
                             selected=until(step, ("open", "Bell"), ("drop", "Drop")),
                             repeats=until(step, ("open", 1), ("twice", 2)),
                             volume=until(step, ("open", 0.5), ("louder", 0.6), ("set-volume", 0.8)))
        check_focus(host, row, peers, expected, pane=pane)
        if step != "open":
            moved = expected != previous
            moves += moved
            if host != "windows":
                change = {"on": True, "off": False, "twice": 2, "louder": 0.6, "set-volume": 0.8}
                check_events(host, step, row["events"], peers, expected, moved,
                             selection=("Bell", "Drop") if step == "drop" else None,
                             value_change=change.get(step))
        focus[step] = previous = expected
    print(f"{host} · {len(rows)} snapshots, {moves} focus moves, keyboard and assistive edits passed")
    return dict(focus=focus, moves=moves)


def check_speech(folder, backend):
    speech = load(folder/"utterances.json")["states"]
    assert list(speech) == STEPS
    for step, phrase in {
        "start": SWITCH + " toggle button pressed.", "off": "not pressed", "twice": "2",
        "sound": "Bell selected radio button.", "next": "Drop not selected radio button.",
        "louder": "0.6", "back": "Alert volume horizontal slider 0.6 60 percent.",
        "set-volume": "0.8", "on": "pressed", "second": "Repeat alerts spin button 2.",
        "third": "Drop selected radio button.", "fourth": "Alert volume horizontal slider 0.8 80 percent.",
        "reverse": "Drop selected radio button.",
    }.items():
        assert speech[step].count(phrase) == 1, (backend, step, speech[step])
    committed = "selected" in speech["drop"]
    if backend == "x11":
        assert committed, speech["drop"]
    print(f"Orca · {backend} · immediate selection announcement: {committed}")
    return committed


def verify(folder, host):
    if host != "linux":
        return replay(folder, host)
    data = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            key = f"{backend}/{scale}"
            path = folder/key
            data[key] = result = replay(path, host)
            if folder == ARCHIVE/"linux" or os.getenv("GLASS_PREFERENCES_ORCA") or (path/"utterances.json").exists():
                result["announcedSelection"] = check_speech(path, backend)
    return data


if __name__ == "__main__":
    run(ARCHIVE, verify)
