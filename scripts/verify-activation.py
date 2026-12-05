"""Measure real Metal/SwiftUI window and application focus transitions."""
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


def inspect(directory, theme, app_switch=False):
    records = json.loads((directory / "conditions.json").read_text())
    presets = ["clear", "regular", "frosted"]
    specimens = ["backdrop", *(f"{engine}-{style}" for engine in ("gpui", "swiftui") for style in presets)]
    focus_states = ["key", "inactive", "restored"]
    unfocused = "background" if app_switch else "inactive"
    names = {f"strength-{level:03}-{unfocused}.png" for level in STRENGTHS}
    if app_switch:
        focus_states.extend(["before-switch", "background"])
    else:
        names.update(f"ramp-{specimen}-inactive.png" for specimen in ["backdrop", *("swiftui-" + style for style in presets)])
    names.update(f"{scene}-{specimen}-{state}.png" for scene in ("chart", "steps")
                 for specimen in specimens for state in focus_states)
    assert records.keys() == names, "incomplete or mixed activation capture"
    common = records["chart-backdrop-key.png"]
    expected = "NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua"
    assert common["appearance"] == expected and common["scale"] == 2
    assert not common["reduceTransparency"] and not common["increaseContrast"], "standard contrast/transparency required"
    for filename, state in records.items():
        foreground = not filename.endswith("-background.png")
        key = foreground and not filename.endswith("-inactive.png")
        expected_state = {**common, "keyWindow": key, "mainWindow": key, "applicationActive": foreground}
        if app_switch:
            expected_state["foregroundOwner"] = "probe" if foreground else "companion"
        assert state == expected_state, (filename, state)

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
        for state in focus_states:
            bare_state = read(directory, scene, "backdrop", state)
            assert bare_state.shape == background.shape
            assert score(bare_state, background, distance <= 0) < .5, (scene, state)
        for style in presets:
            states = {}
            for engine in ["gpui", "swiftui"]:
                frames = {}
                for state in focus_states:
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
                if app_switch:
                    row[region]["background_error"] = score(rust["background"], native["background"], mask)
            if app_switch:
                # A direct paired comparison of the same mounted specimen, including its label.
                row["window_vs_app_switch"] = {}
                for engine, frames in states.items():
                    assert score(frames["before-switch"], frames["key"], distance <= 0) < 1, (engine, row)
                    delta = np.abs(frames["background"] - frames["inactive"])[distance <= 0]
                    row["window_vs_app_switch"][engine] = {
                        "capsule_mae": round(float(delta.mean()), 4),
                        "max_channel_difference": int(delta.max()),
                    }
                    if common["os"] == "Version 27.2.1 (Build 26B131)":
                        assert delta.mean() < .5, (engine, row)
            if common["os"] == "Version 27.2.1 (Build 26B131)":
                assert row["material"]["inactive_error"] < 7 and row["rim"]["inactive_error"] < 17, row
                assert row["material"]["gpui_change"] > 1, row
                if app_switch:
                    assert row["material"]["background_error"] < 7 and row["rim"]["background_error"] < 17, row
            rows.append(row)
    previous = None
    steps = []
    anchors = {0: "clear", 50: "regular", 100: "frosted"}
    background = read(directory, "chart", "backdrop", unfocused)
    for level in STRENGTHS:
        with Image.open(directory / f"strength-{level:03}-{unfocused}.png") as img:
            frame = np.asarray(img.convert("RGB"), dtype=np.int16)
        assert score(frame, background, exterior) < .5, level
        if level in anchors:
            anchor = read(directory, "chart", "gpui-" + anchors[level], unfocused)
            assert score(frame, anchor, masks["material"]) < 1, level
        if previous is not None:
            steps.append(score(previous, frame, masks["material"]))
        previous = frame
    assert min(steps) > .05 and max(steps) < 15, steps
    result = {"conditions": common, "frames": len(records), "comparisons": rows,
              f"{unfocused}_adjacent_strength_mae": steps}
    if app_switch:
        result["focus_conditions"] = {s: records[f"chart-backdrop-{s}.png"] for s in focus_states}
    return result, cy


def contact_sheet(directory, cy, destination, app_switch):
    states = [("inactive", "Other window"), ("background", "Other app")] if app_switch else [("key", "Key"), ("inactive", "Inactive")]
    columns = [(engine, state, label) for state, label in states for engine in ("swiftui", "gpui")]
    presets = ["clear", "regular", "frosted"]
    sheet = Image.new("RGB", (1048, 318), "#fafbfc")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=15)
    for col, (engine, state, label) in enumerate(columns):
        title = ("SwiftUI" if engine == "swiftui" else "GPUI") + " · " + label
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
    parser.add_argument("--app-switch", action="store_true", help="require a separate foreground process and compare with same-app focus loss")
    parser.add_argument("--save", type=Path, help="write scores and labeled tonal-step comparisons")
    args = parser.parse_args()
    report = {}
    centers = {}
    for theme in ["light", "dark"]:
        result, cy = inspect(args.directory / theme, theme, args.app_switch)
        report[theme] = result
        centers[theme] = cy
        for row in result["comparisons"]:
            state = "background" if args.app_switch else "inactive"
            print(f'{theme:5} {row["scene"]:6} {row["style"]:8} {state} MAE: '
                  f'{row["material"][state+"_error"]:.2f} interior, {row["rim"][state+"_error"]:.2f} rim')
    if args.save:
        for theme, cy in centers.items():
            source = args.directory / theme
            target = args.save / theme
            target.mkdir(exist_ok=True, parents=True)
            contact_sheet(source, cy, args.save / f"{theme}.png", args.app_switch)
            records = json.loads((source / "conditions.json").read_text())
            capture_state = "background" if args.app_switch else "inactive"
            names = [f"steps-{specimen}-{capture_state}.png" for specimen in
                     ("backdrop", "swiftui-clear", "swiftui-regular", "swiftui-frosted")]
            for name in names:
                shutil.copyfile(source / name, target / name)
            (target / "conditions.json").write_text(json.dumps({n: records[n] for n in names}, indent=2) + "\n")
        (args.save / "results.json").write_text(json.dumps(report, indent=2) + "\n")
