"""Compare a Web-only experiment with SwiftUI, including each side of the silhouette."""

import json
import runpy
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[3] / "scripts"
study = runpy.run_path(str(SCRIPTS / "verify-shapes.py"))
ROOT = study["REFERENCE"]
read = study["read"]
LABELS = ["curves", *[f"shift-{i}" for i in range(6)]]
MODES = ("base", "candidate", "shadow")
NATIVE = ROOT / "dark/swiftui"


def captures(folder):
    record = json.loads((folder / "capture.json").read_text())
    assert (
        record["source"]
        == "3f159e38a5e2b1338655f3a6bb317be113b431f253035baf5bde1cee115ff61c"
    )
    assert (
        record["candidate"]
        == "48696004e8374d48895b3450e8e64f30e22b500b884e446dedef872b8c977cac"
    )
    assert record["version"] == "glassloom-0739c9e97c467abf"
    cases = record["cases"]
    assert len(cases) == 17
    assert (
        record["shadow"]
        == "ec580c2451b74e0209cae9d47dc3bc9d46ef034c41fe953c102cbe8822d77dcd"
    )
    pairs = {}
    for c in cases:
        assert "SwiftShader" in c["adapter"]
        imgs = c["images"]
        assert list(imgs) == LABELS and imgs["shift-0"] == imgs["shift-5"]
        assert len(set(imgs.values())) == 6
        key = (c["backend"], c["theme"], c["scale"])
        pairs.setdefault(key, {})[c["variant"]] = imgs
    for backend in ("WebGPU", "WebGL 2"):
        for theme in ("light", "dark"):
            for scale in (1, 2):
                group = pairs[backend, theme, scale]
                if theme == "dark" and scale == 1:
                    for mode in MODES[:2]:
                        assert group[mode] == pairs["WebGPU", "dark", 1][mode]
                    assert all(
                        group["base"][k] != group["candidate"][k] for k in LABELS
                    )
                else:
                    assert group["base"] == group["candidate"]
    result = []
    for version in MODES:
        directory = (
            folder / version if folder == HERE else folder / "webgpu-dark-1" / version
        )
        frames = []
        for i, name in enumerate(LABELS):
            p = directory / f"{name}.png"
            assert (
                sha256(p.read_bytes()).hexdigest()
                == pairs["WebGPU", "dark", 1][version][name]
            )
            frames.append(read(p, 1))
            if i:
                study["check_backdrop"](frames[-1], study["OFFSETS"][i - 1])
        result.append(np.stack(frames))
    return result


def grade(folder):
    base, candidate, shadow = captures(folder)
    native = np.stack([read(NATIVE / f"{name}.png", 2) for name in LABELS])
    mask = read(NATIVE / "mask.png", 2)[:, :, 0] > 127
    interior = study["erode"](mask)
    inside = mask & ~interior
    outside = ~mask & ~study["erode"](~mask)
    assert np.array_equal(base[:, interior], candidate[:, interior])
    assert np.array_equal(
        base[:, ~(inside | outside)], candidate[:, ~(inside | outside)]
    )
    assert np.array_equal(base[:, :248], candidate[:, :248])
    assert np.array_equal(base[:, 440:], candidate[:, 440:])
    assert np.array_equal(base[:, 248:440, 372:668], candidate[:, 248:440, 372:668])

    def bands(center):
        box = np.zeros_like(mask)
        box[248:440, center - 148 : center + 148] = True
        return [box & m for m in (interior, inside, outside, inside | outside)]

    def score(delta, region):
        return round(float(abs(delta[:, region]).mean()), 4)

    def summary(delta, center):
        result = {}
        for name, region in zip(
            ("interior", "rim", "outside", "both"), bands(center), strict=True
        ):
            result[name] = {
                "flat": score(delta[:1], region),
                "positions": score(delta[1:-1], region),
                "changes": score(np.diff(delta[1:], axis=0), region),
            }
        return result

    _, rim, outer, _ = bands(200)
    windows = HERE.parent / "windows-arm/shapes-dark"
    circular = read(windows / "circular.png", 1)
    current = read(windows / "curves.png", 1)
    assert abs(base[0] - current)[rim | outer].max() <= 1
    target = score((circular - native[0])[None], rim)
    assert (
        score((candidate[0] - native[0])[None], rim)
        < target
        < score((base[0] - native[0])[None], rim)
    )
    assert score((candidate[0] - native[0])[None], outer) < score(
        (circular - native[0])[None], outer
    )

    # A 1x raster assigns a single RGB value to a 2x2 block on the
    # reference grid. The per-channel median on just its rim samples is
    # the minimum absolute error even with advance knowledge of the mask.
    def blocks(a):
        return (
            a.reshape(352, 2, 520, 2, -1)
            .transpose(0, 2, 1, 3, 4)
            .reshape(-1, 4, a.shape[2])
        )

    covered = blocks(rim[:, :, None])[:, :, 0]
    rows = covered.any(axis=1)
    samples = blocks(native[0])[rows]
    use = covered[rows]
    best = np.nanmedian(np.where(use[:, :, None], samples, np.nan), axis=1)
    average = samples.mean(axis=1)

    def score_blocks(prediction):
        return round(float(abs(samples - np.rint(prediction[:, None]))[use].mean()), 4)

    results = {
        "circularRim": target,
        "minimumPossible": score_blocks(best),
        "averagedReference": score_blocks(average),
    }
    for key, center in (("gray", 200), ("plum", 520), ("amber", 840)):
        comparisons = results[key] = {}
        for name, layers in zip(MODES, (base, candidate, shadow), strict=True):
            delta = layers - native
            comparisons[name] = summary(delta, center)
            if center == 200:
                comparisons[name]["shiftRims"] = [
                    score(d[None], rim) for d in delta[1:-1]
                ]
    old, new = results["gray"]["base"], results["gray"]["candidate"]
    assert all(a < b for a, b in zip(new["shiftRims"], old["shiftRims"], strict=True))
    for metric in ("flat", "positions", "changes"):
        assert new["both"][metric] < old["both"][metric]
        if metric != "flat":
            assert new["outside"][metric] < old["outside"][metric]
            assert new["rim"][metric] < old["rim"][metric]
    # Restrict changed pixels to an aligned one-point bounding box. This is
    # a conservative footprint simulation, not a Metal rendering.
    clipped = base.copy()
    box = np.s_[:, 270:418, 122:278]
    clipped[box] = shadow[box]
    clipped_score = score((clipped[0] - native[0])[None], outer)
    results["shadowClippedOutside"] = clipped_score
    rejected = results["gray"]["shadow"]
    assert new["outside"]["flat"] > old["outside"]["flat"]
    assert rejected["rim"]["flat"] < target
    assert rejected["outside"]["flat"] < old["outside"]["flat"] < clipped_score
    assert rejected["rim"]["changes"] > old["rim"]["changes"]
    # The separate SwiftUI motion recording supplies center scanlines, not full frames.
    replay = runpy.run_path(str(SCRIPTS / "verify-shape-motion.py"))
    _, anchors = replay["grade"](ROOT / "motion/mac/dark/swiftui", "dark", "swiftui")
    assert np.array_equal(base[:, 344], candidate[:, 344])
    results["grayCut"] = round(
        float(abs(candidate[1:6, 344, rim[344]] - anchors[:, 4, rim[344]]).mean()), 4
    )
    return results


if __name__ == "__main__":
    data = grade(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
    if len(sys.argv) == 1:
        assert json.loads((HERE / "results.json").read_text()) == data
    print(json.dumps(data, indent=2))
