"""Read synchronized text, blank glass and frame counters on Web, Metal, Linux and Windows."""

import argparse
import hashlib
import json
import math
import re
import runpy
from collections import defaultdict
from pathlib import Path
from statistics import median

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
TRAVEL = {"astronaut": 352, "coffee": 440, "camera": 352, "brick": 352, "rocket": 480, "chelsea": 291}
PER_SCENE = 8
TOTAL = 2 * len(SCENES) * PER_SCENE


def native_target(metal, linux, windows):
    if metal:
        return "metal", "Metal"
    if linux:
        return "linux", "Vulkan"
    if windows:
        return "windows", "D3D11"
    return None, None


def frame_id(shot, reflected):
    code = shot[4, 4:128:8]
    assert np.array_equal(code, reflected[4, 4:128:8]), "Frame counters disagree"
    assert (code == code[:, :1]).all() and np.isin(code, (0, 255)).all()
    return sum(1 << b for b, channel in enumerate(code[:, 0]) if channel)


def pack(source, folder, *, metal=False, linux=False, windows=False):
    """Keep every fully covered RGB sample and a small border on each side."""
    stem, backend = native_target(metal, linux, windows)
    native = backend is not None
    if native:
        if metal and folder.resolve() == (ROOT / "metal").resolve() and not (source / "comparison.json").is_file():
            raise ValueError("Use --compare when updating the archive, or choose a new --folder")
        channels = 4 if metal else 3
        frames = np.memmap(source / ("frames.rgba" if metal else "frames.rgb"), dtype=np.uint8,
                           mode="r").reshape(TOTAL + 2, 320, 1600, channels)
        if metal:
            assert (frames[..., 3] == 255).all(), "Transparent Metal sample"
        draws = json.loads((source / "draws.json").read_text())
        record = {"sha256": hashlib.sha256(frames).hexdigest(),
                  "runs": [dict(backend=backend, stem=stem, thicknesses=THICKNESSES,
                                count=len(draws), draws=draws)]}
        if linux or windows:
            for i in (0, 1):
                assert frame_id(frames[i], frames[i, 160:]) == 65535 - i, "Wrong mask frame"
            record["host"] = json.loads((source / "host.json").read_text())
        folder.mkdir(parents=True, exist_ok=True)
        for index, name in [(6, "coffee"), (77, "split")]:
            Image.fromarray(frames[index]).save(folder / f"{name}.png")
        if metal and (source / "comparison.json").exists():
            comparison = json.loads((source / "comparison.json").read_text())
            grade_reader(comparison, record["sha256"])
            (folder / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n")
    else:
        record = json.loads((source / "capture.json").read_text())
    masks, atlas = [], []

    def read(name):
        if native:
            key = name.removeprefix(f"{stem}-")
            index = {"mask": 0, "reverse": 1}[key] if key in ("mask", "reverse") else int(key) + 2
            return frames[index, :, :, :3]
        with Image.open(source / f"{name}.png") as image:
            assert image.size == (1600, 320)
            return np.asarray(image.convert("RGB"))

    def crop(image):
        panels = image[:160].reshape(160, 5, 320, 3).transpose(1, 0, 2, 3)
        # Allow for native font widths on the desktop guests.
        return panels[:, 40:120, 80:240] if linux or windows else panels[:, 40:120, 96:224]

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
            # Web reflects one glass texture. Native draws a second identical
            # row without text at the same orientation, in the same scene.
            reflected = shot[160:] if native else shot[::-1]
            run["ids"].append(frame_id(shot, reflected))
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


def grade_reader(report, digest):
    """Check paired launches and per-frame work independently of elapsed time."""
    assert re.fullmatch("[a-f0-9]{40}", report["base"])
    assert re.fullmatch("[a-f0-9]{64}", digest) and report["sha256"] == digest
    order = ["baseline", "current", "current", "baseline"] * 2
    assert [trial["variant"] for trial in report["trials"]] == order
    samples = defaultdict(list)
    for trial in report["trials"]:
        variant = trial["variant"]
        assert trial["reads"] == (15 if variant == "baseline" else 0)
        times = trial["ns"]
        assert len(times) == 16 and all(math.isfinite(t) and t > 0 for t in times)
        samples[variant].extend(times)
    return {key: median(values) for key, values in samples.items()}


def grade(folder, *, apple=False, metal=False, linux=False, windows=False, factorial=False, quarter=False):
    record = json.loads((folder / "capture.json").read_text())
    stem, backend = native_target(metal, linux, windows)
    if metal and (folder == ROOT / "metal" or (folder / "comparison.json").exists()):
        report = json.loads((folder / "comparison.json").read_text())
        print("Median foreground ns", grade_reader(report, record["sha256"]))
    if linux or windows:
        host = record["host"]
        assert re.fullmatch(r"[0-9a-f]{64}", host["binary"])
        assert re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
        if windows:
            drivers = {
                "Microsoft Basic Render Driver": "D3D11 / WARP",
                "Red Hat VirtIO GPU 3D controller": "D3D11 / Red Hat VirtIO GPU 3D controller",
            }
            assert host["os"].split()[:2] == ["Windows", "11"] and host["architecture"] == "ARM64"
            assert host["adapter"] in drivers and drivers[host["adapter"]] == host["driver"]
            assert host["renderScale"] == 2 and host["dpi"] == 96
        else:
            assert host["driver"] in ("lvp_icd.json", f"lvp_icd.{host['architecture']}.json")
            assert host["os"] and host["mesa"]
    backends = [backend] if backend else ["WebGPU", "WebGL 2"]
    assert not quarter or factorial
    if factorial:
        assert apple and not backend and "trial" in record
        backends = ["WebGPU"]
        changes = {}
    count = len(backends)
    assert [r["backend"] for r in record["runs"]] == backends
    width = 160 if linux or windows else 128
    with Image.open(folder / "masks.png") as im:
        assert im.size == (width, count * 160) and im.mode == "RGB"
        masks = np.asarray(im).reshape(count, 2, 80, width, 3)
    with Image.open(folder / "samples.png") as im:
        assert im.mode == "RGB" and im.height == TOTAL * count * 10
        samples = np.asarray(im).reshape(count, TOTAL, 2, 5, im.width, 3)
    rows = defaultdict(list)
    for run, (positive, reverse), frames in zip(
        record["runs"], masks, samples, strict=True
    ):
        assert run["thicknesses"] == THICKNESSES
        if backend:
            assert run["stem"] == stem
            assert len(run["draws"]) == TOTAL
            assert run["ids"] == list(range(1, TOTAL + 1))
        if metal:
            assert {frame["device"] for frame in run["draws"]} == {run["draws"][0]["device"]}
            assert run["draws"][0]["device"]
        elif apple:
            assert "ANGLE Metal Renderer: Apple M" in run["adapter"]
            renderer = run["renderer"]
            if run["backend"] == "WebGPU":
                assert renderer["vendor"] == "apple" and renderer["architecture"]
                assert renderer["isFallbackAdapter"] is False
            else:
                assert "ANGLE Metal Renderer: Apple M" in renderer
        elif not backend:
            assert "SwiftShader" in run["adapter"]
        assert len(run["ids"]) == run["count"] == TOTAL
        core = (positive == 255).all(axis=2) & (reverse == 0).all(axis=2)
        assert not core[39:41].any() and not core[:, [0, -1]].any()
        split, size = int(core[:40].sum()), int(core.sum())
        assert min(split, size - split) > 100, (run["stem"], "fully covered pixels", split, size - split)
        assert frames.shape[-2] == size + 160
        trace = {frame["n"]: frame for frame in run["draws"]}
        assert list(trace) == list(range(1, len(run["draws"]) + 1))
        states = []
        for stamp in range(run["ids"][0], run["ids"][-1] + 1):
            draw = trace[stamp]
            if metal:
                assert draw["reads"] == 0, (stamp, "unexpected AppKit contrast reads")
                assert draw["lenses"] == (0 if draw["high"] or draw["solid"] else 10), (stamp, draw)
            elif not backend:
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
            if factorial and scene == "camera":
                scene = "brick"
            if quarter:
                if scene == "coffee":
                    scene = "astronaut"
                # The second photographic path is one quarter down each source.
                expected_y = {"astronaut": 88, "split": 0, "brick": 88, "rocket": 66, "chelsea": 35}
                assert frame["y"] == expected_y[scene], (scene, frame["y"])
            high, solid = setting in ("high", "both"), setting in ("solid", "both")
            dark = i >= TOTAL // 2
            assert (frame["scene"], frame["dark"], frame["high"], frame["solid"]) == (
                scene,
                dark,
                high,
                solid,
            ), (i, frame)
            t = stamp
            if factorial:
                step = i % PER_SCENE
                t = 75 + 3 * step if scene == "brick" else 2 + 6 * step
            x = (
                80 + 30 * math.sin(t * 2 * math.pi / 41)
                if scene == "split"
                else (1 - math.cos(t * math.pi / 45)) * TRAVEL[scene] / 2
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
                layers = frames[first : i + 1, 1].transpose(1, 0, 2, 3)
                if factorial and setting == "live":
                    # The experiment records lost detail as a failure per trial.
                    # Keep the normal release check strict for all renderers.
                    theme = "dark" if dark else "light"
                    changes[f"{theme}-{scene}"] = np.ptp(layers, axis=1).max((1, 2)).tolist()
                    continue
                for layer in layers:
                    changed = (layer != layer[0]).any()
                    assert changed == (setting == "live"), (
                        i,
                        setting,
                        "frozen or leaking material",
                    )
    scores = {
        f"{setting}-{role}": {
            "labels": len(values) * 5,
            "pixels": sum(n for _, n in values),
            "minimum": round(min(ratio for ratio, _ in values), 4),
        }
        for (setting, role), values in rows.items()
    }
    return (scores, changes) if factorial else scores


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run the grader with Python assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path)
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--apple-gpu", action="store_true")
    backend.add_argument("--metal", action="store_true")
    backend.add_argument("--linux", action="store_true")
    backend.add_argument("--windows", action="store_true")
    args = parser.parse_args()
    native = dict(metal=args.metal, linux=args.linux, windows=args.windows)
    if args.folder is None:
        subfolder, _ = native_target(**native)
        args.folder = ROOT / (subfolder or ("apple" if args.apple_gpu else ""))
    if args.pack:
        pack(args.pack, args.folder, **native)
    report = grade(args.folder, apple=args.apple_gpu, **native)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(report, indent=2) + "\n")
    assert report == json.loads(path.read_text())
    print(report)
