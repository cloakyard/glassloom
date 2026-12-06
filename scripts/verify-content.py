#!/usr/bin/env python3
"""Compare vertically scrolling photos, type and independent overlapping toolbar pairs."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scroll_metrics import Recording, movie, registration

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT/"reference/groups"
BASE = ROOT/"evidence/interaction/content"


def mae(diff):
    return round(float(np.abs(diff).mean()), 3)


def scrolling(root, scene, theme, video):
    register = registration(scene, theme)
    native, current = [Recording(root/theme/app, theme, register) for app in ("swiftui", "gpui")]
    old = root/theme/"before"
    prior = Recording(old if old.exists() else BASE/scene/theme/"before", theme, register)
    runs = [native, prior, current]
    assert len({r.os for r in runs}) == 1
    steps = np.intersect1d(native.steps, np.intersect1d(current.steps, prior.steps))
    assert len(steps) >= 115, "Too few common scroll positions"
    a, b, c = [r.images[r.presented[np.searchsorted(r.steps, steps)]].astype(np.int16) for r in runs]
    y, x = np.ogrid[:128, :320]
    radius = np.hypot(abs(x+.5-160)-52, y+.5-64)
    face = (radius < 40) & (radius > 12)
    rim = (radius >= 40) & (radius < 46) & (abs(x+.5-160) > 52)
    consecutive = np.diff(steps) == 1
    rails = abs(np.arange(320)+.5-160) > 120

    def score(data):
        diff = data-a
        assert mae(diff[:, :, rails]) < 1, "Uncovered imagery changed"
        result = dict(face=mae(diff[:, face]), rim=mae(diff[:, rim]),
                      change=mae(np.diff(diff[:, face], axis=0)[consecutive]),
                      previous=mae((data[:-1, face]-a[1:, face])[consecutive]))
        assert result["face"] < result["previous"], result
        return result

    before, after = score(b), score(c)
    assert after["face"] < before["face"] and after["rim"] < before["rim"], (before, after)
    assert after["change"] < before["change"], (before, after)
    if video:
        movie(root/theme, native, current)
        movie(root/(theme+"-stack"), native, current, stacked=True)
    return dict(matched_steps=len(steps), swiftui=native.summary(), before=prior.summary(),
                gpui=current.summary(), before_mae=before, after_mae=after)


def layers(root, theme):
    names = [row["name"] for row in csv.DictReader((FIXTURES/"layers.csv").read_text().splitlines())]
    old = root/theme/"before"
    prior = old if old.exists() else BASE/"layers"/theme/"before"
    frames = []
    profile = None
    for folder in (root/theme/"swiftui", prior, root/theme/"gpui"):
        conditions = json.loads((folder/"conditions.json").read_text())
        if not frames:
            native = conditions
            assert native["key"] and native["scale"] == 2 and native["dark"] == (theme == "dark")
            assert not any(native[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
        else:
            assert set(conditions) == {name+".png" for name in names}
            for info in conditions.values():
                assert info["applicationActive"] and info["keyWindow"]
                assert info["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
                assert all(info[k] == native[k] for k in ("scale", "os", "increaseContrast", "reduceMotion", "reduceTransparency"))
        archive = folder/"frames.webp"
        if (folder/"backdrop.png").exists():
            sheet = Image.new("RGB", (400, 168*len(names)))
            for i, name in enumerate(names):
                with Image.open(folder/(name+".png")) as image:
                    profile = profile or image.info["icc_profile"]
                    assert image.info["icc_profile"] == profile and image.width == 640
                    sheet.paste(image.crop((120, 316, 520, 484)), (0, 168*i))
            sheet.save(archive, lossless=True, icc_profile=profile)
        with Image.open(archive) as image:
            profile = profile or image.info["icc_profile"]
            assert profile == image.info["icc_profile"], "Display profiles differ"
            row = dict(zip(names, np.asarray(image, dtype=np.int16).reshape(len(names), 168, 400, 3)))
        assert np.array_equal(row["backdrop"], row["backdrop-return"])
        for frame in row.values():
            assert np.max(abs(frame[80:88, 196:204]-row["backdrop"][84, 200])) <= 1, "Later sibling changed"
        frames.append(row)
    y, x = np.ogrid[:168, :400]
    dx, dy = x+.5-200, y+.5-84
    dl, dr = np.hypot(dx+20, dy+16), np.hypot(dx-20, dy-16)
    crossing = ((abs(dl-44) < 3) & (dr < 40)) | ((abs(dr-44) < 3) & (dl < 40))
    overlap = (dl < 42) & (dr < 42)
    overlap &= (abs(dx) > 5) | (abs(dy) > 5)
    a, b, c = frames
    results = {}
    for suffix in ("", "-shift"):
        l, r = "left-right"+suffix, "right-left"+suffix
        for data in frames:
            for name in (l, r):
                assert mae(data[name][:, :16]-a[name][:, :16]) < 1
                assert data[name][[68, 100], [76, 324]].min() >= 245
        # Subtract the opposite order to isolate the visible rim from local color bias.
        edge = [(data[l]-data[r])[crossing].astype(float).ravel() for data in frames]
        assert all(mae(delta) > 5 for delta in edge)
        correlation = float(np.corrcoef(edge[0], edge[2])[0, 1])
        assert correlation > .65 and mae(edge[0]-edge[2]) < mae(edge[0]+edge[2]), correlation
        results["shifted" if suffix else "initial"] = dict(
            rim_correlation=round(correlation, 3), rim_change_mae=mae(edge[0]-edge[2]),
            reversed_rim_mae=mae(edge[0]+edge[2]))
        for name, reversed_name in ((l, r), (r, l)):
            results[name] = dict(before=mae((a[name]-b[name])[overlap]), after=mae((a[name]-c[name])[overlap]),
                                 reversed=mae((a[name]-c[reversed_name])[overlap]))
    sheet = Image.new("RGB", (824, 400), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=21)
    for col, (name, data) in enumerate((("SwiftUI", a), ("GPUI", c))):
        x = 8+408*col
        pen.text((x+200, 22), name, font=font, anchor="mm", fill="#202321")
        for row, case in enumerate(("left-right-shift", "right-left-shift")):
            sheet.paste(Image.fromarray(data[case].astype(np.uint8)), (x, 46+178*row))
    sheet.save(root/(theme+".png"), icc_profile=profile)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    flags = parser.add_mutually_exclusive_group(required=True)
    for scene in ("photo", "text", "layers"):
        flags.add_argument("--"+scene, action="store_const", const=scene, dest="scene")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    results = {"scene": args.scene}
    for theme in ("light", "dark"):
        result = layers(args.root, theme) if args.scene == "layers" else scrolling(args.root, args.scene, theme, args.video)
        print(theme, result)
        results[theme] = result
    (args.root/"results.json").write_text(json.dumps(results, indent=2)+"\n")


if __name__ == "__main__":
    main()
