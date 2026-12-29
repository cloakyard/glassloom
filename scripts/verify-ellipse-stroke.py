#!/usr/bin/env python3
"""Recheck both 96 DPI ellipse strokes and the five neighboring border controls."""

import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "evidence/verification/shapes/windows"
PALETTES = ("light", "dark")
REPEATS = {"light": "return", "dark": "repeat"}

# Load a private copy of the original scorer. The six border tiles use the
# selected palette. The lower glass row follows the OS appearance, which
# may be independent of the palette on the ARM guest. Skip that row only.
spec = importlib.util.spec_from_file_location("shape_study", HERE / "verify-shapes.py")
shapes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shapes)
shapes.GLASS = ()


def borders(folder, palette):
    replay = folder / "strokes"
    if replay.is_dir():
        board = shapes.read(replay / f"{palette}.png", 1)
        restored = shapes.read(replay / f"{REPEATS[palette]}.png", 1)
        assert np.array_equal(board, restored), (folder, palette, "client did not restore exactly")
    else:
        board = shapes.read(folder / f"shapes-{palette}/border.png", 1)
    return shapes.tiles(board, palette, "border")


def describe(folder):
    if not (folder / "strokes").is_dir():
        return {"sequence": "separate border captures"}
    result = {"sequence": "light, dark, return, repeat", "exact_client_return": True}
    host = folder / "host.json"
    states = folder / "strokes/states.json"
    if host.is_file():
        result["host"] = json.loads(host.read_text(encoding="utf-8-sig"))
        assert result["host"]["dpi"] == 96, host
    if states.is_file():
        events = json.loads(states.read_text(encoding="utf-8-sig"))
        assert [e["step"] for e in events] == [*PALETTES, *REPEATS.values()], states
        window = events[0]["status"]["window"]
        assert window and all(e["status"]["window"] == window and e["status"]["windows"] == 1
                              and e["status"]["title"] == "Glass shapes" for e in events), states
        result["single_window"] = True
    return result


def measure(native, candidate):
    gaps = {}
    scores = shapes.compare(native, candidate, 1, "border", differences=gaps)
    return {"scores": scores, "misses": gaps, "passed": not gaps}


def compare(palette, baseline, capture):
    reference = shapes.REFERENCE / palette / "swiftui"
    conditions = json.loads((reference / "conditions.json").read_text())
    expected = "NSAppearanceNameDarkAqua" if palette == "dark" else "NSAppearanceNameAqua"
    assert conditions["appearance"] == expected and conditions["keyWindow"] and conditions["scale"] == 2
    assert not any(conditions[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    native = shapes.tiles(shapes.read(reference / "border.png", 2), palette, "border")
    previous = borders(baseline, palette)
    current = borders(capture, palette)
    before, after = (measure(native, tiles) for tiles in (previous, current))
    # The Windows images are expanded 2× by the original reader. Count changed
    # pixels on the actual client grid. Keep changes in the controls visible.
    changed = {
        name: int(np.any(current[name][0][::2, ::2] != previous[name][0][::2, ::2], axis=2).sum())
        for name in shapes.SHAPES
    }
    return {
        "swiftui_os": conditions["os"],
        "ellipse_target_at_least": round(shapes.best_overlap(native["ellipse"][1], 1) - .01, 6),
        "baseline": before,
        "candidate": after,
        "changed_pixels": changed,
    }


def recheck(baseline, capture):
    pairs = {palette: compare(palette, baseline, capture) for palette in PALETTES}
    return {
        "baseline": describe(baseline),
        "candidate": describe(capture),
        "palettes": pairs,
        "passed": all(p["candidate"]["passed"] for p in pairs.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ARCHIVE,
                        help="previous capture root in the same format (default Windows archive)")
    parser.add_argument("--capture", type=Path, required=True,
                        help="root containing strokes/{light,dark,return,repeat}.png or "
                             "shapes-{light,dark}/border.png, each 520 × 352")
    parser.add_argument("--check-recorded", type=Path, help="verify against an existing comparison JSON")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so evidence checks are active")
    report = recheck(args.baseline, args.capture)
    if args.check_recorded:
        assert report == json.loads(args.check_recorded.read_text()), args.check_recorded
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
