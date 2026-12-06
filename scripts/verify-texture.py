#!/usr/bin/env python3
"""Measure moving stripe displacement and color against paired SwiftUI toolbar frames."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import LAYOUTS, lane, rim_samples, specimen

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/interaction/refraction"
with (ROOT / "reference/groups/texture.csv").open() as f:
    CASES = list(csv.DictReader(f))
NAMES = [c["name"] for c in CASES]
SIZE = 640
COLUMNS = 6


def images(folder):
    # Store only the square specimen, dropping title bar margins. WebP is lossless.
    atlas = folder / "frames.webp"
    if not atlas.exists() or any(p.stat().st_mtime > atlas.stat().st_mtime for p in folder.glob("*.png")):
        sheet = Image.new("RGB", (COLUMNS*SIZE, ((len(CASES)+COLUMNS-1)//COLUMNS)*SIZE))
        for i, name in enumerate(NAMES):
            with Image.open(folder/(name+".png")) as im:
                assert im.width in (896, 900) and im.height >= SIZE
                sheet.paste(im.crop((im.width//2-320, 0, im.width//2+320, SIZE)), (i%COLUMNS*SIZE, i//COLUMNS*SIZE))
                if i == 0:
                    profile = im.info["icc_profile"]
                assert profile == im.info["icc_profile"], name
        sheet.save(atlas, lossless=True, method=2, icc_profile=profile)
    with Image.open(atlas) as im:
        a = np.asarray(im)
        return a.reshape(-1, SIZE, COLUMNS, SIZE, 3).transpose(0, 2, 1, 3, 4).reshape(-1, SIZE, SIZE, 3)[:len(CASES)], im.info["icc_profile"]


def conditions(folder, theme, native=None):
    info = json.loads((folder/"conditions.json").read_text())
    if native is None:
        assert info["dark"] == (theme == "dark") and info["key"] and info["scale"] == 2
        assert not any(info[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        return info
    assert set(info) == {n+".png" for n in NAMES}
    for state in info.values():
        assert state["applicationActive"] and state["keyWindow"]
        assert state["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
        assert all(state[k] == native[k] for k in ("os", "scale", "reduceMotion", "increaseContrast", "reduceTransparency"))


def masks(gaps):
    y, x = np.ogrid[:SIZE, :SIZE]
    face = np.zeros((SIZE, SIZE), dtype=bool)
    rim, icons = face.copy(), face.copy()
    for row, sizes in enumerate(LAYOUTS):
        cy = row*160 + 80
        for offset, radius in zip(lane(sizes, gaps, 2)[0], sizes):
            dx, dy = x-320-offset+.5, y-cy+.5
            face |= (dx**2 + dy**2 < (radius-4)**2) & ((abs(dx)>10) | (abs(dy)>10))
            icons |= (abs(dx) < 2) & (abs(dy) < 2)
        for yy, xx, _ in rim_samples(sizes, gaps, outer_only=True):
            rim[cy+yy, 320+xx] = True
    return face, rim, icons


def displacement(frames):
    # The first harmonic of red minus blue gives stripe phase. Start inside the
    # face, where the bend is small, and unwrap toward the edge across one period.
    assert [int(c["offset_pt"]) for c in CASES[:16]] == list(range(0, 32, 2))
    wave = np.exp(2j*np.pi*np.arange(16)/16)

    def phase(y, x):
        rgb = frames[:16, y, x].astype(float)
        return wave @ (rgb[..., 0]-rgb[..., 2])

    profiles = []
    for row, sizes in enumerate(LAYOUTS):
        offsets = lane(sizes, 8, 2)[0]
        for side, index in ((-1, 0), (1, 2)):
            x = 320 + offsets[index] + side*(sizes[index]-np.arange(20, 0, -1)) - int(side < 0)
            # Sample centers at 9.75, 9.25, ... 0.25 pt inward from the exposed edge.
            face, bare = phase(row*160+80, x), phase(324, x)
            assert min(abs(face)) > 120 and min(abs(bare)) > 120
            delta = np.unwrap(np.angle(face*bare.conj())) * (-side*32/(2*np.pi))
            profiles.append(delta[::-1])
    return np.array(profiles)


def mae(a, b):
    return round(float(np.mean(abs(a.astype(float)-b))), 3)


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
    # Check an uncovered line in the third lane, clear of window controls on either axis.
    for i, case in enumerate(CASES):
        if case["palette"] == "pair":
            width = int(case["stripe_width_pt"])*2
            orange = ((np.arange(SIZE)-int(case["offset_pt"])*2)//width) % 2 == 0
            assert np.array_equal(reference[i, 324, :, 0] > 150, orange), case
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
