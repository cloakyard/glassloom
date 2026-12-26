"""Compare held SwiftUI crops with the Web touch shader, in points and RGB levels."""
import argparse
import json
from math import ceil
from pathlib import Path
import runpy
import subprocess
import tempfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
reader = runpy.run_path(str(HERE.parent / "sample-touch.py"))


def captures(root):
    for path in sorted(root.rglob("timeline.json")):
        timeline = json.loads(path.read_text())
        scale = timeline["scale"]
        for name, entry in timeline["movieSeconds"].items():
            if "excluded" in entry or "held" not in entry["frames"]:
                continue
            with Image.open(path.with_name(f"{name}-held.png")) as image:
                pixels = np.asarray(image.convert("RGB"))
            # Recompute from the frame even when the artifact predates
            # the endpoint measurement or carries an older spacing value.
            try:
                spacing = reader["held_spacing"](name, pixels, scale)
            except ValueError as error:
                print(f"Excluded {path.parent}/{name} ({error})")
                continue
            if spacing is None:
                continue
            control = name.split("-")[0]
            # These are the rail centers in the 320 × 78 pt Controls.swift
            # crops, independent of the shader.
            midpoint = 39
            if control == "slider":
                center = reader["slider_fill_end"](pixels, scale)
            elif control == "picker":
                center = 244 if name.endswith("-return") else 76
                midpoint += .5 if scale == 2 else 2/3
            else:
                center = 150
            scene = dict(name=control, scale=scale, dark=path.parent.name == "dark",
                         center=center, midpoint=midpoint)
            yield path, name, pixels, np.mean(spacing), scene


def lens_inset(scene):
    scale = scene["scale"]
    y, x = np.ogrid[:78*scale, :320*scale]
    y = (y+.5)/scale - scene["midpoint"]
    x = (x+.5)/scale - scene["center"]
    radius = scene["height"]/2
    return radius - np.hypot(y, np.maximum(0, abs(x) - (scene["width"]/2 - radius)))


def lip_contrast(pixels, scene):
    """Mean RGB difference between the lower and upper straight lips."""
    scale = scene["scale"]
    top = scene["midpoint"] - scene["height"]/2
    half = (scene["width"] - scene["height"])/2
    # Match held-controls.mjs. Include pixel centres 1 to <3 pt inside
    # the upper edge and mirror those rows across the lens centre.
    first, end = (ceil((top+d)*scale-.5) for d in (1, 3))
    left, right = (ceil((scene["center"]+d)*scale-.5) for d in (-half, half))
    mirror = round(2*scene["midpoint"]*scale)
    return pixels[mirror-end:mirror-first, left:right].mean() - pixels[first:end, left:right].mean()


def render(scenes, shader, folder):
    folder.mkdir()
    manifest = folder/"scenes.json"
    manifest.write_text(json.dumps(scenes))
    subprocess.run(["node", HERE/"render-crops.mjs", shader.resolve()], cwd=folder, check=True)
    return json.loads(manifest.read_text())


def rgb(folder, index, scale):
    return np.fromfile(folder/f"{index}.rgba", np.uint8).reshape(78*scale, 320*scale, 4)[:, :, :3]


def compare(root, shader, scratch, baseline=None):
    frames = list(captures(root))
    if not frames:
        raise SystemExit("No measurable held controls in this capture")
    scenes = []
    indices = []
    for *_, scene in frames:
        if scene not in scenes:
            scenes.append(scene)
        indices.append(scenes.index(scene))
    current, previous = scratch/"current", scratch/"previous"
    rendered = render(scenes, shader, current)
    if baseline and render(scenes, baseline, previous) != rendered:
        raise SystemExit("The two shaders need identical control geometry")
    rows = []
    lips = {}
    changes = []
    failures = []
    for index, (path, name, pixels, spacing, _) in zip(indices, frames):
        scene = rendered[index]
        scale = scene["scale"]
        drawn = rgb(current, index, scale)
        span = np.mean(reader["held_spacing"](name, drawn, scale))
        inset = lens_inset(scene)
        rim = (inset >= 0) & (inset < 2)
        reference = pixels[rim].astype(np.int16)
        error = np.abs(reference - drawn[rim]).mean()
        label = f"{path.parent.relative_to(root)}/{name}"
        print(f"{label}   {spacing:.3f} → {span:.3f} pt   rim {error:.2f}/255")
        rows.append((scene["name"], abs(span-spacing), error))
        key = (scene["name"], "dark" if scene["dark"] else "light", scale)
        lips.setdefault(key, []).append((lip_contrast(pixels, scene), lip_contrast(drawn, scene)))
        if baseline:
            old = rgb(previous, index, scale)
            old_error = np.abs(reference - old[rim]).mean()
            changes.append(error - old_error)
            # A better mean can hide a worse appearance or endpoint.
            # The reflection can fade through the bevel but a rim-only
            # change must preserve the stripe geometry and flat face.
            if error > old_error:
                failures.append(f"{label} rim error increased by {error-old_error:.4f}")
            if abs(span - np.mean(reader["held_spacing"](name, old, scale))) > .001:
                failures.append(f"{label} stripe spacing changed by more than 0.001 pt")
            face = inset >= 5
            if not np.array_equal(old[face], drawn[face]):
                failures.append(f"{label} changed pixels beyond the 5 pt bevel")
    for (kind, theme, scale), values in sorted(lips.items()):
        native, web = zip(*values)
        print(f"{kind} {theme} {scale}× ({len(values)})   lower minus upper lip 1–3 pt   "
              f"SwiftUI {min(native):.2f}–{max(native):.2f}   Web {min(web):.2f}–{max(web):.2f} /255")
    for kind in sorted({row[0] for row in rows}) + ["all"]:
        errors = [(span, rim) for control, span, rim in rows if kind in (control, "all")]
        span, rim = np.mean(errors, axis=0)
        print(f"{kind} ({len(errors)})   mean absolute error {span:.3f} pt   rim {rim:.3f}/255")
    if changes:
        better = sum(delta < 0 for delta in changes)
        print(f"Rim improved in {better}/{len(changes)} frames, mean change {np.mean(changes):+.3f}/255")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, help="Folder containing extracted held-controls artifacts")
    parser.add_argument("--shader", type=Path, default=HERE.parents[1]/"shaders/glass.wgsl")
    parser.add_argument("--check-rim-against", type=Path, metavar="PREVIOUS.wgsl",
                        help="Require no worse rim per frame, stable stripe spacing and an identical flat face")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        compare(args.captures, args.shader, Path(scratch), args.check_rim_against)
