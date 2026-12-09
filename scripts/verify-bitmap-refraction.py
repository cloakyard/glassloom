"""Compare the default Regular capsule to SwiftUI over a bitmap and moving color boundaries."""
import argparse
import json
from pathlib import Path
import runpy
from shutil import copyfile

import numpy as np

from drawing_capture import mac_conditions, read as read_bitmap

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "evidence/interaction"
ARCHIVE = FIXTURES / "capsule-refraction"
shape = runpy.run_path(str(ROOT / "scripts/verify-shapes.py"))
read_shape = shape["read"]
ENGINES = ("gpui", "x11-1", "x11-2", "wayland-1", "wayland-2")
IMAGE_STATES = ("center", "glass", "restored")
SHIFT_STATES = tuple(f"shift-{i}" for i in range(len(shape["OFFSETS"])))
STOPS = ("clear", "quarter", "glass", "three-quarter", "frosted", "return")
NATIVE_STOPS = ("clear", "glass", "frosted", "return")


def bitmap_masks():
    y, x = (np.indices((720, 1120)) + .5) / 2
    distance = np.hypot(np.maximum(abs(x-460)-20, 0), y-300)-16
    return {"rim": abs(distance) < 2, "face": distance < -3}


def window(root, theme, engine):
    if engine in ("swiftui", "gpui"):
        return root / theme / engine
    return root / "linux" / theme / engine


def record(output, images, shapes, linux_images, linux_shapes):
    for study, mac, linux, states in (("images", images, linux_images, IMAGE_STATES),
                                      ("shapes", shapes, linux_shapes, SHIFT_STATES)):
        for theme in ("light", "dark"):
            mac_conditions(mac / theme, theme, states)
            for engine in ("swiftui", *ENGINES):
                is_mac = engine in ("swiftui", "gpui")
                source = (mac if is_mac else linux) / theme / engine
                dest = window(output / study, theme, engine)
                dest.mkdir(parents=True, exist_ok=True)
                files = [state + ".png" for state in states]
                if study == "shapes" and engine == "swiftui":
                    files.append("mask.png")
                for name in [*files, "conditions.json" if is_mac else "vulkan.txt"]:
                    copyfile(source / name, dest / name)


def mae(delta, mask):
    return round(float(np.abs(delta[mask]).mean()), 3)


def bitmap(before, after, theme, engine, scale):
    masks = bitmap_masks()
    report, native_frames = {}, []
    for version, root in (("before", before), ("after", after)):
        native = read_bitmap(window(root, theme, "swiftui")/"glass.png", 2)
        native_frames.append(native)
        folder = window(root, theme, engine)
        bare, glass, restored = [read_bitmap(folder/(s+".png"), scale, engine == "gpui") for s in IMAGE_STATES]
        area = np.s_[536:664, 768:1072]
        np.testing.assert_array_equal(bare[area], restored[area])
        if version == "before":
            baseline = bare[area]
        else:
            np.testing.assert_array_equal(baseline, bare[area])
        assert mae(glass-bare, masks["face"]) > 10, (folder, "glass missing")
        report[version] = {key: mae(glass-native, mask) for key, mask in masks.items()}
    repeat = {key: mae(native_frames[1]-native_frames[0], mask) for key, mask in masks.items()}
    for key in masks:
        assert repeat[key] < .15 and report["after"][key] < report["before"][key], (theme, engine, key, report, repeat)
    return {**report, "native_repeat": repeat}


def strengths(root, theme):
    folder = root/theme
    mac_conditions(folder, theme, STOPS)
    frames = {app: {state: read_bitmap(folder/app/(state+".png"), 2, app=="gpui")
                    for state in states}
              for app, states in (("swiftui", NATIVE_STOPS), ("gpui", STOPS))}
    masks = bitmap_masks()
    area = np.s_[536:664, 768:1072]
    for app, states in frames.items():
        assert abs(states["glass"][area]-states["return"][area]).max() <= (3 if app=="swiftui" else 0)
    for previous, following in zip(STOPS[:4], STOPS[1:5]):
        assert mae(frames["gpui"][previous]-frames["gpui"][following], masks["face"]) > 1, (previous, following)
    errors = {state: {band: mae(frames["gpui"][state]-frames["swiftui"][state], mask)
                      for band, mask in masks.items()} for state in ("clear", "glass", "frosted")}
    return frames, errors


