"""Separate finite display resolution from signed error in Windows glass motion."""
from pathlib import Path
import json
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
SWEEPS = runpy.run_path(str(HERE.parents[4] / "scripts/verify-default-sweeps.py"))
BASE = SWEEPS["BASE"]
MOTION = BASE["MOTION"]
SHAPES = MOTION["SHAPES"]


def projection(native):
    """Four times the least-squares 1× response on the native grid, without rounding."""
    h, w, c = native.shape
    assert h % 2 == w % 2 == 0 and c == 3
    total = native.reshape(h//2, 2, w//2, 2, c).sum((1, 3), dtype=np.int64)
    return total.repeat(2, axis=0).repeat(2, axis=1)


def regions(first, last):
    """Attribute samples to the lens, inner edge, crossing, outer edge or surroundings."""
    erode = SHAPES["erode"]
    body = erode(first) & erode(last)
    far = erode(~first) & erode(~last)
    return dict(body=body, inner=(first & last) & ~body, crossing=first ^ last,
                outer=~(first | last) & ~far, far=far)


def measure(actual, native, bands):
    """Compute exact integer sums in quarter-code units. All arrays are signed RGB."""
    assert actual.shape == native.shape
    assert actual.dtype.kind == native.dtype.kind == "i"
    assert np.array_equal(projection(actual), 4 * actual.astype(np.int64))
    z = projection(native)
    y, x = (4 * a.astype(np.int64) for a in (native, actual))
    energy = int((y*y).sum())
    seen = int((x*y).sum())
    represented = int((z*z).sum())
    assert energy > 0 and 0 <= represented <= energy
    assert represented == (y*z).sum() and seen == (x*z).sum()
    floor, residual = ((y-z)**2).sum(2), ((x-z)**2).sum(2)
    assert energy - represented == floor.sum()
    assert ((x-y)**2).sum() == floor.sum() + residual.sum()
    assert all(mask.shape == floor.shape and mask.dtype == bool for mask in bands.values())
    assert np.all(sum(bands.values()) == 1)
    result = {key: {k: int(field[v].sum()) for k, v in bands.items()}
              for key, field in (("floor", floor), ("excess", residual))}
    # A separate strip spans the 2 pt either side of the fixed color split.
    mid = native.shape[1] // 2
    strip = residual[:, max(mid-4, 0):mid+4]
    result.update(energy=energy, seen=seen, represented=represented, split=int(strip.sum()))
    return result


def summary(records):
    count = len(records)
    passed = [row["seen"] * 2 > row["energy"] for row in records]
    minimum = [row["represented"] * 2 > row["energy"] for row in records]
    total = {key: sum(r[key] for r in records) for key in ("energy", "seen", "represented", "split")}
    for field in ("floor", "excess"):
        total[field] = {k: sum(r[field][k] for r in records) for k in records[0][field]}
    return dict(steps=count, windows=sum(passed), projected=sum(minimum),
                only_projection=sum(p and not a for a, p in zip(passed, minimum, strict=True)),
                **total)


def check():
    original = SWEEPS["ORIGINAL"]
    archive = json.loads((original / "capture.json").read_text())
    matrix = json.loads((HERE.parent / "capture.json").read_text())
    previous = json.loads((HERE.parent / "results.json").read_text())
    groups, all_steps, misses = {}, [], []
    for theme in SWEEPS["THEMES"]:
        # Translate the independent SwiftUI silhouette, never threshold glass colors.
        image = SHAPES["read"](MOTION["ROOT"] / theme / "swiftui/mask.png", 2)
        masks = np.split(BASE["tiles"](image, 2)[..., 0] > 127, 3, axis=1)
        for first in SWEEPS["AXES"]:
            item = matrix[first][theme]
            folder = HERE.parent / first
            if first == "x":
                assert item["windows"]["order"] == archive[theme]["windows"]["order"]
                item, folder = archive[theme], original
            axes = SWEEPS["rotate"](first)
            BASE["conditions"](item["apple"]["metadata"], theme, True, axes=axes)
            images = [BASE["read"](folder, k, theme, item[k]["order"]) for k in ("windows", "apple")]
            for col, axis, color, mask in zip(SWEEPS["AXES"], axes, MOTION["COLORS"], masks, strict=True):
                fields = previous[f"{theme}-{first}"][color]
                assert axis == fields["axis"]
                yy, xx = np.where(mask)
                assert (xx.min(), xx.max(), yy.min(), yy.max()) == (44, 195, 32, 175)
                dx, dy = BASE["AXES"][axis]
                poses = [np.roll(mask, (dy*q//2, dx*q//2), axis=(0, 1)) for q in BASE["STEPS"][::2]]
                steps = []
                for a, b, p, q in zip(*(np.diff(frames[col][::2], axis=0) for frames in images),
                                      poses[:-1], poses[1:], strict=True):
                    row = measure(a, b, regions(p, q))
                    steps.append(row)
                    if row["seen"] * 2 <= row["energy"]:
                        misses.append(row)
                result = summary(steps)
                assert result["windows"] == fields["original"]["2"]["closer_count"]
                assert round(result["seen"]/result["energy"], 6) == fields["original"]["2"]["gain"]
                assert round(result["seen"]/result["represented"], 6) == fields["pixel"]["2"]["gain"]
                groups[f"{theme}-{color}-{axis}"] = result
                all_steps.extend(steps)
    return dict(all=summary(all_steps), missed=summary(misses), groups=groups)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to validate the study")
    report = check()
    assert report == json.loads((HERE / "results.json").read_text())
    for key in ("all", "missed"):
        row = report[key]
        print(key, row["steps"], "Windows", row["windows"], "minimum squared error", row["projected"])
