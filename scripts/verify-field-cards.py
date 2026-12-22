"""Grade the field_cards example on the composited pixels of a live Mac window."""
import argparse
import io
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageCms


def luminance(rgb):
    c = rgb / 255.0
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return linear @ [0.2126, 0.7152, 0.0722]


def contrast(a, b):
    x, y = luminance(a) + 0.05, luminance(b) + 0.05
    return np.maximum(x, y) / np.minimum(x, y)


def read(path, scale):
    with Image.open(path) as frame:
        assert frame.width == 400 * scale and frame.height in (256 * scale, 257 * scale), path
        content = frame.crop((0, 32 * scale, frame.width, 256 * scale)).convert("RGB")
        if profile := frame.info.get("icc_profile"):
            content = ImageCms.profileToProfile(content, io.BytesIO(profile), ImageCms.createProfile("sRGB"))
        return np.asarray(content, dtype=np.int16)


def grade(folder, dark):
    conditions = json.loads((folder / "conditions.json").read_text())
    appearance = "NSAppearanceNameDarkAqua" if dark else "NSAppearanceNameAqua"
    first = conditions["idle.png"]
    scale = first["scale"]
    assert scale in (1, 2) and first["appearance"] == appearance, first
    assert first["keyWindow"] and first["applicationActive"], first

    def load(name):
        filename = f"{name}.png"
        assert conditions[filename] == first, filename
        return read(folder / filename, scale)

    idle = load("idle")
    report = {key: first[key] for key in
              ("os", "scale", "reduceTransparency", "increaseContrast", "reduceMotion")}
    # The two 112 pt rows each contain a 304 × 64 pt card and a 24 pt input.
    for index, name in enumerate(("title", "artist")):
        row = slice(index * 112 * scale, (index + 1) * 112 * scale)

        def crop(frame, x, y, right, bottom):
            return frame[row][y*scale:bottom*scale, x*scale:right*scale]

        def sample(frame, x, y):
            return np.median(crop(frame, x, y, x+6, y+4), axis=(0, 1))

        focused = load(name)
        face = sample(idle, 260, 53)
        card = sample(idle, 200, 32)
        background = sample(idle, 200, 12)
        # This fixture composites an explicit RGBA fill inside the app. A
        # system material can be solid on the same desktop. Check the actual
        # blend on both cards, independently of the recorded OS preferences.
        tint = 0 if dark else 255
        expected = background + (tint - background) * ([102, 128][index] / 255)
        assert np.max(abs(card - expected)) <= 3 and np.max(abs(card - background)) > 8, (
            name, "wrong card tint", background, card, expected)
        # Use the cores of at least ten square points of glyphs. Thin antialiased
        # edges are blends with the face. One stray dark pixel must never pass.
        prompt = crop(idle, 76, 46, 184, 66)
        ratios = contrast(prompt, face).ravel()
        count = 10 * scale ** 2
        ink = np.partition(ratios, -count)[-count]
        assert ink >= 4.5, (name, "prompt contrast", ink)

        def check_focus(frame, double=False):
            delta = np.max(abs(frame - idle), axis=2) > 12
            other = delta[:112*scale] if index else delta[112*scale:]
            assert not other.any(), (name, "inactive card changed")
            for y in (23, 85):
                assert crop(delta, 80, y, 320, y+5).any(axis=0).all(), (name, "horizontal rim")
            for x in (47, 349):
                assert crop(delta, x, 46, x+5, 66).any(axis=1).all(), (name, "vertical rim")
            # Exclude text, selection and the blinking caret, but keep every
            # corner and the entire outset area of the built-in focus ring.
            crop(delta, 70, 46, 330, 66)[:] = False
            extra = crop(delta, 57, 32, 343, 80)
            if double:
                assert extra.sum() > 400 * scale ** 2, (name, "missing control ring")
            else:
                assert not extra.any(), (name, "extra focus outline")

        check_focus(focused)
        stroke = np.median(crop(focused, 120, 24, 280, 26), axis=(0, 1))
        rim = min(contrast(stroke, card), contrast(stroke, background))
        assert rim >= 3, (name, "focus contrast", rim)
        report[name] = dict(prompt=round(float(ink), 2), focus=round(float(rim), 2))
        if index == 0:
            for state in ("restored", "reverse", "typed", "selected", "styled-selected", "undo"):
                frame = load(state)
                check_focus(frame)
                if state in ("restored", "reverse", "undo"):
                    assert np.max(abs(crop(frame, 79, 46, 184, 66) - prompt[:, 3*scale:])) <= 2, state
            defaults = load("defaults")
            check_focus(defaults, double=True)
            check_focus(load("reset-selected"), double=True)
            changed = np.max(abs(crop(defaults, 79, 46, 184, 66) - prompt[:, 3*scale:]), axis=2)
            assert (changed > 8).sum() >= count, "default prompt did not return"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--capture", type=Path, help="Path to glassloom-probe on macOS")
    args = parser.parse_args()
    results = {}
    for theme in ("light", "dark"):
        folder = args.root.resolve() / theme
        if args.capture:
            folder.mkdir(parents=True, exist_ok=False)
            subprocess.run([args.capture.resolve(), "--capture-field-cards", folder, theme],
                           check=True, timeout=45)
        results[theme] = grade(folder, theme == "dark")
        print("field cards", theme, results[theme], flush=True)
    (args.root / "contrast.json").write_text(json.dumps(results, indent=2) + "\n")
