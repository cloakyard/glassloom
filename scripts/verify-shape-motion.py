#!/usr/bin/env python3
"""Grade the presented phase of each lens independently of the exposed backdrop."""
import argparse
import importlib.util
from itertools import groupby
import json
from pathlib import Path

import numpy as np
from PIL import Image

STUDY = Path(__file__).resolve().parents[1] / "evidence/interaction/shapes"
ROWS = [24, 65, 128, 148, 344, 576]
OFFSETS = [-40, -20, 0, 20, 40]
SWEEP = [1, 2, 3, 4, 3, 2, 1, 0]
ANCHORS = [0, 1, 2, 3, 4, 0]
COLORS = [((44,) * 3, (178,) * 3), ((146, 50, 116), (226, 157, 45)),
          ((31, 92, 117), (233, 223, 207))]
# Horizontal cuts strictly inside each visible region, in native 2× pixels.
CUTS = {"panel_rim": (1, -55, 56), "panel_face": (2, -100, 78),
        "compact_face": (4, -65, 66)}


def frames(folder, timeline, pack=False):
    count = len(timeline["frames_ms"])
    shape = count, len(ROWS), 1040, 3
    path = folder / "scanlines.png"
    if pack:
        bgra = np.fromfile(folder / "frames.bgra", dtype=np.uint8).reshape(*shape[:-1], 4)
        rgb = bgra[..., 2::-1].reshape(-1, 1040, 3)
        Image.fromarray(rgb).save(path)
    with Image.open(path) as im:
        assert im.mode == "RGB" and im.size == (1040, count * len(ROWS)), path
        result = np.asarray(im).reshape(shape)
    if pack:
        np.testing.assert_array_equal(result.reshape(rgb.shape), rgb)
    return result.astype(np.int16)


def phase_from_backdrop(images):
    phases = []
    for col, (left, right) in enumerate(COLORS):
        center = 200 + col * 320
        exposed = images[:, 0, center-122:center+122]
        splits = (np.array(OFFSETS) * 2 + 122)[:, None, None]
        templates = np.where(np.arange(244)[None, :, None] < splits, left, right)
        errors = abs(exposed[:, None] - templates).max(axis=(2, 3))
        assert np.all(errors.min(axis=1) <= 3), ("exposed backdrop", col)
        phases.append(errors.argmin(axis=1))
    assert np.all(np.asarray(phases) == phases[0]), "backdrops out of phase"
    return phases[0]


def sweep_result(sequence):
    observed = [int(v) for v, _ in groupby(sequence)]
    if observed and observed[0] == 0:
        observed.pop(0)  # A repeat of the preceding resting frame.
    cursor = 0
    for step in observed:
        assert step in SWEEP[cursor:], ("out of order", observed)
        cursor = SWEEP.index(step, cursor) + 1
    assert observed and observed[-1] == 0, ("failed to restore", observed)
    return {"observed": observed, "missing": len(SWEEP) - len(observed)}


