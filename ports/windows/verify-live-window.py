"""Regrade paired live D3D11 captures from the same interactive Windows desktop."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


STEPS = (
    ("start", 336, 192, 1),
    ("fractional", 420, 240, 1.25),
    ("large", 504, 288, 1.5),
    ("double", 672, 384, 2),
    ("odd", 491, 287, 1.5),
    ("return", 336, 192, 1),
    ("restart", 336, 192, 1),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def background(width, height, offset=0):
    colors = np.array([[240, 170, 58], [35, 97, 210], [150, 225, 190]])
    y, x = np.ogrid[:height, :width]
    return colors[((x + y // 3 + offset) // 12) % 3]


def read(path, width, height):
    with Image.open(path) as im:
        require(im.size == (width, height) and im.mode == "RGB", f"{path}: size or format")
        return np.array(im, dtype=np.int16)


def check_bounds(name, image, scale):
    h, w, _ = image.shape
    backdrop = background(w, h, 7 if name == "scroll" else 0)
    # A single lens has 96 pt half-width. The overlapping pair is displaced
    # 21 pt on each side of center. Target coordinates round out to pixels.
    radius = (96 if name == "clear" else 117) * scale
    left = int(w / 2 - radius)
    right = w // 2 if name == "clip" else w - left
    top = int(h / 2 - 48 * scale)
    changed = (image != backdrop).any(axis=2)
    count = changed.sum()
    require(count > 1000, f"{name}: empty lens")
    require(changed[top:h - top, left:right].sum() == count,
            f"{name}: changed pixels outside the lens bounds")
    return count


def check_desktop(sample, path):
    attempts = sample["attempts"]
    require(1 <= len(attempts) <= 5 and sample["retries"] == len(attempts) - 1,
            f"{path}: invalid desktop attempt count")
    for i, attempt in enumerate(attempts):
        count, matched, peak = attempt["sampled"], attempt["withinTwo"], attempt["maxError"]
        require(0 <= matched <= count <= 45 and 0 <= peak <= 255
                and (peak <= 2) == (matched == count), f"{path}: inconsistent desktop sample")
        require(attempt["verified"] is (i == len(attempts) - 1) and
                (matched == 45) == attempt["verified"], f"{path}: stale desktop sample")
    require(all(sample[key] == attempts[-1][key] for key in
                ("verified", "sampled", "withinTwo", "maxError")), f"{path}: desktop mismatch")


def verify(directory, driver):
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    require(report["schema"] == 1 and report["requested"] == driver, f"{directory}: driver")
    require(report["firstFrameIdenticalAfterResize"] is True and
            report["firstFrameIdenticalAfterRestart"] is True, f"{directory}: recovery")
    require(report["desktopVerified"] is True, f"{directory}: unverified desktop")
    captures = {}
    for (name, w, h, scale), frame in zip(STEPS, report["frames"], strict=True):
        path = directory / (name + ".png")
        require(frame["clientPixels"] == [w, h] and frame["renderScale"] == scale
                and frame["capture"] == path.name and frame["windowDpi"] > 0, f"{path}: metrics")
        require(frame["presented"] == 6 and frame["changedOutsideClip"] == 0
                and frame["changedInsideClip"] > 1000, f"{path}: clip or presentation")
        delta = frame["changedInOverlap"]
        require(all(delta[k] > 100 for k in ("priorLens", "reverse", "scroll")), f"{path}: order")
        image = captures[name] = read(path, w, h)
        check_bounds(name, image, scale)
        check_desktop(frame["desktop"], path)
    for name in ("return", "restart"):
        require(np.array_equal(captures["start"], captures[name]), f"{directory}: {name}")
    first = report["frames"][0]
    _, w, h, _ = STEPS[0]
    for name in ("clip", "clear", "reverse", "scroll"):
        captures[name] = read(directory / (name + ".png"), w, h)
        count = check_bounds(name, captures[name], 1)
        if name == "clip":
            require(count == first["changedInsideClip"], f"{directory}: changed clip pixel count")
    area = np.s_[h * 2 // 5:h * 3 // 5, w * 2 // 5:w // 2]
    for name in ("scroll", "reverse"):
        delta = (captures[name][area] != captures["start"][area]).any(axis=2)
        require(delta.sum() == first["changedInOverlap"][name], f"{directory}: {name} overlap")
    require((captures["clear"][area] != background(w, h)[area]).any(axis=2).sum() > 100,
            f"{directory}: clear lens")
    return report, captures


def compare(adapter, warp):
    left, gpu = verify(adapter, "adapter")
    right, cpu = verify(warp, "warp")
    require(left["adapter"] != right["adapter"], "Same adapter used twice")
    require(left["architecture"] == right["architecture"], "Different executable architectures")
    require([f["windowDpi"] for f in left["frames"]] == [f["windowDpi"] for f in right["frames"]],
            "Different window DPI")
    comparison = {}
    for name, image in gpu.items():
        h, w, _ = image.shape
        backdrop = background(w, h, 7 if name == "scroll" else 0)
        painted = ((image != backdrop) | (cpu[name] != backdrop)).any(axis=2)
        require(painted.any(), f"{name}: both images contain only stripes")
        difference = np.abs(image - cpu[name])
        comparison[name] = {
            "paintedPixels": int(painted.sum()),
            "meanPainted": round(float(difference[painted].mean()), 5),
            "mean": round(float(difference.mean()), 5),
            "max": int(difference.max()),
        }
    return comparison


def verify_stress(directory, driver):
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    require(report.get("mode") == "stress" and report["schema"] == 1
            and report["requested"] == driver, f"{directory}: expected a stress report for {driver}")
    require(report["portrait"] == [240, 336] and report["landscape"] == [336, 240]
            and report["windowDpi"] > 0, f"{directory}: dimensions or DPI")
    rows = report["cycles"]
    require(len(rows) == report["restoredFramesIdentical"] == 100 and report["presented"] == 300
            and report["idleMs"] == 20 and report["idlePresents"] == 0, f"{directory}: incomplete")
    for i, row in enumerate(rows, 1):
        require(row["cycle"] == i and row["phase"] == (i * 7) % 36, f"{directory}: cycle {i}")
        require(row["idleUs"] > 0 and row["before"] == row["after"]
                and row["before"] > 0, f"{directory}: invalid idle counter at cycle {i}")
    summary = {
        "idleUs": sum(row["idleUs"] for row in rows),
        "elapsedMs": report["elapsedMs"],
    }
    for key in ("handles", "gdi", "user", "workingSetBytes", "peakWorkingSetBytes",
                "privateBytes", "dxgiLocalBytes", "dxgiNonLocalBytes"):
        values = [row["resources"][key] for row in rows]
        known = [v for v in values if v is not None]
        require((len(known) == len(rows) or key.startswith("dxgi"))
                and all(isinstance(v, int) and v >= 0 for v in known), f"{directory}: {key}")
        summary[key] = {
            "first": values[0], "last": values[-1],
            "min": min(known, default=None), "max": max(known, default=None),
            "samples": len(known),
        }
    return report, summary


def stress_pair(adapter, warp):
    left, gpu = verify_stress(adapter, "adapter")
    right, cpu = verify_stress(warp, "warp")
    require(left["adapter"] != right["adapter"], "Same adapter used twice")
    require(left["architecture"] == right["architecture"]
            and left["windowDpi"] == right["windowDpi"], "Different executables or DPI")
    return {"adapter": gpu, "warp": cpu}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adapter", type=Path)
    parser.add_argument("warp", type=Path)
    parser.add_argument("--stress", action="store_true", help="Check 100 recovery cycles per driver")
    args = parser.parse_args()
    check = stress_pair if args.stress else compare
    print(json.dumps(check(args.adapter, args.warp), indent=2))