def compare_strengths(root, theme):
    previous, old_errors = strengths(root/"before", theme)
    current, new_errors = strengths(root/"after", theme)
    masks = bitmap_masks()
    changes = {}
    area = np.s_[536:664, 768:1072]
    for state in STOPS:
        difference = current["gpui"][state]-previous["gpui"][state]
        changes[state] = {band: mae(difference, mask) for band, mask in masks.items()}
        if state in ("clear", "frosted"):
            np.testing.assert_array_equal(previous["gpui"][state][area], current["gpui"][state][area])
        else:
            assert changes[state]["rim"] > .1, state
    for state in NATIVE_STOPS:
        drift = current["swiftui"][state]-previous["swiftui"][state]
        assert all(mae(drift, m) < .15 for m in masks.values()), (theme, state)
    assert new_errors["glass"]["rim"] < old_errors["glass"]["rim"]
    return dict(before=old_errors, after=new_errors, changes=changes)


def linux_strengths(folder, reference, theme):
    mac, _ = strengths(reference, theme)
    masks = bitmap_masks()
    result = {}
    for engine in ENGINES[1:]:
        scale = int(engine[-1])
        frames = {s: read_bitmap(folder/engine/f"strength-{s}.png", scale) for s in STOPS}
        np.testing.assert_array_equal(frames["glass"], frames["return"])
        scores = {}
        for state, frame in frames.items():
            # Among all five displayed Mac strengths, the closest face must
            # be the one requested through the Linux example's arrow keys.
            choices = {s: mae(frame-mac["gpui"][s], masks["face"]) for s in STOPS[:5]}
            expected = "glass" if state == "return" else state
            assert min(choices, key=choices.get) == expected, (engine, state, choices)
            scores[state] = {"metal_face": choices[expected]}
            if state in NATIVE_STOPS:
                delta = frame-mac["swiftui"][state]
                scores[state].update({k: mae(delta, m) for k, m in masks.items()})
        result[engine] = scores
    return result


def moving_edges(before, after, theme, engine, scale):
    # Independent native mask for the compact 76 × 72 pt DefaultGlassEffectShape.
    mask_file = window(after, theme, "swiftui")/"mask.png"
    mask = read_shape(mask_file, 2)[:, :, 0] > 127
    old_mask = read_shape(window(before, theme, "swiftui")/"mask.png", 2)[:, :, 0] > 127
    np.testing.assert_array_equal(mask, old_mask)
    report, refs = {}, []
    for version, root in (("before", before), ("after", after)):
        rows, native_frames, changed = [], [], []
        for i, dx in enumerate(shape["OFFSETS"]):
            filename = f"shift-{i}.png"
            native = read_shape(window(root, theme, "swiftui")/filename, 2)
            actual = read_shape(window(root, theme, engine)/filename, scale, engine == "gpui")
            for frame in (native, actual):
                shape["check_backdrop"](frame, dx)
            if i == 0:
                start = actual
            if i == len(SHIFT_STATES)-1:
                np.testing.assert_array_equal(start[8:692], actual[8:692])
                break
            native_frames.append(native)
            changed.append(actual)
            for color, cx in (("gray", 100), ("plum", 260), ("teal", 420)):
                tile = np.s_[248:440, 2*cx-148:2*cx+148]
                face = mask[tile]
                inside = shape["erode"](face)
                assert face[96, 148] and inside.sum() > 10000, mask_file
                delta = actual[tile]-native[tile]
                rows.append(dict(color=color, offset_pt=dx, rim=mae(delta, face & ~inside), face=mae(delta, inside)))
        if version == "before":
            controls = changed
        else:
            for old, new in zip(controls, changed):
                # The row above uses 16 pt rounded corners. The stationary
                # bottom row draws glass on three constant tones.
                for section in (np.s_[24:218, 40:1000], np.s_[478:672, 40:1000]):
                    np.testing.assert_array_equal(old[section], new[section])
        refs.append(native_frames)
        report[version] = rows
    compact = mask[248:440]
    body = shape["erode"](compact)
    repeat = {band: max(mae((new-old)[248:440], area) for old, new in zip(*refs))
              for band, area in (("face", body), ("rim", compact & ~body))}
    assert max(repeat.values()) < .15, (theme, repeat)
    means = {version: {band: round(float(np.mean([r[band] for r in rows])), 3)
                       for band in ("rim", "face")} for version, rows in report.items()}
    assert all(means["after"][k] < means["before"][k] for k in ("rim", "face")), (engine, theme, means)
    return {"mean": means, "native_repeat_max": repeat, "positions": report}


