#!/usr/bin/env python3
"""Check the public slider with same-scale SwiftUI and GPUI thumb crops."""
import argparse
import csv
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

metrics = runpy.run_path(str(Path(__file__).with_name("verify-interaction.py")))
phases = metrics["PHASES"]
baseline = Path(__file__).resolve().parents[1]/"evidence/interaction/macos"


def crops(folder, folder_report):
    result = {}
    for app in ["swiftui", "gpui"]:
        conditions = json.loads((folder/app/"conditions.json").read_text())
        frames = []
        for name in phases:
            file = f"slider-{name}.png"
            state = conditions[file] if app == "gpui" else conditions
            assert state["scale"] == 2 and state.get("key", state.get("keyWindow"))
            assert not any(state[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
            x = folder_report[app]["slider"][name]["centerX"]
            with Image.open(folder/app/file) as image:
                y = 250 if app == "swiftui" else image.height/2-float((folder/app/f"{name}.center").read_text().split()[1])
                left, top = round(2*x)-64, round(2*y)-24
                frames.append(np.array(image.convert("RGB").crop((left, top, left+128, top+48))))
        result[app] = np.stack(frames)
    return result


def compare(folder, report):
    frames = crops(folder, report)
    # Fixed 16 x 12 pt interior, aligned on the measured silhouette center.
    diff = np.abs(frames["swiftui"].astype(np.int16) - frames["gpui"])
    errors = {name: round(float(diff[i, 12:36, 48:80].mean()), 3)
              for i, name in enumerate(phases) if name in ("held", "mid", "dragged")}
    return frames, errors


def comparison(frames):
    image = Image.new("RGB", (808, 176), "#f7f8f5")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=15)
    for i, caption in enumerate(("Rest", "Press", "Drag", "Hold", "Release")):
        draw.text((156+i*132, 13), caption, font=font, fill="#162c37")
    for i, (key, caption) in enumerate([("swiftui", "SwiftUI"), ("gpui", "GlassSlider")]):
        y = 45+i*60
        draw.text((15, y+15), caption, font=font, fill="#162c37")
        for j, crop in enumerate(frames[key]):
            image.paste(Image.fromarray(crop), (142+j*132, y))
    return image


def verify_lens(errors, previous):
    # The old lens repeated the fill cap. Fail if a new lens loses the
    # improvement in any of the three active phases of the Aqua fixture.
    assert set(errors) == set(previous) == {"held", "mid", "dragged"}
    assert all(errors[k] < previous[k] for k in errors), (errors, previous)


def verify(path, check):
    report = json.loads((path/"results.json").read_text())
    for app in ("swiftui", "gpui"):
        measured, _ = metrics["measure"](path, app, "slider", 2)
        assert measured == report[app]["slider"]
    widths = {phase: abs(report["swiftui"]["slider"][phase]["width"]-
                         report["gpui"]["slider"][phase]["width"]) for phase in phases}
    assert widths == report["sliderWidthErrorPt"] and max(widths.values()) <= 4
    actual = list(csv.DictReader((path/"gpui/interruption.csv").read_text().splitlines()))
    assert [(r["event"], int(r["percent"]), r["editing"]) for r in actual] == [
        ("press", 75, "true"), ("reverse", 30, "true"), ("past-right", 100, "true"),
        ("past-left", 0, "true"), ("return", 37, "true"), ("escape", 37, "false"),
        ("late-move", 37, "false"), ("late-up", 37, "false")]
    frames, errors = compare(path, report)
    _, previous = compare(baseline, json.loads((baseline/"results.json").read_text()))
    verify_lens(errors, previous)
    data = dict(width_error_pt=widths, interior_mae=errors, previous_interior_mae=previous, interruption=actual)
    sheet = comparison(frames)
    if check:
        assert json.loads((path/"slider.json").read_text()) == data
        with Image.open(path/"slider.png") as saved:
            for i, name in enumerate(("swiftui", "gpui")):
                for j, crop in enumerate(frames[name]):
                    x, y = 142+j*132, 45+i*60
                    assert np.array_equal(np.array(saved.crop((x, y, x+128, y+48))), crop)
    else:
        (path/"slider.json").write_text(json.dumps(data, indent=2)+"\n")
        sheet.save(path/"slider.png")
    print("Width error", widths, "Interior error", previous, "to", errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    verify(args.directory, args.check_recorded)
