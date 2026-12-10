"""Measure Clear against SwiftUI across three capsule sizes and three independent backdrops."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
from shutil import copyfile

import numpy as np
from PIL import Image

from drawing_capture import mac_conditions, read
from fixture import center_y, read_rgb

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/clear-capsules"
bitmap = runpy.run_path(str(ROOT / "scripts/verify-bitmap-refraction.py"))
ENGINES = bitmap["ENGINES"]
STATES = ("bare", "clear", "quarter", "regular", "frosted", "return")
NATIVE = ("bare", "mask", "clear", "regular", "frosted", "return")
THEMES = ("light", "dark")
SIZES = ((72, 32), (104, 48), (140, 64))
PATTERNS = ("vertical", "horizontal", "diagonal")
mae = bitmap["mae"]


def frames(folder, engine):
    scale = 2 if engine in ("gpui", "swiftui") else int(engine[-1])
    return {s: read(folder/(s+".png"), scale, engine == "gpui")
            for s in (NATIVE if engine == "swiftui" else STATES)}


def tiles(mask_image):
    mask = mask_image[:, :, 0] > 127
    assert np.all(mask_image == mask_image[:, :, :1])
    outside = mask.copy()
    for row, (width, height) in enumerate(SIZES):
        y = 60 + row*120
        for col, pattern in enumerate(PATTERNS):
            x = 96 + col*184
            area = np.s_[2*y-height-8:2*y+height+8, 2*x-width-8:2*x+width+8]
            shape = mask[area]
            ys, xs = np.nonzero(shape)
            assert (xs.min(), xs.max(), ys.min(), ys.max()) == (8, 7+width*2, 8, 7+height*2)
            face = bitmap["shape"]["erode"](shape)
            outside[area] = False
            yield f"{width}x{height}/{pattern}", area, {"rim": shape & ~face, "face": face}
    assert not outside.any()


def check_chart(native, sample):
    rows = {}
    for key, area, bands in tiles(native["mask"]):
        for state in (native, sample):
            assert np.abs(state["clear"][area]-state["return"][area]).max() <= (3 if state is native else 0)
        # The bare pixels also check the color, placement and orientation of each tile.
        assert mae(sample["bare"][area]-native["bare"][area], bands["face"]) < 5, key
        delta = sample["clear"][area]-native["clear"][area]
        rows[key] = {band: mae(delta, mask) for band, mask in bands.items()}
        for a, b in zip(("bare", "clear", "quarter", "regular"), ("clear", "quarter", "regular", "frosted")):
            assert mae(sample[a][area]-sample[b][area], bands["rim"]) > .5, (key, a, b)
    return rows


def check_stops(native, sample, metal):
    # A changed pixel alone cannot distinguish a requested quarter stop from Frosted.
    masks = list(tiles(native["mask"]))
    for state in STATES:
        distances = {candidate: sum(mae(sample[state][area]-metal[candidate][area], bands["face"])
                                    for _, area, bands in masks) for candidate in STATES[:-1]}
        expected = "clear" if state == "return" else state
        assert min(distances, key=distances.get) == expected, (state, distances)


def archive_files(source, dest, names):
    dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        copyfile(source/name, dest/name)


def record(root, runs):
    for version, mac, linux in (("before", runs[0], runs[2]), ("after", runs[1], runs[3])):
        for theme in THEMES:
            mac_conditions(mac/theme, theme, STATES)
            for engine in ("swiftui", *ENGINES):
                desktop = engine in ("gpui", "swiftui")
                source = (mac if desktop else linux)/theme/engine
                states = NATIVE if engine == "swiftui" else STATES
                archive_files(source, root/version/theme/engine,
                              [*(s+".png" for s in states), "conditions.json" if desktop else "vulkan.txt"])
    mac, linux = runs[4:]
    for theme in THEMES:
        for engine in ("swiftui", *ENGINES):
            desktop = engine in ("swiftui", "gpui")
            states = bitmap["NATIVE_STOPS"] if engine == "swiftui" else bitmap["STOPS"]
            prefix = "" if desktop else "strength-"
            archive_files((mac if desktop else linux)/theme/engine, root/"coast"/theme/engine,
                          [*(prefix+s+".png" for s in states), "conditions.json" if desktop else "vulkan.txt"])


def circular_controls(before, after):
    """Compare the large circular positive controls on fresh matching Metal builds."""
    check_conditions = runpy.run_path(str(ROOT/"scripts/verify-contrast.py"))["conditions"]
    controls = runpy.run_path(str(ROOT/"scripts/verify-clear-rim.py"))
    names = sorted({actual for actual, _ in controls["SCENES"].values()} |
                   set(controls["CONTROLS"]) | {f"strength-{v:03}" for v in range(0, 101, 5)})
    result = {}
    for theme in THEMES:
        folders = (before/theme, after/theme)
        conditions = [check_conditions(f, theme, "standard") for f in folders]
        assert conditions[0] == conditions[1] and conditions[0][0]["scale"] == 2
        centers = [center_y(read_rgb(f, "backdrop"), read_rgb(f, "glass")) for f in folders]
        assert centers[0] == centers[1] == int(centers[0])
        cy = int(centers[0])
        box = (428, cy-96, 972, cy+96)
        hashes = {}
        for name in names:
            pair = []
            for folder in folders:
                with Image.open(folder/(name+".png")) as frame:
                    assert frame.width == 1400 and frame.height >= box[3]
                    pair.append(hashlib.sha256(frame.convert("RGB").crop(box).tobytes()).hexdigest())
            assert pair[0] == pair[1], (theme, name)
            hashes[name] = pair[0]
        result[theme] = dict(conditions=conditions[0][0], frames_per_run=conditions[0][1],
                             crop=box, matching_sha256=hashes)
    return result


def first_draw(root, source=None):
    """Classify the first light Linux Clear sample separately from settled optics."""
    result = {}
    for engine in ENGINES[1:]:
        folder = root/"first-draw"/engine
        if source:
            archive_files(source/engine, folder, [*(s+".png" for s in STATES), "vulkan.txt"])
            first = source/engine/"clear-first.png"
            if first.exists():
                copyfile(first, folder/"clear.png")
        actual = frames(folder, engine)
        expected = frames(root/"after/light"/engine, engine)
        for state in ("bare", "quarter", "regular", "frosted", "return"):
            np.testing.assert_array_equal(actual[state], expected[state])
        matches = [s for s in ("bare", "clear") if np.array_equal(actual["clear"], expected[s])]
        assert len(matches) == 1, engine
        result[engine] = matches[0]
    return {"delay_after_key_seconds": .45, "first_clear_sample": result}


def check_live(scores, expected):
    for target, bands in scores.items():
        for band, value in bands.items():
            assert value <= expected[target][band] + 1, (target, band, value, expected[target][band])


def coast(root, theme):
    old = bitmap["ARCHIVE"]/"strengths"
    result = {}
    for folder in (old/"after", root/"coast"):
        bitmap["strengths"](folder, theme)
    masks = bitmap["bitmap_masks"]()
    tile = np.s_[536:664, 768:1072]
    for engine in ENGINES:
        desktop = engine == "gpui"
        scale = 2 if desktop else int(engine[-1])
        prefix = "" if desktop else "strength-"
        sample = []
        for version, path in (("before", old/("after" if desktop else "linux")), ("after", root/"coast")):
            folder = path/theme/engine
            states = {s: read(folder/(prefix+s+".png"), scale, desktop) for s in bitmap["STOPS"]}
            np.testing.assert_array_equal(states["return"][tile], states["glass"][tile])
            native = read((old/"after" if version == "before" else path)/theme/"swiftui/clear.png", 2)
            result.setdefault(engine, {})[version] = {k: mae(states["clear"]-native, m) for k, m in masks.items()}
            sample.append(states)
        for state in ("glass", "three-quarter", "frosted", "return"):
            np.testing.assert_array_equal(sample[0][state][tile], sample[1][state][tile])
        for state in ("clear", "quarter"):
            assert mae(sample[0][state]-sample[1][state], masks["rim"]) > .5
        assert result[engine]["after"]["rim"] < result[engine]["before"]["rim"]
    return result


def grade(root):
    results = {}
    for theme in THEMES:
        rows = {}
        roots = [root/version/theme for version in ("before", "after")]
        for path in roots:
            mac_conditions(path, theme, STATES)
        refs = [frames(path/"swiftui", "swiftui") for path in roots]
        np.testing.assert_array_equal(refs[0]["mask"], refs[1]["mask"])
        for _, area, bands in tiles(refs[0]["mask"]):
            for state in NATIVE:
                for mask in bands.values():
                    assert mae(refs[0][state][area]-refs[1][state][area], mask) < .15, (theme, state)
        metal = [frames(path/"gpui", "gpui") for path in roots]
        for engine in ENGINES:
            if engine != "gpui":
                assert bitmap["adapter"](roots[0]/engine) == bitmap["adapter"](roots[1]/engine)
            runs = [frames(path/engine, engine) for path in roots]
            for state in ("bare", "regular", "frosted"):
                np.testing.assert_array_equal(runs[0][state], runs[1][state])
            for _, area, bands in tiles(refs[0]["mask"]):
                assert mae(runs[0]["quarter"][area]-runs[1]["quarter"][area], bands["rim"]) > .05
            for ref, run, model in zip(refs, runs, metal):
                check_stops(ref, run, model)
            scores = [check_chart(ref, run) for ref, run in zip(refs, runs)]
            for width, height in SIZES[:2]:
                keys = [f"{width}x{height}/{p}" for p in PATTERNS]
                assert sum(scores[1][k]["rim"] for k in keys) < sum(scores[0][k]["rim"] for k in keys)
            rows[engine] = dict(zip(("before", "after"), scores))
        results[theme] = {"chart": rows, "coast": coast(root, theme)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", type=Path)
    action.add_argument("--linux-run", nargs=2, metavar=("DIRECTORY", "THEME"))
    action.add_argument("--record", type=Path, nargs=6, metavar=("OLD_MAC", "NEW_MAC", "OLD_LINUX", "NEW_LINUX", "COAST_MAC", "COAST_LINUX"))
    action.add_argument("--first-draw", type=Path, metavar="LIGHT_LINUX_REPEAT")
    action.add_argument("--circular-controls", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    action.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.run or args.linux_run:
        expected = json.loads((args.archive/"results.json").read_text())
    if args.run:
        for theme in THEMES:
            path = args.run/theme
            mac_conditions(path, theme, STATES)
            ref, run = frames(path/"swiftui", "swiftui"), frames(path/"gpui", "gpui")
            check_stops(ref, run, frames(args.archive/"after"/theme/"gpui", "gpui"))
            scores = check_chart(ref, run)
            check_live(scores, expected[theme]["chart"]["gpui"]["after"])
            print(theme, scores)
    elif args.linux_run:
        path, theme = args.linux_run
        assert theme in THEMES
        ref = frames(args.archive/"after"/theme/"swiftui", "swiftui")
        metal = frames(args.archive/"after"/theme/"gpui", "gpui")
        for engine in ENGINES[1:]:
            run = frames(Path(path)/engine, engine)
            check_stops(ref, run, metal)
            scores = check_chart(ref, run)
            check_live(scores, expected[theme]["chart"][engine]["after"])
            print(engine, scores)
    elif args.first_draw:
        report = first_draw(args.archive, args.first_draw)
        (args.archive/"first-draw/results.json").write_text(json.dumps(report, indent=2)+"\n")
    elif args.circular_controls:
        controls = circular_controls(*args.circular_controls)
        (args.archive/"circular-controls.json").write_text(json.dumps(controls, indent=2)+"\n")
    else:
        if args.record:
            record(args.archive, args.record)
        result = grade(args.archive)
        report = args.archive/"results.json"
        if args.record:
            report.write_text(json.dumps(result, indent=2)+"\n")
        else:
            assert result == json.loads(report.read_text())
            assert first_draw(args.archive) == json.loads((args.archive/"first-draw/results.json").read_text())
        for theme in THEMES:
            print(theme, result[theme]["coast"])
