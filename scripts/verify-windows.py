"""Regrade offscreen HLSL against the recorded SwiftUI steps and color chart."""
from pathlib import Path
import argparse
import json

import numpy as np
from PIL import Image
from fixture import capsule_masks, check_contrast_capsule, check_regular_capsule

ROOT = Path(__file__).resolve().parents[1]


def measure(directory, mode, warp=False, state="standard", *, recorded=False):
    crop = [428, 269, 972, 461]
    if not warp:
        conditions = json.loads((directory / "conditions.json").read_text())
        assert conditions["shader"] == "HLSL" and conditions["device"] and conditions["backend"]
        assert conditions["dark"] == (mode == "dark") and not conditions["increased_contrast"]
        assert conditions["scale"] == 2 and conditions["center"] == [272, 96]
        assert conditions["crop"] == crop
    reference = ROOT / "reference/fixtures/macos"
    if state == "standard":
        reference /= "dark" if mode == "dark" else ""
    else:
        reference /= "contrast/increased"
        if state == "inactive":
            reference /= "inactive"
        reference /= mode
    result = {}
    for style in ("clear", "regular", "frosted"):
        if state == "inactive":
            source = reference / f"chart-swiftui-{style}-inactive.png"
        else:
            folder = "strength" if state == "standard" and style == "frosted" else ""
            source = reference / folder / f"steps-swiftui-{style}.png"
        with Image.open(source) as image:
            expected = np.asarray(image.convert("RGB").crop(crop))
        if not warp:
            with Image.open(directory / f"{style}-swiftui.png") as image:
                assert np.array_equal(expected, np.asarray(image)), "reference crop changed"
        with Image.open(directory / f"{style}-hlsl.png") as image:
            actual = np.asarray(image.convert("RGB"))
        assert actual.shape == expected.shape == (192, 544, 3)
        _, masks = capsule_masks(expected, 96, scale=2, shoulders=True)
        inside, rim = masks["interior"], masks["rim"]
        diff = np.abs(actual.astype(float) - expected)
        result[style] = dict(interior=round(float(diff[inside].mean()), 2),
                             rim=round(float(diff[rim].mean()), 2))
        # The older dark curve missed the active steps by 7.7 levels and
        # the inactive chart by 2.6. Guard the Clear crest independently.
        face_limit = 8 if state == "standard" else 5
        if state != "standard" and mode == "dark" and style == "regular":
            face_limit = 2
        assert diff[inside].mean() < face_limit, (mode, state, style, "interior", result[style])
        if state == "standard" and not recorded:
            # Historical readbacks retain their original scores. Fresh ones
            # use the same tonal-step limits as Metal and software Vulkan.
            if style == "clear":
                assert diff[rim].mean() < 4 and diff[inside].mean() < 2, (mode, style, result[style])
            elif style == "regular":
                result[style]["shoulders"] = round(float(diff[masks["shoulders"]].mean()), 2)
                check_regular_capsule(result[style], steps=True, dark=mode == "dark")
        if state == "increased" and style != "frosted" and not recorded:
            result[style]["shoulders"] = round(float(diff[masks["shoulders"]].mean()), 2)
            check_contrast_capsule(result[style], style, steps=True)
        if state != "standard":
            # A missing inactive edge ray leaves an 11–12 level Clear
            # error on the color chart even if the center looks correct.
            rim_limit = 11 if style in ("clear", "regular") else 15
            if state == "inactive" and style == "clear":
                rim_limit = 6
            assert diff[rim].mean() < rim_limit, (mode, state, style, "rim", result[style])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--warp", "--readback", action="store_true", help="grade the native D3D11 test output against the original SwiftUI images")
    parser.add_argument("--contrast", action="store_true", help="include active and inactive high-contrast D3D11 readbacks")
    parser.add_argument("--web-capsules", action="store_true", help="also compare 24 active D3D11 crops to SwiftUI and WebGPU")
    args = parser.parse_args()
    if args.contrast and not args.warp:
        parser.error("--contrast requires --readback or --warp")
    if args.web_capsules and (not args.contrast or args.check_recorded):
        parser.error("--web-capsules requires fresh D3D11 readbacks with --contrast")
    results = {mode: measure(args.directory / mode, mode, args.warp, recorded=args.check_recorded)
               for mode in ("light", "dark")}
    if args.contrast:
        for state in ("increased", "inactive"):
            results[state] = {mode: measure(args.directory / state / mode, mode, True, state, recorded=args.check_recorded)
                              for mode in ("light", "dark")}
    if args.web_capsules:
        from fixture import read_rgb
        from glass_replay import check_web_capsules

        def readback(theme, contrast, chart, style):
            folder = args.directory / ("increased" if contrast else "") / theme
            if chart != "steps-backdrop":
                folder /= chart
            return read_rgb(folder, f"{style}-hlsl")

        swift, web = check_web_capsules(readback=readback)
        (args.directory / "capsules.json").write_text(json.dumps({"swiftui": swift, "webgpu": web}, indent=2)+"\n")
    path = args.directory / "summary.json"
    if args.check_recorded:
        assert results == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(results, indent=2)+"\n")
    print("Offscreen HLSL vs SwiftUI, mean absolute error per RGB channel out of 255", results)
