#!/usr/bin/env python3
"""Drive the shared Shapes study with native pointer and keyboard events."""

import argparse
import json
import runpy
from pathlib import Path

from PIL import Image

driver = runpy.run_path(str(Path(__file__).with_name("verify-document-scenes.py")))
read = driver["read"]
PAGES = [f"{style}{i}" for style in ("masks", "opaque") for i in range(4)] + [
    "stripes0",
    "stripes8",
]
PROBES = [
    ("ellipseOutside", "19 51"),
    ("ellipseInside", "23 80"),
    ("ellipseSpace", "space"),
    ("unevenOutside", "179 51"),
    ("unevenTop", "301 51"),
    ("unevenBottom", "179 109"),
    ("unevenOpposite", "301 109"),
    ("unevenSpace", "space"),
    ("concentricOutside", "330 10"),
    ("concentricInside", "400 80"),
    ("concentricSpace", "space"),
    ("press", "hold 23 80"),
    ("leave", "move 197 124"),
    ("cancel", "release"),
    ("tab", "tab"),
    ("activate", "space"),
]
STEPS = [(name, "c" if i else "") for i, name in enumerate(PAGES)] + [
    ("restore", "c"),
    *PROBES,
]


def plan():
    return [
        {
            "mode": "shapes",
            "shapes": True,
            "width": 480,
            "height": 704,
            "steps": [f"{name} {action}".strip() for name, action in STEPS],
            "front": {name: "Shapes" for name, _ in STEPS},
            "titles": ["Shapes"],
        }
    ]


def archive(host, source, out):
    mac = host in ("mac", "mac-dark")
    appearance = "dark" if host == "mac-dark" else "light"
    folder = source / (appearance if mac else "shapes")
    meta = (
        {
            "os": (source / "host.txt").read_text().strip(),
            "input": "GPUI pointer, keyboard, AppKit AX",
            "scale": 2,
            "appearance": appearance,
        }
        if mac
        else read(source / "host.json")
    )
    if host == "windows":
        assert meta["dpi"] == 96
        meta["scale"] = 1
    out.mkdir(parents=True, exist_ok=True)
    for name, obj in [("host", meta), ("states", read(folder / "states.json"))]:
        (out / f"{name}.json").write_text(
            json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
        )
    for page in PAGES + ["restore"]:
        frame = driver["rgb"](folder / (page + ".png"))
        if mac:
            assert frame.shape == (1474, 960, 3), frame.shape
            # The title ends at 32 pt. The 33rd extra point is below
            # the content. The uncovered stripe row checks this split.
            frame = frame[64 : 64 + 1408]
        scale = meta["scale"]
        if frame.shape != (704 * scale, 480 * scale, 3):
            raise ValueError(
                f"{host} {page} needs the full 480 × 704 pt client at {scale}×, got {frame.shape}"
            )
        Image.fromarray(frame).save(out / (page + ".png"))


ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification"
ACTIONS = ARCHIVE / "shape-actions"
MASKS = ARCHIVE / "desktop-shape-masks"
HOSTS = ("mac", "mac-dark", "windows", "linux")
NAMES = ("Ellipse", "Uneven", "Concentric")


def verify_states(host, rows):
    mac = host.startswith("mac")
    role = {"windows": "Button", "linux": "button"}.get(host, "AXButton")
    assert [row["step"] for row in rows] == [name for name, _ in STEPS], host
    window = rows[0]["status"]["window"]
    assert int(window) > 0
    counts = [0, 0, 0]
    focused = 0
    targets = {
        "ellipseInside": 0,
        "unevenTop": 1,
        "unevenBottom": 1,
        "concentricInside": 2,
    }
    for row in rows:
        step = row["step"]
        context = (host, step)
        assert row["status"] == {"title": "Shapes", "window": window, "windows": 1}, (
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
        if step in targets:
            focused = targets[step]
            counts[focused] += 1
        elif step == "tab" and not mac:
            # The recorded Mac respects its system keyboard navigation setting.
            focused = (focused + 1) % len(NAMES)
        elif step.endswith("Space") or step == "activate":
            counts[focused] += 1
        peers = row["peers"]
        assert len(peers) == len(NAMES), context
        right = 0
        for i, peer in enumerate(peers):
            label = peer["label" if mac else "name"]
            assert label == f"{NAMES[i]} {counts[i]}", (context, label)
            assert peer["role"] == role and peer["enabled"] is True, context
            assert peer["focused"] is (i == focused), context
            x, y, width, height = peer["frame" if mac else "bounds"]
            assert x >= right and width > 0 and x + width <= 480, context
            assert y >= 640 and height > 0 and y + height <= 704, context
            right = x + width


def verify_restore(first, restored, scale):
    size = (480 * scale, 704 * scale)
    with Image.open(first) as a, Image.open(restored) as b:
        assert a.size == size == b.size
        assert a.mode == "RGB" == b.mode
        # The three counters occupy the final 64 points.
        board = (0, 0, size[0], 640 * scale)
        assert a.crop(board).tobytes() == b.crop(board).tobytes(), restored


def check_recorded():
    for host in HOSTS:
        actions, images = ACTIONS / host, MASKS / host
        verify_states(host, read(actions / "states.json"))
        verify_restore(
            images / "masks0.png",
            actions / "restore.png",
            read(images / "host.json")["scale"],
        )
    print(f"{len(STEPS) * len(HOSTS)} Shapes states, {len(HOSTS)} exact board restores")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", type=Path)
    group.add_argument("--mac", type=Path)
    group.add_argument("--archive", nargs=3, metavar=("HOST", "SOURCE", "OUTPUT"))
    group.add_argument("--check-recorded", action="store_true")
    args = p.parse_args()
    if not __debug__:
        p.error("Run without -O so evidence checks are active")
    if args.check_recorded:
        check_recorded()
    elif args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        driver["capture"](args.mac, shapes=STEPS)
    else:
        host, source, output = args.archive
        assert host in ("mac", "mac-dark", "windows", "linux")
        archive(host, Path(source), Path(output))
