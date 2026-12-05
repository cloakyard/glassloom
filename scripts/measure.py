"""Time repeated complete Metal command buffers. Usage: measure.py path/to/gpui-glass-probe"""
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

binary = Path(sys.argv[1]).resolve(strict=True)
for trial in range(3):
    for mode in (["bare", "glass"] if trial % 2 == 0 else ["glass", "bare"]):
        run = subprocess.run(
            [binary, "--timing", mode], check=True, capture_output=True, text=True, timeout=45,
            env={**os.environ, "GPUI_GLASS_GPU_TIMING": "1"},
        )
        frames = [float(line.split()[1]) for line in run.stderr.splitlines() if line.startswith("gpu_ms ")]
        # Exclude startup and take the same sample count from each launch.
        samples = sorted(frames[20:140])
        if len(samples) != 120 or samples[0] <= 0:
            raise ValueError(f"{mode}: missing valid GPU timestamps ({len(frames)} buffers)")
        p95 = samples[math.ceil(.95 * len(samples)) - 1]
        print(f"trial {trial + 1} {mode:5}   n={len(samples)}   median {median(samples):.3f} ms   p95 {p95:.3f} ms", flush=True)
