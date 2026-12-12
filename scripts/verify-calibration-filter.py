#!/usr/bin/env python3
"""Measure the shared group filter with fixed falloff at nine byte values."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
layers = runpy.run_path(str(HERE/"verify-calibration-layers.py"))
stripes = runpy.run_path(str(HERE/"verify-calibration-stripes.py"))
STUDY = layers["STUDY"].parent / "filter"
LEVELS = (0, 32, 64, 96, 128, 160, 192, 224, 255)
SHIFTS = (0, 32, 64)


def save(path, frames, base):
    """Each row uses the same reference. XOR preserves every byte."""
    rows, cols, h, w, _ = frames.shape
    data = (frames ^ base).transpose(0, 2, 1, 3, 4).reshape(rows*h, cols*w, 3)
    Image.fromarray(data).save(path, lossless=True, method=2)


def read(path, rows, base):
    cols, h, w, _ = base.shape
    data = layers["rgb"](path)
    if data.shape != (rows*h, cols*w, 3):
        raise ValueError(f"Wrong filter atlas dimensions in {path}")
    return data.reshape(rows, h, cols, w, 3).transpose(0, 2, 1, 3, 4) ^ base


def check_levels(samples, location="capture"):
    if len(samples) != len(LEVELS):
        raise ValueError(f"Expected nine filter levels at {location}")
    for i, sample in enumerate(samples):
        for j, earlier in enumerate(samples[:i]):
            if np.array_equal(sample, earlier):
                raise ValueError(f"Duplicate filter levels {LEVELS[j]} and {LEVELS[i]} at {location}")


def photos(theme, output, capture=None):
    srgb = layers["reference"](theme)
    readings = {level: {} for level in LEVELS}
    for scene in layers["SCENES"][:-1]:
        artwork = layers["rgb"](layers["ART"]/f"{scene}.png")
        original, channels = layers["unpack"](layers["STUDY"]/f"{theme}-{scene}.webp")
        falloff = channels[:, 0]
        base = falloff.reshape(-1, 168, 400, 3)
        path = output / f"{theme}-{scene}.webp"
        if capture:
            raw = layers["collect"](capture, theme, scene, srgb, LEVELS, SHIFTS)
        else:
            raw = read(path, len(LEVELS), base).reshape(len(LEVELS), *falloff.shape).swapaxes(0, 1)
        # Verify the two extremes independently of this run. The first is
        # falloff-only and the last has both edits at their maximum.
        if not np.array_equal(raw[:, 0], falloff) or not np.array_equal(raw[:, -1], original[:5:2, 1]):
            raise ValueError(f"Layer endpoints changed in {theme} {scene}")
        for shift, samples in zip(SHIFTS, raw, strict=True):
            check_levels(samples, f"{theme} {scene} step {shift}")
            key = f"{scene}-{shift:02}"
            native = np.stack([srgb[f"{key}-{name}"] for name in layers["VIEWS"]])
            for level, views in zip(LEVELS, samples, strict=True):
                layers["check_position"](views, artwork, shift, 8)
                readings[level][key] = layers["scores"](views, native)
        if capture:
            save(path, raw.swapaxes(0, 1).reshape(len(LEVELS), *base.shape), base)
    result = {}
    for level, samples in readings.items():
        rows = list(samples.values())
        mean = {k: round(float(np.mean([s[k] for s in rows])), 3) for k in rows[0]}
        result[str(level)] = dict(mean=mean, positions=samples)
    return result


def stripe_scores(theme, output, capture=None):
    reference = stripes["read_strip"](stripes["EDGE"]/f"{theme}-tuned.webp", 33)
    stripes["fixed_comparison"](reference, theme)
    path = output / f"{theme}-stripes.webp"
    base = reference[:, 2]
    if capture:
        samples = []
        for level in LEVELS:
            tiles = stripes["playback_tiles"](capture, theme, stripes["EVERY_POINT"],
                                               prefix=f"{theme}-{level}-")
            if not np.array_equal(tiles[:, :2], reference[:, :2]):
                raise ValueError(f"Changed recording at filter {level}")
            samples.append(tiles[:, 2])
        samples = np.stack(samples)
    else:
        samples = read(path, len(LEVELS), base)
    for step, position in enumerate(samples.swapaxes(0, 1)):
        check_levels(position, f"{theme} stripes step {step}")
    if not np.array_equal(samples[-1], base):
        raise ValueError(f"Full filter stripe endpoint changed in {theme}")
    results = {}
    for level, live in zip(LEVELS, samples, strict=True):
        if not np.array_equal(live[0], live[-1]):
            raise ValueError(f"Stripe return changed at filter {level}")
        score = stripes["compare"](reference[:, 0], live)
        results[str(level)] = {k: v for k, v in score.items() if k not in ("sample", "swiftui")}
    if capture:
        save(path, samples, base)
    return results


def verify(output, capture=None, stripe_capture=None):
    report = {}
    for theme in ("light", "dark"):
        report[theme] = dict(photos=photos(theme, output, capture),
                             stripes=stripe_scores(theme, output, stripe_capture))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", nargs=2, type=Path, metavar=("LAYERS", "STRIPES"))
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.capture and not args.output:
        parser.error("--capture requires --output")
    output = args.output or STUDY
    if args.capture:
        output.mkdir(parents=True, exist_ok=True)
    results = verify(output, *(args.capture or []))
    path = output/"results.json"
    if args.capture:
        path.write_text(json.dumps(results, indent=2)+"\n")
    elif results != json.loads(path.read_text()):
        raise SystemExit("Recorded filter results changed")
    print("Verified nine group filter levels on three photographs and the 1 pt stripe sweep in both appearances")
