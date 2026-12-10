"""Isolate Windows bitmap edge alignment and atlas filtering against original SwiftUI frames."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

BITMAP = runpy.run_path(str(Path(__file__).with_name("verify-images.py")))
ROOT = BITMAP["REFERENCE"]


def compare(theme, current):
    ref, old, new = [BITMAP["inspect"](folder, scale, theme) for folder, scale in
                     ((ROOT / theme / "swiftui", 2), (ROOT / "windows/before-alignment" / theme, 1), (current, 1))]
    aligned = {stage: BITMAP["read"](ROOT / "windows/alignment-only" / theme / (stage + ".png"), 1)
               for stage in ("center", "start", "end")}
    report = {}
    for name in ("start", "end"):
        rect = BITMAP["TILES"]["fit"]

        def sample(trial):
            return {"bounds_pt": trial[1]["bounds_pt"][name]["fit"],
                    "tile_mae": round(float(BITMAP["crop"](abs(trial[0][name] - ref[0][name]), rect).mean()), 3)}
        native, before, after = map(sample, (ref, old, new))
        aligned_error = round(float(BITMAP["crop"](abs(aligned[name] - ref[0][name]), rect).mean()), 3)
        assert before["bounds_pt"] != native["bounds_pt"] == after["bounds_pt"], (theme, name, before, after, native)
        assert after["tile_mae"] < aligned_error < before["tile_mae"], (theme, name, before, after)
        report[name] = dict(swiftui_bounds_pt=native["bounds_pt"], before=before, aligned_tile_mae=aligned_error, after=after)
    # All perimeter probes are on opaque, flat source texels, including those in
    # the half-opacity template. Average the four SwiftUI samples per Windows pixel.
    edges = {}
    for treatment in ("stretch", "template", "half_template"):
        native, before, after = [BITMAP["crop"](trial[0]["center"], BITMAP["TILES"][treatment])
                                 for trial in (ref, old, new)]
        alignment_control = BITMAP["crop"](aligned["center"], BITMAP["TILES"][treatment])
        assert np.array_equal(alignment_control, before), (theme, treatment, "integer-aligned control")
        h, w, _ = native.shape
        width, height = w // 2, h // 2
        points = [(x, y) for x in (0, width // 2, width - 1) for y in (0, height - 1)]
        points += [(x, y) for x in (0, width - 1) for y in (height // 4, height // 2, height * 3 // 4)]

        def pixels(image):
            return np.array([image[2*y:2*y+2, 2*x:2*x+2].mean((0, 1)) for x, y in points])
        expected, earlier, current_pixels = map(pixels, (native, before, after))
        before_errors = abs(earlier - expected).max(axis=1)
        after_errors = abs(current_pixels - expected).max(axis=1)
        assert after_errors.max() <= 4 and before_errors.max() > 8, (theme, treatment, before_errors, after_errors)
        edges[treatment] = dict(probes=len(points), max_error_before=float(before_errors.max()),
                                max_error_after=float(after_errors.max()), swiftui_top=expected[2].tolist(),
                                before_top=earlier[2].tolist(), after_top=current_pixels[2].tolist())
    report["perimeter"] = edges
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--capture", type=Path, help="directory containing the new Windows images-light and images-dark")
    args = parser.parse_args()
    result = {theme: compare(theme, args.capture / ("images-" + theme) if args.capture else ROOT / "windows" / theme)
              for theme in ("light", "dark")}
    path = (args.capture if args.capture else ROOT / "windows") / "alignment.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print("Windows fit bounds and color error checked against both native anchors in light and dark.")
