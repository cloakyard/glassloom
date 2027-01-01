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


def reversal_metrics(samples):
    """Compare the same positions on both renderers, without wrapping 8-bit deltas."""
    shots = samples.reshape(2, 2, len(SCENES), PER_SCENE, 2, 5, -1, 3)
    # Steps 3 and 4 repeat in reverse after the turning point (step 5).
    assert np.array_equal(shots[:, :, :, 3:5], shots[:, :, :, 7:5:-1]), "return pixels differ"
    # A material can pass the overall motion check while freezing near the turn.
    live = [i for i, (_, setting) in enumerate(SCENES) if setting == "live"]
    faces = shots[:, :, :, :, 1][:, :, live]
    moved = (faces[:, :, :, 1:] != faces[:, :, :, :-1]).any(axis=(-1, -2))
    assert moved.all(), ("frozen live step", np.argwhere(~moved))
    error = shots[0].astype(np.int16) - shots[1]
    worst = int(np.abs(error).max())
    # Keep each signed step local to its own scene, appearance and preference.
    steps = np.abs(np.diff(error, axis=2))
    assert worst <= 1, ("WebGPU / WebGL 2 sample mismatch", worst)
    # Check the particular low-contrast pan lost by the deeper blur trial.
    brick = shots[:, 1, SCENES.index(("camera", "live")), :, 1, -1]
    return {
        "movingSteps": int(moved.sum()),
        "maxChannelDifference": worst,
        "maxSignedChangeDifference": int(steps.max()),
        "darkUltraThickBrickRange": np.ptp(brick, axis=1).max((1, 2)).tolist(),
    }


def check_policy_pair(run, index, stamp):
    """Require a new draw of the same backdrop with small-text protection off."""
    protected = run["ids"][index]
    assert protected < stamp <= len(run["draws"]), "stale default material"
    if index + 1 < len(run["ids"]):
        assert stamp < run["ids"][index + 1], "wrong pan position"
    before, after = (run["draws"][n - 1] for n in (protected, stamp))
    assert before["protectText"] is True and after["protectText"] is False
    assert after == dict(before, n=stamp, protectText=False), "unmatched default backdrop"


def check_backdrop(source, face, label, *, tolerance=0):
    """Compare all four exposed edges of every 2x plate, excluding the stamp."""
    assert source.shape == face.shape == (160, 1600, 3), label
    # The plates start 16 px inside each cell. Leave two guard pixels
    # for antialiasing. The first eight rows can carry a different draw ID.
    def borders(frame):
        cells = frame.reshape(160, 5, 320, 3)
        return frame[8:14], frame[-14:], cells[14:-14, :, :14], cells[14:-14, :, -14:]

    edges = ("top", "bottom", "left", "right")
    for edge, expected, actual in zip(edges, borders(source), borders(face), strict=True):
        if tolerance:
            assert np.abs(expected.astype(np.int16) - actual).max() <= tolerance, (label, edge)
        else:
            assert np.array_equal(expected, actual), (label, edge)


def plate_regions():
    """Pixel centers on the five 144 × 64 pt, radius 16 pt circular-corner plates at 2×."""
    y, x = np.ogrid[:160, :320]
    distance = np.hypot(np.maximum(abs(x + .5 - 160) - 112, 0),
                        np.maximum(abs(y + .5 - 80) - 32, 0))
    # Keep the original 64 × 40 pt comparison intact. For the new regions
    # exclude the first plate's changing 128 × 8 px frame counter plus 48 px
    # for the outer blur tap and bilinear reads through the 16 px mip.
    clean = np.ones((len(THICKNESSES), 160, 320), bool)
    clean[0, :8 + 48, :128 + 48] = False
    center = np.zeros_like(clean)
    center[:, 40:120, 96:224] = True
    return dict(center=center, rim=clean & (distance <= 32) & (distance > 28),
                interior=clean & (distance <= 28))


