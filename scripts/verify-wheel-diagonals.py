#!/usr/bin/env python3
"""Compare nested precise diagonals and discrete wheel handoff in both orientations."""
import argparse
import json
from pathlib import Path
from shutil import copyfile
import runpy

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-nested-scroll.py")))
measure, plans = study["measure"], study["PLAN"]
precise = plans["precise"] + plans["diagonals"]
archive = study["ARCHIVE"] / "diagonals"


STAGES = ("inner-first", "inner-edge", "cross-mid-forward", "cross-mid-tie")
NOTCH_STAGES = ("inner-first", "inner-edge", "rail-across")


def lens_error(reference, image, scale):
    """Mean absolute sRGB channel error across two 112 × 40 pt capsules."""
    if scale == 1:
        # Integrate the four native 2× samples that cover one compositor pixel.
        reference = reference.reshape(352, 2, 520, 2, 3).mean(axis=(1, 3))
    assert reference.shape == image.shape == (352*scale, 520*scale, 3)
    y, x = (np.indices((40*scale, 112*scale)) + .5) / scale
    distance = np.hypot(np.maximum(abs(x - 56) - 36, 0), y - 20) - 20
    masks = {"interior": distance < -2, "rim": (distance >= -2) & (distance <= 0)}
    delta = np.abs(reference.astype(float) - image)
    lenses = [delta[143*scale:183*scale, left*scale:(left+112)*scale] for left in (44, 274)]
    return {name: round(float(np.stack([crop[mask] for crop in lenses]).mean()), 2)
            for name, mask in masks.items()}


def regular_lens_errors(folder):
    read = study["SCROLL"]["read_image"]
    return {stage: lens_error(read(folder/"swiftui"/(stage + ".png"), 2),
                              read(folder/"gpui"/(stage + ".png"), 2, True), 2)
            for stage in STAGES}


def save_compact(root, destination):
    """Retain delivery logs, all offset strips and the stills used to grade optics."""
    for receipt in root.rglob("input.json"):
        folder = receipt.parent
        events = json.loads(receipt.read_text())["events"]
        stages = NOTCH_STAGES if len(events) == len(plans["notches"]) else STAGES
        files = ["input.json", "profiles.png", "start.png", events[-1]["stage"] + ".png",
                 *(stage + ".png" for stage in stages)]
        if (folder/"vulkan.txt").exists():
            files.append("vulkan.txt")
        output = destination/folder.relative_to(root)
        output.mkdir(parents=True, exist_ok=True)
        for name in files:
            copyfile(folder/name, output/name)
    copyfile(root/"results.json", destination/"results.json")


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
    parser.add_argument("--archive", type=Path, help="save a compact copy of a newly packed run")
    args = parser.parse_args()
    if args.archive and (not args.pack or args.archive.resolve().is_relative_to(args.root.resolve())):
        parser.error("--archive requires --pack and a destination outside the capture directory")
    if bool(args.linux) != bool(args.page):
        parser.error("A Linux comparison requires its page orientation")
    report = linux(args.root, args.page, args.linux, args.reference, args.pack) if args.linux else mac(args.root, args.before, args.pack)
    file = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(file.read_text()), file
    else:
        file.write_text(json.dumps(report, indent=2) + "\n")
    if args.archive:
        save_compact(args.root, args.archive)
    print("Nested diagonal wheel comparison verified:", args.root)
