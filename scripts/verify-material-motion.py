"""Read synchronized DOM ink, reflected glass and embedded moving frame counters."""

import argparse
import json
import math
import runpy
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/material-motion"
brightness = runpy.run_path(str(Path(__file__).with_name("verify-luminance-split.py")))[
    "brightness"
]
THICKNESSES = ["ultraThin", "thin", "regular", "thick", "ultraThick"]
SCENES = [
    ("coffee", "live"),
    ("split", "live"),
    ("camera", "high"),
    ("camera", "live"),
    ("rocket", "solid"),
    ("rocket", "live"),
    ("chelsea", "both"),
    ("chelsea", "live"),
]
TRAVEL = {"coffee": 440, "camera": 352, "rocket": 480, "chelsea": 291}
PER_SCENE = 8
TOTAL = 2 * len(SCENES) * PER_SCENE


def pack(source, folder):
    """Keep every fully covered RGB sample and a small border on each side."""
    record = json.loads((source / "capture.json").read_text())
    masks, atlas = [], []

    def read(name):
        with Image.open(source / f"{name}.png") as image:
            assert image.size == (1600, 320)
            return np.asarray(image.convert("RGB"))

    def crop(image):
        panels = image[:160].reshape(160, 5, 320, 3).transpose(1, 0, 2, 3)
        return panels[:, 40:120, 96:224]

    for run in record["runs"]:
        stem = run["stem"]
        positive, reverse = [crop(read(f"{stem}-{key}")) for key in ("mask", "reverse")]
        # Identical centered typography in all five cells uses one common mask.
        for mask in (positive, reverse):
            assert (mask[0] == mask).all()
            masks.append(mask[0])
        empty = (positive == 0).all(axis=3) & (reverse == 255).all(axis=3)
        core = (positive[0] == 255).all(axis=2) & (reverse[0] == 0).all(axis=2)
        run["ids"] = []
        for i in range(run["count"]):
            shot = read(f"{stem}-{i}")
            reflected = shot[::-1]
            code = shot[4, 4:128:8]
            assert np.array_equal(code, reflected[4, 4:128:8])
            assert (code == code[:, :1]).all() and np.isin(code, (0, 255)).all()
            run["ids"].append(
                sum(1 << b for b, channel in enumerate(code[:, 0]) if channel)
            )
            ink, under = crop(shot), crop(reflected)
            assert np.array_equal(ink[empty], under[empty]), (stem, i, "registration")
            for cells in (ink, under):
                # Flatten in mask order so the first line precedes the second.
                atlas.append(
                    np.concatenate(
                        (cells[:, core], cells[:, :, 0], cells[:, :, -1]), axis=1
                    )
                )
    folder.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.concatenate(masks)).save(folder / "masks.png")
    Image.fromarray(np.concatenate(atlas)).save(folder / "samples.png")
    (folder / "capture.json").write_text(
        json.dumps(record, separators=(",", ":")) + "\n"
    )


