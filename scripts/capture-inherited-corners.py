#!/usr/bin/env python3
"""Replay the three nested corner cases and verify hit ownership throughout a reversal."""

import argparse
import itertools
import json
import math
import runpy
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DRIVER = runpy.run_path(str(ROOT / "scripts/verify-document-scenes.py"))
READ = DRIVER["read"]
FRAMES = [f"frame{i}" for i in range(12)] + ["restore"]
EVENTS = [
    ("clock", "m"),
    ("outerOutside", "9 169"),
    ("outerInside", "10 240"),
    ("outerSpace", "space"),
    ("insetOutside", "173 173"),
    ("insetInside", "240 240"),
    ("insetSpace", "space"),
    ("rtlOutside", "327 171"),
    ("rtlInside", "400 240"),
    ("rtlSpace", "space"),
    ("press", "hold 80 240"),
    ("leave", "move 80 80"),
    ("cancel", "release"),
    ("tab", "tab"),
    ("activate", "space"),
]
STEPS = [(name, "c" if index else "") for index, name in enumerate(FRAMES)] + EVENTS
HOSTS = ("mac", "mac-dark", "windows", "linux")
ARCHIVE = ROOT / "evidence/verification/inherited-corners"


def plan():
    return [
        {
            "mode": "inherited",
            "shapes": True,
            "width": 480,
            "height": 384,
            "steps": [f"{name} {action}".strip() for name, action in STEPS],
            "front": {name: "Shapes" for name, _ in STEPS},
            "titles": ["Shapes"],
        }
    ]


def archive(host, source, out):
    mac = host.startswith("mac")
    appearance = "dark" if host == "mac-dark" else "light"
    folder = source / (appearance if mac else "inherited")
    meta = (
        {
            "os": (source / "host.txt").read_text().strip(),
            "appearance": appearance,
            "input": "GPUI pointer, keyboard, AppKit AX",
            "scale": 2,
        }
        if mac
        else READ(source / "host.json")
    )
    if host == "windows":
        assert meta["dpi"] == 96
        meta["scale"] = 1
    out.mkdir(parents=True, exist_ok=True)
    for name, data in [("host", meta), ("states", READ(folder / "states.json"))]:
        (out / (name + ".json")).write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        )
    for name in [*FRAMES, "clock"]:
        image = DRIVER["rgb"](folder / (name + ".png"))
        if mac:
            assert image.shape == (834, 960, 3), image.shape
            image = image[64:832]
        assert image.shape == (384 * meta["scale"], 480 * meta["scale"], 3), image.shape
        Image.fromarray(image).save(out / (name + ".png"))
    trace = [
        line
        for line in (folder / "app.log").read_text(encoding="utf-8-sig").splitlines()
        if line.startswith("inherit ")
    ]
    if not trace:
        raise ValueError(f"No rendered motion samples for {host}")
    (out / "motion.txt").write_text("\n".join(trace) + "\n")


def verify_states(host, rows):
    mac = host.startswith("mac")
    assert [r["step"] for r in rows] == [s[0] for s in STEPS], host
    window = rows[0]["status"]["window"]
    assert int(window) > 0
    counts = [0, 0, 0]
    focus = 0
    roles = {"linux": "button", "windows": "Button"}
    hits = {"outerInside": 0, "insetInside": 1, "rtlInside": 2}
    for row in rows:
        step = row["step"]
        context = host, step
        assert row["status"] == {"title": "Shapes", "windows": 1, "window": window}, (
            context
        )
        if mac:
            assert row["scale"] == 2 and row["reduced"] is False, context
            assert row["appearance"] == ("Dark" if host == "mac-dark" else "Light"), (
                context
            )
            [native] = row["native"]
            assert (
                native["key"]
                and not native["minimized"]
                and native["title"] == "Shapes"
            ), context
            assert native["number"] == rows[0]["native"][0]["number"], context
        if step in hits:
            focus = hits[step]
            counts[focus] += 1
        elif step == "tab" and not mac:
            focus = (focus + 1) % 3
        elif step.endswith("Space") or step == "activate":
            counts[focus] += 1
        right = 0
        for i, (name, peer) in enumerate(
            zip(("Outer", "Inset", "RTL"), row["peers"], strict=True)
        ):
            assert peer["label" if mac else "name"] == f"{name} {counts[i]}", context
            assert peer["enabled"] is True and peer["role"] == roles.get(
                host, "AXButton"
            ), context
            assert peer["focused"] is (i == focus), context
            x, y, width, height = peer["frame" if mac else "bounds"]
            assert (
                right <= x
                and width > 0
                and x + width <= 480
                and 320 <= y
                and height > 0
                and y + height <= 384
            ), context
            right = x + width
    return counts


