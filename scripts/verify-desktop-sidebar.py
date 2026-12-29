#!/usr/bin/env python3
"""Check the mounted macOS sidebar against SwiftUI disclosure and outline recordings."""

import argparse
import json
import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/sidebar/mac"
THEMES = ("light", "dark")
GUEST = runpy.run_path(str(ROOT / "scripts/verify-sidebar-guests.py"))
SIDE = GUEST["SIDE"]


def plan():
    steps = (ROOT / "reference/interaction/sidebar-deep.steps").read_text().splitlines()
    return GUEST["plan"]() + [
        {"mode": "deep", "height": 192, "steps": [s.replace(":", " ") for s in steps]}
    ]


def inputs(spec):
    commands = []
    position = None
    for step in spec["steps"]:
        args = step.split()
        if args[1:2] == ["invoke"]:
            args[1] = "ax"
        if args[1:2] == ["hold"]:
            position = args[2:]
        if args[1:] == ["release"]:
            assert position, "release requires an earlier press"
            args.extend(position)
            position = None
        commands.append(":".join(args))
    return "\n".join(commands)


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/sidebar_replay.rs"
        scene = "crates/glassloom/examples/sidebar/scene.rs"
        _, files = inspector["sources"](
            {
                example: native / "SidebarReplay.rs",
                "crates/glassloom/examples/control_replay.rs": native
                / "ControlReplay.rs",
                scene: ROOT / scene,
            }
        )
        outline = "crates/glassloom/src/outline_access.m"
        files[outline] = b"\n".join(
            [
                (native / "SidebarEvents.m").read_bytes(),
                files[outline],
                (native / "EdgeAppearance.m").read_bytes(),
                (native / "SidebarPeers.m").read_bytes(),
            ]
        )
        inspector["prepare"](files, sys.stderr)
        command = [
            "cargo",
            "build",
            "--locked",
            "--quiet",
            "-p",
            "glassloom",
            "--example",
            "sidebar_replay",
            "--message-format=json-render-diagnostics",
        ]
        messages = subprocess.check_output(
            command, text=True, cwd=cache / "workspace"
        ).splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "sidebar_replay"
        ]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"])
            + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in ("light", "dark"):
            for spec in plan():
                folder = out / theme / spec["mode"]
                folder.mkdir(parents=True)
                data = subprocess.check_output(
                    [binary, theme, inputs(spec), str(spec["height"])],
                    cwd=folder,
                    timeout=100,
                )
                # The public study also writes individual changes before the final trace.
                frames = json.loads(data.splitlines()[-1])
                images = {}
                for frame in frames:
                    path = folder / (frame["step"] + ".png")
                    previous = images.setdefault(path.read_bytes(), path)
                    if previous != path:
                        path.unlink()
                    frame["image"] = previous.name
                save_frames(folder, frames)


def save_frames(folder, frames):
    # One line per step keeps successive captures easy to diff.
    lines = [json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in frames]
    (folder / "states.json").write_text("[\n" + ",\n".join(lines) + "\n]\n")


# Match both visible rows and offscreen rows requested through accessibilityRows.
LABELS = GUEST["LAYOUT"]["LABELS"]
DEEP = ["", *(f"Level {i}" for i in range(1, 7)), "Leaf", "Notes"]
LEVELS = {4: 1, 5: 1, 7: 1, 8: 2, 9: 1}
NATIVE = ROOT / "evidence/performance/sidebar-keys/appearance/sidebar"


