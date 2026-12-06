#!/usr/bin/env python3
"""Read the moving backdrop itself to compare the same position in each toolbar."""
import argparse
import json
from pathlib import Path

import numpy as np

from scroll_metrics import Recording, movie


def compare(native, gpui):
    assert native.os == gpui.os
    steps, i, j = np.intersect1d(native.steps, gpui.steps, return_indices=True)
    assert len(steps) >= 115, "Too few matched presentations"
    a, b = [r.images[r.presented[idx]].astype(float) for r, idx in ((native, i), (gpui, j))]
    y, x = np.ogrid[:128, :320]
    radius = np.hypot(abs(x+.5-160)-52, y+.5-64)
    mask = (radius < 40) & (radius > 12)
    error = float(abs(a[:, mask]-b[:, mask]).mean())
    # A one-step-old frame should be a worse match than the registered presentation.
    consecutive = np.diff(steps) == 1
    stale = float(abs(a[1:][consecutive][:, mask]-b[:-1][consecutive][:, mask]).mean())
    assert error < stale and error < 10, (error, stale)
    return dict(swiftui=native.summary(), gpui=gpui.summary(), matched_steps=len(steps),
                face_rgb_mae=round(error, 3), previous_step_rgb_mae=round(stale, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    report = {}
    for theme in ("light", "dark"):
        native, gpui = [Recording(args.root/theme/app, theme) for app in ("swiftui", "gpui")]
        report[theme] = compare(native, gpui)
        print(theme, report[theme])
        if args.video:
            movie(args.root/theme, native, gpui)
    (args.root/"results.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