def verify_motion(lines):
    # The timestamps come from the Rust render callback, not the display.
    assert lines and len(lines) % 6 == 0
    times = []
    errors = []
    offsets = []
    for group in range(0, len(lines), 6):
        for index, line in enumerate(lines[group : group + 6]):
            name, stamp, tile, *values = line.split()
            assert name == "inherit" and int(tile) == index and len(values) == 8
            micros = int(stamp)
            if index == 0:
                assert 0 <= micros <= 840000 and (not times or micros > times[-1])
                times.append(micros)
            assert times[-1] == micros
            x, y, width, height, *radii = map(float, values)
            assert all(map(math.isfinite, [x, y, width, height, *radii]))
            # GPUI independently rounds the layout to a backing pixel.
            d = 28 * math.sin(math.pi * micros / 840000) ** 2
            col = index % 3
            dx = x - 160 * col
            dy = y - 160 * (index // 3)
            left, top, right, bottom = [
                (8, 8, 8, 8),
                (12, 12, 12, 12),
                (6 + d / 2, 10, 22, 18),
            ][col]
            assert (
                abs(dx - left) <= 0.501
                and dy == top
                and dx + width == 160 - right
                and dy + height == 160 - bottom
            ), (index, line)
            if col == 2:
                # In RTL, leading physically sits on the right.
                gaps = (
                    max(right, top),
                    max(dx, top),
                    max(dx, bottom),
                    max(right, bottom),
                )
            else:
                gaps = (left,) * 4
            expected = [max(12 if col else 0, 30 + d - gap) for gap in gaps]
            errors.extend(abs(a - b) for a, b in zip(radii, expected, strict=True))
            if index == 0:
                offsets.append(radii[0] - 22)
    assert max(errors) < 0.001, max(errors)
    assert len(times) >= 10 and times[0] < 100000 and times[-1] == 840000, times
    peak = offsets.index(max(offsets))
    assert offsets[peak] > 26 and 1 < peak < len(times) - 2 and offsets[-1] == 0
    assert all(a <= b + 0.001 for a, b in itertools.pairwise(offsets[: peak + 1]))
    assert all(a >= b - 0.001 for a, b in itertools.pairwise(offsets[peak:]))
    gaps = sorted(b - a for a, b in itertools.pairwise(times))
    return {
        "renderSamples": len(times),
        "resolvedCorners": len(errors),
        "maxRadiusErrorPt": round(max(errors), 6),
        "p95RenderIntervalMs": gaps[math.ceil(0.95 * len(gaps)) - 1] / 1000,
        "maxRenderIntervalMs": gaps[-1] / 1000,
    }


def measure(folder, host):
    rows = READ(folder / "states.json")
    counters = verify_states(host, rows)
    scale = READ(folder / "host.json")["scale"]
    with (
        Image.open(folder / "frame0.png") as first,
        Image.open(folder / "clock.png") as last,
    ):
        assert first.size == last.size == (480 * scale, 384 * scale)
        assert first.mode == last.mode == "RGB" and first.tobytes() == last.tobytes(), (
            host
        )
    return {
        "states": len(rows),
        "finalCounters": counters,
        "clockRestored": True,
        **verify_motion((folder / "motion.txt").read_text().splitlines()),
    }


def check(root):
    result = {host: measure(root / host, host) for host in HOSTS}
    if root == ARCHIVE:
        assert result == READ(root / "actions.json")
    print(json.dumps(result, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    choose = p.add_mutually_exclusive_group(required=True)
    choose.add_argument("--mac", type=Path)
    choose.add_argument("--plan", type=Path)
    choose.add_argument("--archive", nargs=3, metavar=("HOST", "SOURCE", "DESTINATION"))
    choose.add_argument("--check-recorded", action="store_true")
    choose.add_argument("--captures", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Run without -O so checks are active")
    if args.mac:
        DRIVER["capture"](args.mac, shapes=STEPS, inherited=True)
    elif args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.archive:
        host, src, dest = args.archive
        if host not in HOSTS:
            p.error("invalid host name")
        archive(host, Path(src), Path(dest))
    else:
        check(args.captures or ARCHIVE)


if __name__ == "__main__":
    main()
