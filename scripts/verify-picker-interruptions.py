#!/usr/bin/env python3
"""Check a disabled radio, keyboard skip, Escape policy and the compact picker's label baseline."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "evidence/verification/picker-mac"
picker = runpy.run_path(str(HERE / "verify-picker.py"))
THEMES = ("light", "dark")
STEPS = {
    # committed index, number of changes, visible ring index
    **dict.fromkeys("initial unavailable blocked-access blocked-click over-disabled across".split(), (0, 0, None)),
    **dict.fromkeys("commit guarded blocked-release".split(), (2, 1, None)),
    "focus-far": (2, 1, 2), "skip": (2, 1, 0),
    **dict.fromkeys("keyboard enabled tracking escape".split(), (0, 2, 0)),
    "late-release": (0, 2, 0), "recovery": (2, 3, 2),
}


def read(path):
    return json.loads(path.read_text())


def interruption(root, theme):
    faces, settings = {}, []
    for app in ("swiftui", "gpui"):
        folder = root / theme / app
        log = read(folder / "input.json")
        assert log["scale"] == 2 and log["os"].startswith("Version 27.")
        assert not any(log[k] for k in ("keyboardNavigation", "increaseContrast", "reduceTransparency", "reduceMotion"))
        settings.append(log["os"])
        tree = read(folder / "blocked-mid-ax.json")
        choices = [c for c in tree if c["parentRole"] == "AXRadioGroup"]
        assert [c["name"] for c in choices] == ["Near", "Mid", "Far"]
        assert all(c["role"] == "AXRadioButton" for c in choices)
        assert [c["enabled"] for c in choices] == [True, False, True]
        assert [c["value"] for c in choices] == [1, 0, 0]
        expected = STEPS.copy()
        # The mounted AppKit control continues its mouse tracking loop across
        # the posted Escape. Glassloom cancels and waits for a new press.
        if app == "swiftui":
            expected.update({"late-release": (1, 3, 1), "recovery": (2, 4, 2)})
        assert set(log["phases"]) == set(expected)
        samples = faces[app] = {}
        for step, (index, changes, focus) in expected.items():
            assert log["phases"][step] == dict(selection=index, changes=changes), (theme, app, step)
            path = folder / (step + ".png")
            with Image.open(path) as image:
                frame = np.asarray(image.convert("RGB"), dtype=float)
            ring = frame[len(frame)//2 - 28]
            active = np.flatnonzero(np.abs(ring[2*picker["CENTERS"]] - ring[80]).max(axis=1) > 18)
            assert active.tolist() == ([] if focus is None else [focus]), (app, step, active)
            samples[step] = picker["measure"](path, index)
        # Dragging over Mid never highlights it. Far lights up before the
        # commit. After Escape only Glassloom must have cleared the preview.
        def delta(a, b):
            return np.abs(samples[a][2] - samples[b][2]).max()

        assert delta("over-disabled", "unavailable") <= 2
        assert delta("tracking", "enabled") >= 12
        assert delta("escape", "tracking" if app == "swiftui" else "enabled") <= 2
    assert settings[0] == settings[1]
    for step in STEPS.keys() - {"escape", "late-release"}:
        width, center, face = faces["swiftui"][step]
        actual, pos, ink = faces["gpui"][step]
        assert abs(width - actual) <= 1 and center == pos, (theme, step, width, actual, center, pos)
        assert np.abs(face - ink).max() <= 2, (theme, step)
    print(theme, "17 states, 15 matching faces and 2 explicit Escape differences")


def label_strip(folder):
    # Preserve only the 37 x 17 pt center of each segment, in replay order.
    rows = []
    for name in picker["EXPECTED"]:
        with Image.open(folder / (name + ".png")) as image:
            assert image.width == 720 and image.height in (680, 682)
            y = image.height // 2
            pixels = np.asarray(image.convert("RGB"))
            rows.append(np.hstack([pixels[y-17:y+17, x-37:x+37] for x in 2*picker["CENTERS"]]))
    return np.vstack(rows)


def grade_labels(path):
    with Image.open(path) as image:
        assert image.size == (3*3*74, 34*len(picker["EXPECTED"]))
        values = np.asarray(image.convert("RGB"), dtype=float)
    reference, old, new = np.split(values, 3, axis=1)
    def error(trial):
        return np.abs(trial - reference).reshape(-1, 34, 3, 74, 3).mean(axis=(1, 3, 4))
    before, after = error(old), error(new)
    assert np.all(after < before) and after.max() < 6
    return before, after


def compare_repeat(root, standard):
    """Compare new AppKit and GPUI captures without replacing the reference strips."""
    for theme in THEMES:
        with Image.open(ARCHIVE / f"{theme}-labels.png") as strip:
            swift, _, gpui = np.split(np.asarray(strip.convert("RGB")), 3, axis=1)
        for app, expected in (("swiftui", swift), ("gpui", gpui)):
            actual = label_strip(standard / theme / app)
            np.testing.assert_array_equal(actual, expected, err_msg=f"{theme} {app} labels changed")
            for name in STEPS:
                path = Path(theme) / app / f"{name}.png"
                with Image.open(ARCHIVE / path) as saved, Image.open(root / path) as repeat:
                    np.testing.assert_array_equal(np.asarray(repeat.convert("RGB")), np.asarray(saved.convert("RGB")),
                                                  err_msg=f"Changed interruption frame: {path}")
    print(f"{len(THEMES)*2*len(STEPS)} interruption frames and "
          f"{len(THEMES)*3*len(picker['EXPECTED'])} paired label crops match the archive")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare-standard", type=Path, metavar="STANDARD",
                      help="compare new interruption frames and standard label crops with the saved Mac samples")
    mode.add_argument("--labels", nargs=2, type=Path, metavar=("BEFORE", "AFTER"),
                        help="standard compare-picker runs to extract the three-way label strips")
    args = parser.parse_args()
    if args.compare_standard and args.root.resolve() == ARCHIVE.resolve():
        parser.error("--compare-standard requires a fresh interruptions directory as the first argument")
    for theme in THEMES:
        interruption(args.root, theme)
        if args.labels:
            before, after = args.labels
            folders = (after / theme / "swiftui", before / theme / "gpui", after / theme / "gpui")
            strip = np.hstack([label_strip(folder) for folder in folders])
            Image.fromarray(strip).save(args.root / (theme + "-labels.png"))
    if args.compare_standard:
        compare_repeat(args.root, args.compare_standard)
    if args.labels or args.root == ARCHIVE:
        trials = [grade_labels(args.root / (t + "-labels.png")) for t in THEMES]
        before, after = np.hstack(trials)
        print(f"{before.size} label crops, mean RGB error {before.mean():.3f} → {after.mean():.3f}")
