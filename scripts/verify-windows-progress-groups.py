"""Grade Windows indicators, waiting cycles and circular toolbars against native SwiftUI captures."""
import argparse
import csv
from io import BytesIO
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image, ImageCms
from indicator_motion import period, sampling_issue
from fixture import read_rgb
from toolbar_metrics import bridge, face_mask, lane, specimen

SCRIPTS = Path(__file__).resolve().parent
EVIDENCE = SCRIPTS.parent / "evidence/interaction"
INDICATORS = runpy.run_path(str(SCRIPTS / "verify-indicators.py"))
TIMED = runpy.run_path(str(SCRIPTS / "verify-timed.py"))
ACTIVITY = runpy.run_path(str(SCRIPTS / "verify-activity.py"))
LEVELS, BOXES = INDICATORS["LEVELS"], INDICATORS["BOXES"]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def observations(folder, title, size, states):
    rows = read_json(folder / "observations.json")["states"]
    assert [row["state"] for row in rows] == list(states), folder
    assert len({row["window"] for row in rows}) == 1, folder
    for row in rows:
        assert (row["title"], row["size"], row["dpi"], row["windows"], row["translation_px"]) == (
            title, size, 96, 1, [0, 0]), row
    return {row["state"]: row["automation"] for row in rows}


def check_ranges(tree, percent, busy=False):
    nodes = {n["name"]: n for n in tree["controls"] if n["role"] == "ProgressBar"}
    assert nodes.keys() == BOXES.keys(), nodes
    for name, node in nodes.items():
        assert node["enabled"] and tree["focused"] != node, node
        if busy and name in ("Download", "Sync"):
            assert "range" not in node, node
        else:
            v = node["range"]
            assert v["min"] == 0 and v["max"] == 1 and v["readOnly"], node
            assert abs(v["value"] - percent / 100) < 1e-6, node


def swiftui_srgb(folder, name):
    # Window screenshots carry the Mac display profile. DWM returns the fixture's
    # sRGB buffer. Convert before averaging the four native pixels per logical point.
    with Image.open(folder / (name + ".png")) as im:
        profile = BytesIO(im.info["icc_profile"])
        rgb = ImageCms.profileToProfile(im.convert("RGB"), profile, ImageCms.createProfile("sRGB"), outputMode="RGB")
        return np.asarray(rgb, dtype=np.int16)


