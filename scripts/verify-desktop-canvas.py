#!/usr/bin/env python3
"""Compare GPUI shape placement, draw order and input to SwiftUI Canvas and Path."""

import argparse
import json
import runpy
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/canvas/mac"
BASE = runpy.run_path(str(ROOT / "scripts/verify-paths.py"))
THEMES = ("light", "dark")
STATES = BASE["STATES"]


def read(path):
    return json.loads(path.read_text())


@lru_cache(maxsize=8)
def native(root, theme, name):
    return BASE["read"](root / "swiftui" / f"{theme}-{name}.png", 2)


def iou(a, b):
    union = np.count_nonzero(a | b)
    return float(np.count_nonzero(a & b) / union) if union else 1.0


def compare(image, index, hit, theme, scale, root=ARCHIVE):
    """Check a single 560 × 360 pt RGB frame against the same native arrangement."""
    assert scale in (1, 2) and image.shape == (360 * scale, 560 * scale, 3)
    assert theme in THEMES and index in range(3) and hit in range(-1, 5)
    trial = image.astype(np.int16, copy=False)
    if scale == 1:
        trial = trial.repeat(2, axis=0).repeat(2, axis=1)
    ref = native(root, theme, f"marks-{index}-{hit}")
    for frame in (trial, ref):
        assert abs(frame[80:652, 20] - (41 if theme == "dark" else 240)).max() <= 3

    def panels(frame):
        return BASE["panel_masks"](frame, theme, STATES[index])

    def marks(frame):
        labels = BASE["labels"](frame[384:656, 48:688], theme)
        y, x = np.nonzero(labels)
        assert x.min() >= 32 and x.max() < 620 and y.min() >= 16 and y.max() < 252, (
            "stamp clip"
        )
        assert bool((labels == 3).any()) == (hit >= 0), "selected mark"
        return labels

    def dashes(frame):
        return BASE["labels"](frame[384:656, 752:1072], theme) == 3

    before, after = panels(ref), panels(trial)
    corners = min(iou(before[k], after[k]) for k in before)
    assert corners >= (0.987 if scale == 1 else 0.994), ("corner inheritance", corners)
    a, b = marks(ref), marks(trial)
    symbols = min(iou(a == c, b == c) for c in (1, 2, 3))
    assert symbols >= (0.967 if scale == 1 else 0.988), ("symbol paint", symbols)
    target = dashes(ref)
    curve = iou(target, dashes(trial))
    limit = BASE["grid_limit"](target) if scale == 1 else 1.0
    assert curve >= limit - 0.065, ("dash coverage", curve, limit)
    return {
        name: round(value, 6)
        for name, value in {
            "corners": corners,
            "symbols": symbols,
            "dashes": curve,
            "dashGridLimit": limit,
        }.items()
    }


def plan():
    return [
        "start",
        "miss:27:195",
        "hit:53:227",
        "top:105:241",
        "rotated:155:272",
        "flipped:244:235",
        "sheared:264:295",
        "clipped:38:219",
        "focus:ax:focus Next",
        "next:space",
        "offset:71:227",
        "reverse:ax:Next",
        "mirrored:315:227",
        "restored:c",
        "held:hold:270:19",
        "cancel:release:327:67",
        "press:hold:270:19",
        "accept:release:270:19",
        "again:c",
        "home:c",
    ]


def contours():
    steps = []
    for state in STATES:
        steps.append(state if state == "standard" else state + ":c")
        steps.extend(
            f"{state}-{x}:{x}:260" for x in (32, 56, 104, 152, 208, 232, 280, 328)
        )
    return steps


def record(binary, folder, theme, paths):
    folder.mkdir()
    steps = contours() if paths else plan()
    data = subprocess.check_output(
        [binary, theme, "\n".join(steps), "paths" if paths else "stamps"],
        cwd=folder,
        text=True,
        timeout=120,
    )
    lines = data.splitlines()
    frames = json.loads(lines[-1])
    if paths:
        hits = [
            line.removeprefix("path hit ")
            for line in lines
            if line.startswith("path hit ")
        ]
        (folder / "hits.txt").write_text("\n".join(hits) + "\n")
    unique = {}
    for frame in frames:
        image = folder / (frame["step"] + ".png")
        stored = unique.setdefault(image.read_bytes(), image)
        if image != stored:
            image.unlink()
        frame["image"] = stored.name
    lines = [json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in frames]
    (folder / "states.json").write_text("[\n" + ",\n".join(lines) + "\n]\n")


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    (out / "swiftui").mkdir()
    native_dir = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "Reference"
        subprocess.run(
            [
                "swiftc",
                "-parse-as-library",
                "-D",
                "CANVAS_OFFSCREEN",
                native_dir / "PathReference.swift",
                native_dir / "CanvasReference.swift",
                "-o",
                binary,
            ],
            check=True,
        )
        subprocess.run([binary, out / "swiftui"], check=True, timeout=60)
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        folder = "crates/glassloom/examples/"
        _, files = inspector["sources"](
            {
                folder + "canvas_replay.rs": native_dir / "CanvasReplay.rs",
                folder + "control_replay.rs": native_dir / "ControlReplay.rs",
                **{
                    folder + "paths/" + name: ROOT / folder / "paths" / name
                    for name in ("stamps.rs", "scene.rs")
                },
            }
        )
        for file in ("EdgeAppearance.m", "ControlPeers.m"):
            files["crates/glassloom/src/button_access.m"] += (
                b"\n" + (native_dir / file).read_bytes()
            )
        inspector["prepare"](files, sys.stderr)
        cmd = [
            "cargo",
            "build",
            "--locked",
            "--quiet",
            "-p",
            "glassloom",
            "--example",
            "canvas_replay",
            "--message-format=json-render-diagnostics",
        ]
        messages = subprocess.check_output(
            cmd, text=True, cwd=cache / "workspace"
        ).splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "canvas_replay"
        ]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"])
            + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in THEMES:
            record(binary, out / theme, theme, False)
            record(binary, out / theme / "contours", theme, True)


