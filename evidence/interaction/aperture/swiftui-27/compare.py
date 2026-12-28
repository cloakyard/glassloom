"""Measure the full-resolution PNG pair described in README.md."""
import argparse
import json

import numpy as np
from PIL import Image


def measure(device, swift, web):
    width, height, scale = {"iphone": (402, 874, 3), "ipad": (1180, 820, 2)}[device]
    images = []
    for path in (swift, web):
        with Image.open(path) as frame:
            if frame.size != (width * scale, height * scale):
                raise ValueError(f"{path} has the wrong size or orientation for {device}")
            images.append(np.asarray(frame.convert("RGB"), dtype=float))

    y, x = np.indices(images[0].shape[:2]) / scale
    r = np.hypot(x - width * .54, y - height * .42)
    radius = min(135, width * .32)
    regions = {
        "background": (r > 150) & (y > 145) & (y < 550),
        "interior": r < radius - 2,
        "center": r < radius - 35,
        "rim": (r > radius - 2) & (r < radius),
    }
    error = np.abs(images[0] - images[1])
    report = {name: {"rgb_mae": round(float(error[mask].mean()), 2)}
              for name, mask in regions.items()}
    for key, image in zip(("swiftui", "web"), images):
        gray = image @ [.2126, .7152, .0722]
        change = sum(np.abs(gray - np.roll(gray, scale, axis)) for axis in (0, 1)) / 2
        for name, mask in regions.items():
            report[name][key + "_change_1pt"] = round(float(change[mask].mean()), 2)
    return report


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("device", choices=("iphone", "ipad"))
    args.add_argument("swift", help="SwiftUI PNG")
    args.add_argument("web", help="WKWebView PNG")
    print(json.dumps(measure(**vars(args.parse_args())), indent=2))
