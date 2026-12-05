"""Fit inactive glass color from the native chart and ramp. Requires NumPy, Pillow and SciPy."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from fixture import center_y


def samples(directory, scene, style, radius, center):
    def load(name):
        with Image.open(directory / f"{scene}-{name}-inactive.png") as img:
            return img.convert("RGB")

    source = load("backdrop")
    width, height = source.size
    # Match the renderer's four generated mip levels.
    mips = [source]
    for _ in range(4):
        mip = mips[-1]
        mips.append(mip.resize((mip.width // 2, mip.height // 2), Image.Resampling.BOX))
    mips = [np.asarray(im, dtype=float) / 255 for im in mips]
    x, y = np.meshgrid(np.arange(width // 2 - 252, width // 2 + 252, 4),
                       np.arange(round(center) - 78, round(center) + 78, 3))
    dx, dy = x + .5 - width / 2, y + .5 - center
    sdf = np.hypot(np.maximum(abs(dx) - 172, 0), dy) - 76
    inside = (sdf < -5) & ((abs(dx) > 115) | (abs(dy) > 28))
    target = np.asarray(load("swiftui-" + style))[y[inside], x[inside]].ravel() / 255
    x, y = x[inside] + .5, y[inside] + .5

    def sample(level, u, v):
        image = mips[level]
        coords = [v * image.shape[0] / height - .5, u * image.shape[1] / width - .5]
        return np.stack([map_coordinates(channel, coords, order=1, mode="nearest", prefilter=False)
                         for channel in image.transpose(2, 0, 1)], axis=-1)

    detail = sample(3, x, y)  # 4 pt detail footprint at 2×.
    taps = [(-1, 1), (0, 2), (1, 1)]
    wide = sum(wx * wy * sample(4, x + 2 * radius * i, y + 2 * radius * j) / 16
               for i, wx in taps for j, wy in taps)
    luma = np.array([.2126, .7152, .0722])
    wide_luma = np.broadcast_to((wide @ luma)[:, None], wide.shape)
    detail_luma = np.broadcast_to((detail @ luma)[:, None], detail.shape)
    features = np.stack([detail, wide, detail_luma, wide_luma, wide_luma**2, np.ones_like(wide)], axis=-1)
    return features.reshape(-1, 6), target


def fit(directory, appearance):
    records = json.loads((directory / "conditions.json").read_text())
    for scene in ("chart", "ramp"):
        for specimen in ("backdrop", "swiftui-clear", "swiftui-regular", "swiftui-frosted"):
            state = records[f"{scene}-{specimen}-inactive.png"]
            assert state["appearance"] == appearance and state["scale"] == 2
            assert state["applicationActive"] and not (state["keyWindow"] or state["mainWindow"])
            assert not (state["increaseContrast"] or state["reduceTransparency"])
    def chart(name):
        with Image.open(directory / f"chart-{name}-key.png") as img:
            return np.asarray(img.convert("RGB"))
    center = center_y(chart("backdrop"), chart("gpui-clear"))
    for style, radius in [("clear", 18), ("regular", 12), ("frosted", 32)]:
        pairs = [samples(directory, scene, style, radius, center) for scene in ("chart", "ramp")]
        matrix, target = (np.concatenate(parts) for parts in zip(*pairs))
        coefficients = np.linalg.solve(matrix.T @ matrix + .02 * np.eye(6), matrix.T @ target)
        print(directory.name, style, np.round(coefficients, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    root = parser.parse_args().capture
    fit(root / "light", "NSAppearanceNameAqua")
    fit(root / "dark", "NSAppearanceNameDarkAqua")
