"""Pack a verified native capture into a lossless, color-profiled showcase filmstrip."""
import argparse
import math
from pathlib import Path
import shutil

import numpy as np
from PIL import Image
from fixture import ATLAS_COLUMNS, STRENGTHS, center_y, strength_crop, tile_position
from verify import check


def pack_atlas(source, destination):
    with Image.open(source / "backdrop.png") as bare, Image.open(source / "glass.png") as glass:
        crop = strength_crop(bare.width, center_y(np.asarray(bare), np.asarray(glass)))
        profile = bare.info.get("icc_profile")
    w, h = crop[2] - crop[0], crop[3] - crop[1]
    strip = Image.new("RGB", (ATLAS_COLUMNS * w, math.ceil(len(STRENGTHS) / ATLAS_COLUMNS) * h))
    for index, level in enumerate(STRENGTHS):
        with Image.open(source / f"strength-{level:03d}.png") as img:
            assert img.info.get("icc_profile") == profile, "mixed color profiles in sweep"
            strip.paste(img.convert("RGB").crop(crop), tile_position(index, w, h))
    destination.mkdir(parents=True, exist_ok=True)
    strip.save(destination / "gpui-strength.webp", lossless=True, method=6, icc_profile=profile)


def pack(source, destination):
    check(source, require_strength=True)
    pack_atlas(source, destination)
    for name in ["swiftui-frosted.png", "steps-swiftui-frosted.png", "steps-gpui-frosted.png", "conditions.json"]:
        shutil.copyfile(source / name, destination / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    pack(args.capture, args.destination)
