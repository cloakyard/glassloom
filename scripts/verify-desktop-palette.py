#!/usr/bin/env python3
"""Check the mounted macOS picker and its popover against the SwiftUI palette."""

import argparse
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(ROOT / "scripts/verify-palette.py"))
ARCHIVE = ROOT / "evidence/verification/color-picker/mac"
THEMES = ("light", "dark")


def plan():
    return (ROOT / "ports/palette.steps").read_text().splitlines() + [
        "open-ax:ax:Tint",
        "first-green:ax:Green",
        "host:f5",
        "adjust:ax:Blue",
        "host-cancel:ax:Cancel",
        "again-ax:ax:Tint",
        "red-max:end",
        "accept-ax:ax:Done",
        "restore-alpha:a",
        "alpha-open:100:450",
        "tab-green:tab",
        "tab-blue:tab",
        "tab-alpha:tab",
        "opaque:end",
        "escape:escape",
        "recovered:660:450",
    ]


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "Palette"
        subprocess.run(
            [
                "swiftc",
                "-parse-as-library",
                "-D",
                "PALETTE_OFFSCREEN",
                native / "PalettePopover.swift",
                "-o",
                binary,
            ],
            check=True,
        )
        subprocess.run([binary, out / "swiftui"], check=True, timeout=30)
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/palette_replay.rs"
        scene = "crates/glassloom/examples/palette/scene.rs"
        _, files = inspector["sources"](
            {
                example: native / "PaletteReplay.rs",
                "crates/glassloom/examples/control_replay.rs": native / "ControlReplay.rs",
                scene: ROOT / scene,
            }
        )
        for file in ("EdgeAppearance.m", "ControlPeers.m"):
            files["crates/glassloom/src/button_access.m"] += (
                b"\n" + (native / file).read_bytes()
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
            "palette_replay",
            "--message-format=json-render-diagnostics",
        ]
        messages = subprocess.check_output(
            command, text=True, cwd=cache / "workspace"
        ).splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "palette_replay"
        ]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"])
            + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in ("light", "dark"):
            folder = out / theme
            folder.mkdir()
            # The placement and swatch checks need the settled layer. The
            # independent Help motion trace measures intermediate frames.
            transitions = {"below", "dismiss", "again", "outside", "reopened",
                           "edit", "cancel", "reopen", "saved", "rollback",
                           "cancel-open", "rgb", "closed", "open-ax", "again-ax",
                           "alpha-open", "escape"}
            commands = (s + ":wait:240" if s.split(":")[0] in transitions else s for s in plan())
            data = subprocess.check_output(
                [binary, theme, "\n".join(commands)], cwd=folder, timeout=100
            )
            # Save equal PNGs once per appearance. Keep the full input
            # sequence and recheck the pixels for every state.
            frames = json.loads(data)
            files = {}
            for frame in frames:
                path = folder / (frame["step"] + ".png")
                previous = files.setdefault(path.read_bytes(), path)
                if previous != path:
                    path.unlink()
                frame["image"] = previous.name
            save_frames(folder, frames)


def save_frames(folder, frames):
    # One line per step keeps successive captures easy to diff.
    lines = [json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in frames]
    (folder / "states.json").write_text("[\n" + ",\n".join(lines) + "\n]\n")


HOST = [10, 80, 50, 120]
SAVED = [255, 80, 50, 120]
EXTRA = {
    # Model after the input, focused channel or restored trigger.
    "open-ax": (BASE["START"], "Red"),
    "first-green": ([34, 127, 146, 255], "Red"),
    "host": (HOST, "Red"),
    "adjust": ([10, 80, 51, 120], "Red"),
    "host-cancel": (HOST, "Tint"),
    "again-ax": (HOST, "Red"),
    "red-max": (SAVED, "Red"),
    "accept-ax": (SAVED, "Tint"),
    "restore-alpha": (SAVED, "Tint"),
    "alpha-open": (SAVED, "Red"),
    "tab-green": (SAVED, "Green"),
    "tab-blue": (SAVED, "Blue"),
    "tab-alpha": (SAVED, "Opacity"),
    "opaque": ([255, 80, 50, 255], "Opacity"),
    "escape": (SAVED, "Tint"),
    "recovered": (BASE["START"], "Tint"),
}


