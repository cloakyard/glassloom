"""Measure one paused 2× calibration window against its two archived slider frames."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

from toolbar_metrics import recorded_frames

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "evidence/interaction/slider/motion"
STUDY = HERE.parent / "evidence/linux/calibration/motion"
thumb_row = runpy.run_path(str(HERE / "verify-slider-motion.py"))["thumb_row"]


def lanes(window):
    # The left column has a fixed 24 pt inset. Locate the three 40 pt bands
    # from the blue track and teal paper so font metrics can move them vertically.
    column = window[:, 48:448]
    if column.shape[1] != 400:
        raise ValueError("Expected the full 2× calibration window")
    r, g, b = column[:, 6].astype(int).T
    rows = np.flatnonzero((b - r > 50) & (g - r > 30))
    bands = [column[band[0]:band[-1] + 1] for band in np.split(rows, np.where(np.diff(rows) > 1)[0] + 1)
             if len(band) == 80]
    if len(bands) != 3:
        raise ValueError("Expected three unobscured 2× slider rows. Capture the client area at native size.")
    return bands


def matching_frames(folder, tile):
    count = len(json.loads((folder / "timeline.json").read_text())["frames_ms"])
    frames = recorded_frames(folder, count, dimensions=(400, 80))
    # Several consecutive presentations can have the same pixels.
    matches = [i + 1 for i, frame in enumerate(frames) if np.array_equal(frame, tile)]
    if not matches:
        raise ValueError(f"No exact {folder.name} frame in {folder.parent.name}. Check scale, crop and color conversion.")
    return matches


def measure(path, appearance):
    with Image.open(path) as image:
        tiles = lanes(np.asarray(image.convert("RGB")))
    result = {}
    for label, tile in zip(("swiftui", "gpui", "live"), tiles, strict=True):
        # Edited growth and stretch can exceed the native study's 15–35 pt range.
        options = {"width_limits": (12, 42)} if label == "live" else {}
        width, center = thumb_row(tile[32], **options)
        row = {"width_pt": width, "center_pt": center}
        if label != "live":
            row["matching_frames"] = matching_frames(ARCHIVE / appearance / label, tile)
        if label != "swiftui":
            row["width_delta_pt"] = width - result["swiftui"]["width_pt"]
            row["center_delta_pt"] = center - result["swiftui"]["center_pt"]
        result[label] = row
    return result


def recorded():
    cases = {name: measure(STUDY / f"{name}.png", "dark" if name == "dark" else "light")
             for name in ("light", "edited", "dark")}
    for lane in ("swiftui", "gpui"):
        assert cases["light"][lane] == cases["edited"][lane], "Reference changed during the edit"
    assert cases["light"]["live"]["center_pt"] == cases["edited"]["live"]["center_pt"]
    assert cases["light"]["live"]["width_pt"] < cases["edited"]["live"]["width_pt"]
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="full-size PNG of the paused motion view")
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--appearance", choices=("light", "dark"), default="light")
    args = parser.parse_args()
    if args.check_recorded:
        results = recorded()
        assert results == json.loads((STUDY / "results.json").read_text()), "Recorded slider measurements changed"
        print("Passed both appearances and the paused profile edit")
    else:
        print(json.dumps(measure(args.capture, args.appearance), indent=2))
