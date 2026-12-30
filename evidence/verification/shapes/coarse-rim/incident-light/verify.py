"""Replay the no-extra-sample reflection trial. This diagnostic grants no release credit."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
study = runpy.run_path(str(HERE.parent / "shoulder/verify.py"))
MODES = ("base", "candidate")
SERIES = ("sweep", "diagonal")


def validate(root, folder):
    data = json.loads((root / "capture.json").read_text())
    assert data["source"] == "3f159e38a5e2b1338655f3a6bb317be113b431f253035baf5bde1cee115ff61c"
    assert data["candidate"] == "b716a68f24c8392acb7159feeaaa30812284607813dc43d6d1e73fc3efc74bcc"
    hashes = [data["candidate"], "b7ef79f4f452223df7bf583777672a1aab8dbb9f4f91544845ae494755aa6c15",
              "772ce433dcb9976b01fcc003cebe41c49f9a30963a1d2e051c530298bb0fe6a1"]
    modes = [*MODES, "base-probe", "candidate-probe"]
    for mode, digest in zip(modes[1:], hashes, strict=True):
        assert sha256((root / f"{mode}.wgsl").read_bytes()).hexdigest() == digest
    expected = study["sampling"]["trial"]["LABELS"] + [f"{s}-{i}" for s in SERIES for i in range(42)]
    for case, mode in zip(data["cases"], modes, strict=True):
        assert case["variant"] == mode and "SwiftShader" in case["adapter"]
        assert (case["backend"], case["theme"], case["scale"]) == ("WebGPU", "dark", 1)
        images = case["images"]
        assert list(images) == expected and images["shift-0"] == images["shift-5"]
        for label in SERIES:
            assert images[f"{label}-0"] == images[f"{label}-41"]
            assert len({images[f"{label}-{i}"] for i in range(41)}) == 41
        for name, digest in images.items():
            assert sha256((folder / mode / f"{name}.png").read_bytes()).hexdigest() == digest
    return dict(package=data["version"], chromium=data["cases"][0]["chromium"])


def affine(samples):
    """Could each pixel follow a straight ramp rounded to the nearest RGB8 code?

    A line through the half-unit intervals must have slope between every pair's
    (difference ± 1) / separation. If these bounds overlap, some intercept fits.
    Include ties conservatively. Compatibility alone cannot prove linear shading.
    """
    lower, upper = -np.inf, np.inf
    for step in range(1, len(samples)):
        delta = samples[step:] - samples[:-step]
        lower = np.maximum(lower, (delta.max(axis=0) - 1) / step)
        upper = np.minimum(upper, (delta.min(axis=0) + 1) / step)
    return lower <= upper


def read(folder, label):
    frames = []
    for i in range(41):
        with Image.open(folder / f"{label}-{i}.png") as im:
            assert im.size == (520, 352) and "icc_profile" not in im.info
            frames.append(np.asarray(im.crop((0, 124, 520, 220)).convert("RGB"), dtype=np.int16))
    return np.stack(frames)


def second(samples):
    return abs(np.diff(samples, n=2, axis=0))


def sweep(folder, label):
    mask = study["read"](study["native"] / "mask.png", 2)[248:440, 52:348, 0] > 127
    bands = study["sampling"]["bands"](mask)
    region = bands["both"].any(1)
    exterior = ~bands["rim"].any(1)[region]
    area = region.reshape(96, 148)
    result, flat = {}, {}
    for mode in MODES:
        frames = read(folder / mode, label)
        probe = read(folder / (mode + "-probe"), label)
        levels = 36 + 4 * np.arange(41) if label == "sweep" else 3 * np.arange(41)
        assert np.array_equal(frames[:, 0, 260, 0], levels)
        for name, x in (("grayGradient", 100), ("flatGray", 260), ("colorGradient", 420)):
            values = frames[:, :, x-74:x+74][:, area]
            first = abs(np.diff(values, axis=0))
            metrics = dict(peakStep=int(first.max()), peakSecond=int(second(values).max()),
                           meanAbsSecond=round(float(second(values).mean()), 6))
            result.setdefault(name, {})[mode] = metrics
            if name == "colorGradient":
                continue
            red = values[:, :, 0]
            assert (red[:, :, None] == values).all()
            r, g, b = probe[:, :, x-74:x+74][:, area].transpose(2, 0, 1)
            precise = r + (g + b / 255) / 256
            assert abs(red - precise).max() < 0.50002, "Probe and normal render disagree"
            metrics["probePeakStep"] = round(float(abs(np.diff(precise, axis=0)).max()), 6)
            metrics["probeMeanAbsSecond"] = round(float(second(precise).mean()), 6)
            if name == "flatGray":
                flat[mode] = red

    a, b = (flat[mode] for mode in MODES)
    compatible = affine(a) & affine(b) & exterior & (a != b).any(axis=0)
    change = second(b) - second(a)
    result["flatGrayAttribution"] = dict(
        compatibleExteriorPixels=int(compatible.sum()),
        contribution=round(float(change[:, compatible].sum() / change.size), 6),
        remainder=round(float(change[:, ~compatible].sum() / change.size), 6))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    assert affine(np.array([4, 5, 5, 6])) and not affine(np.array([4, 7, 4]))
    root = Path(sys.argv[1])
    folder = root / "webgpu-dark-1"
    result = validate(root, folder)
    result.update(study["check_lenses"](folder))
    result.update({key: sweep(folder, key) for key in SERIES})
    print(json.dumps(result, indent=2))
