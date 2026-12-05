"""Check actual window captures from --capture. Requires Pillow and NumPy."""
import argparse
import json
from fixture import STRENGTHS, center_y
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def check(directory, require_strength=False):
    def read(name):
        with Image.open(directory / f"{name}.png") as image:
            return np.asarray(image.convert("RGB")).astype(float)

    bare, flat, glass, shifted, bare_shifted = map(
        read, ["backdrop", "flat", "glass", "shifted", "backdrop-shifted"]
    )
    height, width, _ = bare.shape
    assert all(image.shape == bare.shape for image in [flat, glass, shifted, bare_shifted])
    # Fixed initial content is 700 x 364 pt with a 64 pt footer. The titlebar is OS-sized.
    scale = width / 700
    title = height / scale - 364
    if np.array_equal(bare, glass):
        raise ValueError(
            "Backdrop and GPUI captures are identical. Check that the probe window is visible "
            "and can redraw, then rerun the comparison."
        )
    center = center_y(bare, glass) / scale
    y, x = (np.indices((height, width)) + 0.5) / scale
    dx, dy = x - 350, y - center
    distance = np.hypot(np.maximum(abs(dx) - 86, 0), dy) - 38
    rim = (distance < -1) & (distance > -13)
    interior = (distance < -18) & (abs(dx) > 56)
    outside = (distance > 3) & (y > title + 4) & (y < title + 296)
    conditions = json.loads((directory / "conditions.json").read_text())
    # The contrast study separately validates the environment of each mounted SwiftUI view.
    for recorded in conditions.values():
        recorded.pop("swiftuiContrast", None)
    dark = conditions["glass.png"]["appearance"] in ("NSAppearanceNameDarkAqua", "NSAppearanceNameAccessibilityDarkAqua")
    ink_value = glass.min(axis=2) > 248 if dark else glass.max(axis=2) < 45
    ink = (abs(dx) < 54) & (abs(dy) < 15) & ink_value & (abs(glass - bare).max(axis=2) > 30)

    def changed(a, b, mask):
        return (np.abs(a - b).max(axis=2)[mask] > 8).mean()

    rim_pixels = changed(glass, flat, rim)
    outside_pixels = changed(glass, flat, outside)
    updated = changed(glass, shifted, interior)
    stable_ink = (np.abs(glass - shifted).max(axis=2)[ink] <= 8).mean() if ink.any() else 0
    print(f"Rim changed by bend {rim_pixels:.1%}, exterior {outside_pixels:.2%}")
    print(f"Glass interior changed on shift {updated:.1%}, stable foreground pixels {stable_ink:.1%}")
    assert rim_pixels > .15 and outside_pixels < .005, "bend must affect the rim inside the capsule"
    assert updated > .10 and changed(bare, bare_shifted, interior) > .10, "scene update missing"
    assert ink.sum() > 75 and stable_ink > .90, "foreground label changed with the backdrop"

    def track(image, row):
        # Isolate the warm diagonal transect in the cyan map.
        r, g, b = image[row].T
        hit = (r - g > 12) & (r - b > 32) & (x[row] > 226) & (x[row] < 474)
        assert hit.sum() > 4, f"survey transect missing at row {row}"
        return np.flatnonzero(hit).mean()

    native, native_shifted = read("appkit"), read("appkit-shifted")
    assert changed(native, native_shifted, interior) > .10, "AppKit did not track scene updates"
    # Keep font rendering and the outer antialiased boundary out of the material score.
    material = (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12))
    near_edge = (distance <= 0) & (distance >= -2)
    for scene in ["chart", "shifted", "steps"]:
        for style in ["clear", "regular"]:
            pairs = {
                "chart": ("glass" if style == "clear" else "gpui-regular", "swiftui-" + style),
                "shifted": ("shifted" if style == "clear" else "gpui-regular-shifted", f"swiftui-{style}-shifted"),
                "steps": ("steps-gpui-" + style, "steps-swiftui-" + style),
            }
            gpui_name, reference_name = pairs[scene]
            a, b = read(gpui_name), read(reference_name)
            assert conditions[gpui_name + ".png"] == conditions[reference_name + ".png"], (
                f"{gpui_name} and {reference_name} were captured under different window or system settings"
            )
            delta = np.abs(a - b)
            mae = delta[material].mean()
            rim_mae = delta[near_edge].mean()
            print(f"{scene:7} {style:7} pixel MAE vs SwiftUI: material {mae:.2f}/255, rim {rim_mae:.2f}/255")
            # Fixture-specific regression budgets for the key, standard light and dark appearances.
            state = conditions[reference_name + ".png"]
            standard = (state["keyWindow"] and state["appearance"] in ("NSAppearanceNameAqua", "NSAppearanceNameDarkAqua")
                        and not state["reduceTransparency"] and not state["increaseContrast"])
            if not standard:
                print("  Informational score: this capture is outside the calibrated key-window configuration.")
            if standard:
                assert mae < (9 if style == "clear" else 12), f"{scene} {style} material regression"
                assert rim_mae < (36 if style == "clear" else 24), f"{scene} {style} rim regression"
            if scene == "steps" or style != "clear":
                continue
            rows = [round((center + side * (38 - inset)) * scale)
                    for inset in range(2, 13) for side in (-1, 1)]
            # Native accessibility or inactive-window glass may fully obscure the transect.
            if standard:
                error = np.median([abs(track(a, row) - track(b, row)) / scale for row in rows])
                print(f"  Median line position difference over 22 rows: {error:.2f} pt")
                assert error < 1.5, f"{scene} refraction geometry regression"


    if require_strength or (directory / "strength-000.png").exists():
        previous = None
        step_errors = []
        for level in STRENGTHS:
            name = f"strength-{level:03d}"
            frame = read(name)
            assert conditions[name + ".png"] == conditions["glass.png"], f"{name} capture conditions changed"
            assert changed(frame, bare, outside) < .005, f"{name} affected the exterior"
            assert (np.abs(frame - glass).max(axis=2)[ink] <= 8).mean() > .90, f"{name} obscured the label"
            if level in (0, 50):
                anchor = glass if level == 0 else read("gpui-regular")
                assert np.abs(frame - anchor)[material].mean() < 1, f"{name} differs from preset"
            if previous is not None:
                step_errors.append(np.abs(frame - previous)[material].mean())
            previous = frame
        print(f"21 GPUI strengths: adjacent material differences {min(step_errors):.2f}–{max(step_errors):.2f}/255")
        assert min(step_errors) > .1 and max(step_errors) < 15, "unchanged or discontinuous strength step"
        for actual, target in [("strength-100", "swiftui-frosted"), ("steps-gpui-frosted", "steps-swiftui-frosted")]:
            state = conditions[target + ".png"]
            assert conditions[actual + ".png"] == state, "Frosted pair conditions differ"
            error = np.abs(read(actual) - read(target))
            interior_error, rim_error = error[material].mean(), error[near_edge].mean()
            print(f"{actual}: vs SwiftUI thick material over regular glass: material {interior_error:.2f}, rim {rim_error:.2f}/255")
            if state["keyWindow"] and state["appearance"] in ("NSAppearanceNameAqua", "NSAppearanceNameDarkAqua") and not (state["reduceTransparency"] or state["increaseContrast"]):
                assert interior_error < 8 and rim_error < 20, f"{actual} Frosted regression"


