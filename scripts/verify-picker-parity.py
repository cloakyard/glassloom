#!/usr/bin/env python3
"""Compare real segmented pickers with SwiftUI across desktop hosts and browsers."""
import argparse
from pathlib import Path
import runpy
from shutil import copytree
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from preferences_access import CHOICES, check_values, observations
from studio_capture import ROOT, load

HERE = ROOT / "scripts"
DATA = ROOT / "evidence"
PROOF = DATA / "verification/picker-parity"
APPLE = DATA / "interaction/apple-27"
contacts = runpy.run_path(str(HERE / "sample-touch.py"))["contacts"]
section = runpy.run_path(str(HERE / "verify-interaction.py"))["cross_section"]
stages = ("rest", "held", "mid", "dragged", "released")
engines = ("chromium", "firefox", "webkit")


def frame(path, scale, stage, reduced):
    with Image.open(path) as image:
        assert image.size == (320*scale, 78*scale)
        cx = 76 if stage in ("held", "rest") or reduced and stage != "released" else 244
        if stage == "mid" and not reduced:
            cx = section(image, scale, (160, 39), 12, (17, 84))["centerX"]
        rim = section(image, scale, (cx, 39), 7, (17, 63))
        rgb = np.asarray(image.convert("RGB"), dtype=float)
    # Label cores must be visible even when the DOM ink is hidden by the
    # optical layer. Check the dimmed destination separately from the rim.
    for x, label in zip((76, 160, 244), ("held", "mid", "dragged")):
        green = rgb[33*scale:45*scale, (x-18)*scale:(x+18)*scale, 1]
        dimmed = reduced and stage == label and label != "held"
        assert (60 if dimmed else 0) <= np.percentile(green, 5) <= (120 if dimmed else 36), (path, x)
    return rim, rgb[18*scale:60*scale, 34*scale:286*scale]


def check_contacts(points, conditions):
    trace = contacts(points)
    assert trace["travelPt"] == 168 and abs(trace["duration"] - 2.1) < 1e-6
    assert abs(trace["halfTravel"] - 1.1) < .01
    assert points[0]["x"] == conditions["width"]/2 - 84
    assert points[-1]["x"] == conditions["width"]/2 + 84
    assert all(abs(p["y"] - conditions["height"]/2) < 1 for p in points)


def semantic(run):
    for step, focus, value in (("far", 2, 2), ("preview", 1, 2), ("commit", 1, 1)):
        lines = ['- radiogroup "Range":']
        for i, name in enumerate(("Near", "Mid", "Far")):
            lines.append(f'  - radio "{name}"' + (" [checked]" if value == i else ""))
        assert run[step] == dict(focus=focus, tree="\n".join(lines)), step


def compare(run, folder, device, mode, *, original=False):
    motion = load(APPLE / f"{device}-motion.json")[mode]
    prior = load(APPLE / f"{device}-results.json")[mode]["selection"]
    conditions = motion["conditions"]
    assert conditions["os"] == "Version 27.3 (Build 24C64)"
    reduced = mode == "reduced"
    assert conditions["reduceMotion"] == reduced
    scale = conditions["scale"]
    fixture = PROOF / device / mode
    points = load(fixture / "input.json")
    check_contacts(points, conditions)
    assert run["backend"] == "WebGL 2" and tuple(run["frames"]) == stages
    semantic(run)
    errors = []
    last = -1
    for stage, pressed in zip(stages, (-1, 0, 1, 2, -1)):
        state = run["frames"][stage]
        assert state["pressed"] == pressed and state["ms"] > last
        last = state["ms"]
        count = 0 if stage == "rest" else sum(p["seconds"]*1000 <= last + .001 for p in points)
        assert state["contacts"] == count
        released = stage == "released"
        assert (count == len(points)) == released
        assert state["edits"] == ([2] if released else []) and state["selected"] == (2 if released else 0)
        raised = pressed >= 0 and not reduced
        assert state["lift"] == int(raised) and state["ink"] == raised
        moving = stage == "mid" and not reduced
        if moving and not original:
            # At this speed the measured 105 pt scan line corresponds to
            # a capsule about 107 pt wide. A rigid held face fails here.
            assert 106 <= state["width"] <= 108
        else:
            assert abs(state["width"] - (104 if raised else 80)) < .1
        if reduced:
            assert state["opacity"] == [.4 if pressed == i and i else 1 for i in range(3)]
        # The older reduced-motion sampler sought a travelling rim and
        # had no score. Look at the stationary Near segment in those frames.
        name = "selection-beforeUp" if reduced and stage == "dragged" else stage
        native, ref = frame(fixture / (name + ".png"), scale, stage, reduced)
        assert native == (prior["rest"] if reduced and stage in ("mid", "dragged") else prior[stage])
        web, trial = frame(folder / (stage + ".png"), scale, stage, reduced)
        assert abs(state["centerX"] - web["centerX"]) <= .5
        center = abs(native["centerX"] - web["centerX"])
        width = abs(native["width"] - web["width"])
        error = np.abs(trial - ref).mean()
        # One tenth of a segment in transit. Score held, reduced and
        # landed centers more tightly, within one logical point.
        center_limit, width_limit = (8.4, 3) if original else (5, 1)
        assert center <= (center_limit if moving else 1) and width <= (width_limit if moving else 2), (folder, stage, web)
        assert error <= 10, (folder, stage, error)
        errors.append((center, width, error))
    return errors


