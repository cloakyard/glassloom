"""Measure a Metal/SwiftUI key-window round trip produced by --capture-activation."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from fixture import center_y


def read(directory, scene, specimen, state):
    with Image.open(directory / f"{scene}-{specimen}-{state}.png") as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def score(a, b, mask):
    return round(float(np.abs(a[mask] - b[mask]).mean()), 3)


def inspect(directory, theme):
    records = json.loads((directory / "conditions.json").read_text())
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
        for style in ["clear", "regular", "frosted"]:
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
            rows.append(row)
    return {"conditions": common, "frames": len(records), "comparisons": rows}, cy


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
    for theme in ["light", "dark"]:
        result, cy = inspect(args.directory / theme, theme)
        report[theme] = result
        for row in result["comparisons"]:
            print(f'{theme:5} {row["scene"]:6} {row["style"]:8} inactive MAE: '
                  f'{row["material"]["inactive_error"]:.2f} interior, {row["rim"]["inactive_error"]:.2f} rim')
        if args.save:
            args.save.mkdir(exist_ok=True, parents=True)
            contact_sheet(args.directory / theme, cy, args.save / f"{theme}.png")
    if args.save:
        (args.save / "results.json").write_text(json.dumps(report, indent=2) + "\n")
