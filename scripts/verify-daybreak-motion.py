#!/usr/bin/env python3
"""Compare production Rust and JS finite tracks against the SwiftUI timeline."""

import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/daybreak"
STUDY = ROOT / "reference/interaction"


def rows(command):
    data = np.fromstring(subprocess.check_output(command, text=True), sep=" ")
    assert data.size == 1201 * 7 and np.isfinite(data).all()
    return data.reshape(1201, 7)


def rust():
    # Include the public finite tracks, skipping the GPUI drawing entry points.
    source = (ROOT / "crates/glassloom/src/animation.rs").read_text()
    timeline = source[
        source.index("/// One sample shared") : source.index(
            "    /// Automatic movement settles"
        )
    ]
    tracks = source[source.index("/// Nonempty sequence") :]
    with tempfile.TemporaryDirectory() as temp:
        script = Path(temp) / "samples.rs"
        binary = Path(temp) / "samples"
        script.write_text(
            timeline + "}\n" + tracks + "\n" + (STUDY / "DaybreakMotion.rs").read_text()
        )
        subprocess.run(["rustc", "--edition=2024", script, "-o", binary], check=True)
        return rows([binary])


def compare(trial, native):
    t, other = np.asarray(native["samples"]).T
    index = np.arange(1201)
    phase = np.searchsorted([450, 900], index, side="right")
    progress = (index - 450 * phase) / np.where(phase == 2, 300, 450)
    target = np.column_stack(
        [
            112 + t * 240,
            80 + abs(t - 1) * 78,
            0.34 + 0.16 * t,
            0.36 + 0.22 * abs(t - 1),
            other,
            phase,
            progress,
        ]
    )
    error = abs(trial - target)
    maximum = error.max(0)
    assert np.all(maximum <= [0.00005, 0.00005, 1e-7, 1e-7, 1e-7, 0, 1e-7]), maximum
    # Compare the discrete velocities over one millisecond, including
    # samples immediately adjacent to the cubic and hold boundaries.
    velocity = abs(np.diff(trial[:, :5], axis=0) - np.diff(target[:, :5], axis=0)).max(
        0
    )
    assert velocity[:2].max() < 0.0001 and velocity[2:].max() < 2e-7
    return {
        "maxError": maximum.round(9).tolist(),
        "maxDeltaError": velocity.round(9).tolist(),
    }


def web_summary():
    # The site replay grades the pixel buffers before temporary PNGs are
    # removed. Recheck the recorded measurements even in an offline checkout.
    runs = json.loads((ARCHIVE / "web.json").read_text())
    assert set(runs) == {"chromium", "firefox", "webkit"}
    assert runs["chromium"]["emulatedTouch"] == {
        "cancelled": True,
        "retreat": True,
        "secondContact": True,
        "release": "Coast",
        "nativeScroll": True,
    }
    count = 0
    for engine, run in runs.items():
        for scale in (1, 2):
            scene = run[f"{scale}x"]
            active = engine == "chromium"
            backend = ("WebGPU" if scale == 1 else "WebGL 2") if active else "Opaque"
            assert scene["renderer"].split(" · ")[0] == backend
            sun = scene["sunCentersPt"]
            assert scene["frames"] == len(sun) == 36 and scene["scale"] == scale
            assert sun["held"] == sun["paused"]
            for name, source in [
                ("reverse", "noon"),
                ("midway", "rising"),
                ("returned", "dawn"),
                ("settled", "dusk"),
                ("jump", "dusk"),
            ]:
                assert np.max(abs(np.subtract(sun[name], sun[source]))) < 0.8
            assert set(scene["swiftui"]) == {
                "dawn",
                "rising",
                "noon",
                "falling",
                "dusk",
            }
            for name, values in scene["swiftui"].items():
                assert values["center"] == sun[name]
                assert np.max(abs(np.subtract(values["reference"], sun[name]))) < 0.8
                assert values["mean"] < 2.5 and values["p95"] < 9
                assert values["maximum"] <= 15 and values["edge"] <= 6
            area = scene["changedAreaPt2"]
            assert area["mesh"] > 500 and area["label"] > 50
            assert area["strength"] > 100 if active else area["strength"] == 0
            count += scene["frames"]
    return count


def main():
    native = json.loads((ARCHIVE / "mac/swiftui/motion.json").read_text())
    assert native["ticks"] == list(range(0, 1201, 50))
    report = {
        "os": native["os"],
        "periodicTicks": len(native["ticks"]),
        "browserFrames": web_summary(),
        "samples": len(native["samples"]),
    }
    report["rust"] = compare(rust(), native)
    report["web"] = compare(rows(["node", STUDY / "DaybreakMotion.mjs"]), native)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    main()