def comparison(directory, output):
    panels = [("glass", "GPUI  /  Clear"), ("swiftui-clear", "SwiftUI  /  Clear"),
              ("gpui-regular", "GPUI  /  Regular"), ("swiftui-regular", "SwiftUI  /  Regular")]
    if (directory / "strength-100.png").exists():
        panels.extend([("strength-100", "GPUI  /  Frosted"), ("swiftui-frosted", "SwiftUI  /  Frosted composition")])
    rows = len(panels) // 2
    width, height = 620, 234
    padding, label = 18, 46
    image = Image.new("RGB", (2 * width + 3 * padding, rows * (height + label) + (rows + 1) * padding), "#f4f7f2")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("Arial.ttf", 25)
    except OSError:
        font = ImageFont.load_default(size=25)
    for i, (name, title) in enumerate(panels):
        left = padding + (i % 2) * (width + padding)
        top = padding + (i // 2) * (height + padding + label)
        draw.text((left + 2, top + 2), title, font=font, fill="#153e44")
        with Image.open(directory / (name + ".png")) as source:
            scale = source.width / 700
            center_y = source.height - (364 - 150) * scale
            box = (195 * scale, center_y - 58.5 * scale, 505 * scale, center_y + 58.5 * scale)
            crop = source.convert("RGB").crop(tuple(round(v) for v in box))
            image.paste(crop.resize((width, height), Image.Resampling.LANCZOS), (left, top + label))
    # Preserve the screen profile for the screenshot crops.
    image.save(output, icc_profile=source.info.get("icc_profile"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--comparison", type=Path, help="save a labeled comparison of the captured material presets")
    parser.add_argument("--require-strength", action="store_true", help="require all 21 strength captures")
    args = parser.parse_args()
    check(args.directory, require_strength=args.require_strength)
    if args.comparison:
        comparison(args.directory, args.comparison)