def adapter(path):
    log = (path/"vulkan.txt").read_text()
    return next(line.split("=", 1)[1].strip() for line in log.splitlines() if "deviceName" in line)


def grade(root):
    result = {}
    for theme in ("light", "dark"):
        for study, states in (("images", IMAGE_STATES), ("shapes", SHIFT_STATES)):
            for archive in (FIXTURES, root):
                mac_conditions(archive/study/theme, theme, states)
        result[theme] = {}
        for engine in ENGINES:
            scale = 2 if engine == "gpui" else int(engine[-1])
            if engine != "gpui":
                for study in ("images", "shapes"):
                    assert adapter(window(FIXTURES/study, theme, engine)) == adapter(window(root/study, theme, engine))
            result[theme][engine] = dict(
                bitmap=bitmap(FIXTURES/"images", root/"images", theme, engine, scale),
                shifts=moving_edges(FIXTURES/"shapes", root/"shapes", theme, engine, scale))
    return result


def record_strengths(root, runs):
    for version, run in zip(("before", "after"), runs):
        for theme in ("light", "dark"):
            strengths(run, theme)
            for app, states in (("gpui", STOPS), ("swiftui", NATIVE_STOPS)):
                dest = root/version/theme/app
                dest.mkdir(parents=True, exist_ok=True)
                for name in ["conditions.json", *(state+".png" for state in states)]:
                    copyfile(run/theme/app/name, dest/name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ARCHIVE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", nargs=4, type=Path, metavar=("IMAGES_MAC", "SHAPES_MAC", "IMAGES_LINUX", "SHAPES_LINUX"))
    mode.add_argument("--check-recorded", action="store_true")
    mode.add_argument("--strength-run", type=Path, help="check one live bitmap strength sweep")
    mode.add_argument("--linux-strength-run", choices=("light", "dark"), help="check a Linux arrow-key sweep")
    parser.add_argument("--record-strengths", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--record-linux-strengths", type=Path, metavar="LINUX")
    args = parser.parse_args()
    if args.strength_run:
        for theme in ("light", "dark"):
            print(theme, strengths(args.strength_run, theme)[1])
        raise SystemExit(0)
    if args.linux_strength_run:
        print(linux_strengths(args.root, ARCHIVE/"strengths/after", args.linux_strength_run))
        raise SystemExit(0)
    if args.record:
        record(args.root, *args.record)
    if args.record_strengths:
        record_strengths(args.root/"strengths", args.record_strengths)
    if args.record_linux_strengths:
        for theme in ("light", "dark"):
            for engine in ENGINES[1:]:
                source = args.record_linux_strengths/theme/engine
                dest = args.root/"strengths/linux"/theme/engine
                dest.mkdir(parents=True, exist_ok=True)
                for name in ["vulkan.txt", *(f"strength-{s}.png" for s in STOPS)]:
                    copyfile(source/name, dest/name)
    result = grade(args.root)
    sweep = {theme: compare_strengths(args.root/"strengths", theme) for theme in ("light", "dark")}
    for theme in sweep:
        sweep[theme]["linux"] = linux_strengths(args.root/"strengths/linux"/theme, args.root/"strengths/after", theme)
    for path, report in ((args.root/"results.json", result), (args.root/"strengths/results.json", sweep)):
        if args.check_recorded:
            assert report == json.loads(path.read_text()), path
        else:
            path.write_text(json.dumps(report, indent=2)+"\n")
    for theme, engines in result.items():
        for engine, row in engines.items():
            print(theme, engine, {k: row["bitmap"][k]["rim"] for k in ("before", "after")}, row["shifts"]["mean"])
