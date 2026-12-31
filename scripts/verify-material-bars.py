"""Measure a test-material-package.mjs capture against the 2× SwiftUI chart."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

chart = runpy.run_path(str(Path(__file__).with_name("verify-material-contrast.py")))
transition, rows = chart["transition"], chart["ROWS"]


def local_response(frame, scale, phase):
    """Separate six individual bar responses from the broad color gradient."""
    assert frame.shape == (480 * scale, 640 * scale, 3)
    x = np.arange(64 * scale) // scale
    line = frame[4 * scale, 536 * scale:600 * scale]
    expected = np.where(((x + phase) // 8) % 2, 16, 255)
    assert abs(line.astype(int) - expected[:, None]).max() <= 2, "bar registration"
    stripes = np.stack([frame[(y-8)*scale:(y+8)*scale, 536*scale:600*scale] for y in rows])
    # Exclude the antialiased shoulders. The outer two bars are guards.
    blocks = stripes.reshape(len(rows), 16 * scale, 8, 8 * scale, 3)
    core = blocks[:, :, :, 2 * scale:6 * scale].mean((1, 3, 4))
    return core[:, 1:-1] - (core[:, :-2] + core[:, 2:]) / 2


def measure(image, scale, shifted):
    chart["CHART"]["check_backdrop"](image, shifted)
    bars = local_response(image, scale, 8 if shifted else 0)
    # The stripe grid and the navy/cream edge can move independently.
    # Check every exposed column used by transition(), before averaging.
    colors = [[24, 54, 80], [243, 235, 224]]
    expected = np.repeat(colors[::-1] if shifted else colors, [120 * scale, 86 * scale], axis=0)
    exposed = image[4 * scale, 40 * scale:246 * scale]
    assert abs(exposed - expected).max() <= 2, "navy/cream registration"
    left, center, right = transition(chart["scan"](image), shifted=shifted).T
    return dict(bars=bars, widthPt=right-left, midpointPt=center, leftPt=left, rightPt=right)


def errors(folder, native):
    host = chart["read"](folder / "host.json")
    scale = host["scale"]
    assert scale in (1, 2) and host["surface"] in ("WebGPU", "WebGL 2")
    result = {}
    for theme in chart["THEMES"]:
        normal = chart["rgb"](folder / f"{theme}-normal.png")
        np.testing.assert_array_equal(normal, chart["rgb"](folder / f"{theme}-restored.png"))
        for state in ("normal", "shift"):
            shifted = state == "shift"
            image = chart["rgb"](folder / f"{theme}-shift.png") if shifted else normal
            sample = measure(image, scale, shifted)
            target = measure(native[theme][state], 2, shifted)
            for key in sample:
                result.setdefault(key, []).append(abs(sample[key] - target[key]))
    return host, result


def comparison(previous, current):
    first, last = np.stack(previous), np.stack(current)
    assert first.shape == last.shape and first.shape[1] == len(rows)
    delta = (last - first).round(6)
    worse = (delta > 0).swapaxes(0, 1).reshape(len(rows), -1).sum(axis=1)
    return dict(before=float(first.mean()), after=float(last.mean()),
                better=int((delta < 0).sum()), worseByThickness=worse.tolist())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="One Chromium surface and scale, with host.json")
    parser.add_argument("--swiftui", type=Path, default=chart["ARCHIVE"] / "swiftui")
    parser.add_argument("--before", type=Path, help="Match a second build on the same surface and scale")
    args = parser.parse_args()
    native = chart["references"](args.swiftui)
    host, current = errors(args.folder, native)
    report = {"host": host, "mean": {key: float(np.mean(v)) for key, v in current.items()}}
    if args.before:
        other, before = errors(args.before, native)
        for key in ("scale", "surface", "browser", "build", "renderer"):
            assert host.get(key) == other.get(key), key
        report["comparison"] = {k: comparison(before[k], v) for k, v in current.items()}
    print(json.dumps(report, indent=2))
