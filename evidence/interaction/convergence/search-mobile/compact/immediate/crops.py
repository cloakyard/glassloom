"""Record or replay both rendering backends without discarding single-level differences."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
SIZES = {402: (804, 224), 820: (850, 210)}


def digest(image):
    return sha256(image.tobytes()).hexdigest()


def compare(first, second):
    change = ImageChops.difference(first, second)
    # A pixel counts once, whether one or all three channels changed.
    r, g, b = change.split()
    maximum = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return dict(before=digest(first), after=digest(second),
                changed=maximum.width * maximum.height - maximum.histogram()[0],
                peak=maximum.getextrema()[1])


def pairs():
    for api in ("gl", "gpu"):
        for width, size in SIZES.items():
            for appearance in ("dark", "light"):
                for moment in ("before", "after"):
                    yield api, f"{width}-{appearance}-{moment}", size


def pack(folder, output):
    """Save one lossless image per distinct RGB buffer, shared across both runs."""
    archive = output / "rgb"
    archive.mkdir(parents=True, exist_ok=True)
    runs = {}
    for run in ("crops", "recheck"):
        records = {}
        for api, key, size in pairs():
            images = []
            for side in ("before", "final"):
                path = folder / f"{run}-{api}-{side}" / f"{key}.png"
                with Image.open(path) as image:
                    rgb = image.convert("RGB")
                if rgb.size != size:
                    raise ValueError(f"Unexpected dimensions in {path}")
                target = archive / (digest(rgb) + ".webp")
                if not target.exists():
                    rgb.save(target, lossless=True)
                images.append(rgb)
            records[f"{api}/{key}"] = compare(*images)
        runs[run] = records
    versions = json.loads((folder / "final/timing.json").read_bytes())["versions"]
    report = dict(versions=versions, scale=2, runs=runs)
    (output / "crops.json").write_text(json.dumps(report, indent=2) + "\n")


def verify(folder):
    report = json.loads((folder / "crops.json").read_bytes())
    expected = {f"{api}/{key}": size for api, key, size in pairs()}
    if set(report["runs"]) != {"crops", "recheck"} or report["scale"] != 2:
        raise ValueError("Expected both runs at 2×")
    for run, records in report["runs"].items():
        if records.keys() != expected.keys():
            raise ValueError(f"Incomplete comparison in {run}")
        for key, record in records.items():
            images = []
            for side in ("before", "after"):
                path = folder / "rgb" / (record[side] + ".webp")
                with Image.open(path) as image:
                    if image.mode != "RGB" or image.size != expected[key]:
                        raise ValueError(f"Unexpected format in {path}")
                    images.append(image.copy())
            if compare(*images) != record:
                raise ValueError(f"Unreproducible comparison in {run} {key}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="Input folder containing both orders")
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.pack:
        pack(args.pack, args.output)
    for run, records in verify(args.output)["runs"].items():
        differences = {k: (v["changed"], v["peak"]) for k, v in records.items() if v["changed"]}
        print(run, len(records), "pairs, differences (pixels, peak)", differences)