def grade(folder, theme, app, pack=False):
    time = json.loads((folder / "timeline.json").read_text())
    assert time["rows"] == ROWS and time["width"] == 1040 and time["scale"] == 2
    assert time["key"] and time["active"] and not any(time[k] for k in (
        "increaseContrast", "reduceTransparency", "reduceMotion")), folder
    assert time["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert time["window_height"] in ((704,) if app == "swiftui" else (768, 770))
    assert [e["step"] for e in time["commands"]] == ANCHORS + SWEEP * 2
    assert [e["phase"] for e in time["commands"]] == ["anchor"] * 6 + ["slow"] * 8 + ["fast"] * 8
    commands = np.asarray([e["ms"] for e in time["commands"]])
    pts = np.asarray(time["frames_ms"])
    assert np.isfinite(commands).all() and np.isfinite(pts).all()
    assert np.all(np.diff(commands) > 0) and np.all(np.diff(pts) > 0)
    images = frames(folder, time, pack)
    phases = phase_from_backdrop(images)
    # Last matching frame during each long hold. Require the frame at the end
    # of the hold to show the requested offset, including the initial return.
    indices = []
    for i, step in enumerate(ANCHORS):
        valid = np.flatnonzero((pts >= (commands[i] if i else -np.inf)) & (pts < commands[i+1]))
        assert len(valid) and phases[valid[-1]] == step, ("unsettled anchor", folder, step)
        indices.append(valid[-1])
    anchors = images[indices[:5]]
    sweeps = {}
    for name, first, stop in (("slow", 6, commands[14]), ("fast", 14, np.inf)):
        selected = (pts >= commands[first]) & (pts < stop)
        times = pts[selected] - commands[first]
        steps = phases[selected]
        result = sweep_result(steps)
        previous = 0
        changes = []
        for step, ms in zip(steps, times):
            if step != previous:
                changes.append({"ms": round(float(ms), 2), "offset_pt": OFFSETS[step]})
                previous = step
        result["presentations"] = changes
        sweeps[name] = result
    max_delta = {}
    worst_stationary = 0
    for col, center in enumerate((200, 520, 840)):
        # The trailing 24 pt of the original panel must show bare backdrop.
        for row in [1, 2]:
            assert np.max(abs(images[:, row, center+80:center+128]
                              - images[:, 0, center+80:center+128])) <= 1, ("clip leak", folder, col)
        assert np.max(abs(images[:, 3, center-96:center+128] - [49, 145, 93])) <= 1, ("foreground", folder)
        static = images[:, 5, center-90:center+90]
        worst_stationary = max(worst_stationary, int(abs(static-static[0]).max()))
        for band, (row, lo, hi) in CUTS.items():
            samples = images[:, row, center+lo:center+hi]
            references = anchors[:, row, center+lo:center+hi]
            scores = abs(samples[:, None] - references).mean(axis=(2, 3))
            assert np.all(scores.argmin(axis=1) == phases), ("stale glass", folder, col, band)
            max_delta[band] = max(max_delta.get(band, 0), round(float(scores.min(axis=1).max()), 3))
    assert worst_stationary <= 8, ("stationary lens", folder, worst_stationary)
    return {"frames": len(images), "lens_phase_checks": len(images) * 3 * len(CUTS),
            "sweeps": sweeps, "max_mean_return_delta": max_delta,
            "stationary_max_delta": worst_stationary}, anchors


def still_reader():
    spec = importlib.util.spec_from_file_location("shape_stills", Path(__file__).with_name("verify-shapes.py"))
    stills = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stills)
    return stills


def clipped_pixels(image, original):
    """Check both sides of the vertical cut and the opaque stripe in a full still."""
    visible = []
    for center in (200, 520, 840):
        for ys in (slice(64, 144), slice(152, 192)):
            outside = slice(center+80, center+128)
            assert abs(image[ys, outside] - image[24, outside]).max() <= 1, "clip leak"
            inside = slice(center-128, center+80)
            visible.append(abs(image[ys, inside] - original[ys, inside]).ravel())
        assert abs(image[144:152, center-96:center+128] - [49, 145, 93]).max() <= 1, "foreground"
    error = np.concatenate(visible)
    return float(error.mean()), int(error.max())


def grade_clips(folder, original_folder, scale, native, stills):
    images = np.stack([stills.read(folder / f"step-{i}.png", scale) for i in range(6)])
    rows = images[:, ROWS]
    assert np.array_equal(phase_from_backdrop(rows), ANCHORS), folder
    assert np.array_equal(images[0], images[-1]), ("failed to restore", folder)
    assert np.array_equal(images[0:1, 476:672].repeat(6, axis=0), images[:, 476:672])
    by_band = {band: [] for band in CUTS}
    for i, image in enumerate(images):
        original = stills.read(original_folder / f"shift-{i}.png", scale)
        assert clipped_pixels(image, original) == (0, 0), ("resized glass", folder, i)
    for center in (200, 520, 840):
        for band, (row, lo, hi) in CUTS.items():
            actual = rows[:5, row, center+lo:center+hi]
            expected = native[:, row, center+lo:center+hi]
            for a, b in zip(np.diff(actual, axis=0), np.diff(expected, axis=0)):
                assert float((a.astype(float) * b).mean()) > 0, ("lens response", band, folder)
            by_band[band].append(float(abs(actual-expected).mean()))
    return {"positions": len(images), "restored": True, "visible_pixels_unchanged": True,
                    "anchor_mean_rgb_error": {b: round(float(np.mean(v)), 3) for b, v in by_band.items()}}


