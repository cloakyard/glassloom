#!/usr/bin/env python3
"""Compare X11 and Wayland Layers crops with each other and available Mac positions."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

sweep = runpy.run_path(str(Path(__file__).with_name("verify-layer-sweep.py")))
layers = sweep["layers"]
STUDY = layers["STUDY"].parent / "sweep"


def paired(directory, theme, scene, srgb, capture=None):
    original, _ = layers["unpack"](layers["STUDY"] / f"{theme}-{scene}.webp")
    tuned = original[:, 1]
    path = directory / f"{theme}-{scene}.webp"
    if capture:
        a, b = (layers["collect"](d, theme, scene, srgb, ("paired",))[:, 0] for d in capture)
        if not np.array_equal(a, b):
            raise ValueError(f"X11 and Wayland differ for {theme} {scene}")
        # Keep all return samples. Dark uses the previous full-filter setting.
        if theme == "dark":
            if not np.array_equal(a, tuned):
                raise ValueError("Dark profile differs from full filter")
        else:
            strip = (a ^ tuned).transpose(0, 2, 1, 3, 4).reshape(-1, 1600, 3)
            Image.fromarray(strip).save(path, lossless=True)
            if not np.array_equal(layers["rgb"](path), strip):
                raise ValueError("Paired crops changed while saving")
    if theme == "dark":
        return original, tuned
    strip = layers["rgb"](path)
    if strip.shape != (9 * 168, 1600, 3):
        raise ValueError("Wrong paired sweep dimensions")
    return original, tuned ^ strip.reshape(9, 168, 4, 400, 3).transpose(0, 2, 1, 3, 4)


def verify(directory, capture=None):
    results = {}
    for theme in ("light", "dark"):
        srgb = layers["reference"](theme)
        metal = layers["field_frames"](theme, "gpui")
        field = layers["ROOT"] / "evidence/interaction/field" / theme
        sweep["conditions"](*(json.loads((field / app / "conditions.json").read_text())
                              for app in ("swiftui", "gpui")), theme, srgb)
        results[theme] = {}
        for scene in sweep["SCENES"]:
            original, live = paired(directory, theme, scene, srgb, capture)
            paper = sweep["artwork"](scene, theme)
            rows = {}
            for i, (step, shift, gap) in enumerate(sweep["poses"]()):
                views = live[i]
                layers["check_position"](views, paper, shift, gap)
                if step > 64 and not np.array_equal(views, live[8-i]):
                    raise ValueError(f"Return mismatch for {theme} {scene} at {step}")
                if np.array_equal(views, original[i, 0]):
                    raise ValueError("Profile edit is missing")
                row = dict(gap_pt=gap, offset_pt=shift, rgb_sha256=hashlib.sha256(views.tobytes()).hexdigest(),
                           changed_pixels=int(np.any(views != original[i, 0], axis=-1).sum()))
                # No inferred matches for raster text, changing gaps or the return.
                if step <= 64 and layers["anchors"](srgb, scene, shift) is not None:
                    key = f"{scene}-{shift:02}-"
                    a, b = (np.stack([tiles[key+name] for name in sweep["VIEWS"]])
                            for tiles in (srgb, metal))
                    row["mac"] = sweep["grade"](a, b, paper, shift, gap)
                    row["paired"] = layers["scores"](views, a[1:], gap)
                    row["linux_below"] = sweep["bottom_band"](np.stack([layers["backdrop"](paper, shift), *views]))
                rows[str(step)] = row
            results[theme][scene] = rows
    return results


def compare_native(directory, native):
    """Compare the three Linux profiles to real paired captures at every stop."""
    results = {}
    names = sweep["plan"]()
    for theme in ("light", "dark"):
        profiles = {}
        for scene in sweep["SCENES"]:
            original, live = paired(directory, theme, scene, None)
            profiles[scene] = dict(default=original[:, 0], full=original[:, 1], paired=live)
        results[theme], _ = sweep["verify_theme"](native, theme, names, profiles)
    path = native / "layer-sweep-linux.json"
    path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Compared three Linux profiles with all 72 SwiftUI positions in {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", nargs=2, type=Path, metavar=("X11", "WAYLAND"))
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--native", type=Path, help="also compare against a new compare-groups --layer-sweep run")
    args = parser.parse_args()
    if args.capture and not args.output:
        parser.error("--capture requires --output")
    out = args.output or STUDY
    if args.capture:
        out.mkdir(parents=True, exist_ok=True)
    report = verify(out, args.capture)
    path = out / "results.json"
    if args.capture:
        path.write_text(json.dumps(report, indent=2) + "\n")
    elif report != json.loads(path.read_text()):
        raise SystemExit("Recorded paired sweep results changed")
    print("Checked 288 paired crops, returns and 18 positions against archived Mac captures")
    if args.native:
        compare_native(out, args.native)
