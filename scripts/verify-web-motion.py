"""Compare browser scroll and ordered layers against the desktop SwiftUI recordings."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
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
APPLE = ROOT / "evidence/web/hardware/motion/results.json"
PHOTOS = ("coffee", "chelsea", "rocket")


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def capture(folder, *, webgl=False, apple=False):
    folder.mkdir()
    # The native replay reads RGB bytes without applying a second ICC transform.
    for name in (*PHOTOS, "page-light", "page-dark"):
        Image.fromarray(pixels(ART / (name + ".png"))).save(folder / (name + ".png"))
    flags = ["--webgl"] if webgl else []
    if apple:
        flags.append("--apple-gpu")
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
    return maxima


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
    return report


def runtime_hashes():
    modules = ("glass", "webgl", "glass-glsl", "profiles", "parameters", "material")
    files = ["shaders/glass.wgsl", *(f"ports/web/{name}.mjs" for name in modules)]
    return {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in files}


def hardware_report(work, maxima, gpu, gl):
    """Retain both grades and the complete RGB fingerprints without duplicating the atlases."""
    def host(*args):
        return subprocess.check_output(args, text=True).strip()

    for backend, result in (("webgpu", gpu), ("webgl", gl)):
        paths = sorted((work / backend).glob("*-*.png"))
        result["rgbSha256"] = {p.name: sha256(pixels(p)).hexdigest() for p in paths
                               if p.name.startswith(("light-", "dark-"))}
    return dict(macOS=host("sw_vers", "-productVersion"), build=host("sw_vers", "-buildVersion"),
                processor=host("sysctl", "-n", "machdep.cpu.brand_string"), sourceSha256=runtime_hashes(),
                webgpu=gpu, webgl=gl, worstFrameMean=maxima)


def check_hardware(report):
    """Audit the saved measurements. Recomputing raw pixel scores requires a new capture."""
    gpu, gl = report["webgpu"], report["webgl"]
    assert gpu["browser"]["chromium"] == gl["browser"]["chromium"]
    device, context = gpu["browser"]["adapter"], gl["browser"]["adapter"]
    assert device["vendor"] == "apple" and device["architecture"].startswith("metal-")
    assert device["isFallbackAdapter"] is False and context["api"] == "WebGL 2"
    assert report["processor"].startswith("Apple M")
    assert "ANGLE Metal Renderer: " + report["processor"] in context["renderer"]
    assert report["sourceSha256"] == runtime_hashes(), "Runtime changed. Repeat the hardware study."
    errors = report["worstFrameMean"]
    assert set(errors) == {*MASKS, "crossing", "overlap"} and all(0 <= n < 1 for n in errors.values())
    original = json.loads((SAVED / "results.json").read_text())
    for backend in (gpu, gl):
        assert backend["scales"] == original["scales"]
        hashes = backend["rgbSha256"]
        scenes = ("photo", "text", *(photo + "-layers" for photo in PHOTOS))
        assert set(hashes) == {f"{theme}-{scene}.png" for theme in ("light", "dark") for scene in scenes}
        assert all(re.fullmatch("[0-9a-f]{64}", value) for value in hashes.values())
        for theme in ("light", "dark"):
            for scene in ("photo", "text"):
                row = backend["motion"][theme][scene]
                baseline = original["motion"][theme][scene]
                assert all(row[k] == baseline[k] for k in ("steps", "adjacent"))
                assert 0 <= row["face"] < min(row["previous"], 12 if scene == "photo" else 6)
                assert 0 <= row["rim"] < 14
            for photo in PHOTOS:
                layers = backend["layers"][theme][photo]
                rows = [layers[str(offset)] for offset in OFFSETS]
                assert all(r["shadow"]["outer_shadow"] < r["default"]["outer_shadow"] for r in rows)
                for profile in ("default", "shadow"):
                    assert np.mean([r[profile]["overlap"] for r in rows]) < 17
                    assert min(r[profile]["order_correlation"] for r in rows) > .5
    print(report["processor"], "WebGPU and WebGL 2 motion, scales and order passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", action="store_true", help="compare Chromium WebGPU and WebGL 2 (default SwiftShader)")
    mode.add_argument("--input", type=Path, help="grade an existing raw browser capture")
    parser.add_argument("--apple-gpu", action="store_true", help="check the Apple GPU report, or capture on Metal")
    parser.add_argument("--write", action="store_true", help="update the archive after all comparisons pass")
    options = parser.parse_args()
    if options.apple_gpu and options.input:
        parser.error("Hardware verification requires both live Chromium backends")
    if options.capture or options.input:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = options.input
            if options.capture:
                if options.apple_gpu:
                    runtime = runtime_hashes()
                source, gl = work / "webgpu", work / "webgl"
                capture(source, apple=options.apple_gpu)
                capture(gl, webgl=True, apple=options.apple_gpu)
                maxima = compare_backends(source, gl)
                # Require the same SwiftUI registration and motion tests on the fallback.
                alternate = work / "graded-webgl"
                alternate.mkdir()
                gl_grade = grade(alternate, gl)
            output = work / "graded"
            output.mkdir()
            gpu_grade = grade(output, source)
            if options.apple_gpu:
                report = hardware_report(work, maxima, gpu_grade, gl_grade)
                assert report["sourceSha256"] == runtime, "Runtime changed during capture"
                check_hardware(report)
                if options.write:
                    APPLE.parent.mkdir(parents=True, exist_ok=True)
                    APPLE.write_text(json.dumps(report, indent=2) + "\n")
            elif options.write:
                shutil.copytree(output, SAVED, dirs_exist_ok=True)
    elif options.write:
        parser.error("Use --capture or --input with --write")
    elif options.apple_gpu:
        check_hardware(json.loads(APPLE.read_text()))
    else:
        grade(SAVED)