def linux(root, theme, reference):
    stills = still_reader()
    _, native = grade(reference / theme / "swiftui", theme, "swiftui")
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            folder = root / name
            assert "llvmpipe" in (folder / "vulkan.txt").read_text().lower()
            report[name] = grade_clips(folder, STUDY / "linux" / theme / name, scale, native, stills)
    return report


def buffering(root, reference, pack=False):
    report = {}
    stills = still_reader()
    for theme in ("light", "dark"):
        _, native = grade(reference / theme / "swiftui", theme, "swiftui")
        original = stills.read(STUDY / theme / "gpui/shift-0.png", 2, True)
        report[theme] = {}
        for order in ("forward", "reverse"):
            pair, held = {}, {}
            for limit in ("3", "2"):
                folder = root / theme / order / limit
                timeline = json.loads((folder / "timeline.json").read_text())
                assert timeline["drawable_limit"] == int(limit), folder
                run, anchors = grade(folder, theme, "gpui", pack)
                held[limit] = anchors
                mean, _ = clipped_pixels(stills.read(folder / "restored.png", 2, True), original)
                assert mean <= .5, ("visible shape changed", folder, mean)
                commands = [event["ms"] for event in timeline["commands"] if event["phase"] == "fast"]
                fast = run["sweeps"]["fast"]
                timings = {}
                if fast["observed"] == SWEEP:
                    delays = [s["ms"] - (ms - commands[0]) for s, ms in zip(fast["presentations"], commands)]
                    timings = {"first_ms": round(delays[0], 2), "median_ms": round(float(np.median(delays)), 2),
                               "last_ms": round(delays[-1], 2)}
                pair[limit] = {"frames": run["frames"], "sweeps": run["sweeps"], "fast_command_to_capture": timings,
                               "lens_phase_checks": run["lens_phase_checks"],
                               "panel_face_error": round(float(np.mean([abs(anchors[:, 2, x-100:x+78]
                                   - native[:, 2, x-100:x+78]).mean() for x in (200, 520, 840)])), 3)}
            pair["max_anchor_difference"] = int(abs(held["3"] - held["2"]).max())
            report[theme][order] = pair
    return report


def compare(root, pack=False):
    report = {}
    for theme in ("light", "dark"):
        reports, anchors = {}, {}
        for app in ("swiftui", "gpui"):
            reports[app], anchors[app] = grade(root / theme / app, theme, app, pack)
            stills = still_reader()
            metal = app == "gpui"
            restored = stills.read(root / theme / app / "restored.png", 2, metal)
            stills.check_backdrop(restored, -40)
            original = stills.read(STUDY / theme / app / "shift-0.png", 2, metal)
            mean, maximum = clipped_pixels(restored, original)
            assert mean <= (0.5 if metal else 4), ("visible shape changed", theme, app, mean)
            reports[app]["unclipped_visible_error"] = {"mean": round(mean, 3), "max": maximum}
        delta = abs(anchors["gpui"] - anchors["swiftui"])
        reports["anchor_mean_rgb_error"] = {
            key: round(float(np.mean([delta[:, row, x+lo:x+hi].mean() for x in (200, 520, 840)])), 3)
            for key, (row, lo, hi) in CUTS.items()}
        report[theme] = reports
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--linux", choices=["light", "dark"])
    variant.add_argument("--buffers", action="store_true")
    parser.add_argument("--reference", type=Path,
                        default=STUDY / "motion/mac")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pack", action="store_true", help="encode the recorded BGRA rows as lossless RGB")
    mode.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.buffers:
        report = buffering(args.root, args.reference, args.pack)
    elif args.linux:
        report = linux(args.root, args.linux, args.reference)
    else:
        report = compare(args.root, args.pack)
    output = args.root / "results.json"
    if args.check_recorded:
        assert report == json.loads(output.read_text()), output
    else:
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if args.buffers:
        for theme, orders in report.items():
            for order, pair in orders.items():
                print(theme, order, "buffers 3 and 2", [pair[n]["fast_command_to_capture"] for n in ("3", "2")])
        raise SystemExit(0)
    if args.linux:
        print(args.linux, "clipping, foreground and restoration passed on", ", ".join(report))
        raise SystemExit(0)
    for theme, pair in report.items():
        for app in ("swiftui", "gpui"):
            entry = pair[app]
            print(theme, app, entry["frames"], "frames;", entry["lens_phase_checks"], "phase checks;",
                  entry["sweeps"]["fast"]["missing"], "fast positions missing")
