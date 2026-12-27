"""Recompute paired offscreen GPU medians and check the recorded Metal pixel comparisons."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median

MODES = ("untrimmed", "planned")
ALIGNED = {f"aligned-{power}-{side}" for power in range(5) for side in (-1, 1)}
MIXED = {"mixed-shallow-first", "mixed-deep-first"}
MARGINS = {f"{name}-{scale}x" for name in ("capsule", "reflection", "shadow", "shared")
           for scale in (1, 1.5, 2, 3)} | {
    "phase-831x640", "phase-832x639", "phase-832x640", "pitch-255", "pitch-271",
    "top-left", "bottom-right", "shallow", "clear-fractional", "contrast", "layers",
    "clear-base", "transposed",
}


def summary(rows, margins):
    # Older recordings predate mixed-depth checks or aligned transfers.
    aligned = margins.keys() == MARGINS | MIXED | ALIGNED
    controls = {"transposed"} if aligned else {"phase-832x640", "pitch-255", "clear-base", "transposed"}
    assert aligned or margins.keys() in (MARGINS, MARGINS | MIXED), "Incomplete margin matrix"
    for name, item in margins.items():
        assert item["passes"] == (3 if name == "layers" else 1), name
        shared = name.startswith("shared-") or name in MIXED
        assert item["lenses"] == (2 if shared else item["passes"]), name
        w, h = item["size"]
        old, new = item["untrimmed_pixels"], item["copied_pixels"]
        assert 0 < new <= old <= w*h*item["passes"] and (old == new) == (name in controls), name
        assert item["max_error"] == 0 and item["visible_pixels"] > 500, name
    if MIXED <= margins.keys():
        assert margins["mixed-shallow-first"] == margins["mixed-deep-first"]
    cases = [(w, mode) for w in (1920, 1918, 3840, 3838) for mode in ("independent", "shared")]
    assert [(r["width"], r["layout"]) for r in rows] == cases, "Incomplete transfer matrix"
    results = []
    for r in rows:
        width, height = r["width"], r["height"]
        assert height == width*9//16 and r["passes"] == (8 if r["layout"] == "independent" else 3)
        assert r["max_rgb_error"] == 0
        old, new = (r["copied_pixels"][m] for m in MODES)
        assert 0 < new <= old <= width*height*r["passes"]
        assert (old == new) == (width == 3840 and not aligned), "Check the aligned 4K transfer"
        if width in (1918, 3838):
            assert old == width*height*r["passes"]
        pairs = r["gpu_ms"]
        assert [(p["offset_px"], p["first"]) for p in pairs] == [
            (2*step, first) for step in range(12) for first in MODES], "Unpaired order or offset"
        assert all(0 < p[m] < math.inf for p in pairs for m in MODES), "Invalid GPU duration"
        medians = {first: {m: round(median(p[m] for p in pairs if first == "both" or p["first"] == first), 6)
                           for m in MODES} for first in (*MODES, "both")}
        results.append(dict(width=width, height=height, layout=r["layout"], copied_pixels=r["copied_pixels"],
                            median_gpu_ms_by_first_draw=medians,
                            faster_pairs=sum(p["planned"] < p["untrimmed"] for p in pairs)))
    # Bind every recorded margin and timing to the report, including samples
    # that would not change the paired medians.
    digest = sha256(json.dumps([rows, margins], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(margin_checks=len(margins), measured_pairs=sum(len(r["gpu_ms"]) for r in rows),
                samples_sha256=digest, runs=results)


def circle_summary(records):
    # Preserve the first 43-case study, including its older 1x workload.
    moving = "1440x810-grid" in records
    assert len(records) == (156 if moving else 43), "Incomplete circle matrix"
    for key, row in records.items():
        assert row["max_rgb_error"] == 0 and row["pixels"] > 0, key
        assert 1 <= row["passes"] <= row["lenses"], key
    grids = {"960x540": 8, "1920x1080": 1, "1920x1088": 1, "1918x1078": 8, "3840x2160": 1}
    if moving:
        grids.update({"960x540": 1, "1440x810": 8, "2880x1620": 1, "3838x2158": 8})
        for size in ("960x540", "1440x810", "1920x1080", "3840x2160"):
            for dx in range(1, 8 if size == "960x540" else 16):
                for direction in ("move", "return"):
                    key = f"{size}-{direction}-{dx}"
                    assert key in records and records[key]["lenses"] == 24, key
        for size, scale in (("960x540", 1), ("1920x1080", 2)):
            for dx, passes in ((2 * scale, (1, 8)), (6 * scale, (8, 1))):
                assert tuple(records[f"{size}-{d}-{dx}"]["passes"] for d in ("move", "return")) == passes, size
    for size, expected in grids.items():
        grid = records[f"{size}-grid"]
        reverse = records[f"{size}-reverse"]
        assert grid["lenses"] == 24 and grid["passes"] == expected, size
        assert all(reverse[field] == grid[field] for field in ("lenses", "passes", "pixels")), size
        assert records[f"{size}-continuous"]["passes"] == (12 if size == "1440x810" else 8), size
        assert 0 <= grid["full_max_error"] <= 4 and 0 <= grid["full_mean_error"] < .1, size
    digest = sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(circle_checks=len(records), circles_sha256=digest)


def verify(root):
    rows, margins = (json.loads((root / name).read_text()) for name in ("transfers.json", "margins.json"))
    report = summary(rows, margins)
    if ALIGNED <= margins.keys():
        report.update(circle_summary(json.loads((root / "circles.json").read_text())))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to validate the study")
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = verify(args.root)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert report == json.loads(dest.read_text())
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {report['margin_checks']} Metal margin records and {report['measured_pairs']} timing pairs")
