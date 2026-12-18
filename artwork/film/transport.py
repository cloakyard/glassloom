"""Composite titles over the WebGPU playback controls in the 0.2 film."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SIZE = (1920, 1080)


@lru_cache(None)
def face(size, bold=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.truetype("/System/Library/Fonts/HelveticaNeue.ttc", size, index=1 if bold else 0)


@lru_cache(None)
def shade():
    edge = np.abs(np.linspace(-1, 1, SIZE[1]))
    opacity = 207 * np.clip((edge - .36) / .64, 0, 1) ** .82
    return Image.fromarray(opacity.astype("uint8")[:, None]).resize(SIZE)


def transport(plates, index, end=False):
    with Image.open(plates / f"{index}.jpg") as src:
        im = src.resize(SIZE, Image.Resampling.LANCZOS)
    im.paste("#060621", (0, 0, *SIZE), shade())
    draw = ImageDraw.Draw(im)
    center = SIZE[0] // 2
    draw.text((center, 167), "Glassloom", font=face(153, True), anchor="mm", fill="white")
    if end:
        draw.text((center, 896), "glassloom.cloakyard.com", font=face(68, True), anchor="mm", fill="white")
        draw.text((center, 985), "crates.io/crates/glassloom", font=face(45), anchor="mm", fill="#d5d8ff")
    else:
        draw.text((center, 914), "Liquid Glass for Rust", font=face(82), anchor="mm", fill="white")
    return im
