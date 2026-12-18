"""Check that one control adjusts search, inline commands and More on a fixed backdrop."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/search/material"
LEVELS = ("clear", "quarter", "regular", "three-quarter", "frosted")


def compare(folder, scale, dark=False):
    def frame(name, width=520):
        with Image.open(folder / f"{name}.png") as image:
            assert abs(image.width - width*scale) <= 2 and abs(image.height - 380*scale) <= 2, (folder, name, image.size)
            return np.asarray(image.convert("RGB"), dtype=np.int16)

    def sample(image, left, right, top=52, bottom=74):
        return image[round(top*scale):round(bottom*scale), round(left*scale):round(right*scale)]

    def sweep(prefix, width, field, actions):
        images = [frame(prefix + name, width) for name in LEVELS]
        opaque, disabled, restored = [frame(prefix + name, width) for name in ("opaque", "disabled", "restored")]
        # An attempted edit while opaque should leave the saved strength alone.
        for before, after in ((opaque, disabled), (images[-1], restored)):
            np.testing.assert_array_equal(sample(before, 0, width, 0, 126), sample(after, 0, width, 0, 126))
        for image in (*images[1:], opaque):
            np.testing.assert_array_equal(sample(image, 0, width, 6, 25), sample(images[0], 0, width, 6, 25))

        face = sample(opaque, *field)
        assert np.all(face == face[0, 0]), (folder, prefix, "field")
        fraction = (sample(opaque, *actions) == face[0, 0]).all(axis=2).mean()
        assert fraction > .75, (folder, prefix, "commands", fraction)
        response = []
        for bounds in (field, actions):
            cells = [sample(image, *bounds) for image in images]
            delta = [round(float(abs(x - cells[0]).mean()), 2) for x in cells]
            assert all(a < b for a, b in zip(delta, delta[1:])), (folder, prefix, bounds, delta)
            assert delta[-1] > 8, (folder, prefix, bounds, delta)
            response.append(delta)
        return response

    # Swatches reflect the active palette independently of the toolbar.
    # Search, inline Next and the overflow submenu each choose a new one.
    for name, color in (("start", 0x218a99), ("sunrise", 0xff955f), ("inline", 0x4764a7),
                        ("overflow", 0x729356)):
        image = frame(name, 300 if name == "overflow" else 520)
        rgb = (color >> 16, color >> 8 & 255, color & 255)
        assert np.all(sample(image, 34, 58, 208, 220) == rgb), (folder, name)

        assert (sample(image, 8, 14, 160, 172).mean() < 100) == dark, (folder, name)
    wide = sweep("", 520, (100, 370), (438, 506))
    # Stay to the right of the compact placeholder and left of the rounded cap.
    narrow = sweep("compact-", 300, (145, 220), (260, 286))
    # Opening More should reveal a panel below the chevron, with the palette
    # still unchanged. The "overflow" swatch above checks the eventual action.
    menu, closed = frame("menu", 300), frame("compact-restored", 300)
    delta = abs(menu - closed)
    assert sample(delta, 150, 282, 90, 111).mean() > 20, folder
    assert sample(delta, 20, 120, 90, 111).mean() < 2, folder
    assert not sample(delta, 34, 58, 208, 220).any(), folder
    print(folder, "mean channel change from Clear · field and arrows", wide, "compact and More", narrow)


def compare_desktops(root, scale):
    # The original captures predate the active render barrier. Their
    # states are classified by verify-toolbar-activation.py.
    errors = {}
    x11 = root / "x11" / str(scale)
    wayland = root / "wayland/light" / str(scale)
    for name in ("start", "sunrise", "inline", "menu", "overflow", *(
        prefix + level for prefix in ("", "compact-") for level in (*LEVELS, "opaque", "disabled", "restored")
    )):
        with Image.open(x11 / f"{name}.png") as a, Image.open(wayland / f"{name}.png") as b:
            def toolbar(image):
                return np.asarray(image.convert("RGB"), dtype=np.int16)[:126*scale]
            errors[name] = float(abs(toolbar(a) - toolbar(b)).mean())
    initial = errors.pop("start")
    if root.resolve() != ROOT.resolve():
        assert initial < 1, (scale, "startup after active render", initial)
    assert max(errors.values()) < 1, (scale, errors)
    print(f"{scale}× X11 and Wayland · initial error {initial:.3f}, worst after input {max(errors.values()):.3f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", type=Path, default=ROOT)
    args = parser.parse_args()
    for scale in (1, 1.25, 1.5, 2):
        compare(args.linux / "x11" / str(scale), scale)
    for theme in ("light", "dark"):
        for scale in (1, 2):
            compare(args.linux / "wayland" / theme / str(scale), scale, theme == "dark")
    for scale in (1, 2):
        compare_desktops(args.linux, scale)
