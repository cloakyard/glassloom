#!/usr/bin/env python3
"""Verify the public slider through the AT-SPI value and the painted thumb."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def verify(root, appearance):
    result = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            adapter = next(line.split("=", 1)[1].strip() for line in (path/"vulkan.txt").read_text().splitlines()
                           if "deviceName" in line)
            steps = {}
            for name, expected in (("initial", 50), ("snapped", 75), ("minimum", 0),
                                   ("step", 5), ("maximum", 100), ("back", 95)):
                state = json.loads((path/f"{name}.json").read_text())
                assert state["limits"] == [0, 100, 5] and state["value"] == expected
                assert state["role"] == "slider" and state["label"] == "Glass strength"
                if name not in ("initial", "snapped"):
                    assert state["focused"], (path, name, state)
                with Image.open(path/f"{name}.png") as image:
                    assert image.width == 360*scale
                    pixels = np.asarray(image.convert("RGB"))
                # The thumb is the only white object on the middle band.
                band = pixels[78*scale:105*scale]
                ys, xs = np.where(np.min(band, axis=2) >= 245)
                assert len(xs) >= 150*scale**2, (path, name)
                x = float(xs.min()+xs.max()+1)/(2*scale)
                assert abs(x-(55+expected*2.5)) <= 1, (path, name, x)
                steps[name] = dict(value=expected, focused=state["focused"], center_x_pt=x)
            result[path.name] = dict(adapter=adapter, steps=steps)
    return dict(appearance=appearance, role="slider", limits=[0, 100], step=5, requested=73, runs=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("appearance", choices=["light", "dark"])
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = verify(args.root, args.appearance)
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    print("Verified slider range, AT-SPI set, keyboard focus and six thumb positions in four Linux windows")
