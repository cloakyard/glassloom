#!/usr/bin/env python3
"""Compare the held rim and released face of the Windows form switch with SwiftUI."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "evidence/interaction"
FORM = runpy.run_path(str(ROOT / "scripts/verify-forms.py"))


def measure(folder):
    native = json.loads((STUDIES / "switch/results.json").read_text())["light"]["stops"]
    form = json.loads((folder / "results.json").read_text())
    label_end = int(form["text_bounds"]["sounds"][2])
    result = {}
    for side, held, released in (("left", "drag-off", "off-again"), ("right", "drag-on", "on")):
        frame = FORM["read"](folder / f"released-{side}.png", 1)
        white = np.flatnonzero(frame[204, label_end:244].min(axis=1) > 235)
        assert white.size and np.all(np.diff(white) == 1), (side, white)
        center = round(label_end + (int(white[0]) + int(white[-1]) + 1) / 2)
        # Match the Mac grader's two-point midline strip and distance between darkest pixels.
        # Stop the search at the end of the label so a black letter cannot become a rim.
        lifted = FORM["read"](folder / f"held-{side}.png", 1)
        row = lifted[203:205].mean(axis=(0, 2))
        left = label_end + int(row[label_end:center].argmin())
        right = center + int(row[center:244].argmin())
        assert max(row[left], row[right]) < 100 and abs((left + right + 1)/2 - center) <= 1
        mac = dict(held_rim_pt=native[held]["swiftui"]["rim_span_pt"],
                   released_face_pt=native[released]["swiftui"]["white_width_pt"])
        windows = dict(held_rim_pt=right-left, released_face_pt=len(white))
        assert all(abs(windows[key] - mac[key]) <= 1 for key in mac), (side, mac, windows)
        result[side] = dict(swiftui=mac, windows=windows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=STUDIES / "forms/windows/light")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = measure(args.folder)
    report = args.folder / "drag-width.json"
    if args.check_recorded:
        assert result == json.loads(report.read_text()), report
    else:
        report.write_text(json.dumps(result, indent=2) + "\n")
    print("Windows held rim and released face", result)
