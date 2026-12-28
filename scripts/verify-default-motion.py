#!/usr/bin/env python3
"""Compare each compact default lens's response with the same SwiftUI transition."""
import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np

SHAPES = runpy.run_path(str(Path(__file__).with_name("verify-shapes.py")))
ROOT = SHAPES["REFERENCE"]
REVISION = ROOT.parent / "capsule-refraction/shapes"
PROOF = ROOT.parents[1] / "verification/shapes"
OFFSETS = SHAPES["OFFSETS"]
COLORS = ("gray", "plum-amber", "teal-cream")


def response(actual, expected):
    """Project the RGB change onto the native change, before any spatial averaging."""
    a, b = actual.astype(np.float64), expected.astype(np.float64)
    assert a.shape == b.shape and a.ndim == 2 and a.shape[1] == 3
    native = (b*b).sum()
    assert native > 0, "SwiftUI must change"
    # Two different comparisons with a frozen lens (all changes zero).
    # A near-static lens can beat zero yet still be much closer to zero than SwiftUI.
    residual = ((a-b)**2).sum()
    gain = (a*b).sum() / native
    return dict(gain=round(float(gain), 6), relative_rmse=round(float(np.sqrt(residual/native)), 6),
                beats_frozen=bool(residual < native), closer_to_swiftui=bool(residual < (a*a).sum()))


def interiors(reference):
    # Same 76 × 72 pt compact lenses and rim exclusion as the desktop study.
    mask = SHAPES["read"](reference/"mask.png", 2)[:, :, 0] > 127
    for x in (200, 520, 840):
        region = np.s_[248:440, x-148:x+148]
        face = mask[region]
        yy, xx = np.nonzero(face)
        assert xx.size and (np.ptp(xx)+1, np.ptp(yy)+1) == (152, 144) and face[96, 148]
        yield region, SHAPES["erode"](face)


def changes(folder, regions, scale, metal, *, native=False):
    frames = []
    for index, offset in enumerate(OFFSETS):
        image = SHAPES["read"](folder/f"shift-{index}.png", scale, metal)
        SHAPES["check_backdrop"](image, offset)
        frames.append([image[region][body] for region, body in regions])
    for column in zip(*frames, strict=True):
        drift = abs(column[0] - column[-1])
        if native:
            assert drift.max() <= 4 and drift.mean() < .01
        else:
            assert not drift.any(), (folder, "failed to restore")
        yield np.diff(column, axis=0)


def board(folder, scale, metal, regions, expected):
    return {color: [response(a, b) for a, b in zip(actual, native, strict=True)]
            for color, actual, native in zip(COLORS, changes(folder, regions, scale, metal), expected, strict=True)}


def reference_frames(root, theme):
    reference = root/theme/"swiftui"
    conditions = json.loads((reference/"conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    regions = list(interiors(ROOT/theme/"swiftui"))
    expected = list(changes(reference, regions, 2, False, native=True))
    return regions, expected, conditions


def archive(root):
    result = {}
    for theme in ("light", "dark"):
        regions, expected, conditions = reference_frames(root, theme)
        mac = root/theme/"gpui"
        windows = json.loads((mac/"conditions.json").read_text())
        for i in range(len(OFFSETS)):
            window = windows[f"shift-{i}.png"]
            assert window["applicationActive"] and window["mainWindow"]
            assert all(window[k] == v for k, v in conditions.items())
        scores = result[theme] = {}
        scores["metal-2"] = board(mac, 2, True, regions, expected)
        for backend in ("x11", "wayland"):
            for scale in (1, 2):
                label = f"{backend}-{scale}"
                folder = root/"linux"/theme/label
                assert "llvmpipe" in (folder/"vulkan.txt").read_text()
                scores[label] = board(folder, scale, False, regions, expected)
        if root == REVISION:
            # WARP used the original SwiftUI reference, independently of the Metal/Linux repeat.
            regions, expected, _ = reference_frames(ROOT, theme)
            scores["d3d11-1"] = board(PROOF/"windows"/f"shapes-{theme}", 1, False, regions, expected)
    return result


def issues(themes):
    for theme, windows in themes.items():
        for backend, scores in windows.items():
            for color, samples in scores.items():
                for start, end, row in zip(OFFSETS[:-1], OFFSETS[1:], samples, strict=True):
                    if not row["beats_frozen"] or not row["closer_to_swiftui"]:
                        yield f'{theme} {backend} {color} {start} → {end} pt, gain {row["gain"]:.4f}'


def web(folder, comparison):
    suite = runpy.run_path(str(Path(__file__).with_name("verify-web-shapes.py")))
    environment = json.loads((folder/"environment.json").read_text())
    assert environment["os"] and any("/shapes.astro" in k for k in environment["sha256"])
    result = {}
    for theme in ("light", "dark"):
        regions, expected, _ = reference_frames(ROOT, theme)
        for engine in ("chromium", "firefox", "webkit"):
            for scale in (1, 2):
                path = folder/engine/f"{theme}-{scale}"
                trace = json.loads((path/"trace.json").read_text())
                assert (trace["engine"], trace["theme"], trace["scale"]) == (engine, theme, scale)
                assert trace["version"] and trace["renderer"].startswith(("WebGPU", "WebGL 2"))
                assert trace["tab"] in ("Tab", "Alt+Tab") and not trace["artwork"]
                assert trace["steps"] == [
                    {"offset": pos, "focus": f'- slider "Move color boundary": "{pos}"'} for pos in OFFSETS
                ], path
                result[f"{engine}-{theme}-{scale}"] = suite["isolated"](
                    path, theme, scale, trace["renderer"],
                    lambda name: suite["read_tile"](path/(name+".png"), scale))
                comparison[theme][f"{engine}-{scale}"] = board(path, scale, False, regions, expected)
    return result


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so all comparisons execute")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-recorded", action="store_true", help="require the archived results, including any gaps")
    mode.add_argument("--json", action="store_true", help="print the full report")
    parser.add_argument("--board", type=Path, help="grade a new directory with shift-0.png through shift-5.png")
    parser.add_argument("--web", type=Path, help="grade a fresh test-default-motion.mjs output directory")
    parser.add_argument("--theme", choices=("light", "dark"))
    parser.add_argument("--scale", type=int, choices=(1, 2))
    parser.add_argument("--metal", action="store_true", help="crop a Metal window title bar")
    args = parser.parse_args()
    report = {"offsets_pt": list(OFFSETS)}
    if args.board:
        if not args.theme or not args.scale or args.check_recorded or args.web:
            parser.error("--board needs --theme and --scale and cannot use --check-recorded or --web")
        regions, expected, _ = reference_frames(ROOT, args.theme)
        scores = board(args.board, args.scale, args.metal, regions, expected)
        report["comparison"] = {args.theme: {str(args.board): scores}}
    else:
        if args.theme or args.scale or args.metal:
            parser.error("--theme, --scale and --metal need --board")
        report.update(original=archive(ROOT), comparison=archive(REVISION))
        report["web_tiles"] = web(args.web or PROOF/"response/web", report["comparison"])
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        if args.check_recorded:
            baseline = PROOF/"response/results.json"
            assert report == json.loads(baseline.read_text()), baseline
        if "original" in report:
            print(f'{len(list(issues(report["original"])))} original Metal/Linux transitions closer to frozen')
        gaps = list(issues(report["comparison"]))
        for gap in gaps:
            print(gap)
        print(f"{len(gaps)} open transitions in the comparison")
        if gaps:
            sys.exit(1)