def web(folder):
    errors, versions = [], set()
    for engine in engines:
        report = load(folder / f"{engine}.json")
        versions.add(report["version"])
        cases = [f"{device}/{mode}" for device in ("iPhone", "iPad") for mode in ("standard", "reduced")]
        assert set(report["runs"]) == set(cases)
        for case in cases:
            errors.extend(compare(report["runs"][case], folder / engine / case, *case.split("/"),
                                  original=folder.resolve() == (PROOF / "web").resolve()))
    assert len(versions) == 1
    print(next(iter(versions)), len(errors), "WebGL frames. Max center, width and RGB mean errors",
          np.max(errors, axis=0).round(2).tolist(), "Average RGB error", round(float(np.mean(errors, axis=0)[2]), 3))


def accent(path, scale, x, y):
    with Image.open(path) as image:
        a = np.asarray(image.convert("RGB"), dtype=float)
    # Limit the search to Bell (Near in the Mac fixture) and take only
    # columns with a sustained blue fill, avoiding subpixel text edges.
    r, g, b = a[round((y-14)*scale):round((y+14)*scale), (x-31)*scale:(x+31)*scale].transpose(2, 0, 1)
    mask = (b-r > 100) & (b-g > 65)
    return np.array([(mask.sum(axis=0) > 6*scale).sum(), (mask.sum(axis=1) > 24*scale).sum()]) / scale


def shade(values):
    return 1 - np.asarray(values["pressed"]) / values["cancelled"]


def desktop():
    archive = DATA / "interaction/picker"
    mixed = runpy.run_path(str(HERE / "verify-picker-interruptions.py"))
    picker = mixed["picker"]
    # Work on a copy since the older grader also writes fresh filmstrips.
    with TemporaryDirectory() as tmp:
        copy = copytree(archive, Path(tmp)/"picker")
        picker["verify"](copy)
        assert load(copy / "results.json") == load(archive / "results.json")
    compact = load(APPLE / "ordered-input/controls/picker.json")
    for theme in ("light", "dark"):
        mixed["interruption"](mixed["ARCHIVE"], theme)
        mixed["grade_labels"](mixed["ARCHIVE"] / f"{theme}-labels.png")
        for step, (value, changes) in picker["EXPECTED"].items():
            row = compact[theme][step]
            assert (row["selection"], row["changes"]) == (value, changes)
            assert row["centerErrorPt"] <= .25 and row["maxFaceChannelError"] <= 5
    source = mixed["ARCHIVE"] / "light/swiftui"
    reference = accent(source / "unavailable.png", 2, 127, 170)
    assert reference.tolist() == [53, 24]
    rest, hold = [picker["measure"](source / f"{name}.png", 0)[2][2] for name in ("unavailable", "across")]
    ratio = shade(dict(pressed=hold, cancelled=rest))
    native = load(source / "input.json")["phases"]
    form = runpy.run_path(str(HERE / "verify-form-parity.py"))
    reference_form = form["reference"](DATA / "verification/forms/swiftui.json")
    availability = runpy.run_path(str(HERE / "verify-preferences-availability.py"))
    focus = form["focus"]
    for host in ("mac", "windows", "linux"):
        def replay(script):
            base = script["ARCHIVE"] / host
            report = script["verify"](base, host)
            assert report == load(base / "results.json")
            return report if host == "linux" else {"": report}
        values, keys = replay(availability), replay(focus)
        assert values.keys() == keys.keys()
        for variant, settings in values.items():
            path = focus["ARCHIVE"] / host / variant
            for row in observations(path, host, focus["STEPS"]):
                if row["state"] in ("sound", "next", "drop"):
                    step = "drop" if row["state"] == "drop" else "twice"
                    switch, repeats, *choices, volume = reference_form[step]
                    check_values(host, step, row.get("automation", row)["controls"],
                                 previews=bool(switch), repeats=repeats,
                                 selected=CHOICES[choices.index(1)], volume=volume)
            # Compare by option index across differently named fixtures.
            for step, probe in (("blocked-click", "blocked-click"), ("hold", "across"),
                                ("choose-ping", "commit"), ("skip-back", "skip")):
                selected = native[probe]["selection"]
                expected = 0 if step == "skip-back" else selected
                assert settings["focus"][step] == CHOICES[expected]
            if host == "mac":
                continue
            scale = int(variant[-1]) if variant else 1
            wide = DATA / "interaction/preferences" / host / variant / "wide.png"
            size = accent(wide, scale, 402, 301)
            delta = np.max(np.abs(shade(settings["faceRGB"]) - ratio))
            assert abs(size[0]-reference[0]) <= 2 and size[1] == reference[1], size
            assert delta < .01, (host, variant, delta)
            print(host, variant, "accent", size.tolist(), "max shade difference", round(float(delta), 4))
    for bridge in ("x11", "wayland"):
        assert load(archive / "linux-atspi.json")[bridge] == dict(
            group="Range", choices=["Near", "Mid", "Far"], initial="Near", afterClick=["Far"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF / "web")
    parser.add_argument("--web-only", action="store_true", help="Skip the desktop archives for a browser replay")
    args = parser.parse_args()
    web(args.web)
    if not args.web_only:
        desktop()
