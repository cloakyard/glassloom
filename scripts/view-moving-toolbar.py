"""Create an offline position inspector using the exact decoded comparison pixels."""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from moving_toolbar import ARCHIVE, REGIONS, TRAVEL, cases, native_frames, read


def atlas(frames):
    stream = BytesIO()
    Image.fromarray(frames.astype(np.uint8).reshape(-1, 320, 3)).save(stream, "WEBP", lossless=True, method=1)
    stream.seek(0)
    with Image.open(stream) as saved:
        np.testing.assert_array_equal(np.asarray(saved).reshape(frames.shape), frames)
    return "data:image/webp;base64," + b64encode(stream.getvalue()).decode("ascii")


def sample(folder, backdrop):
    _, steps, reference = native_frames(folder, backdrop)
    # Keep the first observed presentation at each offset. Never interpolate a gap.
    positions = TRAVEL[steps]
    first = [np.flatnonzero(positions == x)[0] for x in range(65)]
    native = reference[first]
    data = dict(swiftui=atlas(native), steps=steps[first].tolist(), scores={})
    for shader in ("metal", "wgsl"):
        pixels = read(folder, shader)
        data[shader] = atlas(pixels)
        error = np.abs(pixels - native)
        if shader == "metal":
            # Adjacent offsets can tie at display precision.
            data["peak"] = int(error[:, REGIONS["lower"]].mean(axis=(1, 2)).argmax())
        data["scores"][shader] = {
            key: error[:, REGIONS[key]].mean(axis=(1, 2)).round(2).tolist()
            for key in ("face", "highlight", "lower", "shadow")
        }
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--folder", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    records = {name: sample(args.folder / name, backdrop) for name, backdrop, _ in cases(args.folder)}
    if args.folder == ARCHIVE:
        extra = ARCHIVE.parent / "clear-groups"
        records.update({name: sample(extra / name, backdrop) for name, backdrop, _ in cases(extra)})
    template = Path(__file__).with_name("moving-toolbar.html").read_text()
    with args.output.open("x", encoding="utf-8") as f:
        f.write(template.replace("/*ATLAS*/", json.dumps(records, separators=(",", ":"))))


if __name__ == "__main__":
    main()