def grade(folder, *, apple=False):
    record = json.loads((folder / "capture.json").read_text())
    assert [r["backend"] for r in record["runs"]] == ["WebGPU", "WebGL 2"]
    with Image.open(folder / "masks.png") as im:
        assert im.size == (128, 320) and im.mode == "RGB"
        masks = np.asarray(im).reshape(2, 2, 80, 128, 3)
    with Image.open(folder / "samples.png") as im:
        assert im.mode == "RGB" and im.height == TOTAL * 20
        samples = np.asarray(im).reshape(2, TOTAL, 2, 5, im.width, 3)
    rows = defaultdict(list)
    for run, (positive, reverse), frames in zip(
        record["runs"], masks, samples, strict=True
    ):
        assert run["thicknesses"] == THICKNESSES
        if apple:
            assert "ANGLE Metal Renderer: Apple M" in run["adapter"]
            renderer = run["renderer"]
            if run["backend"] == "WebGPU":
                assert renderer["vendor"] == "apple" and renderer["architecture"]
                assert renderer["isFallbackAdapter"] is False
            else:
                assert "ANGLE Metal Renderer: Apple M" in renderer
        else:
            assert "SwiftShader" in run["adapter"]
        assert len(run["ids"]) == run["count"] == TOTAL
        core = (positive == 255).all(axis=2) & (reverse == 0).all(axis=2)
        assert not core[39:41].any() and not core[:, [0, -1]].any()
        split, size = int(core[:40].sum()), int(core.sum())
        assert min(split, size - split) > 100 and frames.shape[-2] == size + 160
        trace = {frame["n"]: frame for frame in run["draws"]}
        assert list(trace) == list(range(1, len(run["draws"]) + 1))
        states = []
        for stamp in range(run["ids"][0], run["ids"][-1] + 1):
            draw = trace[stamp]
            expected = (
                "Opaque" if draw["solid"] else run["backend"] + " · Shared glass shader"
            )
            assert draw["mode"] == expected, (stamp, draw)
            state = (draw["dark"], draw["high"], draw["solid"])
            if not states or states[-1] != state:
                states.append(state)
        # Three excursions and restorations per theme plus one theme change.
        assert len(states) == 14, states
        previous = 0
        for i, (stamp, (ink, under)) in enumerate(zip(run["ids"], frames, strict=True)):
            assert stamp in trace and stamp > previous, (run["backend"], i, stamp)
            previous = stamp
            frame = trace[stamp]
            scene, setting = SCENES[i // PER_SCENE % len(SCENES)]
            high, solid = setting in ("high", "both"), setting in ("solid", "both")
            dark = i >= TOTAL // 2
            assert (frame["scene"], frame["dark"], frame["high"], frame["solid"]) == (
                scene,
                dark,
                high,
                solid,
            ), (i, frame)
            x = (
                80 + 30 * math.sin(stamp * 2 * math.pi / 41)
                if scene == "split"
                else (1 - math.cos(stamp * math.pi / 45)) * TRAVEL[scene] / 2
            )
            assert abs(frame["x"] - x) <= 0.50001
            assert np.array_equal(ink[:, size:], under[:, size:])
            # Compare the displacement toward the ink endpoint at each
            # pixel. A fallback that paints both roles alike must fail.
            distance = under[:, :size].astype(float) - (255 if dark else 0)
            assert np.all(distance)
            opacity = (under[:, :size].astype(float) - ink[:, :size]) / distance
            assert (
                opacity[:, :split].mean(axis=(1, 2))
                > opacity[:, split:].mean(axis=(1, 2))
            ).all()
            for role, region in (
                ("primary", slice(split)),
                ("secondary", slice(split, size)),
            ):
                text = brightness(ink[:, region]) + 0.05
                face = brightness(under[:, region]) + 0.05
                ratio = text / face if dark else face / text
                assert ratio.min() >= 4.5, (frame, role, ratio.min())
                rows[setting, role].append((float(ratio.min()), ratio.size))
            if i % PER_SCENE == PER_SCENE - 1:
                first = i + 1 - PER_SCENE
                assert len({trace[n]["x"] for n in run["ids"][first : i + 1]}) >= 4
                for layer in frames[first : i + 1, 1].transpose(1, 0, 2, 3):
                    changed = (layer != layer[0]).any()
                    assert changed == (setting == "live"), (
                        i,
                        setting,
                        "frozen or leaking material",
                    )
    return {
        f"{setting}-{role}": {
            "labels": len(values) * 5,
            "pixels": sum(n for _, n in values),
            "minimum": round(min(ratio for ratio, _ in values), 4),
        }
        for (setting, role), values in rows.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--apple-gpu", action="store_true")
    args = parser.parse_args()
    if args.folder is None:
        args.folder = ROOT / "apple" if args.apple_gpu else ROOT
    if args.pack:
        pack(args.pack, args.folder)
    report = grade(args.folder, apple=args.apple_gpu)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(report, indent=2) + "\n")
    assert report == json.loads(path.read_text())
    print(report)
