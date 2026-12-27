#!/usr/bin/env python3
"""Compare a native/studio frame suite with explicit, window-only Mac captures."""
import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("hold", "rest", "settled", "flat", "final")
SIZE = (1960, 1280)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, expected):
    content = path.read_bytes()
    with Image.open(io.BytesIO(content)) as image:
        require(image.format == "PNG" and image.size == expected, f"{path}: expected {expected} PNG")
        profile = image.info.get("icc_profile")
        image = image.convert("RGB")
        if profile:
            image = ImageCms.profileToProfile(image, io.BytesIO(profile), ImageCms.createProfile("sRGB"))
        return np.asarray(image, dtype=np.int16), hashlib.sha256(content).hexdigest()


def compare(suite, directory):
    require(suite["backend"] == "macos" and suite["phase"] == "suite" and suite["status"] == "passed",
            "Need a successful macOS frame suite")
    rows = []
    for scenario in ("river-circle", "river-tile"):
        case, = (c for c in suite["results"] if c["scene"] == "native/studio" and c["scenario"] == scenario)
        settings = case["settings"]
        require(case["status"] == "passed" and settings["capture"] == "frames" and settings["scale"] == 2
                and settings["nativeWindow"] == "hidden" and settings["renderer"] == "metal"
                and not settings["reducedTransparency"], f"{scenario}: need a hidden 2× Metal capture with glass")
        for stage in STAGES:
            key = f"{scenario}/{stage}"
            artifact, = (f for f in case["artifacts"] if f["stage"] == stage)
            hidden, digest = read(ROOT / artifact["path"], SIZE)
            require(digest == artifact["sha256"], f"{key}: changed inspector PNG")
            visible, shown = read(directory / (key + ".png"), (SIZE[0], SIZE[1] + 64))
            delta = np.abs(visible[64:] - hidden)
            # The title bar divider and rounded lower window corners come
            # from the compositor. Still count all outliers in the report.
            outside = delta.max(axis=2) > 4
            content = outside.copy()
            content[0] = False
            content[-32:, :32] = content[-32:, -32:] = False
            # Compare the full lifted footprint, even when the lens is at rest.
            x, y = (742, 470) if stage == "rest" else (496, 426)
            lens = delta[y - 216:y + 216, x - 216:x + 216]
            rows.append(dict(stage=key, hidden=digest, presented=shown,
                             lensMean=round(float(lens.mean()), 5), lensMax=int(lens.max()),
                             allOver4=int(outside.sum()), contentOver4=int(content.sum())))
    return dict(schema=1, build=suite["build"], input=suite["input"], frames=rows,
                passed=all(row["lensMax"] <= 1 and row["contentOver4"] == 0 for row in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="JSON from inspect-macos.py suite native/studio --capture frames")
    parser.add_argument("captures", type=Path, help="Folder with river-circle/ and river-tile/ window PNGs")
    args = parser.parse_args()
    result = compare(json.loads(args.suite.read_text()), args.captures)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
