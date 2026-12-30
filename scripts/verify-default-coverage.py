#!/usr/bin/env python3
"""Diagnose the dark 1× default shape. This never relaxes the native-grid release test.

Run with --capture DIR and GLASSLOOM_WEB_PACKAGE set to the current unpacked
glassloom-web folder. Requires the coarse-rim board's Playwright and Naga.
Replay those frames offline with --replay DIR. No shader in the package is edited.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "evidence/verification/shapes/coarse-rim"
SAMPLING = runpy.run_path(str(BOARD / "sampling.py"))
SHADER = ROOT / "shaders/glass.wgsl"
WINDOWS = BOARD.parent / "windows-arm/shapes-dark"
NATIVE = SAMPLING["study"]["REFERENCE"] / "dark/swiftui"
TILE = np.s_[248:440, 52:348]  # Compact neutral lens centered at (100, 172) pt.


def probe(source, endpoint):
    # Capture the two sides before interpolation and before output quantization.
    # Leave exact 0 and 1 untouched, including pixels outside the write bounds.
    finish = "return mix(under, vec4f(saturate(glass_saturation(color) + material.brightness), 1), lens_coverage(coverage));"
    assert source.count(finish) == 1, "Review the new coverage calculation before measuring"
    return source.replace(finish, f"""if material.dark > 0.5 && material.scale == 1.0 && coverage > 0.0 && coverage < 1.0 {{
        coverage = {endpoint}.0;
    }}
    {finish}""")


def capture(out):
    package = Path(os.environ["GLASSLOOM_WEB_PACKAGE"]).resolve()
    source, = package.glob("glassloom-*/glass-*.wgsl")
    assert source.read_bytes() == SHADER.read_bytes(), "Build a Web package from this checkout"
    out.mkdir(parents=True, exist_ok=False)
    # Reuse the unchanged board. Its two experiment slots serve as the
    # uncovered and covered endpoints. The second also runs on WebGL 2.
    (out / "shadow.wgsl").write_text(probe(source.read_text(), 0))
    shader = out / "candidate.wgsl"
    shader.write_text(probe(source.read_text(), 1))
    generate = runpy.run_path(str(ROOT / "scripts/webgl-shader.py"))["generate"]
    generate.__globals__["SOURCE"] = shader
    (out / "candidate.mjs").write_text(generate())
    subprocess.run(["node", BOARD / "capture.mjs", out], check=True, cwd=ROOT, stdout=sys.stderr,
                   env={**os.environ, "GLASSLOOM_WEB_PACKAGE": str(package)})
    (out / "host.json").write_text(json.dumps(dict(
        system=platform.platform(), input="Playwright artwork offsets without pointer or key events",
    ), indent=2) + "\n")


def resolve(frames, linear):
    """Resolve four *rendered* samples into one output pixel, in either color space."""
    result = []
    for frame in frames:
        h, w, channels = frame.shape
        samples = SAMPLING["blocks"](frame)
        mean = SAMPLING["linear_mean"](samples) if linear else samples.mean(axis=1)
        pixels = np.rint(mean).astype(frame.dtype).reshape(h // 2, w // 2, channels)
        result.append(pixels.repeat(2, axis=0).repeat(2, axis=1))
    return np.stack(result)


def bound(native, base, circular, uncovered, covered, masks):
    """An optimistic integer lower bound with unchanged total exterior error.

    Grant independent channel choices anywhere between the two quantized
    endpoints, even though the renderer uses one scalar coverage. For each
    channel a median minimizes L1 error. Project it onto the allowed interval.
    If exterior error may not increase, inner error cannot fall below this
    combined minimum minus the baseline exterior error.
    """
    n, a, control, u, v = map(SAMPLING["blocks"], (native, base, circular, uncovered, covered))
    for frame in (a, control, u, v):
        assert (frame == frame[:, :1]).all(), "Expected 1× samples expanded without filtering"
    low, high = np.minimum(u, v), np.maximum(u, v)
    assert ((low <= a) & (a <= high)).all(), "Baseline outside the measured coverage interval"
    rim, outer = masks["rim"], masks["outside"]
    assert not (rim & outer).any()
    both = rim | outer
    active = both.any(axis=1)
    target = np.where(both[active, :, None], n[active], np.nan)
    median = np.rint(np.nanmedian(target, axis=1, keepdims=True))
    best = np.clip(median, low[active], high[active])
    minimum = int(np.abs(best - n[active])[both[active]].sum())
    outside = int(np.abs(a - n)[outer].sum())
    inner = int(np.abs(control - n)[rim].sum())
    count = int(rim.sum()) * n.shape[-1]
    return dict(variablePixels=int(np.any(u != v, axis=(1, 2)).sum()),
                innerChannels=count, minimumCombined=minimum, baselineOuter=outside,
                lowerBoundInner=minimum - outside, circularInner=inner,
                lowerBoundMAE=(minimum - outside) / count, circularMAE=inner / count)


def analyze(out):
    record = json.loads((out / "capture.json").read_text())
    host = json.loads((out / "host.json").read_text())
    shader = SHADER.read_text()
    for key, code in (("source", shader), ("shadow", probe(shader, 0)), ("candidate", probe(shader, 1))):
        assert record[key] == hashlib.sha256(code.encode()).hexdigest(), key

    def load(scale, mode):
        case, = (item for item in record["cases"] if item["backend"] == "WebGPU"
                 and item["theme"] == "dark" and item["scale"] == scale and item["variant"] == mode)
        folder = out / f"webgpu-dark-{scale}" / mode
        assert "SwiftShader" in case["adapter"]
        assert list(case["images"]) == SAMPLING["trial"]["LABELS"]
        for name, digest in case["images"].items():
            assert hashlib.sha256((folder / f"{name}.png").read_bytes()).hexdigest() == digest, name
        return SAMPLING["load"](folder, scale)[:, TILE[0], TILE[1]].copy()

    base, under, face = (load(1, key) for key in ("base", "shadow", "candidate"))
    high = load(2, "base")
    native = SAMPLING["load"](NATIVE, 2)[:, TILE[0], TILE[1]].copy()
    windows = SAMPLING["load"](WINDOWS, 1)[:, TILE[0], TILE[1]].copy()
    circular = SAMPLING["read"](WINDOWS / "circular.png", 1)[TILE]
    masks = SAMPLING["bands"](SAMPLING["read"](NATIVE / "mask.png", 2)[TILE][:, :, 0] > 127)
    difference = abs(windows - base).max(axis=(1, 2, 3)).tolist()
    assert difference[0] == 0 and max(difference) <= 1, ("Different Windows baseline", difference)
    assert np.any(under[0] != face[0]), "No fractional coverage detected"
    limits = bound(native[0], base[0], circular, under[0], face[0], masks)
    cases = dict(direct=base, resolvedSRGB=resolve(high, False), resolvedLinear=resolve(high, True))
    scores = SAMPLING["audit_tile"](native, cases, masks)
    errors = {name: {key: {metric: data[metric][0] for metric in ("static", "positions", "changes")}
                     for key, data in case.items() if key in ("rim", "outside", "interior")}
              for name, case in scores.items()}
    return dict(host=host, chromium=record["cases"][0]["chromium"], package=record["version"],
                source=record["source"], maximumWindowsDifference=difference,
                staticCoverage=limits, nativeGridMAE=errors)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="Capture into a new directory then analyze")
    mode.add_argument("--replay", type=Path, help="Recheck existing captures offline")
    args = parser.parse_args()
    output = (args.capture or args.replay).resolve()
    if args.capture:
        capture(output)
    print(json.dumps(analyze(output), indent=2))