def region_motion(frames, masks):
    """Check both Web engines and the optional native pair against the same reference."""
    assert frames.shape[1] in (5, 7)
    rgb, steps = [], []
    for i, mask in enumerate(masks):
        pixels = frames[:, :, i][:, :, mask]
        assert np.array_equal(pixels[:, 1:3], pixels[:, 3:5]), (i, "renderer divergence")
        assert np.array_equal(pixels[3:5], pixels[7:5:-1]), (i, "return pixels differ")
        pairs = pixels[:, 1:3]
        if pixels.shape[1] == 7:
            delta = np.abs(pixels[:, 5:].astype(np.int16) - pairs)
            assert delta.max() <= 1, (i, "Metal divergence", delta.max())
            pairs = np.concatenate((pairs, pixels[:, 5:]), axis=1)
        assert (pairs[1:] != pairs[:-1]).any(axis=(-1, -2)).all(), (i, "frozen face")
        error = pairs.astype(np.int16) - pixels[:, :1]
        rgb.append(np.abs(error).mean(axis=(0, 2, 3)))
        steps.append(np.abs(np.diff(error, axis=0)).mean(axis=(0, 2, 3)))
    return [dict(rgb=a.round(4).tolist(), signedStep=b.round(4).tolist())
            for a, b in zip(np.array(rgb).T, np.array(steps).T, strict=True)]


def compare_swiftui(source, folder, metal=None):
    """Grade the historic center, outer 2 pt rim and inner face on matched 2× backdrops."""
    from studio_capture import rgb

    conditions = json.loads((source / "conditions.json").read_text())
    run, gl_run = json.loads((folder / "capture.json").read_text())["runs"]
    trace = {draw["n"]: draw for draw in run["draws"]}
    results = {"protected": {}, "default": {}}
    if metal:
        count = sum(setting == "live" for _, setting in SCENES) * PER_SCENE * 2
        native = iter(np.memmap(metal, mode="r", dtype=np.uint8).reshape(count, 2, 160, 1600, 4))
        results.update(metalProtected={}, metalDefault={})

    regions = plate_regions()
    # Reuse one scene buffer. Order is SwiftUI, then the protected and
    # default mirrors from WebGPU followed by the same pair from WebGL.
    frames = np.empty((PER_SCENE, 7 if metal else 5, len(THICKNESSES), 160, 320, 3), np.uint8)

    def plates(image):
        assert image.shape == (160, 1600, 3)
        return image.reshape(160, 5, 320, 3).swapaxes(0, 1)

    for start in range(0, TOTAL, PER_SCENE):
        first = trace[run["ids"][start]]
        if first["solid"] or first["high"]:
            continue
        theme = "dark" if first["dark"] else "light"
        for i in range(start, start + PER_SCENE):
            name = f"swiftui-{i}.png"
            state = conditions.pop(name)
            assert state["scale"] == 2 and state["keyWindow"] and state["os"]
            assert not state["reduceTransparency"] and not state["increaseContrast"]
            assert state["effectiveContrast"] == "standard"
            assert state["appearance"] == ("NSAppearanceNameDarkAqua" if first["dark"] else "NSAppearanceNameAqua")
            art = rgb(source / f"source-{i}.png")
            swift = rgb(source / name)
            web = rgb(source / f"webgpu-{i}.png")[::-1][:160]
            gl = rgb(source / f"webgl2-{i}.png")[::-1][:160]
            assert frame_id(art, swift) == frame_id(art, web) == run["ids"][i], name
            # Only ScreenCaptureKit may round colors during conversion.
            check_backdrop(art, swift, name, tolerance=2)
            defaults = []
            for renderer, protected in ((run, web), (gl_run, gl)):
                check_backdrop(art, protected, (name, renderer["stem"], "protected"))
                shot = rgb(source / f"{renderer['stem']}-default-{i}.png")
                face = shot[::-1][:160]
                check_policy_pair(renderer, i, frame_id(shot, face))
                check_backdrop(art, face, (name, renderer["stem"], "default"))
                defaults.append(face)
            row = frames[i - start]
            row[:5] = [plates(image) for image in (swift, web, defaults[0], gl, defaults[1])]
            center = regions["center"]
            assert not np.array_equal(row[1][center], row[2][center]), (name, "unchanged text policy")
            if metal:
                pair = next(native)
                assert (pair[..., 3] == 255).all(), (name, "transparent Metal frame")
                for dest, face in zip(row[5:], pair[..., :3], strict=True):
                    assert frame_id(art, face) == run["ids"][i], name
                    check_backdrop(art, face, (name, "Metal"))
                    dest[:] = plates(face)
                assert not np.array_equal(row[5][center], row[6][center]), (name, "unchanged Metal text policy")
        scores = {key: region_motion(frames, mask) for key, mask in regions.items()}
        for k, policy in enumerate(results):
            results[policy][theme + "-" + first["scene"]] = dict(
                scores["center"][k], rim=scores["rim"][k], interior=scores["interior"][k])
    assert not conditions
    return results


