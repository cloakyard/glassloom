"""Compare WebGPU and WebGL capsule pixels against GPUI Metal and SwiftUI at recorded scale."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from fixture import (capsule_masks, center_y, check_contrast_capsule,
                     check_regular_capsule, read_rgb, transect_offset)
from glass_replay import FIXTURES, WEBGPU, read_web_crop

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/web/glass"
RGB_TOLERANCE = 1
CHARTS = (
    ("backdrop", "glass", "gpui-regular", "swiftui-clear", "swiftui-regular"),
    ("backdrop-shifted", "shifted", "gpui-regular-shifted", "swiftui-clear-shifted", "swiftui-regular-shifted"),
    ("steps-backdrop", "steps-gpui-clear", "steps-gpui-regular", "steps-swiftui-clear", "steps-swiftui-regular"),
)


def cases():
    for theme in ("light", "dark"):
        for contrast in (False, True):
            folder = FIXTURES / "macos"
            if contrast:
                folder /= "contrast/increased/" + theme
            elif theme == "dark":
                folder /= "dark"
            for bare, clear, regular, native_clear, native_regular in CHARTS:
                source = read_rgb(folder, bare)
                w = source.shape[1]
                scale = w / 700
                cy = center_y(source, read_rgb(folder, native_clear))
                x, y = round(w/2 - 136*scale), round(cy - 48*scale)
                crop = [x, y, int(272*scale), int(96*scale)]
                for mode, metal, native, strength in [("clear", clear, native_clear, 0),
                                                      ("regular", regular, native_regular, 0.5)]:
                    name = f"{theme}-{'increased' if contrast else 'standard'}-{bare}-{mode}"
                    lens = dict(x=226, y=cy/scale-38, width=248, height=76, radius=38,
                                scale=scale, strength=strength, dark=theme == "dark", contrast=contrast)
                    yield dict(id=name, lens=lens, crop=crop), source, cy, folder, metal, native


def capture(out, webgl, calibration=None):
    inputs = []
    for spec, pixels, *_ in cases():
        inputs.append(spec)
        # Match the other GPU replays by feeding the original RGB bytes without an ICC transform.
        Image.fromarray(pixels.astype("uint8")).save(out/(spec["id"] + "-source.png"))
    (out/"inputs.json").write_text(json.dumps(inputs))
    flags = ["--webgl"] if webgl else []
    if calibration is not None:
        flags.extend(["--calibration", calibration])
    subprocess.run(["node", "site/scripts/capture-web-glass.mjs", out, *flags], cwd=ROOT, check=True)


def grade(folder, webgl=False, webgpu=WEBGPU, *, custom=False):
    results = {}
    offsets = {}
    for spec, pixels, cy, refs, metal, native in cases():
        x, y, w, h = spec["crop"]
        area = np.s_[y:y+h, x:x+w]
        actual = read_web_crop(folder, spec["id"])
        assert actual.shape == (h, w, 3)
        lens = spec["lens"]
        _, masks = capsule_masks(pixels, cy, shoulders=lens["strength"] == .5 or lens["contrast"])
        assert np.array_equal(actual[:2], pixels[area][:2]), spec["id"]
        scores = results[spec["id"]] = {}
        if webgl:
            # Compare both the fill and the thin rim with the existing
            # browser capture, independently of the native fit.
            delta = abs(actual - read_web_crop(webgpu, spec["id"]))
            for region, mask in masks.items():
                error = float(delta[mask[area]].mean())
                assert error < RGB_TOLERANCE, (spec["id"], region, "WebGL 2 vs WebGPU", error)
                scores["webgpu_" + region] = round(error, 3)
        for target, label in [(metal, "metal"), (native, "swiftui")]:
            directory = refs
            if label == "metal" and spec["lens"]["contrast"]:
                # The first increased-contrast capture predates the Metal correction.
                # The calibrated Metal archive retains only the held-out steps.
                if not target.startswith("steps-"):
                    continue
                directory = FIXTURES / "macos/contrast/metal" / refs.name
            expected = read_rgb(directory, target)[area]
            delta = abs(actual - expected)
            if not custom and label == "swiftui" and lens["strength"] == 0 and "steps" not in spec["id"]:
                offset = transect_offset(actual, expected, cy - y, lens["scale"], increased_contrast=lens["contrast"])
                assert offset < (.5 if lens["contrast"] else .25), (spec["id"], "Clear stripe displacement", offset)
                offsets[spec["id"]] = round(offset, 3)
            for region, mask in masks.items():
                scores[label + "_" + region] = round(float(delta[mask[area]].mean()), 3)
        if lens["contrast"] and not custom:
            check_contrast_capsule({k: scores["swiftui_" + k] for k in masks},
                                   "clear" if lens["strength"] == 0 else "regular", steps="steps" in spec["id"])
        elif not custom and lens["strength"] == .5:
            check_regular_capsule({k: scores["swiftui_" + k] for k in masks},
                                  steps="steps" in spec["id"], dark=lens["dark"])
        # The newer WGSL contrast fit intentionally differs from the old Metal fit.
        # Preserve the same comparison limit and report all mismatches separately.
        if not spec["lens"]["contrast"]:
            assert scores["metal_interior"] < 4, (spec["id"], scores)
        assert scores["swiftui_interior"] < (9 if spec["lens"]["strength"] == 0 else 12), (spec["id"], scores)
    maxima = {}
    for row in results.values():
        for key, score in row.items():
            maxima[key] = max(maxima.get(key, 0), score)
    print(len(results), "WebGL 2" if webgl else "WebGPU", "frames · worst mean absolute RGB differences / 255", maxima)
    differences = [name for name, row in results.items() if row.get("metal_interior", 0) >= 4]
    print("At or above 4/255 vs the historical Metal reference", differences)
    if differences:
        print("Increased contrast uses the SwiftUI limits.")
    report = dict(browser=json.loads((folder/"browser.json").read_text()), maxima=maxima,
                  aboveMetalLimit=differences, frames=results)
    if offsets:
        report["clear_median_offset_pt"] = offsets
    return report


def check_swiftui_fit(report, baseline):
    """A better face cannot offset a worse rim, even on a single backdrop."""
    frames, reference = report["frames"], baseline["frames"]
    if frames.keys() != reference.keys():
        raise AssertionError(f"Different SwiftUI cases: {sorted(frames.keys() ^ reference.keys())}")
    regressions = []
    for name, scores in frames.items():
        for region in ("swiftui_interior", "swiftui_rim", "swiftui_shoulders"):
            if (region in reference[name]) != (region in scores):
                raise AssertionError(f"Missing {region} in comparison for {name}")
            if region not in reference[name] and region not in scores:
                continue
            before, after = reference[name][region], scores[region]
            if not after < before + RGB_TOLERANCE:
                regressions.append(f"{name} {region}: {before} -> {after} / 255")
    if regressions:
        raise AssertionError("SwiftUI fit regressed\n" + "\n".join(regressions))


def compare_profile(profile):
    # Resolve the same file in both browsers. Never compare a customized
    # WebGL pass with the stock WebGPU archive or update the defaults.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "input.calibration"
        source.write_bytes(profile.read_bytes())
        gpu = root / "webgpu"
        gl = root / "webgl"
        reports = {}
        for folder in (gpu, gl):
            folder.mkdir()
            capture(folder, folder == gl, source)
            reports[folder.name] = grade(folder, folder == gl, gpu, custom=True)
        return {"calibration": source.read_text(), **reports}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", help="exercise Chromium with a software adapter")
    parser.add_argument("--write", action="store_true", help="save fresh graded browser crops")
    parser.add_argument("--webgl", action="store_true", help="use the WebGL 2 translation and the same optical limits")
    parser.add_argument("--calibration", type=Path, help="replay a saved profile on both browser backends")
    parser.add_argument("--report", type=Path, help="write profile measurements to a new JSON file")
    options = parser.parse_args()
    if options.calibration:
        if options.write or options.capture or options.webgl:
            parser.error("--calibration runs both captures and cannot update the baseline")
        if options.report and options.report.exists():
            parser.error("--report needs a new file")
        results = compare_profile(options.calibration)
        if options.report:
            with options.report.open("x") as output:
                json.dump(results, output, indent=2)
                output.write("\n")
        raise SystemExit(0)
    if options.report:
        parser.error("--report requires --calibration")
    archive = ARCHIVE.with_name("webgl") if options.webgl else ARCHIVE
    if options.capture:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            capture(work, options.webgl)
            report = grade(work, options.webgl)
            if not options.write:
                # Both renderers use the same reviewed SwiftUI scores. Leave
                # explicit calibration experiments and baseline updates separate.
                check_swiftui_fit(report, json.loads((WEBGPU/"results.json").read_text()))
            else:
                archive.mkdir(parents=True, exist_ok=True)
                for filename in ["browser.json", *(k + ".png" for k in report["frames"])]:
                    (archive/filename).write_bytes((work/filename).read_bytes())
                (archive/"results.json").write_text(json.dumps(report, indent=2) + "\n")
    elif options.write:
        parser.error("Use --capture with --write")
    else:
        baseline = archive if options.webgl else WEBGPU
        if not baseline.is_dir():
            parser.error("run --capture --webgl or restore evidence/web/webgl")
        assert grade(baseline, options.webgl) == json.loads((baseline/"results.json").read_text())
