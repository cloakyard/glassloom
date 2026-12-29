#!/usr/bin/env python3
"""Grade disabled settings, interrupted picker previews and focus handoffs."""
from functools import partial
from itertools import pairwise
import os

from preferences_access import (CHOICES, GROUP, SLIDER, STEPPER, SWITCH, check_events, check_focus,
                                check_values, observations)
from studio_capture import ROOT, changes_at, load, run, step_list

ARCHIVE = ROOT / "evidence/interaction/preferences-availability"
STEPS = step_list("preferences-availability")
until = partial(changes_at, STEPS)


def replay(folder, host):
    rows = observations(folder, host, STEPS)
    previous = None
    moves = 0
    focus = {}
    commits = {"choose-ping": ("Bell", "Ping"), "choose-drop": ("Ping", "Drop")}
    for row in rows:
        step = row["state"]
        target = until(step, ("open", "Preferences"), ("start", SWITCH), ("lock-previews", STEPPER),
                       ("wrap-back", SLIDER), ("wrap-forward", STEPPER), ("previous", SWITCH),
                       ("sound", "Bell"), ("preview", "Drop"), ("cancel", "Bell"), ("pending", "Drop"),
                       ("remove-drop", "Bell"), ("skip", "Ping"), ("wrap", "Bell"), ("reverse", "Ping"),
                       ("back", "Bell"), ("choose-ping", "Ping"), ("skip-back", "Bell"),
                       ("skip-forward", "Ping"), ("preview-drop", "Drop"),
                       ("unavailable-selection", "Bell"), ("away", "Ping"), ("cancel-away", "Bell"),
                       ("restore-selection", "Drop"), ("lock-sound", SLIDER), ("skip-locked-back", STEPPER),
                       ("skip-locked", SLIDER), ("return", "Drop"), ("section-start", SWITCH),
                       ("section-lock", "Drop"), ("section-back", SLIDER), ("section-forward", "Drop"))
        selected = until(step, ("open", "Bell"), ("choose-ping", "Ping"), ("choose-drop", "Drop"))
        disabled = until(step, ("open", ()), ("lock-previews", (SWITCH,)), ("unlock-previews", ()),
                         ("remove-drop", ("Drop",)), ("restore-drop", ()),
                         ("unavailable-selection", ("Drop",)), ("restore-selection", ()),
                         ("lock-sound", (GROUP, *CHOICES)), ("unlock-sound", ()),
                         ("section-lock", (SWITCH, STEPPER)), ("section-unlock", ()))
        peers = check_values(host, step, row.get("automation", row)["controls"], selected=selected,
                             previews=True, repeats=1, volume=0.5, disabled=disabled)
        check_focus(host, row, peers, target)
        if host == "linux":
            for name in (SWITCH, *CHOICES):
                peer = peers[name]
                assert peer["sensitive"] == ("click" in peer["actions"]) == peer["enabled"], (step, peer)
        if step != "open":
            moved = target != previous
            moves += moved
            if host != "windows":
                check_events(host, step, row["events"], peers, target, moved, selection=commits.get(step))
        focus[step] = previous = target
    print(f"{host} · {len(rows)} states, {moves} focus moves, two commits and both cancellations passed")
    return dict(focus=focus, moves=moves, commits={step: new for step, (_, new) in commits.items()})


def speech(folder, focus):
    recording = load(folder/"utterances.json")
    assert recording.get("shutdown_complete"), f"Incomplete Orca log in {folder}"
    states = recording["states"]
    assert list(states) == STEPS
    # Key echo alone doesn't tell the user which control received focus.
    for previous, step in pairwise(STEPS):
        if focus[step] != focus[previous]:
            target = focus[step]
            matches = [phrase for phrase in states[step] if phrase.startswith(target + " ")]
            assert len(matches) == 1, (folder, step, target, states[step])
            assert "Preferences frame" not in states[step], (step, states[step])
    for step, phrase in {
        "lock-previews": "Repeat alerts spin button 1.",
        "cancel": "Bell selected radio button.",
        "skip": "Ping not selected radio button.",
        "restore-selection": "Drop selected radio button.",
        "lock-sound": "Alert volume horizontal slider 0.5 50 percent.",
        "section-lock": "Drop selected radio button.",
    }.items():
        assert states[step].count(phrase) == 1, (step, states[step])
    return "selected" in states["choose-drop"]


def appearance(folder, scale):
    """Sample the ring and face independently, above the label and pointer."""
    from PIL import Image, ImageStat

    def samples(step):
        with Image.open(folder/(step + ".png")) as image:
            assert image.size == (640 * scale, 536 * scale)
            def band(y):
                return [ImageStat.Stat(image.crop(((x-5)*scale, y*scale, (x+5)*scale, (y+2)*scale))).median[:3]
                        for x in (402, 457, 512)]
            return band(287), band(292)

    def blue(row):
        return [name for name, (r, _, b) in zip(CHOICES, row) if b - r > 80]

    original = samples("sound")
    ring, face = samples("preview")
    assert blue(original[0]) == ["Bell"] and blue(ring) == ["Drop"], folder
    assert blue(face) == ["Bell"] and face == original[1], folder
    assert samples("cancel") == original, folder
    rest = samples("remove-drop")
    held = samples("hold")
    assert held[0] == rest[0] and held[1][:2] == rest[1][:2], folder
    assert held[1][2][0] < rest[1][2][0], folder
    assert samples("cancel-hold") == samples("blocked-release") == rest, folder
    assert blue(samples("choose-ping")[1]) == ["Ping"], folder
    selected = samples("choose-drop")
    unavailable = samples("unavailable-selection")
    assert blue(unavailable[0]) == ["Bell"] and blue(selected[0]) == ["Drop"], folder
    assert blue(unavailable[1]) == blue(selected[1]) == ["Drop"], folder
    assert selected[1][1][0] < unavailable[1][1][0] < rest[1][1][0], folder
    return dict(pressed=held[1][2], cancelled=rest[1][2],
                selected=selected[1][1], unavailable=unavailable[1][1])


def verify(folder, host):
    if host != "linux":
        result = replay(folder, host)
        if folder == ARCHIVE/"windows":
            result["faceRGB"] = appearance(folder, 1)
        return result
    data = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            key = f"{backend}/{scale}"
            path = folder/key
            data[key] = result = replay(path, host)
            if folder == ARCHIVE/"linux":
                result["faceRGB"] = appearance(path, scale)
                before = load(path/"before.json")
                for step, target in (("lock-previews", STEPPER), ("lock-sound", SLIDER)):
                    assert [event["name"] for event in before[step]["events"]] == ["Preferences", target]
                result["windowAnnouncementsBefore"] = sum(
                    row["speech"].count("Preferences frame") for row in before.values())
            if folder == ARCHIVE/"linux" or os.getenv("GLASS_PREFERENCES_ORCA") or (path/"utterances.json").exists():
                result["announcedSelection"] = speech(path, result["focus"])
    return data


if __name__ == "__main__":
    run(ARCHIVE, verify)
