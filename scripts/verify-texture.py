#!/usr/bin/env python3
"""Measure moving stripe displacement and color against paired SwiftUI toolbar frames."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from stripe_metrics import BASE, CASES, NAMES, check_phase, conditions, displacement, images, mae, masks
from toolbar_metrics import specimen


def comparison(path, frames, display):
    # Use identical crops from the 36, 60 and 44 pt row at the same 8 pt offset.
    sheet = Image.new("RGB", (840, 512), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for col, (name, label) in enumerate((("w16-08", "Two colors"), ("color-08", "Eight colors"))):
        x = 136 + 352*col
        pen.text((x+172, 22), label, anchor="mm", font=font, fill="#202321")
        for row, (app, frame) in enumerate(zip(("SwiftUI", "GPUI before", "GPUI after"), frames)):
            y = 44 + 156*row
            if not col:
                pen.text((8, y+74), app, anchor="lm", font=font, fill="#202321")
            sheet.paste(Image.fromarray(frame[NAMES.index(name), 166:314, 148:492]), (x, y))
    sheet.save(path, icc_profile=display)
    sheet.crop((0, 0, 488, 512)).save(path.with_name(path.stem+"-detail.png"), icc_profile=display)


def grade(root, mode, theme):
    current = root/theme
    prior = current/"before"
    if not prior.exists():
        prior = BASE/mode/theme/"before"
    native = conditions(current/"swiftui", theme)
    for folder in (prior, current/"gpui"):
        conditions(folder, theme, native)
    frames = []
    for folder in (current/"swiftui", prior, current/"gpui"):
        a, profile = images(folder)
        if frames:
            assert profile == display, "Use the same display profile for the baseline and replay"
        display = profile
        if mode.endswith("vertical"):
            a = a.swapaxes(1, 2)
        assert mae(a[0], a[-1]) < 0.5, "The original pattern did not return"
        frames.append(a)
    reference, old, new = frames
    check_phase(reference)
    for i, case in enumerate(CASES):
        for a in (old, new):
            assert mae(a[i, 324], reference[i, 324]) < 2, case
    summary = {}
    native_bend, old_bend, new_bend = map(displacement, frames)
    summary["bend_mae_pt"] = dict(before=mae(old_bend, native_bend), after=mae(new_bend, native_bend))
    summary["outermost_pt"] = {k: a[:, 0].round(2).tolist() for k, a in
                               zip(("swiftui", "before", "gpui"), (native_bend, old_bend, new_bend))}
    assert summary["bend_mae_pt"]["after"] < 1.0, summary
    for pattern in ("w16", "w10", "w20", "color"):
        ids = [i for i, n in enumerate(NAMES) if n.startswith(pattern+"-")]
        first = CASES[ids[0]]
        gaps = (int(first["gap"]), int(first["second_gap"]))
        face, rim, icons = masks(gaps)
        for a in frames:
            assert a[ids][:, icons].min() >= 245, "A foreground symbol moved or picked up the backdrop"
        result = {"frames": len(ids)}
        for key, mask in (("face", face), ("rim", rim)):
            target, before, after = [a[ids][:, mask].astype(float) for a in frames]
            scores = dict(before=mae(before, target), after=mae(after, target))
            assert scores["after"] < scores["before"], (pattern, key, scores)
            result[key+"_rgb_mae"] = scores
            if key == "face":
                change = [np.diff(v, axis=0) for v in (target, before, after)]
                result["change_rgb_mae"] = dict(before=mae(change[1], change[0]), after=mae(change[2], change[0]))
                assert result["change_rgb_mae"]["after"] < result["change_rgb_mae"]["before"]
        summary[pattern] = result
    if mode == "texture":
        comparison(root/(theme+".png"), frames, display)
    return summary


def legacy(root):
    """Recheck both original stripe positions, preserving the pre-refraction renderer."""
    results = {}
    for mode in ("mixed", "vertical", "uneven", "uneven-vertical"):
        _, rim, _ = masks((8, -8) if mode.startswith("uneven") else (8, 8))
        if mode.endswith("vertical"):
            rim = rim.T
        results[mode] = {}
        for theme in ("light", "dark"):
            earlier = BASE.parent/"rim"/mode/theme
            new = root/mode/theme/"gpui"
            results[mode][theme] = {}
            states = json.loads((new/"conditions.json").read_text())
            old_states = json.loads((earlier/"gpui/conditions.json").read_text())
            for name in ("striped-a.png", "striped-b.png"):
                assert states[name] == old_states[name]
                native, old, current = [specimen(d/name)[rim] for d in (earlier/"swiftui", earlier/"gpui", new)]
                scores = dict(before=mae(old, native), after=mae(current, native))
                assert scores["after"] < scores["before"], (mode, theme, name, scores)
                results[mode][theme][name] = scores
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--texture-vertical", action="store_const", dest="mode", const="texture-vertical")
    modes.add_argument("--texture", action="store_const", dest="mode", const="texture")
    modes.add_argument("--legacy", action="store_true")
    args = parser.parse_args()
    if args.legacy:
        (args.root/"results.json").write_text(json.dumps(legacy(args.root), indent=2)+"\n")
        return
    mode = args.mode or "texture"
    report = {"axis": "vertical" if mode.endswith("vertical") else "horizontal"}
    for theme in ("light", "dark"):
        data = grade(args.root, mode, theme)
        print(theme, data["bend_mae_pt"], data["w16"]["face_rgb_mae"])
        report[theme] = data
    (args.root/"results.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
