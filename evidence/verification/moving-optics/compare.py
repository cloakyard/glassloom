"""Regrade archived toolbar pixels only. Run from any directory, without a GPU."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from layer_metrics import ART
from scroll_metrics import registration
from toolbar_archive import BASE, THEMES, read
from toolbar_motion import MASKS, RADIUS, TRAVEL, Y, mae, reference

WEB = ROOT / "evidence/web/motion"
INNER = MASKS["rim"] & (RADIUS < 44)
LOWER = INNER & (Y > 24)
np.testing.assert_array_equal(LOWER[::-1], MASKS["highlight"])


def archives(scene, theme):
    """Undo each archive's lossless encoding, retaining its original pixel grid."""
    original = read(BASE / theme / f"{scene}.webp")
    color = BASE / "color"
    revised = original ^ read(color / theme / f"{scene}-xor.webp")
    yield "base", original, BASE / "toolbar.json"
    yield "color", revised, color / "toolbar.json"
    shade = read(BASE / theme / f"{scene}-shadow.webp") ^ read(color / theme / f"{scene}-shadow-xor.webp")
    assert (shade <= revised).all()
    yield "shadow", revised - shade, color / "shadow.json"

    name = "coffee" if scene == "photo" else f"page-{theme}"
    with Image.open(ART / f"{name}.png") as image:
        pixels = np.asarray(image.convert("RGB"))
    paper = np.concatenate([pixels[y:y+128, 140:460] for y in range(72, 202, 2)])
    yield "web", paper ^ read(WEB / theme / f"{scene}.webp"), WEB / "results.json"


def compare(scene, theme):
    steps, native = reference(scene, theme)
    positions = TRAVEL[steps]
    adjacent = np.diff(steps) == 1
    assert set(positions) == set(range(65))
    report = {"samples": len(steps), "adjacent": int(adjacent.sum())}
    for key, atlas, receipt in archives(scene, theme):
        frames = atlas.reshape(65, 128, 320, 3)
        np.testing.assert_array_equal(registration(scene, theme)(frames[TRAVEL]), TRAVEL)
        recorded = json.loads(receipt.read_text())
        recorded = recorded.get("motion", recorded)[theme][scene]
        assert len(steps) == recorded["steps"] + 1 and adjacent.sum() == recorded["adjacent"]
        diff = frames[positions].astype(np.int16) - native
        # Reproduce every archived spatial and temporal region score before splitting the rim.
        for name, mask in MASKS.items():
            assert mae(diff[:, mask]) == recorded[name], (theme, scene, key, name)
            assert mae(np.diff(diff[:, mask], axis=0)[adjacent]) == recorded[name + "_change"]
        lower = diff[:, LOWER]
        per_frame = np.abs(lower).mean(axis=(1, 2))
        peak = per_frame.argmax()
        summary = {
            "mixed_rim": recorded["rim"],
            "inner_2pt": mae(diff[:, INNER]),
            "upper": recorded["highlight"],
            "lower": mae(lower),
            "lower_change": mae(np.diff(lower, axis=0)[adjacent]),
            "lower_peak": mae(lower[peak]),
            "peak_offset_pt": int(positions[peak]),
            "signed_mean_at_peak": round(float(lower[peak].mean()), 3),
            "shadow": recorded["shadow"],
        }
        if key == "base":
            baseline = per_frame
        elif key == "color":
            delta = per_frame - baseline
            summary["largest_delta_vs_base"] = round(float(delta.max()), 3)
            summary["delta_offset_pt"] = int(positions[delta.argmax()])
            summary["samples_above_base_by_gt_1"] = int((delta > 1).sum())
        report[key] = summary
    return report


if __name__ == "__main__":
    result = {theme: {scene: compare(scene, theme) for scene in ("text", "photo")}
              for theme in THEMES}
    if sys.argv[1:] == ["--write"]:
        (HERE / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    elif sys.argv[1:]:
        sys.exit("usage: compare.py [--write]")
    else:
        assert result == json.loads((HERE / "results.json").read_text())
    print("Verified archived toolbar regions and split-rim scores against SwiftUI")