def deep_model(index, step):
    # The root sibling stays visible when the last two branches close.
    selected = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 8, 7, 6, 6, 5, 5][index]
    depth = min(6, (index + 1) // 2)
    if step in ("close6", "ancestor", "close5"):
        depth = 4 if step == "close5" else 5
    branches = {i: i <= depth for i in range(1, 7)}
    rows = [0, *range(1, depth + 2), 8]
    return {"selection": selected, "expanded": list(branches.values())}, rows, branches


def accessibility(
    tree,
    previous,
    names,
    slots,
    levels,
    selected,
    branches,
    badges,
    offset,
    height,
    active,
):
    assert tree["role"] == "AXOutline"
    assert tree["label"] == ("Library" if names == DEEP else "")
    shown, events = [], []
    prior = {row["label"]: row for row in previous}
    rows = tree["rows"]
    assert len({row["id"] for row in rows}) == len(rows)
    assert [row["label"] for row in rows] == [names[i] for i in slots if i]
    for index, row in enumerate(rows):
        label = row["label"]
        item = names.index(label)
        top = slots.index(item) * 32 - offset
        y = max(top, 0)
        extent = min(top + 32, height) - y
        bounds = [10, y, 228, extent] if extent > 0 else [0] * 4
        if extent > 0:
            shown.append(label)
        assert row["index"] == index and row["frame"] == bounds, (
            label,
            row["frame"],
            bounds,
        )
        assert row["enabled"] and row["role"] == "AXRow"
        assert row["level"] == levels.get(item, 0)
        assert row["badge"] == (badges.get(item) or None), (label, "badge")
        assert row["branch"] == (item in branches)
        assert row["expanded"] == branches.get(item, False)
        assert row["selected"] == (item == selected)
        assert row["focused"] == (active and item == selected and extent > 0)
        if label in prior:
            old = prior[label]
            assert row["id"] == old["id"], (label, "replaced retained peer")
            if row["badge"] != old["badge"]:
                events.append(["AXValueChanged", label])
            if row["expanded"] != old["expanded"]:
                events.append(
                    ["AXRowExpanded" if row["expanded"] else "AXRowCollapsed", label]
                )
    assert tree["visible"] == shown
    assert tree["events"] == events, (tree["events"], events)
    assert tree["selected"] == ([names[selected]] if selected in slots else [])
    assert tree["focused"] == (active and selected not in slots)
    return len(rows) - len(shown)


def geometry(image, height):
    """Read selection and marker bounds without relying on the accessibility frame."""
    strip = image[:, 340]
    hit = np.flatnonzero(abs(strip - np.median(strip, axis=0)).max(axis=1) > 14)
    assert len(hit) == 64 and np.all(np.diff(hit) == 1)
    red = (image[:, :, 0] > 205) & (image[:, :, 1] < 78)
    y, x = np.nonzero(red)
    markers = []
    for band in np.split(np.arange(len(x)), np.flatnonzero(np.diff(y) > 1) + 1):
        assert len(band)
        left, top, right, bottom = (
            int(x[band].min()),
            int(y[band].min()),
            int(x[band].max() + 1),
            int(y[band].max() + 1),
        )
        assert right - left == 24 or top == 0 or bottom == 2 * height
        item = round(int(image[(top + bottom) // 2, (left + right) // 2, 2]) / 23)
        markers.append((item, left, top, right, bottom))
    return int(hit[0]) / 2, markers


def check_run(root, theme, spec):
    mode, height = spec["mode"], spec["height"]
    directory = root / theme / mode
    frames = json.loads((directory / "states.json").read_text())
    assert [r["step"] for r in frames] == [s.split()[0] for s in spec["steps"]]
    ref = NATIVE / theme / "swiftui"
    palette = SIDE["colors"](ref, False, 2)
    short = mode == "sidebar-scroll"
    deep = mode == "deep"
    if short:
        ref = SIDE["REFERENCE"] / "scroll-215/light/swiftui"
    elif deep:
        ref = ROOT / "evidence/verification/disclosure/swiftui" / theme
    else:
        native = SIDE["inspect"](ref, 2, theme, native=True, palette=palette)
    config = json.loads((ref / "conditions.json").read_text())
    assert config["scale"] == 2 and config["keyWindow"]
    assert config["appearance"] == (
        "NSAppearanceNameAqua"
        if short or theme == "light"
        else "NSAppearanceNameDarkAqua"
    )
    assert not any(
        config[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion")
    )
    trace = (ref / "state.txt").read_text().splitlines()
    if short or deep:
        assert len(trace) == len(frames)
    clipped_max = 0
    previous = []
    matched, minimum = {}, {}
    images = {f["step"]: directory / f["image"] for f in frames}
    offscreen = markers = row_count = events = values = 0
    names = DEEP if deep else LABELS
    levels = {i: i - 1 for i in range(1, 8)} if deep else LEVELS
    for index, frame in enumerate(frames):
        step = frame["step"]
        path = directory / frame["image"]
        try:
            assert frame["scale"] == 2 and frame["appearance"].lower() == theme
            assert not frame["contrast"] and not frame["reduced"] and frame["device"]
            if deep:
                state, slots, branches = deep_model(index, step)
                badges = {}
            else:
                state = GUEST["expected"](mode, step)
                slots, branches = GUEST["projection"](state)
                badges = GUEST["badges"](state)
            assert frame["state"] == state
            selected = state["selection"]
            image = SIDE["read"](path, 2, height=height)
            if short or deep:
                assert (
                    trace[index] == f"{step} {selected} {int(not deep and branches[3])}"
                )
                source = SIDE["read"](ref / (step + ".png"), 2, height=height)
                top, icons = geometry(source, height)
                actual_top, actual = geometry(image, height)
                assert actual_top == top
                for (item, x, y, right, bottom), (a, ax, ay, ar, ab) in zip(
                    icons, actual, strict=True
                ):
                    assert (item, x + right, y, bottom) == (a, ax + ar, ay, ab)
                    if y == 0 or bottom == 2 * height:
                        # A clipped rounded corner can differ by one edge pixel.
                        clipped_max = max(clipped_max, abs(x - ax) / 2)
                        assert clipped_max <= 0.5
                    else:
                        assert x == ax
                assert (
                    np.max(
                        abs(
                            image[int(top * 2) + 32, 340]
                            - palette["inactive" if step == "initial" else "active"]
                        )
                    )
                    <= 3
                )
                markers += len(icons)
                offset = slots.index(selected) * 32 - top
            else:
                offset = 0
                measurement = SIDE["measure"](
                    image,
                    2,
                    step,
                    selected,
                    theme,
                    palette=palette,
                    projection=(slots, branches),
                    badges=badges,
                )
                GUEST["check_badges"](image, state, minimum, scale=2)
                if step in ("zero", "large"):
                    # A changed count must not move the label or any other row.
                    original = SIDE["read"](images["previous"], 2)
                    ys, xs = np.where(np.any(original != image, axis=2))
                    assert len(xs) and xs.min() >= 390 and xs.max() < 468
                    assert ys.min() >= 76 and ys.max() < 116
                    if step == "large":
                        # Distinguish 999 from the three-digit count on Shared.
                        inserted = SIDE["read"](images["inserted"], 2)
                        assert not np.array_equal(
                            image[76:116, 390:468], inserted[76:116, 390:468]
                        )
                if step in GUEST["SAME_PAINT"]:
                    peer = GUEST["SAME_PAINT"][step]
                    assert np.array_equal(image, SIDE["read"](images[peer], 2)), (
                        step,
                        peer,
                    )
                if step in SIDE["STEPS"]:
                    matched[step] = measurement
            tree = frame["ax"]
            offscreen += accessibility(
                tree,
                previous,
                names,
                slots,
                levels,
                selected,
                branches,
                badges,
                offset,
                height,
                step != "initial",
            )
            previous = tree["rows"]
            row_count += len(previous)
            values += sum(row["badge"] is not None for row in previous)
            events += len(tree["events"])
        except AssertionError as e:
            raise AssertionError(f"{directory}/{step} ({path.name}): {e}") from e
    report = {
        "frames": len(frames),
        "axRows": row_count,
        "offscreen": offscreen,
        "badges": values,
        "notifications": events,
        "nativeHost": config["os"],
    }
    if short or deep:
        report.update(
            matchedMarkers=markers,
            matchedSelections=len(frames),
            maxClippedEdgeErrorPt=clipped_max,
        )
    else:
        assert list(matched) == SIDE["STEPS"]
        report.update(SIDE["compare"](native, {"states": matched}))
        report["identicalSidebarImages"] = len(GUEST["SAME_PAINT"])
        report["minimumBadgeCoreContrast"] = {
            k: round(v, 3) for k, v in minimum.items()
        }
    return report


def grade(root):
    return {
        theme: {spec["mode"]: check_run(root, theme, spec) for spec in plan()}
        for theme in THEMES
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the archives")
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_mutually_exclusive_group()
    args.add_argument("--capture", type=Path)
    args.add_argument("--captures", type=Path)
    options = parser.parse_args()
    if options.capture:
        capture(options.capture.resolve())
    print(json.dumps(grade(options.capture or options.captures or ARCHIVE), indent=2))
