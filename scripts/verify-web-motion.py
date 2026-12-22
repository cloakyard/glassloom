"""Compare browser scroll and ordered layers against the desktop SwiftUI recordings."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image

from layer_metrics import ART, backdrop
from toolbar_layers import OFFSETS, archive, replay_layers
from toolbar_metrics import layer_masks
from toolbar_motion import MASKS, TRAVEL, comparison_strip, measure

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "evidence/web/motion"
PHOTOS = ("coffee", "chelsea", "rocket")


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def capture(folder, *, webgl=False):
    folder.mkdir()
    # The native replay reads RGB bytes without applying a second ICC transform.
    for name in (*PHOTOS, "page-light", "page-dark"):
        Image.fromarray(pixels(ART / (name + ".png"))).save(folder / (name + ".png"))
    flags = ["--webgl"] if webgl else []
    subprocess.run(["node", "site/scripts/capture-web-glass.mjs", folder, "--motion", *flags],
                   cwd=ROOT, check=True)
    adapter = json.loads((folder / "browser.json").read_text())["adapter"]
    assert (adapter.get("api") == "WebGL 2") == webgl, adapter


def layer_views(folder, theme, photo):
    atlas = pixels(folder / f"{theme}-{photo}-layers.png")
    return atlas.reshape(2, len(OFFSETS), 168, 4, 400, 3).transpose(0, 1, 3, 2, 4, 5)


def compare_backends(gpu, gl):
    """Check each position and paint order before compressing the return trip."""
    maxima = {}

    def compare(name, left, right, masks):
        delta = np.abs(left.astype(np.int16) - right)
        for region, mask in masks.items():
            errors = delta[..., mask, :].mean(axis=(-2, -1))
            worst = float(errors.max())
            if worst >= 1:
                index = np.unravel_index(errors.argmax(), errors.shape)
                raise AssertionError(f"{name} {region} {index}: WebGL 2 vs WebGPU {worst:.3f}/255")
            maxima[region] = max(maxima.get(region, 0), round(worst, 3))

    crossing, overlap = layer_masks()
    for theme in ("light", "dark"):
        for scene in ("photo", "text"):
            name = f"{theme}-{scene}"
            frames = [pixels(folder / (name + ".png")).reshape(len(TRAVEL), 128, 320, 3)
                      for folder in (gpu, gl)]
            compare(name, *frames, MASKS)
        for photo in PHOTOS:
            # Both paint orders, with and without shadow, at each offset.
            views = [layer_views(folder, theme, photo)[:, :, 2:] for folder in (gpu, gl)]
            compare(f"{theme}-{photo}", *views, {"crossing": crossing, "overlap": overlap})
    print("WebGL 2 vs WebGPU · worst frame mean absolute RGB differences / 255", maxima)


def travel(folder, source, theme, scene):
    path = folder / (scene + ".webp")
    photo = "coffee" if scene == "photo" else "page-" + theme
    background = pixels(ART / (photo + ".png"))
    paper = np.stack([background[72+2*i:200+2*i, 140:460] for i in range(65)])
    if source:
        frames = pixels(source / f"{theme}-{scene}.png").reshape(len(TRAVEL), 128, 320, 3)
        # Never synthesize a missing reverse step. Discard duplicates only after comparison.
        np.testing.assert_array_equal(frames, frames[:65][TRAVEL])
        assert frames[:, 60:68, [108, 212]].min() == 255, "Missing foreground"
        delta = (frames[:65] ^ paper).reshape(-1, 320, 3)
        Image.fromarray(delta).save(path, lossless=True)
    restored = pixels(path).reshape(paper.shape) ^ paper
    if source:
        np.testing.assert_array_equal(restored, frames[:65])
    if scene == "text":
        # Reuse the desktop registration. Keep only SwiftUI and this renderer.
        pair = comparison_strip(theme, scene, restored, restored)[:, 240:]
        comparison = folder / "compare.webp"
        if source:
            Image.fromarray(pair).save(comparison, lossless=True)
        np.testing.assert_array_equal(pixels(comparison), pair)
    return measure(restored, scene, theme)


def grade(folder, source=None):
    recorded = folder / "results.json"
    if source:
        browser = json.loads((source / "browser.json").read_text())
        scales = json.loads((source / "scales.json").read_text())
    else:
        saved = json.loads(recorded.read_text())
        browser, scales = saved["browser"], saved["scales"]
    assert [row["scale"] for row in scales] == [1, 1.25, 1.5, 2]
    assert all(row["layers"] == 4 and row["matchedFullRedraws"] == 3 for row in scales)
    report = dict(browser=browser, scales=scales, motion={}, layers={})
    for theme in ("light", "dark"):
        target = folder / theme
        if source:
            target.mkdir()
            for photo in PHOTOS:
                art = pixels(ART / (photo + ".png"))
                paper = np.stack([backdrop(art, i) for i in OFFSETS])
                archive(target / (photo + "-layers.webp"), paper, layer_views(source, theme, photo))
        report["motion"][theme] = {scene: travel(target, source, theme, scene) for scene in ("photo", "text")}
        report["layers"][theme] = replay_layers(theme, folder=target)
    if source:
        recorded.write_text(json.dumps(report, indent=2) + "\n")
    else:
        assert report == saved, "Browser evidence is stale"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", action="store_true", help="compare WebGPU and WebGL 2 on Chromium SwiftShader")
    mode.add_argument("--input", type=Path, help="grade an existing raw browser capture")
    parser.add_argument("--write", action="store_true", help="update the archive after all comparisons pass")
    options = parser.parse_args()
    if options.capture or options.input:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = options.input
            if options.capture:
                source, gl = work / "webgpu", work / "webgl"
                capture(source)
                capture(gl, webgl=True)
                compare_backends(source, gl)
                # Keep just the reviewed WebGPU archive. Require the same
                # SwiftUI registration and motion tests on the fallback.
                alternate = work / "graded-webgl"
                alternate.mkdir()
                grade(alternate, gl)
            output = work / "graded"
            output.mkdir()
            grade(output, source)
            if options.write:
                shutil.copytree(output, SAVED, dirs_exist_ok=True)
    elif options.write:
        parser.error("Use --capture or --input with --write")
    else:
        grade(SAVED)
