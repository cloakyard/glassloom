"""Check individual moving materials, exposed pixels and changing-source costs."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "evidence/verification/material-oblique"
THICKNESSES = ["ultraThin", "thin", "regular", "thick", "ultraThick"]
BLUR = [12.25, 12.375, 12.5, 13, 13.5]
SCALES = (1, 1.5, 2)
PHOTOS = ("coffee", "brick", "rocket")
NAMES = ("webgpu", "webgl")
# Regrade the December 30 prototype with its own radii and copy boundaries.
TRIAL = ("base", "deep", "webgl")
TRIAL_BLUR = [6.5, 7, 8, 11, 13.5]
BYTES = 4 * 12 * 32 * 4  # four rows of twelve 32 px RGBA strips


def sha(data):
    return hashlib.sha256(data).hexdigest()


def scenes():
    for scale in SCALES:
        for dark in (False, True):
            for small in (False, True):
                for slope in (1, -1):
                    for width in (4, 8, 14, 20):
                        yield dict(scale=scale, dark=dark, small=small, slope=slope,
                                   width=width, frames=int(2 * width * scale + 1))
                for photo in PHOTOS:
                    yield dict(scale=scale, dark=dark, small=small, photo=photo, frames=33)


def archived(report):
    names = tuple(row["name"] for row in report["runs"])
    assert names in (NAMES, TRIAL), "Missing renderer or changed run order"
    return names == TRIAL


def depths(name, scale, trial):
    radii = TRIAL_BLUR if trial else BLUR
    return [math.ceil(math.log2(b * scale)) + (b > 6.5)
            if name == "deep" else min(4, math.ceil(math.log2(b * scale))) for b in radii]


def check_pixels(data, scene, *, trial=False):
    # The first six patches are the source under each panel and each result.
    # The following six repeat that comparison at a fully exposed corner.
    n = scene["frames"]
    pixels = np.frombuffer(data, np.uint8).reshape(n, 4, 12, 32, 4)
    assert (pixels[..., 3] == 255).all(), ("Nonopaque sample", scene)
    assert (pixels[:, :, 6:7] == pixels[:, :, 7:]).all(), ("Stale exposed source", scene)
    assert np.array_equal(pixels[0], pixels[-1]), ("Did not return", scene)
    if "photo" in scene:
        assert np.array_equal(pixels, pixels[::-1]), ("Reverse photo path", scene)
        assert all((np.diff(pixels[:, :, 0], axis=0) != 0).any(axis=(1, 2, 3))), ("Static photo", scene)
    else:
        s = scene["scale"]
        phase, y, x = np.ogrid[:n, :4, :32]
        for col, dx, dy in ((0, 128*s - 16, 96*s - 2), (6, 0, 0)):
            signal = phase + x + dx + scene["slope"] * (y + dy)
            expected = (np.floor(signal / (s * scene["width"])) % 2) * 255
            assert (pixels[:, :, col, :, :3] == expected[..., None]).all(), ("Wrong stripe phase", scene)
    panel = pixels[:, :, 1:6, :, :3].astype(np.int16)
    assert (panel != pixels[:, :, :1, :, :3]).any(axis=(0, 1, 3, 4)).all(), ("Missing panel", scene)
    if "photo" in scene and not trial:
        assert (panel != panel[:1]).any(axis=(0, 1, 3, 4)).all(), ("Frozen material", scene)
    return pixels[:, :, [0, 6]], np.abs(np.diff(panel, axis=0)).mean(axis=(0, 1, 3, 4))


def measurements(folder, report, raw=None):
    # Store one stream for identical output. Keep the per-renderer digest of
    # each sequence, including matching captures, for independent regrading.
    trial = archived(report)
    names = TRIAL if trial else NAMES
    assert "Metal Renderer: Apple" in report["adapter"]
    assert report["photos"] == {name:sha((ROOT / f"reference/groups/{name}.png").read_bytes())
                                for name in PHOTOS}
    base, webgl = report["runs"][0], report["runs"][-1]
    for key in ("glass", "shader", "material"):
        assert base[key] == webgl[key]
        if trial:
            assert base[key] != report["runs"][1][key]
        assert all(re.fullmatch("[a-f0-9]{64}", r[key]) for r in report["runs"])
    if trial:
        assert base["adapter"] == report["runs"][1]["adapter"]
    assert base["adapter"]["vendor"] == "apple" and base["adapter"]["isFallbackAdapter"] is False
    assert "Metal Renderer: Apple" in webgl["adapter"]
    sources, results, streams = {}, {}, {}
    for run in report["runs"]:
        name = run["name"]
        assert run["thicknesses"] == THICKNESSES
        if raw is None:
            stream = run["stream"]
            assert stream in names
            packed = gzip.decompress((folder / f"{stream}.rgba.gz").read_bytes())
        else:
            packed = bytearray()
        rows = []
        offset = 0
        for i, (scene, entry) in enumerate(zip(scenes(), run["captures"], strict=True)):
            expected = {**scene, "depths":depths(name, scene["scale"], trial),
                        "file":f"{name}-{i}.rgba.gz", "sha256":entry["sha256"]}
            assert entry == expected, ("Unexpected capture", expected)
            end = offset + BYTES * scene["frames"]
            if raw is not None:
                packed.extend(gzip.decompress((raw / entry["file"]).read_bytes()))
                assert len(packed) == end
            data = packed[offset:end]
            assert sha(data) == entry["sha256"], ("Changed samples", entry["file"])
            source, variation = check_pixels(data, scene, trial=trial)
            # Appearance and panel size must not change the underlying art.
            key = (scene["scale"], i % 11)
            assert np.array_equal(sources.setdefault(key, source), source), ("Mismatched input", scene)
            rows.append(variation)
            offset = end
        assert len(packed) == offset
        if raw is not None:
            stream = run["stream"] = streams.setdefault(sha(packed), name)
            if stream == name:
                (folder / f"{stream}.rgba.gz").write_bytes(gzip.compress(packed, mtime=0))
        results[name] = np.array(rows)
    return results


def copy_area(radius, scale, depth):
    # Each bilinear mip sample can reach a parent block beyond the outer tap.
    # Project the left and top edges independently, including odd rows.
    def extent(size, edge):
        span = size*scale
        start = edge*scale - 1 - .75*radius*scale
        margin = min((1 << n) * math.floor(start * (span // (1 << n)) / span - .5)
                     for n in range(1, depth+1))
        return span - 2*margin
    return extent(1024, 432) * extent(600, 260)


def costs(report, timing, read_often):
    trial = archived(report)
    assert timing["readOften"] is read_often
    for key in ("version", "system", "build", "photos", "browser", "adapter"):
        assert timing[key] == report[key], ("Different timing environment", key)
    assert timing["runs"] == [{k:v for k,v in run.items() if k not in ("captures", "stream")} | {"captures":[]}
                              for run in report["runs"][:-1]]
    order = TRIAL[:-1] if trial else NAMES[:-1]
    schedule = [(s,pair,n) for s in SCALES for pair in range(8)
                for n in (order[::-1] if pair % 2 else order)]
    samples = {}
    for (scale,pair,name), row in zip(schedule, timing["timing"], strict=True):
        assert (row["scale"], row["pair"], row["name"]) == (scale,pair,name)
        # The profiler intercepts commands in a separate warm-up pass. A live
        # source requires a full upload, the planned copy and every blur mip.
        radii = TRIAL_BLUR if trial else BLUR
        for radius, depth, ops in zip(radii, depths(name, scale, trial), row["operations"], strict=True):
            if trial:
                pad = math.ceil(1 + .75*radius*scale) + 3*(1 << depth)
                area = (160*scale + 2*pad) * (80*scale + 2*pad)
            else:
                area = copy_area(radius, scale, depth)
            assert ops == dict(upload=[1024*600*scale*scale], copy=[area], passes=1+depth)
        us = row["microseconds"]
        assert len(us) == 30 and all(type(v) is int and v > 0 for v in us)
        samples.setdefault(f"{scale}x-{name}", []).extend(us)
    return {k:dict(draws=len(v), median_us=float(np.median(v)), p95_us=sorted(v)[math.ceil(len(v)*.95)-1])
            for k,v in samples.items()}


def summarize(folder, report, raw=None):
    values = measurements(folder, report, raw)
    trial = archived(report)
    result = {"matchingWebGL":sum(x["sha256"] == y["sha256"] for x,y in zip(
                  report["runs"][0]["captures"], report["runs"][-1]["captures"], strict=True)),
              "frames":sum(r["frames"] for r in scenes()), "thicknesses":THICKNESSES,
              "timing":{}, "variation":{}}
    if not trial:
        assert result["matchingWebGL"] == len(list(scenes())), "WebGPU and WebGL 2 pixels differ"
    for label in ("default","read-often"):
        timing = json.loads((folder / f"{label}.json").read_text())
        result["timing"][label] = costs(report, timing, label=="read-often")
    first, second = (values[name] for name in (TRIAL if trial else NAMES)[:2])
    for kind in ("width","photo"):
        selected = [kind in r for r in scenes()]
        changed = second[selected] - first[selected]
        result["variation"][kind] = {
            "lower":int((changed < 0).sum()), "same":int((changed == 0).sum()),
            "higher":int((changed > 0).sum()),
            "higherByThickness":(changed > 0).sum(axis=0).tolist(),
            "means":{k:v[selected].mean(axis=0).round(5).tolist() for k,v in values.items()}}
    result["byScene"] = [
        {**scene, **{k:v[i].round(6).tolist() for k,v in values.items()}}
        for i,scene in enumerate(scenes())]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--timings", nargs=2, type=Path, metavar=("DEFAULT", "READ_OFTEN"))
    parser.add_argument("--folder", type=Path, default=HERE)
    if not __debug__:
        parser.error("Run with assertions enabled")
    args = parser.parse_args()
    root = args.folder
    if args.pack:
        if not args.timings or root.exists():
            parser.error("Supply both timing files and a new output folder")
        root.mkdir(parents=True)
        for label, file in zip(("default","read-often"), args.timings, strict=True):
            (root / f"{label}.json").write_bytes(file.read_bytes())
        report = json.loads((args.pack / "capture.json").read_text())
        summary = summarize(root, report, args.pack)
        (root / "capture.json").write_text(json.dumps(report, indent=2)+"\n")
        (root / "results.json").write_text(json.dumps(summary, indent=2)+"\n")
    elif args.timings:
        parser.error("Timing files require --pack")
    report = json.loads((root / "capture.json").read_text())
    fresh = summarize(root, report)
    assert fresh == json.loads((root / "results.json").read_text())
    print(f'{fresh["matchingWebGL"]} matching WebGPU/WebGL sequences, {fresh["frames"]} phases per renderer')
    for name, group in fresh["variation"].items():
        print(name, "lower, same, higher:", group["lower"], group["same"], group["higher"])


if __name__ == "__main__":
    main()
