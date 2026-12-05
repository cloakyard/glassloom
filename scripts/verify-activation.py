"""Measure a Metal/SwiftUI key-window round trip produced by --capture-activation."""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from fixture import STRENGTHS, center_y


def read(directory, scene, specimen, state):
    with Image.open(directory / f"{scene}-{specimen}-{state}.png") as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def score(a, b, mask):
    return round(float(np.abs(a[mask] - b[mask]).mean()), 3)


def inspect(directory, theme):
    records = json.loads((directory / "conditions.json").read_text())
    presets = ["clear", "regular", "frosted"]
    specimens = ["backdrop", *(f"{engine}-{style}" for engine in ("gpui", "swiftui") for style in presets)]
    names = {f"{scene}-{specimen}-{state}.png" for scene in ("chart", "steps")
             for specimen in specimens for state in ("key", "inactive", "restored")}
    names.update(f"ramp-{specimen}-inactive.png" for specimen in ["backdrop", *("swiftui-" + style for style in presets)])
    names.update(f"strength-{level:03}-inactive.png" for level in STRENGTHS)
    assert records.keys() == names, "incomplete or mixed activation capture"
    common = records["chart-backdrop-key.png"]
    expected = "NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua"
    assert common["appearance"] == expected and common["scale"] == 2
    assert not common["reduceTransparency"] and not common["increaseContrast"], "standard contrast/transparency required"
    for filename, state in records.items():
        key = not filename.endswith("-inactive.png")
        assert state == {**common, "keyWindow": key, "mainWindow": key, "applicationActive": True}, filename

    bare = read(directory, "chart", "backdrop", "key")
    cy = center_y(bare, read(directory, "chart", "gpui-clear", "key"))
    height, width = bare.shape[:2]
    scale = width / 700
    assert scale == common["scale"]
    y, x = np.indices((height, width)) + .5
    dx, dy = (x - width / 2) / scale, (y - cy) / scale
    distance = np.hypot(np.maximum(abs(dx) - 86, 0), dy) - 38
    masks = {"material": (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12)),
             "rim": (distance <= 0) & (distance >= -2)}
    exterior = (distance > 4) & (abs(dy) < 65) & (abs(dx) < 180)
    rows = []
    for scene in ["chart", "steps"]:
        background = read(directory, scene, "backdrop", "key")
        for style in presets:
            states = {}
            for engine in ["gpui", "swiftui"]:
                frames = {}
                for state in ["key", "inactive", "restored"]:
                    name = f"{scene}-{engine}-{style}-{state}.png"
                    assert name in records, f"missing conditions for {name}"
                    frame = read(directory, scene, f"{engine}-{style}", state)
                    assert frame.shape == background.shape
                    assert score(frame, background, exterior) < .5, f"{name}: backdrop moved"
                    assert score(frame, background, masks["material"]) > 2, f"{name}: missing material"
                    frames[state] = frame
                states[engine] = frames
            row = {"scene": scene, "style": style}
            for region, mask in masks.items():
                native, rust = states["swiftui"], states["gpui"]
                row[region] = {
                    "key_error": score(rust["key"], native["key"], mask),
                    "inactive_error": score(rust["inactive"], native["inactive"], mask),
                    "swiftui_change": score(native["key"], native["inactive"], mask),
                    "gpui_change": score(rust["key"], rust["inactive"], mask),
                    "swiftui_restore": score(native["restored"], native["key"], mask),
                    "gpui_restore": score(rust["restored"], rust["key"], mask),
                }
                assert row[region]["gpui_restore"] < 1 and row[region]["swiftui_restore"] < 1, row
            if common["os"] == "Version 27.2.1 (Build 26B131)":
                assert row["material"]["inactive_error"] < 7 and row["rim"]["inactive_error"] < 17, row
                assert row["material"]["gpui_change"] > 1, row
            rows.append(row)
    previous = None
    steps = []
    anchors = {0: "clear", 50: "regular", 100: "frosted"}
    background = read(directory, "chart", "backdrop", "inactive")
    for level in STRENGTHS:
        with Image.open(directory / f"strength-{level:03}-inactive.png") as img:
            frame = np.asarray(img.convert("RGB"), dtype=np.int16)
        assert score(frame, background, exterior) < .5, level
        if level in anchors:
            anchor = read(directory, "chart", "gpui-" + anchors[level], "inactive")
            assert score(frame, anchor, masks["material"]) < 1, level
        if previous is not None:
            steps.append(score(previous, frame, masks["material"]))
        previous = frame
    assert min(steps) > .05 and max(steps) < 15, steps
    return {"conditions": common, "frames": len(records), "comparisons": rows,
            "inactive_adjacent_strength_mae": steps}, cy


def contact_sheet(directory, cy, destination):
    states = [("swiftui", "key"), ("gpui", "key"), ("swiftui", "inactive"), ("gpui", "inactive")]
    presets = ["clear", "regular", "frosted"]
    sheet = Image.new("RGB", (1048, 318), "#fafbfc")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=15)
    for col, (engine, state) in enumerate(states):
        title = ("SwiftUI" if engine == "swiftui" else "GPUI") + (" · Key" if state == "key" else " · Inactive")
        draw.text((91 + 240*col, 8), title, fill="#202329", font=font)
        for row, preset in enumerate(presets):
            with Image.open(directory / f"steps-{engine}-{preset}-{state}.png") as img:
                crop = img.crop((440, round(cy) - 92, 960, round(cy) + 92)).convert("RGB")
                sheet.paste(crop.resize((232, 82), Image.Resampling.LANCZOS), (88 + 240*col, 34 + row*94))
                profile = img.info.get("icc_profile")
            if col == 0:
                draw.text((8, 65 + row*94), preset.capitalize(), fill="#202329", font=font)
    sheet.save(destination, icc_profile=profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--save", type=Path, help="write scores and labeled tonal-step comparisons")
    args = parser.parse_args()
    report = {}
    centers = {}
    for theme in ["light", "dark"]:
        result, cy = inspect(args.directory / theme, theme)
        report[theme] = result
        centers[theme] = cy
        for row in result["comparisons"]:
            print(f'{theme:5} {row["scene"]:6} {row["style"]:8} inactive MAE: '
                  f'{row["material"]["inactive_error"]:.2f} interior, {row["rim"]["inactive_error"]:.2f} rim')
    if args.save:
        for theme, cy in centers.items():
            source = args.directory / theme
            target = args.save / theme
            target.mkdir(exist_ok=True, parents=True)
            contact_sheet(source, cy, args.save / f"{theme}.png")
            # Keep the original SwiftUI windows used to grade the separate Linux suite.
            records = json.loads((source / "conditions.json").read_text())
            names = ["steps-backdrop-inactive.png", *(f"steps-swiftui-{style}-inactive.png"
                     for style in ("clear", "regular", "frosted"))]
            for name in names:
                shutil.copyfile(source / name, target / name)
            (target / "conditions.json").write_text(json.dumps({n: records[n] for n in names}, indent=2) + "\n")
        (args.save / "results.json").write_text(json.dumps(report, indent=2) + "\n")