def frames(folder, theme, steps):
    rows = read(folder / "states.json")
    assert [row["step"] for row in rows] == [s.split(":")[0] for s in steps]
    for row in rows:
        assert (
            row["device"] and row["scale"] == 2 and row["appearance"] == theme.title()
        )
        assert not row["contrast"] and not row["reduced"]
        yield row, BASE["read"](folder / row["image"], 2)


def check_contours(root, theme, swift):
    folder = root / theme / "contours"
    target, trial = {}, {}
    hits = []
    for row, image in frames(folder, theme, contours()):
        name = row["step"].split("-")[0]
        assert row["state"] == name and row["ax"] == []
        sample = "standard" if name == "restored" else name
        if name == row["step"]:
            initial = image
            target[name] = BASE["masks"](native(root, theme, sample), theme, name)
            trial[name] = BASE["masks"](image, theme, name)
            if name == "standard":
                original = image
            if name == "restored":
                assert np.array_equal(image, original)
            for i, inside in enumerate(swift["hits"][sample + "-contour"]):
                label = "winding" if i < 4 else "even"
                hits.append(label + ("-inside" if inside else "-outside"))
        else:
            assert np.array_equal(initial, image), row["step"]
    assert hits == BASE["expected_hits"]()
    return BASE["compare"](
        (target, hits), (trial, (folder / "hits.txt").read_text().splitlines()), 2
    )


def study(root, theme, swift):
    rows = []
    index, hit = 0, -1
    focused = False
    button = {}
    devices = set()
    for (row, image), step in zip(
        frames(root / theme, theme, plan()), plan(), strict=True
    ):
        name, *args = step.split(":")
        devices.add(row["device"])
        if name in {"next", "reverse", "restored", "accept", "again", "home"}:
            index = (index + 1) % 3
            hit = -1
        elif name == "focus":
            focused = True
        elif len(args) == 2:
            i = swift["points"].index(list(map(int, args)))
            hit = swift["hits"][STATES[index]][i]
        assert row["state"] == {"index": index, "hit": hit}, name
        assert row["ax"] == [
            {
                "enabled": True,
                "focused": focused,
                "frame": [246, 5, 57, 28],
                "label": "Next",
                "role": "AXButton",
                "value": None,
            }
        ], name
        region = image[:80, 440:672]
        blue = int((region[:, :, 2] - region[:, :, 0] > 40).sum())
        assert blue > 2000 if focused else blue == 0, (name, blue)
        button[name] = region.copy()
        try:
            rows.append(dict(step=name, **compare(image, index, hit, theme, 2, root)))
        except AssertionError as e:
            raise AssertionError(f"{theme}/{name}: {e}") from e
    assert len(devices) == 1
    assert abs(button["held"] - button["focus"]).mean() > 4, "missing pressed feedback"
    for a, b in (
        ("held", "press"),
        ("cancel", "focus"),
        ("accept", "focus"),
        ("home", "focus"),
    ):
        assert np.array_equal(button[a], button[b]), (a, b)
    return {
        "device": devices.pop(),
        "frames": len(rows) + len(contours()),
        "marks": rows,
        "contours": check_contours(root, theme, swift),
    }


def grade(root):
    swift = read(root / "swiftui/input.json")
    host = (root / "host.txt").read_text()
    assert swift["scale"] == 2 and all(
        v in host for v in [swift["os"].split()[1], swift["os"].split()[-1].rstrip(")")]
    )
    assert not any(
        swift[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency")
    )
    return {theme: study(root, theme, swift) for theme in THEMES}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--capture", type=Path)
    group.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to check the archives")
    if args.capture:
        capture(args.capture)
    print(json.dumps(grade(args.capture or args.captures or ARCHIVE), indent=2))
