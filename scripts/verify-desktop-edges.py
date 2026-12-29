#!/usr/bin/env python3
"""Compare GPUI scroll profiles with the four SwiftUI scanlines per pose."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evidence/verification/safe-area/edges"
ARCHIVE = STUDY / "desktop"
MODES = [("light", "ltr"), ("dark", "rtl")]
NAMES = [f"{i}{edge}" for i in range(4) for edge in ("Start", "End")]
TARGETS = ("mac", "linux", "windows", "spaced", "before")


def capture(out, target):
    import fcntl

    native = ROOT / "reference/interaction"
    probe = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = probe["CACHE"]
    cache.mkdir(exist_ok=True)
    out.mkdir(parents=True)
    profile = "crates/glassloom/examples/scroll_bars/edge_profile.rs"
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _, files = probe["sources"]({
            profile: ROOT / profile,
            "crates/glassloom/examples/probe.rs": native / "EdgeProfile.rs",
        })
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / "EdgeAppearance.m").read_bytes()
        if target == "before":
            path = "crates/glassloom/src/collection/bar.rs"
            files[path] = subprocess.check_output(["git", "show", "374ab2d26:" + path], cwd=ROOT)
        if target == "spaced":
            # Change only the distance to the row of test markers.
            assert files[profile].count(b".child(chip(") == 1
            files[profile] = files[profile].replace(b".child(chip(", b".mt(px(48.)).child(chip(")
        probe["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example",
                   "probe", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "probe"]
        for theme, mode in MODES:
            dest = out / theme
            dest.mkdir()
            data = subprocess.check_output([binary], cwd=dest, timeout=90, env=dict(os.environ, GLASS_EDGE_PROFILE=mode))
            (dest / "conditions.json").write_bytes(data)


def rgb(path):
    with Image.open(path) as frame:
        return np.array(frame.convert("RGB"))


def scan(image, state, spacing):
    scale = image.shape[1] // 720
    assert scale in (1, 2) and image.shape == (400 * scale, 720 * scale, 3)
    # Sample at 12 pt, clear of every button and its focus indicator.
    lines = []
    for k in range(4):
        x, y, w, h = state["frames"][f"{k}Pane"]
        assert (w, h) == ((320, 128) if k == 3 else (128, 320)) and y == 0
        line = image[12*scale, x*scale:(x+320)*scale] if k == 3 else image[:320*scale, (x+12)*scale]
        lines.append(line)
    lines.append(image[(328+spacing)*scale, :320*scale])
    return np.stack(lines)


def conditions(folder, theme, target):
    if target == "windows":
        rows = json.loads((folder / "observations.json").read_text())["states"]
        assert [r["state"] for r in rows] == ["ready"] + list(map(str, range(54)))
        assert all(r["title"] == "Edge profile" and r["windows"] == 1 and
                   r["size"] == [720,400] and r["dpi"] == 96 for r in rows)
        assert len({r["window"] for r in rows}) == 1
        return dict(dpi=96, windows=1)
    if target == "linux":
        tree = json.loads((folder / "tree.json").read_text())
        assert [s["step"] for s in tree] == list(range(54))
        for state in tree:
            buttons = state["controls"]
            assert [n["name"] for n in buttons] == NAMES
            assert all(n["role"] == "button" for n in buttons)
            assert [n["name"] for n in buttons if n["focused"]] == ["3End"]
        return dict(names=NAMES, role="button", focus="3End", frames=len(tree))
    settings = json.loads((folder / "conditions.json").read_text())
    assert settings["scale"] == 2 and settings["appearance"] == theme.title()
    assert not settings["increaseContrast"] and not settings["reduceTransparency"]
    return settings


def compare(lines, states, reference, target):
    scale = lines.shape[2] // 320
    assert scale == (1 if target in ("linux", "windows") else 2)
    assert lines.shape == (54, 5, 320 * scale, 3)
    assert reference.shape == (216, 640, 3)
    if scale == 1:
        reference = reference.reshape(216, 320, 2, 3).mean(axis=2)
    reference = reference.reshape(54, 4, 320*scale, 3)
    samples = lines[:, :4].astype(float)
    deltas = abs(samples - reference)
    seen, repeats, actions = {}, [], 0
    for i, state in enumerate(states):
        label = state["name"]
        active = i % 27 in (0, 14, 20)
        assert state["hits"] == (NAMES if active else []), label
        # Each active marker expects one click and one keyboard activation per button.
        expected = [(32+3*i,112,208)] + ([(112,160,80)] if active else [(16,32,48)])*8
        actual = lines[i, 4, np.arange(8,144,16)*scale].astype(int)
        assert abs(actual-expected).max() <= 2, (label, actual.tolist())
        actions += len(state["hits"])*2
        key = json.dumps([state["style"], state["frames"]], sort_keys=True)
        if key in seen:
            diff = abs(samples[i]-seen[key])
            repeats.append(int(diff.max()))
            if target != "before":
                # The adjacent counter strip changes underneath the last
                # 12 pt of two Light blur footprints. The other panes
                # are outside the markers' 144 pt width. Test the gap
                # separately and demand exact repeats there.
                if target in ("mac", "windows") and i >= 27 and state["frames"]["0Pane"][0] == 0:
                    assert diff[:, :-12*scale].max() == 0 and diff[2:].max() == 0, label
                    assert diff.max() <= 8, label
                else:
                    assert diff.max() == 0, (label, diff.max())
        seen[key] = samples[i]
    assert len(repeats) == 16 and actions == 96
    stats = {}
    for style, first in [("soft",0), ("hard",27)]:
        for k, (start, end) in enumerate([(44,44), (56,72), (72,56), (44,44)]):
            assert all(s["style"] == style for s in states[first:first+27])
            error = deltas[first:first+27,k]
            body = error[:,(start+10)*scale:(310-end)*scale]
            assert body.max() <= 2, (style, k, body.max())
            edge = np.concatenate([error[:,:(start+8)*scale],error[:,(312-end)*scale:]], axis=1)
            mean, peak = float(edge.mean()), float(edge.max())
            stats[f"{style}-{k}"] = dict(mean=round(mean,3), peak=peak, pixels=edge.size//3)
            if target != "before":
                # Same masks and limits as the packaged Web study.
                assert mean <= (1 if k == 3 else 2) and peak <= (2 if k == 3 else 22), (style,k,mean,peak)
    return dict(actions=actions, repeats=repeats, profiles=stats)


def grade(target, source=None, output=None):
    rows = {}
    folder = ARCHIVE / target
    for theme, mode in MODES:
        native = STUDY / "swiftui"
        data = json.loads((native / f"{mode}.json").read_text())
        states = data["states"]
        assert data["keyWindow"] and data["scale"] == 2 and len(states) == 54
        assert not any(data[k] for k in ("reduceTransparency", "increaseContrast", "reduceMotion"))
        spacing = 48 if target == "spaced" else 0
        if source:
            actual = source / theme
            settings = conditions(actual, theme, target)
            lines = np.stack([scan(rgb(actual / f"{i}.png"), state, spacing) for i, state in enumerate(states)])
        else:
            settings = conditions(folder / theme, theme, target)
            lines = rgb(folder / f"{theme}.png").reshape(54, 5, -1, 3)
            if target not in ("spaced","before"):
                for i in (14, 41):
                    frame = rgb(folder / f"{theme}-{i}.png")
                    assert np.array_equal(scan(frame, states[i], spacing), lines[i])
        result = compare(lines, states, rgb(native / f"{mode}.png"), target)
        rows[theme] = dict(settings=settings, **result)
        if output:
            (output / theme).mkdir(parents=True)
            name = {"linux":"tree.json", "windows":"observations.json"}.get(target, "conditions.json")
            report = json.loads((actual / name).read_text())
            (output / theme / name).write_text(json.dumps(report, separators=(",", ":"))+"\n")
            Image.fromarray(lines.reshape(270, -1, 3)).save(output / f"{theme}.png")
            if target not in ("spaced","before"):
                for i in (14,41):
                    Image.fromarray(rgb(actual / f"{i}.png")).save(output / f"{theme}-{i}.png")
        worst = max(item["mean"] for item in result["profiles"].values())
        print(target, theme, "54 frames, 96 actions, worst profile mean", worst)
    if output:
        (output / "results.json").write_text(json.dumps(rows,indent=2)+"\n")
    if not source:
        assert rows == json.loads((folder / "results.json").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", choices=TARGETS)
    parser.add_argument("--frames", type=Path, help="read new Light and Dark frame directories")
    parser.add_argument("--capture", action="store_true", help="create new hidden Metal frames")
    parser.add_argument("--pack", type=Path, help="save the scanlines and results under a new path")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O")
    if args.capture:
        if args.target not in ("mac","spaced","before") or not args.frames:
            parser.error("--capture requires a Mac target and a new --frames path")
        capture(args.frames.resolve(), args.target)
    if args.pack and (not args.frames or args.pack.exists()):
        parser.error("--pack requires --frames and a new destination")
    if args.frames and not args.target:
        parser.error("--frames requires a target")
    for target in (args.target,) if args.target else TARGETS:
        grade(target, args.frames, args.pack)