def grade(folder, *, apple=False, metal=False, linux=False, windows=False,
          factorial=False, quarter=False, reversal=False):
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
    assert reversal == ("reversal" in record)
    if reversal:
        assert not backend and not factorial and "trial" not in record
        quarter = record["reversal"]["quarter"]
        assert type(quarter) is bool
    assert not quarter or factorial or reversal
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
            if (factorial or reversal) and scene == "camera":
                scene = "brick"
            if quarter:
                if scene == "coffee":
                    scene = "astronaut"
                # The second photographic path is one quarter down each source.
                expected_y = {"astronaut": 88, "split": 0, "brick": 88, "rocket": 66, "chelsea": 35}
                assert frame["y"] == expected_y[scene], (scene, frame["y"])
            elif reversal:
                expected_y = {"coffee": 160, "split": 0, "brick": 216, "rocket": 173, "chelsea": 110}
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
            if reversal:
                step = (0, 1, 2, 3, 4, 5, 4, 3)[i % PER_SCENE]
                t = 2 * step if scene == "split" else 75 + 3 * step
            elif factorial:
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
    if reversal:
        scores["reversal"] = reversal_metrics(samples)
    return (scores, changes) if factorial else scores


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run the grader with Python assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--reversal", action="store_true", help="check fixed WebGPU and WebGL return positions")
    parser.add_argument("--swiftui", action="store_true", help="compare matched SwiftUI reversal stills while packing")
    parser.add_argument("--metal-plates", type=Path, help="also compare plates.rgba from capture-material-metal.py --reversal")
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--apple-gpu", action="store_true")
    backend.add_argument("--metal", action="store_true")
    backend.add_argument("--linux", action="store_true")
    backend.add_argument("--windows", action="store_true")
    args = parser.parse_args()
    native = dict(metal=args.metal, linux=args.linux, windows=args.windows)
    if args.swiftui and not (args.pack and args.reversal and args.apple_gpu):
        parser.error("--swiftui requires --pack, --reversal and --apple-gpu")
    if args.metal_plates and not args.swiftui:
        parser.error("--metal-plates requires --swiftui")
    if args.reversal and args.folder is None:
        parser.error("Choose a separate --folder for the reversal")
    if args.folder is None:
        subfolder, _ = native_target(**native)
        args.folder = ROOT / (subfolder or ("apple" if args.apple_gpu else ""))
    if args.pack:
        pack(args.pack, args.folder, **native)
    report = grade(args.folder, apple=args.apple_gpu, reversal=args.reversal, **native)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(report, indent=2) + "\n")
    assert report == json.loads(path.read_text())
    print(report)
    if args.swiftui:
        print(json.dumps(compare_swiftui(args.pack, args.folder, args.metal_plates)))
