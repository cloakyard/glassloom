"""Regrade the WebGPU filter probes independently of a live browser."""

import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
STUDY = runpy.run_path(str(SCRIPTS / "verify-material-contrast.py"))
ROWS = STUDY["ROWS"]
CHARTS = [(t, s) for t in ("light", "dark") for s in ("normal", "shift")]
VARIANTS = ("base", "taper", "wide")
ADAPTERS = ("hardware", "software")
METRICS = ("faceMAE", "stripMAE", "barSignalMAE", "edgeWidthMAEPt", "stripeMAE", "stripChromaMAE")


def atlas(folder, source, stem, group, scale, names, motion):
    # Keep the exact source rows consumed by the original chart verifier.
    # Motion needs just the first bare line and the 5 stripe bands.
    bands = [(0, 1)] if motion else [(0, 6)]
    for y in ROWS:
        bands.append((y - 8, y + 8))
        if not motion:
            for dy in (-32, -16, 12, 28):
                bands.append((y + dy, y + dy + 4))
    ys = np.concatenate([np.arange(a * scale, b * scale) for a, b in sorted(bands)])
    width = (128 if motion else 640) * scale
    path = folder / (stem + ("-bars.png" if motion else "-chart.png"))
    if source:
        images = []
        for name in names:
            with Image.open(source / group / (name + ".png")) as image:
                assert image.size == (width, 480 * scale)
                images.append(np.asarray(image.convert("RGB"))[ys])
        Image.fromarray(np.concatenate(images)).save(path, optimize=True)
    with Image.open(path) as image:
        assert image.size == (width, len(ys) * len(names))
        assert image.mode == "RGB"
        tiles = np.asarray(image).reshape(len(names), len(ys), width, 3)
    for tile in tiles:
        chart = np.zeros((480 * scale, 640 * scale, 3), dtype=np.uint8)
        chart[ys, -width:] = tile
        yield chart


def stripe_pixels(frame, scale):
    return np.stack([
        frame[(y - 8) * scale:(y + 8) * scale, 536 * scale:600 * scale] for y in ROWS
    ])


def verify(folder, source=None):
    if source:
        folder.mkdir(exist_ok=True, parents=True)
        (folder / "capture.json").write_bytes((source / "capture.json").read_bytes())
    report = json.loads((folder / "capture.json").read_text())
    assert len(report["observations"]) == 12
    assert len({run["browser"] for run in report["observations"]}) == 1
    native = STUDY["references"]()
    baseline = STUDY["before"](native)
    values = {}
    for run in report["observations"]:
        adapter, name, scale = (run[k] for k in ("adapter", "name", "scale"))
        assert scale in (1, 2) and adapter in ADAPTERS and name in VARIANTS
        if adapter == "hardware":
            assert run["device"]["vendor"] == "apple"
            assert run["device"]["isFallbackAdapter"] is False
            assert "ANGLE Metal Renderer: Apple M" in run["gpu"]
        else:
            assert "SwiftShader" in run["gpu"]
        key = (adapter, name, scale)
        assert key not in values
        stem = f"{adapter}-{name}-{scale}"
        group = Path(adapter) / name
        files = [f"{t}-{s}-{scale}" for t, s in CHARTS]
        charts = atlas(folder, source, stem, group, scale, files, False)
        states = {}
        for (theme, state), frame in zip(CHARTS, charts, strict=True):
            STUDY["CHART"]["check_backdrop"](frame, state == "shift")
            target = native[theme][state]
            scores = STUDY["live_errors"](frame, target)
            if name != "wide":
                STUDY["compare_live"](frame, target, baseline[theme][state])
            if (theme, state) == ("dark", "normal"):
                first = scores["barSignal"]
                original = stripe_pixels(frame, scale)
            states[theme, state] = scores
        names = [f"phase-{scale}-{i}" for i in range(17)]
        frames = atlas(folder, source, stem, group, scale, names, True)
        signals, stripes = [], []
        for i, frame in enumerate(frames):
            x = np.arange(128 * scale) // scale
            expected = np.where(((x + i) // 8) % 2, 255, 16)
            assert (frame[0, 512 * scale:] == expected[:, None]).all(), (stem, i)
            signals.append(STUDY["bar_signal"](frame))
            stripes.append(stripe_pixels(frame, scale))
        assert np.array_equal(stripes[0], original)
        assert np.array_equal(stripes[0], stripes[-1])
        assert signals[0].round(2).tolist() == first
        changes = np.abs(np.diff(np.array(stripes, dtype=float), axis=0))
        assert changes.mean() > 0
        values[key] = {
            "charts": states,
            "bars": np.mean(signals[:16], axis=0),
            "delta": changes.mean(),
            "area": run["bounds"]["width"] * run["bounds"]["height"],
        }
    assert len(values) == 12
    summary = {}
    for adapter in ADAPTERS:
        for name in VARIANTS:
            pair = [values[adapter, name, scale] for scale in [1, 2]]
            group = {}
            for state in ("normal", "shift"):
                scores = [p["charts"][theme, state] for p in pair for theme in ("light", "dark")]
                group[state] = {
                    k: round(float(np.mean([row[k] for row in scores])), 3) for k in METRICS
                }
                group[state]["widthReversals"] = sum(
                    int(np.sum(np.diff(row["edgeWidthsPt"]) <= 0)) for row in scores
                )
            group["meanBarSignalByThickness"] = np.mean(
                [row["bars"] for row in pair], axis=0
            ).round(3).tolist()
            group["meanFrameDelta"] = round(float(np.mean([row["delta"] for row in pair])), 4)
            group["readAreaPx"] = [row["area"] for row in pair]
            summary[adapter, name] = group
        base, taper, wide = (summary[adapter, name] for name in VARIANTS)
        assert base["readAreaPx"] == taper["readAreaPx"]
        assert all(w > 3 * b for b, w in zip(base["readAreaPx"], wide["readAreaPx"], strict=True))
        assert wide["meanFrameDelta"] < taper["meanFrameDelta"] < base["meanFrameDelta"]
        for state in ("normal", "shift"):
            assert taper[state]["faceMAE"] == base[state]["faceMAE"]
            assert taper[state]["stripeMAE"] > base[state]["stripeMAE"]
            assert wide[state]["widthReversals"] > 0
            for key in ("edgeWidthMAEPt", "stripMAE", "barSignalMAE"):
                assert wide[state][key] < taper[state][key] < base[state][key]
    return {f"{adapter}-{name}": study for (adapter, name), study in summary.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    args = parser.parse_args()
    results = verify(args.folder, args.pack)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(path.read_text())
    print("48 chart comparisons and 204 stripe positions passed replay validation.")
