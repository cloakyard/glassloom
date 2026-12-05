"""Fit the Dark Aqua response from the native chart and gray ramp. Requires SciPy."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.optimize import least_squares

from fixture import center_y


def observations(directory, prefix, style, frost):
    """Reconstruct the nine-tap sampler and project the native image onto the capsule."""
    name = f"{prefix}swiftui-{style}.png"
    state = json.loads((directory / "conditions.json").read_text())[name]
    if not (state["keyWindow"] and state["appearance"] == "NSAppearanceNameDarkAqua"
            and state["scale"] == 2 and not state["increaseContrast"] and not state["reduceTransparency"]):
        raise ValueError(f"{name} requires the active standard 2× Dark Aqua fixture")
    with Image.open(directory / f"{prefix}backdrop.png") as im:
        source = im.convert("RGB")
    path = directory / name
    if not path.exists() and name == "swiftui-frosted.png":
        path = directory / "strength" / name
    with Image.open(path) as im:
        target = np.asarray(im.convert("RGB"))
    width, height = source.size
    center = center_y(np.asarray(source), target)
    y, x = np.indices((200, 540))
    x += width // 2 - 270
    y += round(center) - 100
    dx, dy = x + .5 - width / 2, y + .5 - center
    arc_x = np.maximum(abs(dx) - 172, 0)
    arc_len = np.hypot(arc_x, dy)
    nx = np.sign(dx) * arc_x / np.maximum(arc_len, 1e-5)
    ny = dy / np.maximum(arc_len, 1e-5)
    distance = arc_len - 76
    depth = np.clip(-distance / (.55 * 76), 0, 1)
    bend = 90 * (1 - np.sqrt(depth * (2 - depth)))
    u, v = x + .5 - bend * nx, y + .5 - bend * ny
    levels = [source]
    for _ in range(4):
        previous = levels[-1]
        levels.append(previous.resize((previous.width // 2, previous.height // 2), Image.Resampling.BOX))

    def sample(level, u, v):
        pixels = np.asarray(levels[level], dtype=float) / 255
        coords = [v * pixels.shape[0] / height - .5, u * pixels.shape[1] / width - .5]
        return np.stack([map_coordinates(channel, coords, order=1, mode="nearest", prefilter=False)
                         for channel in pixels.transpose(2, 0, 1)], axis=-1)

    detail = (sample(0, u, v) + sample(1, u, v)) / 2
    wide = sum(wx * wy * sample(4, u + 2 * frost * i, v + 2 * frost * j) / 16
               for i, wx in [(-1, 1), (0, 2), (1, 1)] for j, wy in [(-1, 1), (0, 2), (1, 1)])
    luma = [0.2126, 0.7152, 0.0722]
    wide_luma = np.broadcast_to((wide @ luma)[..., None], wide.shape)
    detail_luma = np.broadcast_to((detail @ luma)[..., None], detail.shape)
    features = np.stack([detail, wide, detail_luma, wide_luma, wide_luma ** 2, np.ones_like(wide)], axis=-1)
    interior = (distance < -6) & ((abs(dx) > 118) | (abs(dy) > 29))
    return features, target[y, x] / 255, interior, distance, ny


def fit(directory, style, frost):
    design, observations_rgb = [], []
    for prefix in ["ramp-", ""]:
        features, target, inside, distance, ny = observations(directory, prefix, style, frost)
        design.append(features[inside].reshape(-1, 6)[::4])
        observations_rgb.append(target[inside].ravel()[::4])
    matrix = np.concatenate(design)
    rgb = np.concatenate(observations_rgb)
    coeff = least_squares(lambda c: matrix @ c - rgb, np.zeros(6), loss="soft_l1", f_scale=.016).x

    # Fit the directional white highlight on the chart after fixing the material coefficients.
    facing = abs(ny) ** 2.4
    line = np.clip(2.8 * (1.12 + distance / 2), 0, 1)
    glow = .66 * np.exp(np.minimum(distance, 0) / 4)
    base = np.clip(features @ coeff, 0, 1) * (1 - .06 * (1 - facing) * line)[..., None]
    edge = (distance <= -.5) & (distance >= -5)

    def residual(c):
        highlight = ((c[0] + c[1] * ny) * facing * np.maximum(line, glow))[..., None]
        return (base + (1 - base) * highlight - target)[edge].ravel()

    rim = least_squares(residual, [.35, -.1], loss="soft_l1", f_scale=.05).x
    print(style, "color", coeff.round(3), "rim", rim.round(3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    directory = parser.parse_args().capture
    fit(directory, "regular", 8)
    fit(directory, "frosted", 30)
