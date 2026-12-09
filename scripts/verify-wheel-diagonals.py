#!/usr/bin/env python3
"""Compare nested precise diagonals and discrete wheel handoff in both orientations."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-nested-scroll.py")))
measure, plans = study["measure"], study["PLAN"]
precise = plans["precise"] + plans["diagonals"]
archive = study["ARCHIVE"] / "diagonals"


def regular_lens_errors(folder):
    """Mean absolute sRGB channel error at the four published 2× Mac positions."""
    y, x = (np.indices((80, 224)) + .5) / 2
    distance = np.hypot(np.maximum(abs(x - 56) - 36, 0), y - 20) - 20
    masks = {"interior": distance < -2, "rim": (distance >= -2) & (distance <= 0)}
    result = {}
    for stage in ("inner-first", "inner-edge", "cross-mid-forward", "cross-mid-tie"):
        images = [study["SCROLL"]["read_image"](folder/app/(stage + ".png"), 2, app == "gpui")
                  for app in ("swiftui", "gpui")]
        delta = np.abs(images[0].astype(np.int16) - images[1])
        lenses = [delta[286:366, 2*left:2*(left+112)] for left in (44, 274)]
        result[stage] = {name: round(float(np.stack([crop[mask] for crop in lenses]).mean()), 2)
                         for name, mask in masks.items()}
    return result


def mac(root, before, pack):
    result = {}
    for page in ("vertical", "horizontal"):
        result[page] = {}
        for theme in (("light",) if before else ("light", "dark")):
            result[page][theme] = {}
            for mode in (("precise",) if before else ("precise", "notches")):
                folder = (root/"notches" if mode == "notches" else root)/page/theme/"forward"
                plan = plans["notches"] if mode == "notches" else precise
                pair, restored = {}, {}
                for app in ("swiftui", "gpui"):
                    pair[app], dispatch, restored[app] = measure(folder/app, theme, plan,
                        app=app, page=page, compact=True, pack=pack)
                    assert dispatch == "system"
                ref = pair["swiftui"]
                mismatches = [step["stage"] for step in plan if ref[step["stage"]] != pair["gpui"][step["stage"]]]
                if mode == "precise":
                    assert ref["bare-diagonal"][0] == 8 and ref["rail-small-diagonal"][0] == 16
                    assert [ref[k][0] for k in ("cross-prime-child", "cross-mid-forward", "cross-mid-reverse")] == [32, 46, 32]
                    assert ref["parallel-edge-forward"][0] - ref["parallel-prime-end"][0] == 7
                    assert ref["cross-mid-tie"][0] == (40 if page == "vertical" else 32)
                if before:
                    assert "rail-small-diagonal" in mismatches and pair["gpui"]["cross-mid-forward"][0] == 39
                else:
                    assert not mismatches, (page, theme, mismatches)
                result[page][theme][mode] = {**pair, "compared": len(plan), "mismatches": mismatches, "return_lenses": restored}
                if mode == "precise" and not before:
                    result[page][theme][mode]["regular_lens_error_srgb"] = regular_lens_errors(folder)
    return result


def linux(root, page, theme, reference, pack):
    result = {}
    for backend in ("x11", "wayland"):
        continuous = backend == "wayland"
        plan = precise if continuous else plans["notches"]
        mac_root = reference if continuous else reference/"notches"
        native, _, _ = measure(mac_root/page/theme/"forward/swiftui", theme, plan, app="swiftui", page=page, compact=True)
        for scale in (1, 2):
            key = f"{backend}-{scale}"
            positions, _, restored = measure(root/key, theme, plan, backend=backend, scale=scale,
                page=page, compact=True, pack=pack, continuous=continuous)
            assert positions == native, (key, {k:(v,native[k]) for k,v in positions.items() if v != native[k]})
            result[key] = {"compared": len(plan), "positions": positions, "return_lenses": restored}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--before", action="store_true")
    mode.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--page", choices=("vertical", "horizontal"))
    parser.add_argument("--reference", type=Path, default=archive/"mac")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--pack", action="store_true")
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if bool(args.linux) != bool(args.page):
        parser.error("A Linux comparison requires its page orientation")
    report = linux(args.root, args.page, args.linux, args.reference, args.pack) if args.linux else mac(args.root, args.before, args.pack)
    file = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(file.read_text()), file
    else:
        file.write_text(json.dumps(report, indent=2) + "\n")
    print("Nested diagonal wheel comparison verified:", args.root)
