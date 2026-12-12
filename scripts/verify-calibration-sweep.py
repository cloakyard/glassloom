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
SHADOW = STUDY.parent / "shadow"


def delta_frames(path, base, observed=None):
    """Store all nine steps, including the actual return, as a lossless XOR strip."""
    if observed is not None:
        strip = (observed ^ base).transpose(0, 2, 1, 3, 4).reshape(-1, 1600, 3)
        Image.fromarray(strip).save(path, lossless=True)
    strip = layers["rgb"](path)
    if strip.shape != (9 * 168, 1600, 3):
        raise ValueError("Wrong sweep dimensions")
    frames = base ^ strip.reshape(9, 168, 4, 400, 3).transpose(0, 2, 1, 3, 4)
    if observed is not None and not np.array_equal(frames, observed):
        raise ValueError(f"Crops changed while saving {path}")
    return frames


def frames(directory, theme, scene, srgb=None, capture=None, *, shadow=False):
    original, _ = layers["unpack"](layers["STUDY"] / f"{theme}-{scene}.webp")
    base = original[:, 0 if shadow else 1]
    profile = "shadow" if shadow else "paired"
    observed = None
    if capture:
        observed, repeat = (layers["collect"](d, theme, scene, srgb, (profile,))[:, 0] for d in capture)
        if not np.array_equal(observed, repeat):
            raise ValueError(f"X11 and Wayland differ for {theme} {scene}")
        if shadow:
            for folder in capture:
                default = layers["collect"](folder, theme, scene, srgb, ("default",), (0,))[0, 0]
                if not np.array_equal(default, base[0]):
                    raise ValueError(f"Default changed in {folder} for {theme} {scene}")
    # Dark uses the previous full-filter setting in the paired study only.
    if not shadow and theme == "dark":
        if observed is not None and not np.array_equal(observed, base):
            raise ValueError("Dark profile differs from full filter")
        return original, base
    return original, delta_frames(directory / f"{theme}-{scene}.webp", base, observed)


def check_shadow(views, original, gap):
    """An isolated group may only darken in the lower exterior of its contour."""
    y, x = np.ogrid[:168, :400]
    for index, side in enumerate((-1, 1)):
        dx = abs(x + .5 - 200 - side * 72) - (44 + gap)
        dy = y + .5 - 84 - side * 16
        radius = np.hypot(dx, dy)
        # The inward arcs may merge into a bridge. Bound the reach there by
        # the bottom of the pair rather than the individual circle radii.
        outside = (dy > 0) & (dy < 64) & (radius >= 44) & ((dx < 0) | (radius < 64))
        delta = views[index].astype(int) - original[index]
        if np.any(delta[~outside]) or delta.min() < -4 or delta.max() > 0 or not np.any(delta):
            raise ValueError("Expected a soft shadow below each isolated group")


def verify(directory, capture=None, *, shadow=False):
    results = {}
    for theme in ("light", "dark"):
        srgb = layers["reference"](theme)
        metal = layers["field_frames"](theme, "gpui")
        field = layers["ROOT"] / "evidence/interaction/field" / theme
        sweep["conditions"](*(json.loads((field / app / "conditions.json").read_text())
                              for app in ("swiftui", "gpui")), theme, srgb)
        results[theme] = {}
        for scene in sweep["SCENES"]:
            original, live = frames(directory, theme, scene, srgb, capture, shadow=shadow)
            paper = sweep["artwork"](scene, theme)
            rows = {}
            for i, (step, shift, gap) in enumerate(sweep["poses"]()):
                views = live[i]
                layers["check_position"](views, paper, shift, gap, shadow=shadow)
                if shadow:
                    check_shadow(views, original[i, 0], gap)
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
                    row["shadow" if shadow else "paired"] = layers["scores"](views, a[1:], gap)
                    bare = layers["backdrop"](paper, shift)
                    tiles = np.stack([bare, *views])
                    row["linux_below"] = sweep["bottom_band"](tiles)
                    if shadow:
                        default = np.stack([bare, *original[i, 0]])
                        row["default"] = layers["scores"](default[1:], a[1:], gap)
                        row["default_below"] = sweep["bottom_band"](default)
                        row["default_shadow_mae"] = sweep["shadow_error"](default, a, gap)
                        row["linux_shadow_mae"] = sweep["shadow_error"](tiles, a, gap)
                rows[str(step)] = row
            results[theme][scene] = rows
    return results


def compare_native(directory, shadow, native):
    """Compare the four Linux profiles to real paired captures at every stop."""
    results = {}
    names = sweep["plan"]()
    for theme in ("light", "dark"):
        profiles = {}
        for scene in sweep["SCENES"]:
            original, live = frames(directory, theme, scene)
            base = original[:, 0]
            profiles[scene] = dict(default=base, full=original[:, 1], paired=live,
                                   shadow=delta_frames(shadow / f"{theme}-{scene}.webp", base))
        results[theme], _ = sweep["verify_theme"](native, theme, names, profiles)
    path = native / "layer-sweep-linux.json"
    path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Compared four Linux profiles with all 72 SwiftUI positions in {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", nargs=2, type=Path, metavar=("X11", "WAYLAND"))
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--shadow", action="store_true", help="use the shadow-only profile and default controls")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--native", type=Path, help="also compare against a new compare-groups --layer-sweep run")
    args = parser.parse_args()
    if args.capture and not args.output:
        parser.error("--capture requires --output")
    out = args.output or (SHADOW if args.shadow else STUDY)
    if args.capture:
        out.mkdir(parents=True, exist_ok=True)
    report = verify(out, args.capture, shadow=args.shadow)
    path = out / "results.json"
    if args.capture:
        path.write_text(json.dumps(report, indent=2) + "\n")
    elif report != json.loads(path.read_text()):
        raise SystemExit("Recorded layer sweep results changed")
    print("Checked 288 live crops, returns and 18 positions against archived Mac captures")
    if args.native:
        compare_native(STUDY if args.shadow else out, out if args.shadow else SHADOW, args.native)
