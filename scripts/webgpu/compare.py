"""Compare held SwiftUI crops with the Web touch shader, in points and RGB levels."""
import argparse
import json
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
            # crops on the 26.5 simulators, independent of the shader.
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


def rim_mask(scene):
    scale = scene["scale"]
    y, x = np.ogrid[:78*scale, :320*scale]
    y = (y+.5)/scale - scene["midpoint"]
    x = (x+.5)/scale - scene["center"]
    radius = scene["height"]/2
    inset = radius - np.hypot(y, np.maximum(0, abs(x) - (scene["width"]/2 - radius)))
    return (inset >= 0) & (inset < 2)


def compare(root, shader, scratch):
    frames = list(captures(root))
    if not frames:
        raise SystemExit("No measurable held controls in this capture")
    scenes = []
    indices = []
    for *_, scene in frames:
        if scene not in scenes:
            scenes.append(scene)
        indices.append(scenes.index(scene))
    manifest = scratch/"scenes.json"
    manifest.write_text(json.dumps(scenes))
    subprocess.run(["node", HERE/"render-crops.mjs", shader.resolve()], cwd=scratch, check=True)
    scenes = json.loads(manifest.read_text())
    rows = []
    for index, (path, name, pixels, spacing, _) in zip(indices, frames):
        scene = scenes[index]
        scale = scene["scale"]
        drawn = np.fromfile(scratch/f"{index}.rgba", np.uint8).reshape(78*scale, 320*scale, 4)[:, :, :3]
        span = np.mean(reader["held_spacing"](name, drawn, scale))
        error = np.abs(pixels.astype(np.int16) - drawn)[rim_mask(scene)].mean()
        print(f"{path.parent.relative_to(root)}/{name}   {spacing:.3f} → {span:.3f} pt   rim {error:.2f}/255")
        rows.append((scene["name"], abs(span-spacing), error))
    for kind in sorted({row[0] for row in rows}) + ["all"]:
        errors = [(span, rim) for control, span, rim in rows if kind in (control, "all")]
        span, rim = np.mean(errors, axis=0)
        print(f"{kind} ({len(errors)})   mean absolute error {span:.3f} pt   rim {rim:.3f}/255")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, help="Folder containing extracted held-controls artifacts")
    parser.add_argument("--shader", type=Path, default=HERE.parents[1]/"shaders/glass.wgsl")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        compare(args.captures, args.shader, Path(scratch))