def controls(row, extra=EXTRA):
    """Check both the active editor and restored focus in the AppKit view tree."""
    step, state, ax = row["step"], row["state"], row["ax"]
    focus = [item["label"] for item in ax if item["focused"]]
    sliders = {
        item["label"]: item["value"] for item in ax if item["role"] == "AXSlider"
    }
    buttons = {item["label"] for item in ax if item["role"] == "AXButton"}
    assert len(ax) == len(sliders) + len(buttons) and all(
        item["enabled"] for item in ax
    )
    required = {"Tint", "Reset"}
    if step != "removed":
        required.add("Details")
    details = step in BASE["PANELS"]
    if step in extra:
        color, target = extra[step]
        editing = target != "Tint"
    else:
        color = BASE["COLORS"].get(step, BASE["START"])
        editing = step in BASE["EDIT"]
        if details:
            target = "Done"
        elif editing:
            target = {
                "wrap-back": "Done",
                "green": "Green",
                "blue": "Blue",
                "opacity": "Opacity",
                "clear": "Opacity",
                "half": "Opacity",
            }.get(step, "Red")
        else:
            target = "Details" if step in ("dismiss", "origin", "outside") else "Tint"
    assert focus == ([] if step == "start" else [target]), focus
    if editing:
        labels = ["Red", "Green", "Blue", "Opacity"][: 3 if state["rgbOnly"] else 4]
        assert sliders == dict(zip(labels, color[: len(labels)], strict=True))
    else:
        assert sliders == ({"Glass strength": 0.5} if details else {})
    assert (state["details"], state["presented"]) == (details, editing)
    assert state["preview"] == state["selection"] == color
    if details or editing:
        required.add("Done")
    if editing:
        required.add("Cancel")
    assert required == buttons
    for peer in ax:
        x, y, w, h = peer["frame"]
        assert 0 <= x < x + w <= 760 and 0 <= y < y + h <= 540
        if peer["role"] == "AXSlider":
            assert w >= 156 and h == 26


# Direction of travel from the panel edge toward its trigger, edge position
# and center. Include a constrained corner and the picker on its own anchor.
ARROWS = {
    "above": ("down", 419, 380),
    "below": ("up", 121, 380),
    "left": ("right", 543, 270),
    "right": ("left", 217, 270),
    "corner": ("up", 121, 52),
    "edit": ("down", 423, 100),
}


def strip(image, step, scale=2):
    direction, edge, center = ARROWS[step]
    if direction in ("left", "right"):
        image = image.transpose(1, 0, 2)
    reverse = direction in ("up", "left")
    y = scale * (edge - 13 if reverse else edge)
    block = image[y : y + 13 * scale, scale * (center - 20) : scale * (center + 20)]
    return block[::-1] if reverse else block


def widths(block, scale):
    # Screens have different backgrounds and shadows. Use half the local
    # red contrast on each scanline from 1 to 11 logical points deep.
    assert block.shape == (13 * scale, 40 * scale, 3)
    rows = block[scale : 12 * scale : scale, :, 0].astype(float)
    outer = np.median(rows[:, [0, 1, -1, -2]], axis=1)
    mid = rows[:, 20 * scale]
    assert (mid > outer + 4).all(), "missing attachment"
    return (rows > ((mid + outer) / 2)[:, None]).sum(axis=1) / scale


def arrow_reference():
    base = ROOT / "evidence/verification/button-ownership"
    profiles = []
    for name, scale, y in (("iPad", 2, 1317), ("iPhone", 3, 1540)):
        native = BASE["frame"](base / name / "dark/testDialogs Detail popover.png")
        x = native.shape[1] // 2
        profiles.append(
            widths(native[y : y + 13 * scale, x - 20 * scale : x + 20 * scale], scale)
        )
    return np.array(profiles)


def compare_swatch(image, folder, theme, step):
    key = f"{theme}-{step}"
    native = BASE["frame"](folder / f"{key}.png")
    BASE["preview"](native, 2, step)
    assert native.shape == image.shape
    errors = []
    medians = []
    for x in (620, 900):
        a, b = [data[520:560, x - 30 : x + 30].astype(int) for data in (image, native)]
        errors.append(int(np.abs(a - b).max()))
        medians.append(float(abs(np.median(a, (0, 1)) - np.median(b, (0, 1))).max()))
    assert max(errors) <= 2 and max(medians) <= 1
    return {"max": max(errors), "medianMax": max(medians)}


