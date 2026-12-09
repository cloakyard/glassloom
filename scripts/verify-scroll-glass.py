#!/usr/bin/env python3
"""Register precise wheel motion from bare content and grade the glass independently."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/scroll-glass"
ROWS = [24, 120, 144, 176, 208, 232, 364, 396, 430, 468, 496, 528, 560, 584, 620, 652, 680]
AXES = {"h": [47, 78, 52, 63, 42, 87, 59, 77, 43, 52], "v": [31, 44, 24, 49, 37, 33, 38]}
RGB = np.array([[n >> 16, n >> 8 & 255, n & 255] for n in (
    0x34538b, 0xdc8d62, 0x408982, 0xf1ce81, 0x84456f, 0x63acc1, 0xb85053, 0x88a85d, 0x645789, 0xe4bca5)])
MATERIALS = ("clear", "regular", "frosted")
STOPS = [0, 20, 40, 60, 80]
ANCHORS = STOPS + [80, 0, 0]
SWEEP = [20, 40, 60, 80, 60, 40, 20, 0]
STAGES = ["start", "first", "far", "held", "back", "origin"]


def load_cut(folder, stem, count, height, width, pack):
    path = folder / (stem + ".png")
    if pack:
        raw = "frames" if stem == "scanlines" else "column"
        source = np.fromfile(folder / (raw + ".bgra"), np.uint8).reshape(count * height, width, 4)
        rgb = source[:, :, 2::-1].reshape(count if stem == "column" else count*height, -1, 3)
        Image.fromarray(rgb).save(path)
    with Image.open(path) as img:
        expected = (height, count) if stem == "column" else (width, height*count)
        assert img.mode == "RGB" and img.size == expected, path
        data = np.asarray(img)
    if pack:
        np.testing.assert_array_equal(data, rgb)
    return data.reshape(count, height, width, 3)


def position(strip, axis, scale):
    sizes = AXES[axis]
    pattern = np.repeat(RGB[:len(sizes)], np.array(sizes) * scale, axis=0)
    length = (520 if axis == "h" else 176) * scale
    assert strip.shape == (length, 3)
    # Window rounding and the test pointer can occupy the corners.
    lo, hi = 28*scale, length-4*scale
    strip = strip[lo:hi]
    # Locate the full exposed profile, preserving individual device pixels.
    for offset in range(80*scale+1):
        if abs(strip - pattern[lo+offset:hi+offset]).max() <= 3:
            return offset / scale
    raise AssertionError(f"Unregistered {axis} backdrop")


def positions(samples, axis, scale):
    cache = {}
    result = []
    for sample in samples:
        key = sample.tobytes()
        if key not in cache:
            cache[key] = position(sample, axis, scale)
        result.append(cache[key])
    return np.asarray(result)


def face(images, axis, index):
    # Three horizontal cuts away from the rim of the selected capsule.
    center = 200 + 320*index
    rows = (2, 3, 4) if axis == "h" else (10, 11, 12)
    return images[:, rows, center-88:center+88].astype(np.int16)


def lens_error(samples, anchors, offsets, label):
    distances = np.stack([abs(samples-ref).mean(axis=(1, 2, 3)) for ref in anchors], axis=1)
    measured = np.asarray(STOPS)[distances.argmin(axis=1)]
    assert np.array_equal(measured, offsets), ("stale lens", label, int((measured != offsets).sum()))
    return round(float(distances.min(axis=1).max()), 3)


def sweeps(values, pts, commands):
    seen, times = [], []
    previous = 0
    for value, t in zip(values, pts):
        if value != previous:
            seen.append(int(value))
            times.append(float(t))
            previous = value
    cursor = 0
    for item in seen:
        assert item in SWEEP[cursor:], ("out-of-order scroll", seen)
        cursor = SWEEP.index(item, cursor) + 1
    assert seen and seen[-1] == 0, ("failed to return", seen)
    report = {"positions": seen, "missing": len(SWEEP)-len(seen),
              "presentations_ms": [round(t-commands[0], 2) for t in times]}
    if seen == SWEEP:
        delays = np.asarray(times) - commands
        report["first_ms"] = round(float(delays[0]), 2)
        report["median_ms"] = round(float(np.median(delays)), 2)
    return report


def grade(folder, theme, app, pack):
    timeline = json.loads((folder / "timeline.json").read_text())
    assert timeline["rows"] == ROWS and timeline["scale"] == 2 and timeline["width"] == 1040
    assert timeline["window_height"] in ((704,) if app == "swiftui" else (768, 770))
    assert timeline["active"] and timeline["key"] and not any(timeline[key] for key in (
        "reduceMotion", "increaseContrast", "reduceTransparency"))
    assert timeline["appearance"] == ("NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua")
    events = timeline["commands"]
    assert len(events) == 48
    times = np.array([e["ms"] for e in events])
    pts = np.array(timeline["frames_ms"])
    assert np.isfinite(pts).all() and np.isfinite(times).all()
    assert np.all(np.diff(pts) > 0) and np.all(np.diff(times) > 0)
    rows = load_cut(folder, "scanlines", len(pts), len(ROWS), 1040, pack)
    column = load_cut(folder, "column", len(pts), 352, 1, pack)
    offsets = {"h": positions(rows[:, 0], "h", 2), "v": positions(column[:, :, 0], "v", 2)}
    held, report = {}, {"frames": len(pts)}
    for axis, base in (("h", 0), ("v", 24)):
        active = offsets[axis]
        idle = offsets["v" if axis == "h" else "h"]
        subset = events[base:base+24]
        assert [e["axis"] for e in subset] == [axis]*24
        assert [e["phase"] for e in subset] == ["anchor"]*8 + ["slow"]*8 + ["fast"]*8
        assert [e["offset"] for e in subset] == ANCHORS + SWEEP*2
        previous = 0
        for i, event in enumerate(subset):
            expected = previous - event["offset"] if previous != event["offset"] else (20 if previous == 0 else -20)
            assert event["delta"] == expected and event["x"] == 100+160*(i%3)
            assert event["y"] == (88 if axis == "h" else 264) and event["receiver"]
            previous = event["offset"]
        stop = times[24] if axis == "h" else np.inf
        selected = (pts >= (times[base] if base else -np.inf)) & (pts < stop)
        assert np.all(idle[selected] == 0), ("other viewport scrolled", axis)
        assert np.isin(active, STOPS).all(), ("unexpected offset", axis)
        indices = []
        for i, requested in enumerate(ANCHORS):
            index = np.flatnonzero(pts < times[base+i+1])[-1]
            assert active[index] == requested, ("anchor", folder, axis, i, active[index], requested)
            indices.append(index)
        held[axis] = rows[indices[:5]]
        lens = {}
        for i, material in enumerate(MATERIALS):
            samples = face(rows, axis, i)
            anchors = samples[indices[:5]]
            lens[material] = lens_error(samples, anchors, active, (folder, axis, material))
        r = {"max_mean_anchor_delta": lens}
        for phase, i, end in (("slow", 8, times[base+16]), ("fast", 16, stop)):
            selected = (pts >= times[base+i]) & (pts < end)
            r[phase] = sweeps(active[selected], pts[selected], times[base+i:base+i+8])
        report[axis] = r
    restored = [read_image(folder/f"{axis}-restored.png", 2, app == "gpui") for axis in AXES]
    for image in restored:
        assert position(image[24], "h", 2) == position(image[352:, 16], "v", 2) == 0
    # Exclude the window corners. Both stills include all six capsules.
    assert np.array_equal(restored[0][30:-30, 30:-30], restored[1][30:-30, 30:-30]), ("return", folder)
    return report, held


def compare(root, pack):
    result = {}
    for theme in ("light", "dark"):
        result[theme] = {}
        for order in ("forward", "reverse"):
            reports, held = {}, {}
            for app in ("swiftui", "gpui"):
                reports[app], held[app] = grade(root/theme/order/app, theme, app, pack)
            reports["mean_rgb_error"] = {axis: {
                name: round(float(abs(face(held["swiftui"][axis], axis, i) - face(held["gpui"][axis], axis, i)).mean()), 3)
                for i, name in enumerate(MATERIALS)} for axis in AXES}
            result[theme][order] = reports
    return result


def read_image(path, scale, metal=False):
    with Image.open(path) as img:
        assert img.width == 520*scale and img.height in ([384*scale, 385*scale] if metal else [352*scale]), path
        rgb = img.convert("RGB")
        if "icc_profile" in img.info:
            rgb = ImageCms.profileToProfile(rgb, ImageCms.getOpenProfile(io.BytesIO(img.info["icc_profile"])),
                                          ImageCms.createProfile("sRGB"))
        top = 32*scale if metal else 0
        return np.asarray(rgb.crop((0, top, 520*scale, top+352*scale)))


def linux(root, theme, reference):
    _, native = grade(reference/theme/"forward/swiftui", theme, "swiftui", False)
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            folder = root/name
            assert "llvmpipe" in (folder/"vulkan.txt").read_text().lower()
            result = {}
            for axis in AXES:
                perpendicular = read_image(folder/f"{axis}-across.png", scale)
                assert position(perpendicular[12*scale], "h", scale) == 0
                assert position(perpendicular[176*scale:, 8*scale], "v", scale) == 0
                frames = [read_image(folder/f"{axis}-{stage}.png", scale) for stage in STAGES]
                h = [position(im[12*scale], "h", scale) for im in frames]
                v = [position(im[176*scale:, 8*scale], "v", scale) for im in frames]
                active, idle = (h, v) if axis == "h" else (v, h)
                assert idle == [0]*6 and active[0] == active[-1] == 0 and active[2:4] == [80,80]
                assert 0 < active[1] <= 80 and active[4] == 80-active[1], (name, axis, active)
                # Compare the identical endpoints against native anchors. The notch
                # distance can differ across systems and is reported in logical pixels.
                images = np.stack(frames)
                if scale == 1:
                    images = images.repeat(2, axis=1).repeat(2, axis=2)
                row_samples = images[:, ROWS]
                assert np.array_equal(images[0, 40:-16], images[-1, 40:-16]), ("restoration", name, axis)
                assert np.array_equal(images[2, 40:-16], images[3, 40:-16]), ("upper clamp", name, axis)
                stationary = slice(352, 688) if axis == "h" else slice(40, 352)
                assert np.all(images[:, stationary] == images[0, stationary]), ("sibling", name, axis)
                errors = {}
                for i, material in enumerate(MATERIALS):
                    sample = face(row_samples, axis, i)[[0,2]]
                    ref = face(native[axis], axis, i)[[0,4]]
                    assert float(((sample[1]-sample[0]).astype(float)*(ref[1]-ref[0])).mean()) > 0
                    errors[material] = round(float(abs(sample-ref).mean()), 3)
                result[axis] = {"offsets_pt": active, "perpendicular_pt": 0, "endpoint_mean_rgb_error": errors}
            results[name] = result
    return results


DIRECTIONS = [
    ("along", -20, 0, 100), ("across", 0, -20, 260),
    ("mostly-across", -8, -32, 420), ("mostly-along", -32, -8, 260),
    ("opposed", -16, 24, 100), ("across-bare", 0, -20, 12),
    ("aligned-by-one", -20, -19, 420), ("across-by-one", -19, -20, 260),
    ("tied", -20, -20, 100), ("opposed-tie", -20, 20, 100),
]


def axis_cuts(folder, app, events, pack):
    files = [folder/"horizontal.png", folder/"vertical.png"]
    if pack:
        h, v = [], []
        for event in events:
            img = read_image(folder/f"{event['axis']}-{event['stage']}.png", 2, app == "gpui")
            h.append(img[24])
            v.append(img[352:, 16])
        for path, rows in zip(files, (h, v)):
            Image.fromarray(np.stack(rows)).save(path)
    result = []
    for path, length in zip(files, (1040, 352)):
        with Image.open(path) as img:
            assert img.mode == "RGB" and img.size == (length, len(events))
            result.append(np.asarray(img))
    return result


def axes(root, pack, before=False):
    result = {}
    for theme in (("light",) if before else ("light", "dark")):
        windows = {}
        cases = DIRECTIONS[:6] if before else DIRECTIONS
        for app in ("swiftui", "gpui"):
            folder = root/theme/"forward"/app
            info = json.loads((folder/"input.json").read_text())
            assert info["scale"] == 2 and info["key"] and info["active"]
            assert info["appearance"] == ("NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua")
            assert not any(info[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
            events = info["events"]
            assert len(events) == len(cases)*4
            h, v = axis_cuts(folder, app, events, pack)
            hops = np.stack([positions(h, "h", 2), positions(v, "v", 2)], axis=1)
            if not before:
                for i, event in enumerate(events):
                    name = f"{event['axis']}-{event['stage']}"
                    if name in ("h-across", "h-mostly-along", "v-mostly-along"):
                        image = read_image(folder/(name + ".png"), 2, app == "gpui")
                        np.testing.assert_array_equal(image[24], h[i])
                        np.testing.assert_array_equal(image[352:, 16], v[i])
            offsets = {}
            for lane, axis in enumerate(AXES):
                readings = {}
                for i, (stage, along, across, x) in enumerate(cases):
                    n = 2 * (lane*len(cases)+i)
                    for j, (label, a, b) in enumerate([(stage, along, across), (stage+"-return", 200, 0)]):
                        event = events[n+j]
                        assert (event["axis"], event["stage"], event["x"], event["y"]) == (axis, label, x, 88+176*lane)
                        assert (event["dx"], event["dy"]) == ((a,b) if lane == 0 else (b,a))
                        assert event["receiver"]
                    assert hops[n, 1-lane] == 0 and not hops[n+1].any(), ("sibling or return", folder, stage)
                    readings[stage] = hops[n, lane]
                offsets[axis] = readings
            windows[app] = offsets
        diffs = [axis+"-"+stage for axis in AXES for stage, *_ in cases
                 if windows["gpui"][axis][stage] != windows["swiftui"][axis][stage]]
        if not before:
            assert not diffs, ("wheel routing differs", theme, diffs)
        result[theme] = {**windows, "compared": 2*len(cases), "mismatches": diffs}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--linux", choices=("light", "dark"))
    variant.add_argument("--axes", action="store_true")
    variant.add_argument("--before", action="store_true")
    parser.add_argument("--reference", type=Path, default=ROOT/"mac")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--pack", action="store_true")
    modes.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.axes or args.before:
        report = axes(args.root, args.pack, args.before)
    elif args.linux:
        report = linux(args.root, args.linux, args.reference)
    else:
        report = compare(args.root, args.pack)
    output = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == report, output
    else:
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("Registered wheel offsets and glass faces:", args.root)
