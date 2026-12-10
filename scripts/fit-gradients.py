#!/usr/bin/env python3
"""Reproduce the interpolation and angular geometry experiments on the Mac archive."""
from pathlib import Path
import runpy

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-gradients.py")))
root = study["REFERENCE"]


def linear(x):
    return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)


def encode(x):
    return np.where(x <= .0031308, 12.92*x, 1.055*np.maximum(x, 0)**(1/2.4)-.055)


def error():
    # Use the central 100 points to suppress dithering without sampling adjacent tiles.
    native = study["read"](root/"light/swiftui/standard.png", 2)[90:290, 48:368].mean(axis=0)
    colors = np.array([[36, 84, 237], [23, 190, 183], [255, 96, 64]])/255
    lms = np.array([[.4122214708, .5363325363, .0514459929],
                    [.2119034982, .6806995451, .1073969566],
                    [.0883024619, .2817188376, .6299787005]])

    def interpolate(stops):
        x = (np.arange(len(native))+.5)/len(native)
        return np.stack([np.interp(x, [0, .36, 1], channel) for channel in stops.T], axis=1)

    # The remaining Oklab transform is linear and cancels across interpolation.
    cone = interpolate(np.cbrt(linear(colors) @ lms.T))
    models = {"sRGB": interpolate(colors), "linear": encode(interpolate(linear(colors))),
              "Oklab": encode((cone**3) @ np.linalg.inv(lms).T)}
    return {name: round(float(abs(native-255*np.clip(values, 0, 1)).mean()), 3)
            for name, values in models.items()}


def angular(path):
    return dict(study["tiles"](study["read"](path, 2, True)))["angular"]


if __name__ == "__main__":
    print("Horizontal strip", error())
    reference = angular(root/"light/swiftui/shifted.png")
    for model, path in [("physical", "before/physical.png"), ("unit", "light/gpui/shifted.png")]:
        print(model, round(float(abs(reference-angular(root/path)).mean()), 3))
