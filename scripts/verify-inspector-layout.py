#!/usr/bin/env python3
"""Compare the mounted inspector and resize interactions on all desktop hosts."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/inspector-replay/desktop"


def plan():
    steps = [
        "start", "open 360 28", "grab hold 519 180", "stretch move 471 180",
        "reverse move 535 180", "cancel escape", "late release",
        "second hold 519 180", "preview move 479 180", "commit release",
        "grow left", "shrink right", "limited 3", "boundary 2",
        "locked hold 160 180", "stationary move 214 180", "blocked release", "compact 1",
        "dismiss escape", "reopen invoke Details", "expanded 4", "done invoke Done",
        "mirror r", "leading 360 28", "press hold 240 180", "smaller move 210 180",
        "restored 0", "ignored release", "resize hold 200 180", "larger move 244 180",
        "narrow 1", "stray release", "wide 4", "drag hold 200 180",
        "dragged move 229 180", "saved release", "maximum end", "minimum home",
        "hide escape", "again invoke Details", "finish invoke Done",
    ]
    return [dict(mode="inspector", width=720, height=400, inspector=True, steps=steps)]


def inputs():
    commands = []
    position = None
    for step in plan()[0]["steps"]:
        args = step.split()
        if args[1:2] == ["invoke"]:
            args[1] = "ax"
        if args[1:2] in (["hold"], ["move"]):
            position = args[2:]
        if args[1:] == ["release"]:
            assert position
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
        folder = "crates/glassloom/examples/"
        scene = folder + "scroll_bars/scene.rs"
        _, files = inspector["sources"]({
            folder + "inspector_replay.rs": native / "InspectorReplay.rs",
            folder + "control_replay.rs": native / "ControlReplay.rs",
            scene: ROOT / scene,
        })
        for name in ("EdgeAppearance.m", "ControlPeers.m"):
            files["crates/glassloom/src/button_access.m"] += b"\n" + (native / name).read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom",
                   "--example", "inspector_replay", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "inspector_replay"]
        (out / "host.txt").write_bytes(subprocess.check_output(["sw_vers"]) +
                                      subprocess.check_output(["xcodebuild", "-version"]))
        for theme in ("light", "dark"):
            folder = out / theme
            folder.mkdir()
            data = subprocess.check_output([binary, theme, inputs()], cwd=folder, timeout=100)
            frames = json.loads(data.splitlines()[-1])
            (folder / "states.json").write_text("[\n" + ",\n".join(
                "  " + json.dumps(row, ensure_ascii=False) for row in frames) + "\n]\n")


SAVE = {"commit": 240, "grow": 248, "shrink": 240, "restored": 200,
        "saved": 229, "maximum": 280, "minimum": 164}
PREVIEW = {"stretch": 248, "reverse": 184, "preview": 240,
           "smaller": 210, "larger": 244, "dragged": 229}
DIVIDER = "Resize inspector"


def expected():
    preferred, saves, width = 200, 0, 720
    presented = rtl = False
    focus = None
    for action in plan()[0]["steps"]:
        step = action.split()[0]
        if step in SAVE:
            preferred = SAVE[step]
            saves += 1
        if step in ("open", "reopen", "leading", "again"):
            presented, focus = True, "Done"
        if step in ("dismiss", "done", "hide", "finish"):
            presented, focus = False, "Details"
        if step in ("grab", "press", "drag"):
            focus = DIVIDER
        if step == "mirror":
            rtl = True
        if step in ("expanded", "wide"):
            width = 720
        if step == "limited":
            width = 360
        if step == "boundary":
            width, focus = 325, "Glass strength"
        if step in ("compact", "narrow"):
            width, focus = 324, "Done"
        state = dict(width=width, preferred=preferred, saved=saves, presented=presented, rtl=rtl, sample=1)
        yield step, state, focus


def require(condition, *detail):
    if not condition:
        raise ValueError(detail)


def check_peers(row, platform, focus, panel, width, rtl):
    nodes = row["ax"] if platform == "mac" else row["peers"]
    key = "label" if platform == "mac" else "name"
    step = row["step"]
    focused = [n[key] for n in nodes if n.get("focused")]
    require(focused == ([focus] if focus else []), step, "focus", focused)
    visible = [] if panel == width else ["Details", "Top"]
    if panel:
        visible.extend(["Glass strength", "Opaque", "Soft edge", "Done"])
    if 0 < panel < width:
        visible.append(DIVIDER)
    if platform == "ubuntu" and step in SAVE and step != "restored":
        visible.append(f"{DIVIDER}, {panel} points")
    require(sorted(n[key] for n in nodes) == sorted(visible), step, "mounted controls")
    for n in nodes:
        name = n[key]
        if name.startswith(DIVIDER + ","):
            require(n["role"] == "status bar", step, "announcement")
            continue
        x, y, w, h = n["frame" if platform == "mac" else "bounds"]
        require(w > 0 and h > 0 and y >= 0 and y + h <= 400, step, "bounds", n)
        if name == DIVIDER:
            role = {"mac": "AXSplitter", "windows": "Slider", "ubuntu": "separator"}[platform]
            require(n["role"] == role and n["enabled"] == (width > 325), step, "divider role or availability")
            require(abs(n["value"] - panel) < 0.01, step, "value", n)
            left = panel - 3 if rtl else width - panel - 4
            require(abs(x - left) <= 1 and (y, w, h) == (0, 7, 400), step, "hit zone", n)
        else:
            primary = name in ("Details", "Top")
            start = (panel if rtl else 0) if primary else (0 if rtl else width - panel)
            end = start + (width - panel if primary else panel)
            require(n["enabled"] and start <= x and x + w <= end, step, "control outside pane", n)


def swatch(path, origin, panel, scale):
    with Image.open(path) as image:
        require(image.size == (720 * scale, 400 * scale), path, "size")
        pixels = np.asarray(image.convert("RGB"))
    # The row behind the inspector uses the same color. Isolate the
    # contiguous painted swatch from its center, including both margins.
    x, y = (origin + panel // 2) * scale, 65 * scale

    def span(line, mid):
        match = np.max(np.abs(line - np.array([33, 126, 146])), axis=1) <= 2
        require(match[mid], path, "swatch color")
        edges = np.flatnonzero(~match)
        left = int(edges[edges < mid].max(initial=-1)) + 1
        right = int(edges[edges > mid].min(initial=len(line)))
        return left / scale, right / scale

    actual = (*span(pixels[y], x), *span(pixels[:, x], y))
    target = (origin + 14, origin + panel - 14, 48.5, 92.5)
    error = max(abs(a - b) for a, b in zip(actual, target))
    require(error <= 1, path, "swatch edges", actual, target)
    return error


def grade(folder, platform, rows, anchor):
    errors = []
    for row, (step, expected_state, focus) in zip(rows, expected(), strict=True):
        require(step == row["step"], step, "sequence")
        state = row["state" if platform == "mac" else "status"]
        for key, value in expected_state.items():
            actual = state[key]
            require(abs(actual - value) < 0.01 if key == "preferred" else actual == value,
                    step, key, actual, value)
        width, rtl = state["width"], state["rtl"]
        panel = 0
        if state["presented"]:
            panel = width if width == 324 else min(width - 161, PREVIEW.get(step, expected_state["preferred"]))
        check_peers(row, platform, focus, panel, width, rtl)
        if platform == "mac":
            require(row["appearance"].lower() == folder.name and row["scale"] == 2, step, "appearance")
        picture = row.get("image", step + ".png")
        require(Path(picture).name == picture and (folder / picture).is_file(), step, "image")
        if panel:
            x = 0 if rtl else int(width - panel)
            if step == "open":
                require([x, 0, panel, 400] == anchor, step, "SwiftUI bounds")
            errors.append(swatch(folder / picture, x, int(panel), 2 if platform == "mac" else 1))
    return dict(states=len(rows), swatches=len(errors), maxEdgeErrorPt=max(errors),
                saves=state["saved"], finalPreferencePt=state["preferred"])


def verify(root):
    standard = ROOT / "evidence/interaction/scroll-bars/standard/matched"
    report = {}
    for name in ("mac/light", "mac/dark", "windows", "ubuntu"):
        theme = "dark" if name.endswith("dark") else "light"
        native = json.loads((standard / theme / "frames.json").read_text())
        anchor, = [r["frames"]["panel"] for r in native if r["step"] == "inspect"]
        folder = root / name
        rows = json.loads((folder / "states.json").read_text(encoding="utf-8-sig"))
        report[name] = grade(folder, name.split("/")[0], rows, anchor)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", type=Path)
    action.add_argument("--mac", type=Path)
    action.add_argument("--captures", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        capture(args.mac)
    else:
        print(json.dumps(verify(args.captures), indent=2))