def check_paint(image, row):
    # Focus and the filled opacity track must agree with the live peers.
    # The pointer click at half opacity intentionally hides keyboard rings.
    alpha = next((a["value"] for a in row["ax"] if a["label"] == "Opacity"), 0)
    swatch = image[714:732, 184:404].astype(int)
    blue = (swatch[:, :, 2] - swatch[:, :, 0] > 110).sum() / 4
    if alpha == 255:
        assert blue >= 600, "missing opacity track"
    elif alpha == 0:
        assert blue <= 30, "stale opacity track"
    else:
        assert 220 <= blue <= 370, "opacity track did not follow alpha"
    for peer in row["ax"]:
        if peer["role"] != "AXSlider":
            continue
        x, y, w, _ = (round(v * 2) for v in peer["frame"])
        edge = image[y : y + 5, x + 35 : x + w - 35].astype(int)
        painted = (edge[:, :, 2] - edge[:, :, 0] > 45).mean()
        ring = peer["focused"] and row["step"] != "half"
        assert painted > 0.6 if ring else painted < 0.1, (peer, painted)


def grade(root):
    native = BASE["read"](root / "swiftui/states.json")
    profiles = arrow_reference()
    verdict = {}
    names = [line.partition(":")[0] for line in plan()]
    assert [s["name"] for s in native["states"]] == [
        f"{t}-{k}" for t in THEMES for k in ("start", "red", "half", "clear")
    ]
    for item in native["states"]:
        theme, step = item["name"].split("-")
        assert item["scale"] == 2 and ("Dark" in item["appearance"]) == (
            theme == "dark"
        )
        assert item["rgba"] == BASE["COLORS"].get(step, BASE["START"])
    for theme in THEMES:
        reference = BASE["reference"](BASE["RECORD"] / "swiftui" / theme, theme)
        folder = root / theme
        frames = BASE["read"](folder / "states.json")
        assert [r["step"] for r in frames] == names
        result = {
            "frames": len(frames),
            "device": frames[0]["device"],
            "placements": {},
            "swatches": {},
        }
        if theme == "dark":
            result["arrowWidthMAE"] = {}
            result["beforeWidthMAE"] = {}
        counts = (0, 0)
        rgb_only = False
        footer = None
        for row in frames:
            step = row["step"]
            try:
                assert row["appearance"].lower() == theme and row["scale"] == 2
                assert result["device"] == row["device"] and row["device"]
                assert (
                    row["contrast"] == native["contrast"]
                    and row["reduced"] == native["reduceTransparency"]
                )
                path = folder / row["image"]
                assert (
                    path.parent == folder
                    and path.stem in names
                    and path.suffix == ".png"
                )
                img = BASE["frame"](path)
                assert img.shape == (1080, 1520, 3)
                if step in ("rgb-mode", "restore-alpha"):
                    rgb_only = not rgb_only
                state = row["state"]
                assert state["rgbOnly"] == rgb_only
                controls(row)
                if not state["details"]:
                    check_paint(img, row)
                if step in BASE["PANELS"]:
                    BASE["swatch"](img, 2, step)
                    origin = BASE["PANELS"][step]
                    peers = {a["label"]: a["frame"] for a in row["ax"]}
                    x, y, w, h = peers["Glass strength"]
                    assert (x - 14, y - 143.5) == origin and (w, h) == (236, 26)
                    assert peers["Done"] == [x + 88, y + 30.5, 60, 28]
                    result["placements"][step] = list(origin)
                else:
                    samples = BASE["preview"](img, 2, step, state["selection"])
                    if step in reference["previews"]:
                        assert (
                            np.max(abs(np.array(samples) - reference["previews"][step]))
                            <= 1
                        )
                        result["swatches"][step] = compare_swatch(
                            img, root / "swiftui", theme, step
                        )
                counter = img[990:1058, 576:944]
                old = counts
                counts = (
                    old[0] + int(step in ("accept", "accept-ax")),
                    old[1] + int(step in ("reset", "recovered")),
                )
                assert (state["commits"], state["resets"]) == counts
                if footer is not None:
                    assert np.array_equal(counter, footer) == (old == counts)
                footer = counter.copy()
                if theme == "dark" and step in ARROWS:
                    error = abs(widths(strip(img, step), 2) - profiles).mean()
                    before = BASE["frame"](ARCHIVE / "before" / (step + ".png"))
                    prior = abs(widths(strip(before, step), 2) - profiles).mean()
                    result["beforeWidthMAE"][step] = round(float(prior), 3)
                    assert error < 1.5 and error < prior, error
                    result["arrowWidthMAE"][step] = round(float(error), 3)
            except AssertionError as error:
                raise AssertionError(f"{theme}/{step}: {error}") from error
        verdict[theme] = result
    return verdict


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the archives")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    print(json.dumps(grade(args.capture or ARCHIVE), indent=2))
