#!/usr/bin/env python3
"""Compare hidden GPUI horizontal bars with the recorded SwiftUI window on macOS."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evidence/verification/safe-area"


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    probe = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = probe["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _, files = probe["sources"]({
            "crates/glassloom/examples/safe_area.rs": ROOT / "reference/interaction/SafeArea.rs"
        })
        probe["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example",
                   "safe_area", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "safe_area"]
        data = subprocess.check_output([binary], cwd=out, timeout=60)
    version = subprocess.check_output(["sw_vers"], text=True)
    (out / "frames.json").write_text(json.dumps(dict(os=version, states=json.loads(data)),
                                                separators=(",", ":"))+"\n")


def verify(out):
    recording = json.loads((out / "frames.json").read_text())
    rows = iter(recording["states"])
    settings = recording["states"][0]["settings"]
    assert settings["scale"] == 2
    compared = count = maximum = 0
    for mode in ("ltr", "rtl"):
        reference = STUDY / "swiftui"
        native = json.loads((reference / f"{mode}.json").read_text())
        assert native["scale"] == 2 and native["keyWindow"] and len(native["states"]) == 16
        for layout in ("items", "content"):
            for state in native["states"]:
                step, f = state["step"], state["frames"]
                label = f"{mode}-{layout}-{step}"
                row = next(rows)
                assert row["step"] == step and row["settings"] == settings, label
                assert row["eager"] is (layout == "content") and row["rtl"] is (mode == "rtl"), label
                assert row["hits"] == [key[1:] for key in state["hits"] if key.startswith("h")] + ["Start", "End"], label
                x, y, width, height = f["hpane"]
                assert [width, height] == [320, 96]
                origin = f["h0"][0] - x
                direction = 1 if mode == "ltr" else -1
                expected = {str(i): [origin + direction * 48 * i, 48] for i in range(24)}
                for i in (8, 23):
                    assert expected[str(i)][0] == f[f"h{i}"][0] - x, label
                if layout == "items":
                    expected = {i: r for i, r in expected.items() if -48 < r[0] < width}
                for name in ("Start", "End"):
                    rect = f["h"+name]
                    expected[name] = [rect[0]-x, rect[2]]
                assert expected == row["frames"], label
                # Exclude the bar content, button feedback and a 1 pt separator.
                bars = sorted([f["hStart"], f["hEnd"]])
                left, right = 2*(bars[0][2]+1), 2*(width-bars[1][2]-1)
                raw = Image.open(reference / f"{mode}-{step}.png")
                profile = ImageCms.ImageCmsProfile(BytesIO(raw.info["icc_profile"]))
                ref = ImageCms.profileToProfile(raw.convert("RGB"), profile, ImageCms.createProfile("sRGB"))
                actual = np.array(Image.open(out / f"{label}.png").convert("RGB"), dtype=int)
                assert actual.shape == (192, 640, 3) and left < right
                crop = np.array(ref)[2*y:2*(y+height), 2*x+left:2*x+right]
                error = int(np.abs(actual[:, left:right] - crop).max())
                assert error <= 1, (label, error)
                maximum = max(maximum, error)
                compared += 192*(right-left)
                count += 1
    assert next(rows, None) is None
    return dict(settings=settings, states=count, actions=4*count, pixels=compared, maxChannelError=maximum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="new output folder on a 2x Mac")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O")
    out = args.capture or STUDY / "mac"
    if args.capture:
        capture(out)
    print(json.dumps(verify(out), indent=2))
