"""Measure the SwiftUI and GlassSlider rails, resting caps and tick locations at 2×."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

COLUMNS = [(16, 140), (180, 280), (484, 408)]


def segments(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return edges.reshape(-1, 2)


def measure(path):
    with Image.open(path) as image:
        # GPUI can have one extra point below the fixed-height rows.
        assert image.width == 1816 and image.height in (944, 946), path
        pixels = np.asarray(image.convert("RGB"), dtype=int)[:944]
    # At a given position the cap obscures at most one of five rows.
    # Take the median to see the dots even under the cap.
    for left, width in COLUMNS:
        x = left * 2
        for kind, first in (("continuous", 0), ("stepped", 5)):
            caps, rails, marks = [], [], []
            for row in range(5):
                y = 76 + (first + row) * 88
                strip = pixels[y, x:x + width * 2]
                white = segments(strip.min(axis=1) >= 220)
                assert len(white) == 1, (path, left, row, white)
                a, b = white[0]
                assert 36 <= b - a <= 42, (path, left, row, a, b)
                caps.append((int(a) + int(b)) / 4)
                # The two end caps cover a track endpoint, so measure
                # the colored rail on the three interior rows only.
                if 0 < row < 4:
                    scan = pixels[y, x-8:x + width * 2 + 8]
                    active = np.flatnonzero(np.abs(scan - pixels[y, 0]).max(axis=1) > 9)
                    rails.append([(int(active[0]) - 8) / 2, (int(active[-1]) + 1 - 8) / 2])
                marks.append(pixels[y+14, x:x + width * 2])
            dots = np.median(marks, axis=0)
            ticks = segments(np.abs(dots - pixels[y, 0]).max(axis=1) > 14)
            assert len(ticks) == (21 if first else 0), (path, kind, width, ticks)
            assert rails[0] == rails[1] == rails[2], (path, kind, width, rails)
            yield dict(width=width, mode=kind, caps=caps, rail=rails[0],
                       ticks=(ticks.sum(axis=1) / 4).tolist())


def compare(root):
    report = {}
    for theme in ("light", "dark"):
        pair = {}
        for engine in ("swiftui", "gpui"):
            folder = root / theme / engine
            conditions = json.loads((folder / "conditions.json").read_text())
            assert conditions["dark"] == (theme == "dark") and conditions["scale"] == 2
            assert not conditions["increaseContrast"] and "Version 27." in conditions["os"]
            pair[engine] = list(measure(folder / "rails.png"))
        assert conditions == json.loads((root / theme / "swiftui/conditions.json").read_text())
        report[theme] = dict(conditions=conditions, **pair)
    return report


def differences(report):
    for field in ("caps", "rail", "ticks"):
        errors = [abs(x-y) for pair in report.values()
                  for a, b in zip(pair["swiftui"], pair["gpui"], strict=True)
                  for x, y in zip(a[field], b[field], strict=True)]
        yield field, dict(count=len(errors), mean_pt=round(sum(errors) / len(errors), 4), max_pt=max(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    data = compare(args.root)
    metrics = dict(differences(data))
    print(metrics)
    output = args.root / "geometry.json"
    result = dict(summary=metrics, captures=data)
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, output
    else:
        output.write_text(json.dumps(result, indent=2) + "\n")
    assert all(row["max_pt"] <= 0.5 for row in metrics.values()), metrics