def downsample(pixels):
    h, w, channels = pixels.shape
    return pixels.reshape(h // 2, 2, w // 2, 2, channels).mean(axis=(1, 3))


def grade_timers(folder, theme):
    ref = EVIDENCE / "timed/active" / theme / "swiftui"
    conditions, reference, metrics, _ = TIMED["mac"](ref, theme)
    assert conditions["key"]
    states = ("initial", "known", "up", "down", "stepped", "stepped-again", "stepped-third", "interrupt", "idle")
    rows = observations(folder, "Glass indicators", [360, 340], states)
    for name, level in (("initial", 50), ("known", 25), ("interrupt", 50), ("idle", 50)):
        check_ranges(rows[name], level)
    report = {}
    for name in ("up", "down", "stepped", "stepped-again", "stepped-third", "idle"):
        with np.load(folder / (name + ".npz"), allow_pickle=False) as recording:
            times, bars, wheels = [recording[k] for k in ("ms", "bar", "wheel")]
        assert bars.shape == (len(times), 8, 240, 3) and wheels.shape == (len(times), 32, 32, 3)
        assert (np.diff(times) > 0).all() and np.diff(times).max() < 180
        widths = TIMED["width"](bars[:, 4], 1)
        if name == "idle":
            assert np.ptp(widths) == 0 and abs(widths[0] - 119) <= 1 and np.ptp(times) >= 2400
            assert np.ptp(wheels, axis=0).max() == 0
            report[name] = dict(heldWidthPt=float(widths[0]), durationMs=round(float(np.ptp(times))))
            continue
        # A timer changes progress only. Its circular style stays indeterminate, even at the endpoint.
        tree = rows[name]
        nodes = {n["name"]: n for n in tree["controls"] if n["role"] == "ProgressBar"}
        assert nodes.keys() == BOXES.keys() and "range" not in nodes["Sync"], nodes
        for label in ("Download", "Capacity", "Reserve"):
            value = nodes[label]["range"]
            assert value["readOnly"] and value["min"] == 0 and value["max"] == 1
            expected = (0 if name == "down" else 1) if label == "Download" else .25
            assert value["value"] == expected, (folder, name, label, value)
        if name.startswith("stepped"):
            # Discard the last pre-command picture if DWM returned it while the input was in flight.
            steps = np.unique(widths[times >= 100])
            assert len(steps) == 5 and np.max(abs(steps - [4, 59, 119, 179, 239])) <= 1, steps
            assert np.ptp(wheels[times >= 100], axis=0).max() == 0
            report[name] = dict(widthsPt=steps.tolist())
            continue
        pos, settle = TIMED["travel"](times, widths, name == "down")
        error = float(abs(pos - reference[name]).mean())
        angles = np.arange(8)*np.pi/4
        spokes = wheels[:, np.rint(16-11*np.cos(angles)).astype(int), np.rint(16+11*np.sin(angles)).astype(int), 0]
        mask = times > 100
        spin = period(times[mask], spokes[mask].astype(float), 650, 950)
        assert error < 8 and abs(spin - 800) <= 25, (name, error, spin)
        report[name] = dict(settleMs=settle, spinnerMs=spin, meanWidthErrorPt=round(error, 3),
                            swiftuiSettleMs=metrics[name]["settleMs"])
    return report


def grade_indicators(folder, theme):
    phases = ("known", "waiting", "reduced", "resume", "half", "restart", "finished")
    names = [f"frame-{i}" for i in range(len(LEVELS))]
    rows = observations(folder, "Glass indicators", [360, 340], ["initial", *names, *phases])
    native, _ = INDICATORS["frames"](EVIDENCE / "indicators" / theme / "swiftui", theme, 2, "swiftui", swiftui_srgb)
    windows = {name: [] for name in BOXES}
    check_ranges(rows["initial"], 50)
    for state, level in zip(names, LEVELS, strict=True):
        check_ranges(rows[state], level)
        frame = read_rgb(folder, state)
        assert frame.shape == (340, 360, 3)
        for name, (x, y, w, h) in BOXES.items():
            windows[name].append(frame[y:y+h, x:x+w])
    comparisons = INDICATORS["compare"](native, windows, 1, False)
    for name, crops in windows.items():
        assert all(np.array_equal(crops[0], crops[i]) for i in (8, 11)), name
        errors = [round(float(np.abs(downsample(a) - b).mean()), 3)
                  for a, b in zip(native[name], crops, strict=True)]
        assert max(errors) < {"Download": 2, "Sync": 6, "Capacity": 2, "Reserve": 3}[name], (name, errors)
        comparisons[name]["rgbMAE"] = errors
    motion = {}
    native_motion = read_json(EVIDENCE / "activity/results.json")[theme]["swiftui"]
    for phase in phases:
        moving = phase in ACTIVITY["MOVING"]
        check_ranges(rows[phase], ACTIVITY["LEVELS"][phase], moving or phase == "reduced")
        ACTIVITY["picture"](folder, phase, phase, 1)
        if not moving and phase != "reduced":
            continue
        with np.load(folder / (phase + ".npz"), allow_pickle=False) as frames:
            times, bars, wheels = [frames[key] for key in ("ms", "bar", "wheel")]
        assert len(times) >= 8 and np.all(np.diff(times) > 0)
        assert bars.shape == (len(times), 8, 240, 3) and wheels.shape == (len(times), 32, 32, 3)
        change = [int(np.ptp(a, axis=0).max()) for a in (bars, wheels)]
        assert min(change) > 20 if moving else max(change) == 0, (phase, change)
        motion[phase] = dict(samples=len(times), spanMs=round(float(np.ptp(times)), 1),
                             maxSampleGapMs=round(float(np.diff(times).max()), 1), barAndWheelChange=change)
        if phase == "waiting":
            rejected = folder / "waiting-rejected.npz"
            if rejected.exists():
                with np.load(rejected, allow_pickle=False) as first:
                    issue = sampling_issue(first["ms"])
                assert issue, "A complete waiting recording must never be replaced"
                motion[phase]["rejectedTake"] = issue
            angle = np.arange(8) * np.pi / 4
            spokes = wheels[:, np.rint(16-11*np.cos(angle)).astype(int),
                            np.rint(16+11*np.sin(angle)).astype(int), 0].astype(float)
            cycles = ACTIVITY["motion"](times, bars[:, 4, ::3, 0].astype(float), spokes, theme == "dark")
            motion[phase].update(cycles, swiftuiBarMs=native_motion["barMs"], swiftuiSpinnerMs=native_motion["spinnerMs"])
    return dict(dpi=96, colorSpace="sRGB", levels=LEVELS, comparisons=comparisons, motion=motion, timers=grade_timers(folder / "timed", theme),
                automation="Four named read-only ranges; waiting progress omits RangeValue.")


def group_states(pair):
    if pair:
        return {"joined": 8, "empty-bridge": 8, "closing-4": 4, "closing-0": 0,
                **{f"opening-{v}": v for v in range(4, 33, 4)},
                **{f"return-{v}": v for v in range(28, 7, -4)}}
    return {"joined": -8, **{f"gap-{v}": v for v in (-4, 0, 4, 8)}, "cancel-drag": 8, "reentered": 12, "back-to-overlap": 8, "overlap-hit": 12, "reset": -8}


def inspect_group(frame, sizes, gaps, cy, scale):
    cx = frame.shape[1] // 2
    centers, joins = lane(sizes, gaps, scale)
    # Measure the white glyphs independently of the glass silhouette and provider bounds.
    for offset in centers:
        patch = frame[cy-5*scale:cy+5*scale, cx+offset-5*scale:cx+offset+5*scale]
        ys, xs = np.where(patch.min(axis=2) >= 245)
        assert len(xs) and max(abs(xs.mean()+.5-5*scale), abs(ys.mean()+.5-5*scale)) <= 1, (gaps, offset)
    mask = face_mask(frame, frame[cy, 8], cx, cy, cx+centers[0], max(sizes), scale, 96)
    return mask, [float(bridge(mask, scale, j)) for j in joins]


def grade_layout(folder, theme, layout):
    pair, vertical = layout == "pair", layout == "vertical"
    native = (EVIDENCE / "groups" if pair else EVIDENCE / "gaps" / layout) / theme / "swiftui"
    conditions = read_json(native / "conditions.json")
    assert conditions["key"] and conditions["scale"] == 2 and conditions["dark"] == (theme == "dark")
    assert not any(conditions[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    sizes = (44, 44) if pair else (36, 60, 44)
    names = ["Decrease", "Increase"] if pair else ["Decrease", "Reset", "Increase"]
    # Native click counters distinguish an outside release, re-entry and overlap ownership.
    with (SCRIPTS.parent / "reference/groups/pointers.csv").open() as handle:
        probes = [r for r in csv.DictReader(handle) if r["layout"] == ("pair" if pair else "uneven")]
    counts = [0] * len(names)
    assert len(probes) == len(conditions["actions"])
    for probe, native_counts in zip(probes, conditions["actions"], strict=True):
        if probe["action"] != "-":
            counts[names.index(probe["action"])] += 1
        assert counts == native_counts, (native, probe)
    states = group_states(pair)
    trees = observations(folder, "Glass toolbar", [320, 320 if vertical else 200], states)
    results = {}
    first = None
    for name, gap in states.items():
        buttons = [n for n in trees[name]["controls"] if n["role"] == "Button" and n["name"] in names]
        assert sorted(n["name"] for n in buttons if n["enabled"]) == sorted(names), (folder, name, buttons)
        frame = read_rgb(folder, name)
        if vertical:
            frame = frame.swapaxes(0, 1)
        gaps = (gap,) if pair else (gap, -gap)
        mask, heights = inspect_group(frame.astype(float), sizes, gaps, frame.shape[0] // 2, 1)
        results[name] = dict(gapsPt=gaps, bridgePt=heights)
        if name == "joined":
            first = mask
        if name == "cancel-drag":
            assert results["gap-8"]["bridgePt"] == heights
        if name in ("reset", "empty-bridge", "return-8"):
            assert np.array_equal(first, mask), (folder, name)
        if pair:
            ref = f"approach-{gap}" if gap else "touching"
        elif gap in (-8, 8):
            ref = "hit-first" if gap < 0 else "hit-last"
        else:
            continue
        a = specimen(native / (ref + ".png"))
        if vertical:
            a = a.swapaxes(0, 1)
        refmask, reference = inspect_group(a, sizes, gaps, 400 if pair else 240, 2)
        # Compare at one logical pixel per point; native bridge heights retain 0.5 pt steps.
        refmask = downsample(refmask[..., None])[..., 0] >= .5
        overlap = float((mask & refmask).sum() / (mask | refmask).sum())
        results[name].update(swiftuiFrame=ref, swiftuiBridgePt=reference, faceOverlap=round(overlap, 4))
        assert overlap >= .94 and max(abs(a-b) for a, b in zip(reference, heights)) <= 3, (folder, name, results[name])
    return dict(diametersPt=sizes, spacingPt=32, states=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    for study in ("indicators", "groups"):
        folder = args.capture / f"{study}-{args.theme}" if args.capture else EVIDENCE / study / "windows" / args.theme
        report = (grade_indicators(folder, args.theme) if study == "indicators" else
                  {layout: grade_layout(folder / layout, args.theme, layout) for layout in ("pair", "horizontal", "vertical")})
        result = json.dumps(report, indent=2, allow_nan=False) + "\n"
        path = folder / "results.json"
        if args.check_recorded:
            assert read_json(path) == json.loads(result), path
        else:
            path.write_text(result)
        print(study, args.theme, "passed", path)
