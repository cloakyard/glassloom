"""Regrade the incident-light trial using the native fractional-lens captures."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
NATIVE = runpy.run_path(str(HERE.parents[5] / "scripts/verify-default-fractional.py"))
STEPS = NATIVE["STEPS"]
AXES = NATIVE["AXES"]
POSES = list(dict.fromkeys(STEPS))
VARIANTS = {"light": ("base", "candidate"), "dark": ("base", "candidate", "shadow", "reflection")}


def pack(out, theme, variant, case, windows, dest):
    assert case["backend"] == "WebGPU" and case["scale"] == 1
    path = out / f"webgpu-{theme}-1" / variant
    rows = {}
    for i, step in enumerate(STEPS):
        frame = path / f"step-{i}.png"
        assert hashlib.sha256(frame.read_bytes()).hexdigest() == case["images"][frame.stem]
        web = NATIVE["MOTION"]["SHAPES"]["read"](frame, 1)[::2, ::2]
        win = np.concatenate([windows[k][i, ::2, ::2] for k in AXES], axis=1)
        delta = NATIVE["tiles"](web, 1) - win
        assert delta.min() >= -128 and delta.max() <= 127
        assert np.array_equal(rows.setdefault(step, delta), delta)
    # Store only differences from the retained 1× Windows tiles, once per pose.
    image = np.concatenate([rows[step] for step in POSES])
    Image.fromarray((128 + image).astype(np.uint8)).save(dest)


def unpack(path, windows):
    with Image.open(path) as image:
        assert image.mode == "RGB" and image.size == (360, 104 * len(POSES))
        raw = np.asarray(image).astype(np.int16) - 128
    rows = dict(zip(POSES, np.split(raw, len(POSES)), strict=True))
    changes = np.stack([rows[step] for step in STEPS]).repeat(2, axis=1).repeat(2, axis=2)
    data = {}
    for axis, delta in zip(AXES, np.split(changes, 3, axis=2), strict=True):
        pixels = windows[axis] + delta
        assert pixels.min() >= 0 and pixels.max() <= 255
        NATIVE["trajectory"](pixels, axis, False)
        data[axis] = pixels
    return data


def score(actual, reference):
    def response(step):
        report = NATIVE["response"](actual, reference, step)
        return [report["gain"], report["relative_rmse"]]
    return dict(mae=round(float(abs(actual - reference).mean()), 6),
                gain_relative_rmse=[response(step) for step in (1, 2, 4)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="Pack a fresh capture directory")
    parser.add_argument("--folder", type=Path, default=HERE)
    if not __debug__:
        parser.error("Run without Python optimization so the evidence checks are enabled.")
    args = parser.parse_args()
    if args.pack and args.folder.exists():
        parser.error("--pack requires a new --folder for the regraded captures.")
    native = NATIVE["HERE"]
    metadata = json.loads((native / "capture.json").read_text())
    results = {}
    if args.pack:
        args.folder.mkdir(parents=True)
        manifest = json.loads((args.pack / "capture.json").read_text())
        cases = {(c["theme"], c["variant"]): c for c in manifest.pop("cases")}
        assert len(cases) == 6
        for key in ("chromium", "adapter"):
            manifest[key], = {c[key] for c in cases.values()}
        manifest["tiles"] = {}
    else:
        manifest = json.loads((args.folder / "capture.json").read_text())
    for theme in NATIVE["THEMES"]:
        apple, windows = [NATIVE["read"](native, k, theme, metadata[theme][k]["order"])
                          for k in ("apple", "windows")]
        web = {}
        for variant in VARIANTS[theme]:
            path = args.folder / f"{theme}-{variant}.png"
            if args.pack:
                pack(args.pack, theme, variant, cases[theme, variant], windows, path)
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            if args.pack:
                manifest["tiles"][path.name] = checksum
            assert checksum == manifest["tiles"][path.name], path
            web[variant] = unpack(path, windows)
        results[theme] = {}
        for axis in AXES:
            base, trial = web["base"][axis], web["candidate"][axis]
            assert np.array_equal(base, trial) == (theme == "light")
            difference = abs(base - windows[axis])
            assert difference.max() <= 1
            results[theme][axis] = {
                "windows_max": int(difference.max()),
                "windows_mae": round(float(difference.mean()), 6),
                **{k: score(data[axis], apple[axis]) for k, data in web.items()},
            }
    path = args.folder / "results.json"
    if args.pack:
        (args.folder / "capture.json").write_text(json.dumps(manifest, indent=2) + "\n")
        path.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(path.read_text())
    print("Verified 198 captures against SwiftUI and Windows for three lenses")


if __name__ == "__main__":
    main()
