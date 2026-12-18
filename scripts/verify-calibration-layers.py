#!/usr/bin/env python3
"""Grade the Layers workbench at nine paused positions on a 2× desktop."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from layer_metrics import MARK, VIEWS, backdrop, check_position, field_frames, mae, scores

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "reference/groups"
STUDY = ROOT / "evidence/linux/calibration/layers"
SCENES = ("coffee", "chelsea", "rocket", "text")
PROFILES = ("default", "tuned")
CHANNELS = ("falloff", "filter")
STEPS = tuple(range(0, 129, 16))
GAPS = (8, -8, 8, 32, 8)


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def reference(theme, prepare=False):
    frames = field_frames(theme, "swiftui")
    rows = [np.concatenate(anchors(frames, scene, shift), axis=1)
            for scene in SCENES[:-1] for shift in (0, 32, 64)]
    atlas = np.concatenate(rows)
    path = ART / f"field-{theme}-srgb.webp"
    if prepare:
        Image.fromarray(atlas).save(path, lossless=True)
    if not np.array_equal(rgb(path), atlas):
        raise ValueError(f"Workbench sRGB reference differs from the Mac capture in {path}")
    return frames


def anchors(srgb, scene, shift):
    if scene != "text" and shift % 32 == 0:
        return [srgb[f"{scene}-{shift:02}-{view}"] for view in VIEWS[2:]]


def extract(window, theme, expected):
    """Find the four live registration squares without relying on text heights."""
    if window.shape[0] < 1200 or window.shape[1] < 1800:
        raise ValueError("Use the complete 2× workbench window")
    if (window[12, 12].mean() < 128) != (theme == "dark"):
        raise ValueError("Window appearance differs from the selected reference")
    live, centers = [], []
    for column, x in enumerate((288, 808)):
        solid = (window[:, x-4:x+4] == MARK).all(axis=(1, 2))
        runs = np.flatnonzero(np.diff(np.r_[False, solid, False])).reshape(-1, 2)
        rows = [a+4 for a, b in runs if b-a == 8]
        # An sRGB display can preserve the marker exactly in the native row.
        # Never count it as live or drop an extra row without verifying the tile.
        if len(rows) == 3 and expected is not None:
            y = rows[-1]
            if np.array_equal(window[y-84:y+84, x-200:x+200], expected[column]):
                rows.pop()
        if len(rows) != 2:
            raise ValueError("Expected two live squares per column")
        centers.append(rows)
        live.append([window[y-84:y+84, x-200:x+200] for y in rows])
        if expected is not None:
            tile = expected[column]
            # Match the entire native crop, after color conversion.
            candidates = np.flatnonzero((window[:, x] == tile[84, 200]).all(axis=1))
            if not any(y > rows[1] + 168 and np.array_equal(window[y-84:y+84, x-200:x+200], tile)
                       for y in candidates):
                raise ValueError("SwiftUI tile changed or is missing")
    if centers[0] != centers[1]:
        raise ValueError("Misaligned layer columns")
    return np.stack(live, axis=1).reshape(4, 168, 400, 3), centers[0]


def collect(folder, theme, scene, srgb, profiles=PROFILES, steps=STEPS):
    frames = []
    centers = None
    for step in steps:
        expected = anchors(srgb, scene, min(step, 128-step))
        pair = []
        for name in profiles:
            path = folder / f"{theme}-{scene}-{name}-{step:03}.png"
            try:
                tiles, rows = extract(rgb(path), theme, expected)
            except ValueError as error:
                raise ValueError(f"{path}: {error}") from error
            if centers is not None and centers != rows:
                raise ValueError(f"Live panels moved in {path}")
            centers = rows
            pair.append(tiles)
        frames.append(pair)
    return np.stack(frames)


def pack(path, frames, channels=None):
    # Losslessly encode differences from the corresponding forward default.
    # The first five rows are directly viewable. Keep actual return samples.
    base = frames[:5, 0]
    rows = [base, frames[:5, 1] ^ base, (frames[5:] ^ frames[3::-1]).reshape(-1, *base.shape[1:])]
    if channels is not None:
        rows.append((channels ^ base[::2, None]).reshape(-1, *base.shape[1:]))
    strip = np.concatenate(rows).transpose(0, 2, 1, 3, 4).reshape(-1, 1600, 3)
    Image.fromarray(strip).save(path, lossless=True, method=2)


def unpack(path):
    strip = rgb(path)
    if strip.shape not in ((18*168, 1600, 3), (24*168, 1600, 3)):
        raise ValueError("Wrong number or size of layer crops")
    rows = strip.reshape(-1, 168, 4, 400, 3).transpose(0, 2, 1, 3, 4)
    base = rows[:5]
    forward = np.stack([base, base ^ rows[5:10]], axis=1)
    backward = rows[10:18].reshape(forward[:4].shape) ^ forward[3::-1]
    channels = None
    if len(rows) == 24:
        channels = rows[18:].reshape(3, 2, *base.shape[1:]) ^ base[::2, None]
    return np.concatenate([forward, backward]), channels


def grade(frames, scene, theme, srgb, channels=None):
    name = f"page-{theme}" if scene == "text" else scene
    artwork = rgb(ART/f"{name}.png")
    result = {}
    for i, pair in enumerate(frames):
        shift = min(STEPS[i], 128-STEPS[i])
        gap = GAPS[shift//16]
        for views in pair:
            check_position(views, artwork, shift, gap)
        if np.array_equal(pair[0], pair[1]):
            raise ValueError("No visible profile edit")
        if i > 4:
            if not np.array_equal(pair, frames[8-i]):
                raise ValueError(f"Return pixels changed at step {STEPS[i]}")
            continue
        entry = dict(gap_pt=gap, changed_pixels=int(np.any(pair[0] != pair[1], axis=-1).sum()))
        if anchors(srgb, scene, shift) is not None:
            native = np.stack([srgb[f"{scene}-{shift:02}-{view}"] for view in VIEWS])
            samples = dict(zip(PROFILES, pair))
            if channels is not None:
                for profile, views in zip(CHANNELS, channels[shift//32]):
                    check_position(views, artwork, shift, gap)
                    if any(np.array_equal(views, other) for other in samples.values()):
                        raise ValueError(f"Indistinguishable layer profile {profile}")
                    samples[profile] = views
            entry.update({name: scores(views, native) for name, views in samples.items()})
        result[str(shift)] = entry
    return result


def verify(folder, output, separate=None):
    results = {}
    for theme in ("light", "dark"):
        srgb = reference(theme)
        results[theme] = {}
        for scene in SCENES:
            path = output / f"{theme}-{scene}.webp"
            if folder:
                frames = collect(folder, theme, scene, srgb)
                channels = None
                if separate and scene != "text":
                    channels = collect(separate, theme, scene, srgb, CHANNELS, (0, 32, 64))
            else:
                frames, channels = unpack(path)
            results[theme][scene] = grade(frames, scene, theme, srgb, channels)
            if folder:
                pack(path, frames, channels)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="folder containing all 144 window screenshots")
    mode.add_argument("--check-recorded", action="store_true")
    mode.add_argument("--prepare-references", action="store_true", help="rebuild the two sRGB workbench atlases")
    parser.add_argument("--channels", type=Path, help="optional separate falloff and filter photo captures")
    parser.add_argument("--output", type=Path, help="directory for the lossless crops and measurements")
    args = parser.parse_args()
    if args.capture and not args.output:
        parser.error("--capture requires --output")
    if args.channels and not args.capture:
        parser.error("--channels requires --capture")
    if args.prepare_references:
        for theme in ("light", "dark"):
            reference(theme, prepare=True)
        raise SystemExit()
    output = args.output or STUDY
    if args.capture:
        output.mkdir(parents=True, exist_ok=True)
    report = verify(args.capture, output, args.channels)
    file = output / "results.json"
    if args.capture:
        file.write_text(json.dumps(report, indent=2)+"\n")
    elif report != json.loads(file.read_text()):
        raise SystemExit("Recorded layer results changed")
    print("Verified four scenes, two paint orders, both profiles and returns in light and dark")
