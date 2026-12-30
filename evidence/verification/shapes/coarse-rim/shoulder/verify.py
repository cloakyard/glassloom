"""Compare settled shape colors with SwiftUI and report independent continuity risks."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sampling = runpy.run_path(str(HERE.parent / "sampling.py"))
native = sampling["study"]["REFERENCE"] / "dark/swiftui"
read, load, blocks = (sampling[k] for k in ("read", "load", "blocks"))
modes = ("base", "candidate")


def validate(folder):
    report = json.loads((folder / "capture.json").read_text())
    assert report["source"] == "3f159e38a5e2b1338655f3a6bb317be113b431f253035baf5bde1cee115ff61c"
    assert report["candidate"] == "00c57376842e02a2d6b9efd40119ec87dffcb6a7b67a899a30e8e2684c470aca"
    cases = {}
    board = sampling["trial"]["LABELS"]
    extra = [f"sweep-{i}" for i in range(42)]
    for case in report["cases"]:
        assert "SwiftShader" in case["adapter"]
        backend, theme, scale, mode = (case[key] for key in ("backend", "theme", "scale", "variant"))
        stem = f"{backend.replace(' ', '').lower()}-{theme}-{scale}"
        images = case["images"]
        assert list(images) == board + (extra if stem == "webgpu-dark-1" else [])
        assert images["shift-0"] == images["shift-5"]
        if stem == "webgpu-dark-1":
            assert images["sweep-0"] == images["sweep-41"]
            assert len({images[name] for name in extra}) == 41
        for key, digest in images.items():
            assert sha256((folder / stem / mode / f"{key}.png").read_bytes()).hexdigest() == digest
        cases[stem, mode] = [images[key] for key in board]
    assert len(cases) == len(report["cases"]) == 16
    for backend in ("webgpu", "webgl2"):
        for theme in ("light", "dark"):
            for scale in (1, 2):
                stem = f"{backend}-{theme}-{scale}"
                if (theme, scale) == ("dark", 1):
                    for mode in modes:
                        assert cases[stem, mode] == cases["webgpu-dark-1", mode]
                else:
                    assert cases[stem, "base"] == cases[stem, "candidate"]
    return report["cases"][0]["chromium"]


def settled(diff, area):
    samples = np.stack([blocks(frame)[area] for frame in diff])
    changes = np.diff(samples[1:], axis=0)
    return np.abs(samples[:-1]).mean(axis=(1, 2)), np.abs(changes).mean(axis=(1, 2))


def check_lenses(path):
    frames = {key: load(path / key, 1) for key in modes}
    reference = load(native, 2)
    mask = read(native / "mask.png", 2)[:, :, 0] > 127
    changed = (frames["base"] != frames["candidate"]).any(axis=(0, 3))
    assert not changed[344].any(), "Center scanline changed"
    windows = HERE.parent.parent / "windows-arm/shapes-dark"
    assert np.array_equal(read(windows / "curves.png", 1)[248:440, 52:348],
                          frames["base"][0, 248:440, 52:348])
    result = {}
    for name, x in (("gray", 200), ("plum", 520), ("amber", 840)):
        tile = np.s_[248:440, x-148:x+148]
        bands = sampling["bands"](mask[tile])
        if name == "gray":
            error = read(windows / "circular.png", 1)[tile] - reference[0][tile]
            circular = float(np.abs(blocks(error)[bands["rim"]]).mean())
        changed[270:418, x-78:x+78] = False  # Lens plus one point on each side
        result[name] = {}
        for key, images in frames.items():
            delta = (images - reference)[:, tile[0], tile[1]]
            poses, changes = settled(delta, bands["both"])
            if key == "base":
                baseline = poses, changes
            else:
                assert (poses < baseline[0]).all() and (changes < baseline[1]).all()
            scores = result[name][key] = {}
            for band in ("interior", "rim", "outside"):
                pose, change = settled(delta, bands[band])
                scores[band] = np.round([pose[0], pose[1:].mean(), change.mean()], 5).tolist()
                if key == "candidate":
                    assert np.all(np.array(scores[band]) <= result[name]["base"][band])
    assert result["gray"]["candidate"]["rim"][0] < circular < result["gray"]["base"]["rim"][0]
    assert not changed.any(), "Outside one point of padding"
    return dict(circularGrayRim=round(circular, 5), lenses=result)


def continuity(path):
    mask = read(native / "mask.png", 2)[248:440, 52:348, 0] > 127
    area = sampling["bands"](mask)["both"].any(axis=1).reshape(96, 148)
    result = {}
    for mode in modes:
        # Count each 1× pixel in the two bands once. Exclude the return jump.
        frames = np.stack([read(path / mode / f"sweep-{i}.png", 1)[248:440:2, ::2].copy()
                           for i in range(41)])
        assert (frames[:, 0, 260, 0] == 36 + 4 * np.arange(41)).all()
        for name, x in (("grayGradient", 100), ("flatGray", 260), ("colorGradient", 420)):
            samples = frames[:, :, x-74:x+74][:, area]
            first = np.diff(samples, axis=0)
            second = np.diff(first, axis=0)
            result.setdefault(name, {})[mode] = dict(
                peakStep=int(abs(first).max()), peakSecond=int(abs(second).max()),
                meanAbsSecond=round(float(abs(second).mean()), 5))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run the study with Python assertions enabled")
    root = Path(sys.argv[1])
    dark = root / "webgpu-dark-1"
    print(json.dumps(dict(chromium=validate(root), **check_lenses(dark),
                          continuity=continuity(dark)), indent=2))
