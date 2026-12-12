"""Compare a 2× Stripes sweep with the recorded SwiftUI toolbar."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scroll_metrics import Recording, stripe_positions
from stripe_metrics import displacement_profile, mae

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/refraction"
STUDY = ROOT / "evidence/linux/calibration/stripes"
PAPER = np.array([[55, 83, 136], [230, 162, 68]])
EDGE = STUDY.parent / "group-edge"
OFFSETS = np.arange(0, 33, 2)
EVERY_POINT = np.arange(33)


def bands(path, theme):
    with Image.open(path) as image:
        window = np.asarray(image.convert("RGB"))
    if window.shape[1] < 1048 or window.shape[0] < 3*128:
        raise ValueError("Expected the full 2× window")
    if (window[12, 12].mean() < 128) != (theme == "dark"):
        raise ValueError("Window appearance differs from the selected reference")
    # At 2× the left column has a fixed 48 px inset. Locate its rows
    # independently of the window height and host font metrics.
    paper = (abs(window[:, 48, None] - PAPER) <= 1).all(axis=2).any(axis=1)
    edges = np.flatnonzero(np.diff(np.r_[False, paper, False]))
    if not np.all(edges[1::2] - edges[::2] == 128):
        raise ValueError("Expected unobscured 2× stripes")
    return window, edges[::2]


def read_grid(path, theme):
    window, rows = bands(path, theme)
    if len(rows) != 6 or not np.all(np.diff(rows) == 144):
        raise ValueError("Expected six rows of unobscured 2× stripes in Sweep")
    return np.stack([window[y:y+128, x:x+320] for y in rows for x in (48, 388, 728)][:17])


def playback_tiles(directory, theme, offsets=OFFSETS, *, prefix=""):
    """Preserve all three rows without scaling or resampling."""
    sequence = []
    first = None
    for offset in offsets:
        window, rows = bands(directory / f"{prefix}{offset:02}.png", theme)
        if len(rows) != 3 or (first is not None and not np.array_equal(first, rows)):
            raise ValueError("Keep all three playback lanes at the same position")
        first = rows
        sequence.append([window[y:y+128, 48:368] for y in rows])
    return np.array(sequence)


def profile(frames, reverse=False):
    if frames.shape not in ((17, 128, 320, 3), (33, 128, 320, 3)):
        raise ValueError("Expected 16 or 32 positions and a return")
    offsets = EVERY_POINT if len(frames) == 33 else OFFSETS
    expected = -offsets if reverse else offsets
    try:
        actual = stripe_positions(frames)
    except AssertionError as error:
        raise ValueError("Mismatched exposed stripe phase") from error
    if not np.array_equal(actual, expected):
        raise ValueError("Wrong stripe order or missing return")
    bare = frames[:, 4]
    if np.max(abs(bare - PAPER[(bare[..., 0] > 150).astype(int)])) > 1:
        raise ValueError("Exposed stripe colors differ from the recorded backdrop")
    if frames[:, 62:66, [108, 212]].min() < 245:
        raise ValueError("Missing toolbar symbols")
    if mae(frames[0], frames[-1]) > 1.5:
        raise ValueError("Toolbar did not return to its initial appearance")
    # Only the Fourier transform needs increasing phase. Color and change
    # comparisons keep chronological order, including the final transition.
    count = len(frames) - 1
    return displacement(frames[(-np.arange(count)) % count] if reverse else frames[:-1])


def displacement(period):
    values = []
    for side in (-1, 1):
        x = 160 + side*(96 - np.arange(20, 0, -1)) - int(side < 0)
        values.append(displacement_profile(period, x, 64, 4, side))
    return np.array(values)


def readings(frames, bend):
    return dict(left_pt=bend[0].round(3).tolist(), right_pt=bend[1].round(3).tolist(),
                return_rgb_mae=mae(frames[0], frames[-1]))


def edge_summary(bend, reference):
    delta = bend[:, :4] - reference[:, :4]
    return dict(mae_pt=round(float(abs(delta).mean()), 3), max_pt=round(float(abs(delta).max()), 3),
                left_delta_pt=delta[0].round(3).tolist(), right_delta_pt=delta[1].round(3).tolist())


def compare(native, live, reverse=False):
    reference = profile(native, reverse)
    bend = profile(live, reverse)
    error = abs(bend - reference)
    result = dict(swiftui=readings(native, reference), sample=readings(live, bend),
                  bend_mae_pt=round(float(error.mean()), 3), bend_max_pt=round(float(error.max()), 3))
    if len(native) == 33:
        # A 2 pt sweep alone can alias sharp transitions. Retain both choices
        # of starting phase as well as the complete 1 pt measurement.
        result["outer_2pt"] = edge_summary(bend, reference)
        for phase, name in enumerate(("even", "odd")):
            a, b = (displacement(frames[phase:32:2]) for frames in (native, live))
            result[name+"_outer_2pt"] = edge_summary(b, a)
    y, x = np.ogrid[:128, :320]
    radius = np.hypot(abs(x+.5-160)-52, y+.5-64)
    face = (radius < 40) & (radius > 12)
    rim = (radius >= 40) & (radius < 46) & (abs(x+.5-160) > 52)
    for name, mask in (("face", face), ("rim", rim)):
        a, b = (frames[:, mask].astype(float) for frames in (native, live))
        result[name] = dict(rgb_mae=mae(a[:-1], b[:-1]), change_mae=mae(np.diff(a, axis=0), np.diff(b, axis=0)))
    return result


def positions(recording):
    # The last presentation at time zero is the workbench's starting frame.
    frames = {0: recording.at(0)}
    for step, i in zip(recording.steps, recording.presented, strict=True):
        frames[step] = recording.images[i]
    return frames


def period(frames, start, offsets=OFFSETS):
    return np.stack([frames[i] for i in start + offsets])


def recorded_comparison(folder, theme):
    a, b = [Recording(folder / theme / renderer, theme) for renderer in ("swiftui", "gpui")]
    assert a.os == b.os
    native, metal = positions(a), positions(b)
    report = dict(swiftui=a.summary(), gpui=b.summary(), periods=[])
    for start in range(0, 128, 32):
        # Reject a partial traversal even if only an odd-numbered command
        # between measurement samples was missed. Never fill in missing data.
        missing = sorted(set(range(start, start+33)) - (native.keys() & metal.keys()))
        entry = dict(start_step=start, direction="reverse" if start >= 64 else "forward")
        if missing:
            entry["missing_commands"] = missing
        else:
            entry.update(compare(period(native, start), period(metal, start), start >= 64))
        report["periods"].append(entry)
    return report


def fixed_comparison(tiles, theme):
    offsets = EVERY_POINT if len(tiles) == 33 else OFFSETS
    for i, app in enumerate(("swiftui", "gpui")):
        source = Recording(ARCHIVE / "scroll-repeat" / theme / app, theme)
        if not np.array_equal(tiles[:, i], period(positions(source), 0, offsets)):
            raise ValueError(f"Playback differs from {app} in the first forward period")
    return compare(tiles[:, 0], tiles[:, 2])


def measure(path, theme):
    native = Recording(ARCHIVE / "scroll-repeat" / theme / "swiftui", theme)
    return compare(period(positions(native), 0), read_grid(path, theme))


def read_strip(path, count):
    with Image.open(path) as strip:
        if strip.size != (320, count*3*128):
            raise ValueError(f"Expected {count} sets of three unchanged crops")
        return np.asarray(strip.convert("RGB")).reshape(count, 3, 128, 320, 3)


def recorded_edge():
    results = {}
    for theme in ("light", "dark"):
        default, tuned = [read_strip(EDGE / f"{theme}{suffix}.webp", 33) for suffix in ("", "-tuned")]
        earlier = read_strip(STUDY / (theme+"-fixed.webp"), 17)
        if not np.array_equal(default[::2], earlier):
            raise ValueError("Default playback no longer matches the original 2 pt study")
        if not np.array_equal(default[:, :2], tuned[:, :2]):
            raise ValueError("Reference pixels changed with the profile")
        for frames in (default, tuned):
            if not np.array_equal(frames[0, 2], frames[-1, 2]):
                raise ValueError("Fixed-position live pixels did not return")
        results[theme] = dict(default=fixed_comparison(default, theme), tuned=fixed_comparison(tuned, theme))
    return results


def recorded():
    results = {"depth_pt": (np.arange(20)*.5+.25).tolist()}
    for theme in ("light", "dark"):
        study = {run: recorded_comparison(ARCHIVE / run, theme) for run in ("scroll", "scroll-repeat")}
        native = Recording(ARCHIVE / "scroll-repeat" / theme / "swiftui", theme)
        reference = period(positions(native), 0)
        for suffix in ("", "-0.97", "-0", "-saturation", "-resized", "-resized-0.97"):
            study["linux"+suffix] = compare(reference, read_grid(STUDY / (theme+suffix+".png"), theme))
        for suffix in ("", "-0.97"):
            tiles = read_strip(STUDY / (theme+"-fixed"+suffix+".webp"), 17)
            study["fixed"+suffix] = fixed_comparison(tiles, theme)
        results[theme] = study
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="full-size PNG of the Stripes sweep")
    mode.add_argument("--playback", type=Path, help="directory of 00.png, 02.png, …, 32.png from paused playback")
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--every-point", action="store_true", help="use all 33 playback frames, 00.png to 32.png")
    parser.add_argument("--save-tiles", type=Path, help="archive the three playback crops per position as lossless WebP")
    parser.add_argument("--appearance", choices=("light", "dark"), default="light")
    args = parser.parse_args()
    if (args.every_point or args.save_tiles) and not args.playback:
        parser.error("--every-point and --save-tiles require --playback")
    if args.playback:
        tiles = playback_tiles(args.playback, args.appearance, EVERY_POINT if args.every_point else OFFSETS)
        result = fixed_comparison(tiles, args.appearance)
        if args.save_tiles:
            strip = Image.fromarray(tiles.reshape(-1, 320, 3))
            strip.save(args.save_tiles, "WEBP", lossless=True)
        print(json.dumps(result, indent=2))
    elif args.check_recorded:
        if recorded() != json.loads((STUDY / "results.json").read_text()):
            raise SystemExit("Recorded stripe measurements changed")
        if recorded_edge() != json.loads((EDGE / "results.json").read_text()):
            raise SystemExit("Recorded group edge measurements changed")
        print("Passed toolbar recordings, group refraction, saturation and both 1 pt edge comparisons")
    else:
        print(json.dumps(measure(args.capture, args.appearance), indent=2))
