"""Grade the moving toolbar against new SwiftUI pixels, separately at each material."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import tempfile

import numpy as np
from PIL import Image

from scroll_metrics import Recording, register_pixels
from toolbar_motion import MASKS, RADIUS, TRAVEL, Y, mae

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/moving-optics/samples"
MATERIALS = {"clear": 0., "regular": .5, "frosted": 1.}
INNER = MASKS["rim"] & (RADIUS < 44)
REGIONS = {**MASKS, "inner": INNER, "lower": INNER & (Y > 24)}


def cases(root):
    for theme in ("light", "dark"):
        for page in ("river", "notes"):
            stem = "river" if page == "river" else f"notes-{theme}"
            with Image.open(root / f"{stem}.png") as image:
                backdrop = image.convert("RGBA")
            for material, strength in MATERIALS.items():
                yield f"{theme}-{page}-{material}", backdrop, strength


def native_frames(folder, backdrop):
    theme, _, material = folder.name.split("-")
    receipt = json.loads((folder / "timeline.json").read_text())
    assert receipt["material"] == material and receipt["colorSpace"] == "sRGB"
    register = register_pixels(np.asarray(backdrop)[:, :, :3])
    rec = Recording(folder, theme, register)
    steps = np.r_[0, rec.steps]
    frames = rec.images[np.r_[0, rec.presented]]
    assert set(TRAVEL[steps]) == set(range(65)), (folder, "missing position")
    assert np.count_nonzero(np.diff(steps) == 1) >= 115
    return rec, steps, frames.astype(np.int16)


def pack(raw, target):
    target.mkdir(parents=True, exist_ok=False)
    for name in ("river.png", "notes-light.png", "notes-dark.png"):
        shutil.copyfile(raw / name, target / name)
    for name, backdrop, _ in cases(target):
        folder = target / name
        folder.mkdir()
        for file in ("timeline.json", "frames.bgra"):
            shutil.copyfile(raw / name / file, folder / file)
        rec, _, _ = native_frames(folder, backdrop)
        # Recording verified lossless decode of every frame, including duplicates.
        (folder / "frames.bgra").unlink()
        print(name, rec.summary(), flush=True)


def read(folder, shader):
    with Image.open(folder / f"{shader}.webp") as image:
        assert image.size == (320, 128 * 65)
        data = np.array(image.convert("RGB")).reshape(65, 128, 320, 3)
    return data if shader == "metal" else data ^ read(folder, "metal")


def capture(target, render, shader, host):
    for name, backdrop, strength in cases(target):
        folder = target / name
        frames = []
        for offset in range(65):
            panel = Image.new("RGBA", (640, 640))
            panel.paste(backdrop, (20, 264 - 2 * offset))
            pixels = render(panel, 400, strength, dark=name.startswith("dark-"),
                            contrast=False, scale=2, group=(2, 8, 32))
            frames.append(pixels[336:464, 160:480].astype(np.uint8))
        frames = np.stack(frames)
        encoded = frames if shader == "metal" else frames ^ read(folder, "metal")
        Image.fromarray(encoded.reshape(-1, 320, 3)).save(folder / f"{shader}.webp", lossless=True)
        np.testing.assert_array_equal(frames, read(folder, shader))
        print(shader, name, flush=True)
    (target / f"{shader}.json").write_text(json.dumps(host, indent=2) + "\n")


def grade(frames, reference, steps, backdrop):
    # Register the shader independently of the SwiftUI timeline. Pair by visible
    # displacement. No replacement of missing frames or bridging a skipped step.
    register = register_pixels(np.asarray(backdrop)[:, :, :3])
    np.testing.assert_array_equal(register(frames[TRAVEL]), TRAVEL)
    shown = frames[TRAVEL[steps]]
    adjacent = np.diff(steps) == 1
    error = shown - reference
    assert mae(error[:, :, :32]) < 2, "background mismatch"
    result = {}
    for key, mask in REGIONS.items():
        region = error[:, mask]
        spatial = np.abs(region).mean(axis=(1, 2))
        peak = spatial.argmax()
        result[key] = dict(mean=mae(region), change=mae(np.diff(region, axis=0)[adjacent]),
                           peak=mae(region[peak]), offset=int(TRAVEL[steps[peak]]),
                           bias=round(float(region[peak].mean()), 3))
    face = MASKS["face"]
    result["previous"] = mae((shown[:-1, face] - reference[1:, face])[adjacent])
    result["paired"] = mae(error[1:, face][adjacent])
    return result


def measure(root):
    scores = {}
    for name, backdrop, _ in cases(root):
        folder = root / name
        rec, steps, native = native_frames(folder, backdrop)
        report = dict(os=rec.os, **rec.summary(), adjacent=int(np.count_nonzero(np.diff(steps) == 1)))
        for shader in ("metal", "wgsl"):
            frames = read(folder, shader)
            report[shader] = grade(frames, native, steps, backdrop)
            if shader == "metal":
                metal = frames.astype(np.int16)
        report["shader_mae"] = mae((frames - metal)[:, MASKS["face"] | MASKS["rim"]])
        scores[name] = report
        m = report["metal"]
        print(name, len(steps), *(m[k]["mean"] for k in REGIONS), m["paired"], m["previous"], report["shader_mae"])
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ARCHIVE)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pack", type=Path, help="directory containing the SwiftUI run")
    mode.add_argument("--metal", type=Path, help="GPUI build directory containing scene.h")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Verification requires assertions")
    if args.pack:
        pack(args.pack, args.folder)
    elif args.metal:
        with tempfile.TemporaryDirectory() as tmp:
            metal = runpy.run_path(str(ROOT / "scripts/metal-replay.py"))["Metal"](args.metal, Path(tmp))
            capture(args.folder, metal.render, "metal", dict(device=metal.device, shader_sha256=metal.digest))
    else:
        scores = measure(args.folder)
        path = args.folder / "scores.json"
        if args.write:
            path.write_text(json.dumps(scores, indent=2) + "\n")
        else:
            assert json.loads(path.read_text()) == scores, "recorded scores changed"
            for name, result in scores.items():
                for shader in ("metal", "wgsl"):
                    r = result[shader]
                    assert r["paired"] < r["previous"], (name, shader, "held frame fits better")


if __name__ == "__main__":
    main()
