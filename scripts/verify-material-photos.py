"""Compare fully covered label pixels to their exact material backing at each pose."""

import argparse
import json
import runpy
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = (
    Path(__file__).resolve().parents[1]
    / "evidence/verification/material-balance/photos"
)
PHOTOS = ("coffee", "camera", "rocket", "chelsea", "split")
THICKNESSES = ["ultraThin", "thin", "regular", "thick", "ultraThick"]
STEMS = ["webgpu-light", "webgpu-dark", "webgl2-light", "webgl2-dark"]
brightness = runpy.run_path(str(Path(__file__).with_name("verify-luminance-split.py")))[
    "brightness"
]
WIDTH, HEIGHT = 128, 80


def pack(source, folder):
    """Store exact RGB crops once, including masks and frames without ink."""
    atlas = {}

    def crop(path):
        with Image.open(path) as im:
            assert im.size == (1600, 160)
            cells = (
                np.asarray(im.convert("RGB"))
                .reshape(160, 5, 320, 3)
                .transpose(1, 0, 2, 3)
            )
        return cells[:, 40:120, 96:224]

    def store(cells):
        return [atlas.setdefault(cell.tobytes(), len(atlas)) for cell in cells]

    record = json.loads((source / "capture.json").read_text())
    for run in record["runs"]:
        stem = run["stem"]
        # Keep the two full masks, every glyph core and registration borders.
        # Non-core antialiased pixels have no bearing on this measurement.
        positive = crop(source / f"{stem}-mask.png")
        negative = crop(source / f"{stem}-reverse.png")
        run["mask"], run["reverse"] = store(positive), store(negative)
        keep = (positive == 255).all(axis=3) & (negative == 0).all(axis=3)
        empty = (positive == 0).all(axis=3) & (negative == 255).all(axis=3)
        keep[:, :, [0, -1]] = True
        for pose in run["poses"]:
            ink = crop(source / f"{stem}-{pose['id']}.png")
            under = crop(source / f"{stem}-{pose['id']}-under.png")
            assert np.array_equal(ink[empty], under[empty]), (stem, pose)
            for key, samples in (("ink", ink), ("under", under)):
                pose[key] = store(np.where(keep[:, :, :, None], samples, 0))
    folder.mkdir(exist_ok=True, parents=True)
    # Tile eight crops per row so the PNG also opens in desktop viewers.
    padding = bytes((-len(atlas) % 8) * HEIGHT * WIDTH * 3)
    strips = np.frombuffer(b"".join(atlas) + padding, np.uint8).reshape(
        -1, 8, HEIGHT, WIDTH, 3
    )
    Image.fromarray(strips.transpose(0, 2, 1, 3, 4).reshape(-1, 8 * WIDTH, 3)).save(
        folder / "pixels.png"
    )
    (folder / "captures.json").write_text(
        json.dumps(record, separators=(",", ":")) + "\n"
    )


def grade(folder):
    runs = json.loads((folder / "captures.json").read_text())["runs"]
    assert [run["stem"] for run in runs] == STEMS
    with Image.open(folder / "pixels.png") as im:
        assert im.mode == "RGB" and im.width == 8 * WIDTH and im.height % HEIGHT == 0
        strips = np.asarray(im).reshape(-1, HEIGHT, 8, WIDTH, 3)
        cells = strips.transpose(0, 2, 1, 3, 4).reshape(-1, HEIGHT, WIDTH, 3)

    def group(indices):
        assert len(indices) == 5 and all(
            type(i) is int and 0 <= i < len(cells) for i in indices
        )
        return cells[indices]

    rows = defaultdict(list)
    for run in runs:
        assert "SwiftShader" in run["adapter"]
        assert (
            run["stem"] == run["backend"].lower().replace(" ", "") + "-" + run["theme"]
        )
        assert run["thicknesses"] == THICKNESSES and len(run["poses"]) == 10 * len(
            PHOTOS
        )
        positive, negative = group(run["mask"]), group(run["reverse"])
        core = (positive == 255).all(axis=3) & (negative == 0).all(axis=3)
        empty = (positive == 0).all(axis=3) & (negative == 255).all(axis=3)
        assert empty[:, 39:41].all() and empty[:, :, [0, -1]].all()
        for p, pose in enumerate(run["poses"]):
            assert (pose["id"], pose["photo"], pose["step"]) == (
                p,
                PHOTOS[p // 10],
                (p // 2) % 5,
            )
            assert pose["protect"] is bool(p % 2)
            assert pose["paints"] == (0 if pose["protect"] else 1)
            if pose["protect"]:
                # Already-safe dark Thick and Ultra Thick retain their full color.
                plain = run["poses"][p - 1]["under"]
                expected = 3 if run["theme"] == "dark" else 5
                assert [a != b for a, b in zip(plain, pose["under"], strict=True)] == [
                    i < expected for i in range(5)
                ]
            ink, under = group(pose["ink"]), group(pose["under"])
            assert np.array_equal(ink[empty], under[empty])
            for i, thickness in enumerate(THICKNESSES):
                for kind, part in (
                    ("primary", slice(40)),
                    ("secondary", slice(40, None)),
                ):
                    keep = core[i, part]
                    assert keep.sum() > 100
                    text = brightness(ink[i, part][keep]) + 0.05
                    face = brightness(under[i, part][keep]) + 0.05
                    ratio = text / face if run["theme"] == "dark" else face / text
                    assert ratio.min() > 1
                    if pose["protect"]:
                        assert ratio.min() >= 4.5, (
                            run["stem"],
                            pose,
                            thickness,
                            kind,
                            ratio.min(),
                        )
                    rows[pose["protect"], kind].append((float(ratio.min()), len(ratio)))
        for start in range(0, len(run["poses"]), 10):
            for mode in range(2):
                samples = run["poses"][start + mode : start + 10 : 2]
                assert len({tuple(item["under"]) for item in samples}) == 5
    result = {}
    for (protected, kind), values in rows.items():
        key = ("protected-" if protected else "default-") + kind
        result[key] = {
            "labels": len(values),
            "pixels": sum(n for _, n in values),
            "below": sum(v < 4.5 for v, _ in values),
            "minimum": round(min(v for v, _ in values), 4),
        }
    assert result["default-secondary"]["below"] > 0
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.pack:
        pack(args.pack, args.folder)
    report = grade(args.folder)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(report, indent=2) + "\n")
    assert report == json.loads(path.read_text())
    print(report)
