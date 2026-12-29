#!/usr/bin/env python3
"""Replay Daybreak against the native image and pull references."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

BASE = runpy.run_path(str(Path(__file__).with_name("verify-daybreak.py")))
ROOT = BASE["ROOT"]
ARCHIVE = ROOT / "evidence/verification/daybreak"
NATIVE = ARCHIVE / "mac/swiftui"
TONES = ROOT / "evidence/verification/async-image/swiftui"
BUTTONS = [
    "Dawn",
    "Noon",
    "Dusk",
    "Back",
    "Play",
    "Pause",
    "Step",
    "Reduce",
    "Coast",
    "Peaks",
    "Slow",
    "Cancel",
    "Missing",
    "Refresh",
    "Clear",
    "Frost",
]
PHASES = {
    "Empty": "445770",
    "Failed": "9f4431",
    "Loading": "695394",
    "Cancelled": "445770",
    "Ready": "205e5b",
}


def plan():
    return [
        {
            "mode": "daybreak",
            "daybreak": True,
            "width": 704,
            "height": 484,
            "steps": [
                "dawn",
                "rising 572 334",
                "noon 572 334",
                "falling 572 334",
                "dusk 572 334",
                "center 132 334",
                "reverse 308 334",
                "midway 572 334",
                "returned 572 334",
                "reduce 660 334",
                "jump 396 334",
                "manual 132 334",
                "coast 44 394",
                "loading 220 394",
                "blocked 484 394",
                "cancelled 308 394",
                "broken 396 394",
                "retry invoke Refresh",
                "pending 220 394",
                "replaced 132 394",
                "late wait 4400",
                "press hold 440 88",
                "partial move 440 120",
                "armed move 440 176",
                "retreat move 440 110",
                "aborted release",
                "again hold 440 88",
                "ready move 440 176",
                "pulled release",
                "clear 572 394",
                "frost 660 394",
            ],
        },
        {
            "mode": "elastic",
            "daybreak": True,
            "width": 704,
            "height": 484,
            "steps": [
                "empty",
                "failed 396 394",
                "first 44 394",
                "second 132 394",
                "pending 220 394",
                "nil 308 394",
                "failAgain 396 394",
                "clear x",
                "restored invoke Coast",
                "side hold 440 88",
                "drift move 494 96",
                "ignored move 440 205",
                "released release",
                "start hold 440 88",
                "pickup move 440 98",
                "direct move 440 136",
                "below move 440 184",
                "trigger move 440 185",
                "extra move 440 233",
                "reverse move 440 126",
                "repeat move 440 185",
                "lift release",
                "rest wait 750",
                "reduce 660 334",
                "startReduced hold 440 88",
                "reduced move 440 200",
                "settled release",
                "loading 220 394",
                "cleared x",
                "late wait 4400",
            ],
        },
    ]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def expected(case):
    elastic = case["mode"] == "elastic"
    if elastic:
        changes = {
            "failed": ("Failed", None, 1),
            "first": ("Ready", "Coast", 2),
            "second": ("Ready", "Peaks", 3),
            "pending": ("Loading", "Peaks", 4),
            "nil": ("Cancelled", "Peaks", 4),
            "failAgain": ("Failed", "Peaks", 5),
            "clear": ("Empty", None, 5),
            "restored": ("Ready", "Coast", 6),
            "trigger": ("Ready", "Peaks", 7),
            "reduced": ("Ready", "Coast", 8),
            "loading": ("Loading", "Coast", 9),
            "cleared": ("Empty", None, 9),
        }
    else:
        changes = {
            "coast": ("Ready", "Coast", 1),
            "loading": ("Loading", "Coast", 2),
            "cancelled": ("Cancelled", "Coast", 2),
            "broken": ("Failed", "Coast", 3),
            "retry": ("Ready", "Peaks", 4),
            "pending": ("Loading", "Peaks", 5),
            "replaced": ("Ready", "Peaks", 6),
            "pulled": ("Ready", "Coast", 7),
        }
    phase, asset, requests = "Empty", None, 0
    reduced = False
    for line in case["steps"]:
        name = line.split()[0]
        if name in changes:
            phase, asset, requests = changes[name]
        reduced |= name == "reduce"
        elapsed = (
            0
            if elastic
            else {
                "dawn": 0,
                "rising": 300,
                "falling": 900,
                "dusk": 1200,
                "reverse": 0,
                "midway": 300,
                "jump": 1200,
            }.get(name, 600)
        )
        when = elapsed
        if not elastic:
            when = {"reverse": 600, "returned": 0, "reduce": 0}.get(name, elapsed)
        label = (
            "First light" if when < 450 else "High noon" if when < 900 else "Afterglow"
        )
        yield (
            name,
            {
                "phase": phase,
                "asset": asset,
                "error": phase == "Failed",
                "requests": requests,
                "reduce": reduced,
                "elapsed": elapsed,
                "label": label,
            },
        )


def buttons(row, host, expected_focus="Dawn"):
    mac = host == "mac"
    role = {"mac": "AXButton", "windows": "Button", "linux": "button"}[host]
    peers = [p for p in row["ax" if mac else "peers"] if p["role"] == role]
    names = [p["label" if mac else "name"] for p in peers]
    assert sorted(names) == sorted(BUTTONS), names
    busy = row["status"]["phase"] == "Loading"
    disabled = {"Slow", "Missing", "Refresh"} if busy else {"Cancel"}
    focus = []
    for name, peer in zip(names, peers, strict=True):
        i = BUTTONS.index(name)
        x, y, w, h = peer["frame" if mac else "bounds"]
        assert 44 <= w <= 88 and h == 28, (name, w, h)
        assert (
            abs(x + w / 2 - (44 + 88 * (i % 8))) <= 1
            and abs(y + h / 2 - (334 + 60 * (i // 8))) <= 1
        ), (name, x, y)
        assert peer["enabled"] == (name not in disabled), (name, "availability")
        if peer["focused"]:
            focus.append(name)
    assert focus == [expected_focus], ("focus", focus)


def labels(row, host, elastic):
    text, progress = (
        ("Text", "ProgressBar") if host == "windows" else ("label", "progress bar")
    )
    state = row["status"]
    message = {
        "Empty": "Choose Coast or Peaks",
        "Failed": "Could not decode image",
        "Loading": "Loading",
        "Ready": "Pull down to refresh",
        "Cancelled": "Refresh cancelled",
    }[state["phase"]]
    strength = 50 if elastic else {"clear": 0, "frost": 100}.get(row["step"], 50)
    status = f"{state['asset'] or 'Sky'}   ·   {message}"
    time = f"{state['elapsed']} ms   ·   Glass {strength}%"
    peers = {p["name"]: p["bounds"] for p in row["peers"] if p["role"] == text}
    assert set(peers) == {state["label"], status, time}, peers
    x, y, w, h = peers[state["label"]]
    assert abs(x + w / 2 - 91) <= 1 and abs(y + h / 2 - 40) <= 1
    sx, sy, sw, sh = peers[status]
    tx, ty, tw, th = peers[time]
    assert sx == 22 and sx + sw < tx and tx + tw == 682
    assert abs(sy + sh / 2 - 454) <= 1 and abs(ty + th / 2 - 454) <= 1
    loading = [p for p in row["peers"] if p["role"] == progress]
    if state["phase"] == "Loading":
        assert len(loading) == 1 and loading[0]["name"] == "Loading image"
        x, y, w, h = loading[0]["bounds"]
        assert w == h == 32 and y == 438 and sx + sw < x and x + w < tx
    else:
        assert not loading


def crop(frame, scale, box):
    left, top, right, bottom = [round(i * scale) for i in box]
    return frame[top:bottom, left:right]


def compare_tones(frame, name, asset, theme, scale):
    # Measure the bounds from the pure black half of the rendered image.
    patch = crop(frame, scale, (270, 108, 434, 304))
    dark = np.all(patch <= 3, axis=2)
    if not asset:
        assert not dark.any(), "stale image"
        return None
    y, x = np.where(dark)
    assert y.size == 80 * 80 * scale**2, ("black area", y.size)
    assert (y.max() - y.min() + 1, x.max() - x.min() + 1) == (80 * scale, 80 * scale), (
        "extent"
    )
    assert x.min() == (2 if asset == "Coast" else 82) * scale, "wrong image"
    offset = float(y.min() / scale - 4)
    top = 112 + offset
    image = crop(frame, scale, (272, top, 432, top + 80))
    target = "first" if asset == "Coast" else "nil" if name == "nil" else "second"
    with Image.open(TONES / f"{theme}-{target}.png") as native:
        reference = np.asarray(native.convert("RGB"))
    trial = image if scale == 2 else image.repeat(2, 0).repeat(2, 1)
    assert np.array_equal(trial, reference), "tone pixels"
    if name == "lift":
        assert 0 <= offset < 75, offset
        return offset
    # Pointer translation after 10 pt pickup. Beyond 60 pt the 304 pt
    # viewport resists extra travel, briefly easing after activation
    # for the stroke that continues 48 pt past the first crossing.
    travel = {
        "direct": 38,
        "below": 86,
        "trigger": 87,
        "extra": 135,
        "reverse": 28,
        "repeat": 87,
        "reduced": 102,
    }.get(name, 0)
    if name == "extra":
        travel += 3 * 48 * (1 - 48 / 66) ** 2
    extra = max(0, travel - 60) * 0.55
    expected = min(60, travel) + extra / (1 + extra / 304)
    assert abs(offset - expected) <= 0.5 / scale + 0.001, ("travel", offset, expected)
    return offset


def progress(frame, elastic, name, scale):
    if elastic:
        dy = {
            "pickup": 10,
            "direct": 48,
            "below": 96,
            "trigger": 97,
            "extra": 145,
            "reverse": 38,
            "repeat": 97,
            "reduced": 112,
        }.get(name, 0)
        threshold = 96.5
    else:
        dy = {"partial": 32, "armed": 88, "retreat": 22, "ready": 88}.get(name, 0)
        threshold = 64
    expected = 704 * min(1, dy / threshold)
    # The last row of the 8 pt bar is unobscured even under Windows rounded corners.
    line = frame[7 * scale].astype(np.int16)
    green = abs(line - [81, 242, 194]).max(1) <= 3
    white = abs(line - 255).max(1) <= 3
    on, off = (green, white) if dy >= threshold else (white, green)
    actual = float(on.sum()) / scale
    assert not off.any() and abs(actual - expected) <= 1, ("progress", actual, expected)
    assert on[: int(on.sum())].all(), "noncontiguous progress"
    return actual


def verify(folder, host, theme="light", native_dir=NATIVE):
    scale = 2 if host == "mac" else 1
    reports = {}
    for case in plan():
        mode = case["mode"]
        elastic = mode == "elastic"
        root = folder / mode
        rows = read(root / "states.json")
        stats = {"states": len(rows), "buttons": len(rows) * 16, "progress": {}}
        stats["travel" if elastic else "mesh"] = {}
        images = {}
        expected_focus = "Dawn"
        for (name, state), row in zip(expected(case), rows, strict=True):
            try:
                assert row["step"] == name, "input order"
                assert row["status"] == state, (row["status"], state)
                if host == "mac":
                    assert (
                        row["device"]
                        and row["scale"] == 2
                        and row["appearance"].lower() == theme
                    )
                    assert not row["contrast"] and not row["reduced"]
                if host == "windows":
                    expected_focus = {"retry": "Refresh", "restored": "Coast"}.get(
                        name, expected_focus
                    )
                buttons(row, host, expected_focus)
                if host != "mac":
                    labels(row, host, elastic)
                frame = BASE["pixels"](root / row.get("image", name + ".png"), scale)
                status = bytes.fromhex(PHASES[state["phase"]])
                assert (
                    abs(frame[440 * scale, 8 * scale].astype(int) - list(status)).max()
                    <= 3
                ), "status"
                width = progress(frame, elastic, name, scale)
                if width:
                    stats["progress"][name] = width
                if elastic:
                    offset = compare_tones(frame, name, state["asset"], theme, scale)
                    if offset is not None:
                        stats["travel"][name] = offset
                else:
                    if name in BASE["SUN"]:
                        stats["mesh"][name] = BASE["compare_sky"](
                            frame,
                            name,
                            theme,
                            scale,
                            native_dir,
                            rounded_window=host == "windows",
                        )
                    images[name] = frame
            except AssertionError as exc:
                raise AssertionError(f"{mode}/{name}: {exc}") from exc
        if not elastic:
            for start, end in [
                ("noon", "reverse"),
                ("rising", "midway"),
                ("dawn", "returned"),
                ("dusk", "jump"),
                ("noon", "manual"),
            ]:
                assert np.array_equal(
                    images[start][: 304 * scale], images[end][: 304 * scale]
                ), end
            assert np.array_equal(
                images["coast"][202 * scale : 304 * scale],
                images["blocked"][202 * scale : 304 * scale],
            )
            # Reuse the landscape, progression and release thresholds from
            # the original scene, omitting the legacy real-time clock inputs.
            centers = {k: BASE["center"](v, scale, k) for k, v in images.items()}
            stats["changes"] = BASE["check_frames"](
                images, centers, scale, True, realtime=False
            )
            glass = BASE["glass_response"](images["clear"], images["frost"], scale)
            stats["unchangedBackdropPixelsDiffering"] = glass["backdropChangedPixels"]
        reports[mode] = stats
    return reports


def references():
    native = read(TONES / "states.json")
    assert not any(
        native[k] for k in ("contrast", "reduceMotion", "reduceTransparency")
    )
    labels = {
        "empty": "Waiting for content",
        "failed": "Image unavailable",
        "first": "Two tones",
        "second": "Two tones",
        "nil": "Two tones",
        "failAgain": "Image unavailable",
        "clear": "Waiting for content",
    }
    for dark in (False, True):
        rows = [s for s in native["states"] if s["dark"] == dark]
        assert [s["name"] for s in rows] == list(labels)
        for row in rows:
            subject = row["items"][1]
            assert row["scale"] == 2 and subject["label"] == labels[row["name"]]
            if subject["label"] == "Two tones":
                assert subject["role"] == "AXImage" and subject["frame"] == [
                    24,
                    16,
                    160,
                    80,
                ]
            else:
                assert subject["role"] == "AXStaticText"

    # The recorded pans report recognized travel (after pickup). The
    # desktop gestures bracket the same threshold with 86 and 87 pt.
    results = {}
    for device in ("iPhone-17", "iPad-A16"):
        samples = read(
            ARCHIVE.parent / "refresh-handoff/return/swiftui" / (device + ".json")
        )
        pulls = [s for s in samples if s["points"] and s["points"][-1][0] > 0]
        assert len(pulls) == 17
        for pull in pulls:
            extent = max(q[0] for q in pull["points"])
            assert pull["ended"] and not pull["reduceMotion"]
            assert (extent >= 86.5) == (pull["activation"] >= 0) == bool(pull["count"])
            assert pull["count"] in (0, 1)
            assert pull["frames"][-1][0] > 600 and abs(pull["frames"][-1][1]) < 1
        results[device] = {
            "pulls": len(pulls),
            "requests": sum(p["count"] for p in pulls),
        }
    return {"os": native["os"], "imageStates": len(native["states"]), "pulls": results}


def compact(source, target, modes=("daybreak", "elastic")):
    if (source / "host.json").exists():
        target.mkdir(parents=True)
        data = json.loads((source / "host.json").read_text(encoding="utf-8-sig"))
        (target / "host.json").write_text(json.dumps(data, indent=2) + "\n")
    for mode in modes:
        frames = json.loads(
            (source / mode / "states.json").read_text(encoding="utf-8-sig")
        )
        shared = {}
        out = target / mode
        out.mkdir(parents=True)
        for row in frames:
            file = row["step"] + ".png"
            with Image.open(source / mode / file) as frame:
                assert "icc_profile" not in frame.info
                image = frame.convert("RGB")
            row["image"] = shared.setdefault(image.tobytes(), file)
            if row["image"] == file:
                image.save(out / file, compress_level=6)
        lines = [
            json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in frames
        ]
        (out / "states.json").write_text("[\n" + ",\n".join(lines) + "\n]\n")


def grade(root):
    host = read(root / "host.json")
    if host["os"] == "Windows 11":
        assert host["build"] and host["dpi"] == 96
        platform = "windows"
    else:
        assert (
            host["machine"] == "aarch64"
            and host["backend"] == "x11"
            and host["scale"] == 1
        )
        platform = "linux"
    return {"host": host, "references": references(), **verify(root, platform)}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--plan", type=Path)
    action.add_argument("--captures", type=Path)
    parser.add_argument(
        "--archive",
        type=Path,
        help="Also write lossless deduplicated captures in a new directory",
    )
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    else:
        result = grade(args.captures)
        if args.archive:
            compact(args.captures, args.archive)
            assert result == grade(args.archive)
        print(json.dumps(result, indent=2))
