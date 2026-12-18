"""Check installed commands, painted glyphs and the final focus ring during window-edge dragging."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/edge"
controls = runpy.run_path(str(Path(__file__).with_name("verify-adaptive-toolbar.py")))
read, centers = controls["read"], controls["centers"]
COMMANDS = ["Previous", "Next", "Pin", "Copy", "Share", "Add"]
HELD = [540, 532, 520, 400, 360, 400, 520, 532, 540, 552]
RELEASED = [552, 360, 540, 640, 640]
FINE = [532, *range(536, 550), 552]


def trace(folder, fine=False):
    targets = {"start": 640}
    targets.update({f"held-{i}": w for i, w in enumerate(FINE if fine else HELD)})
    for i, width in enumerate(RELEASED[:1] if fine else RELEASED):
        targets[f"release-{i}"] = targets[f"settled-{i}"] = width
    rows = read(folder / "trace.json")
    assert [(r["step"], r["requested"]) for r in rows] == list(targets.items()), folder
    frames = [line for line in (folder / "app.log").read_text(errors="replace").splitlines()
              if line.startswith("edge ")]
    previous = 0
    for row in rows:
        count = row["paints"]
        assert max(1, previous) <= count <= len(frames), (folder, row)
        assert frames[count - 1] == row["observed"], (folder, row)
        previous = count
    return rows


def client(path):
    with Image.open(path) as img:
        frame = np.asarray(img.convert("RGB"), dtype=np.int16)[-280:]
        gray = np.asarray(img.convert("L"))[-280:]
    assert gray.shape[0] == 280 and gray[90, 6] >= 128, path
    # The keyboard ring can disappear during window-manager grabs. It must
    # come back at the correct position after release.
    red, _, blue = frame[:47, 140:].transpose(2, 0, 1)
    _, x = np.nonzero((blue-red > 52) & (blue > 145))
    ring = float((x.max()+x.min()+1)/2 + 140) if len(x) > 130 else None
    # Add and More can occupy nearly identical bounds. The central stroke
    # of the plus is continuous, while the chevrons leave a gap.
    stem = int((gray[20:33, -27:-24] < 175).any(axis=1).sum())
    return gray, ring, stem


def rendered(folder, row, reference=None):
    path = folder / (row["step"] + ".png")
    gray, ring, stem = client(path)
    width = gray.shape[1]
    tag, w, focus, *positions = row["observed"].split()
    assert tag == "edge" and width == int(w) == row["actual"], (path, row)
    labels = [pair.split("=")[0] for pair in positions]
    assert labels == COMMANDS[:len(labels)] and len(labels) in (0, 2, 5, 6), (path, labels)
    assert focus == ("Share" if "Share" in labels else "More"), (path, focus)
    xs = [float(pair.split("=")[1]) for pair in positions]
    if "Add" not in labels:
        xs.append(width-26)
    # The first screenshot after release can still contain the previous
    # compositor buffer. Record it independently from the settled check.
    target = xs[4] if focus == "Share" else xs[-1]
    active = ring is not None and abs(ring-target) <= 2
    try:
        ink = centers(gray, 1, False, xs)
    except AssertionError:
        ink = []
    matches = (len(ink) == len(xs) and all(abs(a-b) <= 2 for a, b in zip(ink, xs))
               and (stem >= 11) == ("Add" in labels))
    if not row["step"].startswith("release-"):
        assert matches, (path, xs, ink, stem)
        if not row["step"].startswith("held-"):
            assert active, (path, ring, target)
    result = dict(width=width, inline=len(labels), ring=ring, pixels_match=matches)
    if reference and reference["width"] == width:
        result["same_commands"] = labels == reference["inline"]
        if matches and result["same_commands"] and len(ink) == len(reference["centers"]):
            result["max_delta"] = max(abs(a-b) for a, b in zip(ink, reference["centers"], strict=True))
    return result


def live_count(width):
    return 6 if width >= 537 else 5 if width >= 529 else 2 if width >= 388 else 0


def native(folder):
    result = {}
    for row in trace(folder, folder.name == "fine"):
        step = row["step"]
        width = row["actual"]
        tag, observed, tracking, *labels = row["observed"].split()
        assert tag == "edge" and width == int(observed) == row["requested"], (folder, row)
        assert tracking == ("held" if step.startswith("held-") else "idle"), row
        assert labels == COMMANDS[:live_count(width)], row
        image = controls["pixels"](folder / f"{step}.png", 1, False, native=True)
        xs = centers(image, 1, False)
        assert image.shape[1] == width, row
        if len(xs) != len(labels) + (len(labels) < 6):
            assert step.startswith("release-"), (folder, row, xs)
            print(folder, step, "early native centers", xs, "inline", labels)
        result[step] = dict(width=width, inline=labels, centers=xs)
    return result


def reference(folder):
    refs = {kind: native(folder / kind) for kind in ("edge", "fine")}
    keyboard_fine = native(folder / "keyboard/fine")
    for step, row in refs["fine"].items():
        repeat = keyboard_fine[step]
        assert repeat["inline"] == row["inline"] and repeat["width"] == row["width"], step
        if not step.startswith("release-"):
            assert repeat["centers"] == row["centers"], (step, row, repeat)
    walks = {"coarse": [640, *HELD], "fine": [640, *FINE],
             "jumps": [w for stop in range(536, 550) for w in (640, 532, stop)],
             "fast": [640, *FINE], "single": [640, 360, 540, 640]}
    for keyboard, path in [(False, folder), (True, folder / "keyboard")]:
        data = read(path / "steps.json")
        assert [r["keyboard"] for r in data] == [keyboard]*sum(map(len, walks.values()))
        for mode, widths in walks.items():
            samples = [r for r in data if r["mode"] == mode]
            collapsed = False
            for row, width in zip(samples, widths, strict=True):
                count = live_count(width)
                if collapsed and 537 <= width < 549:
                    count = 5
                assert row["width"] == width and row["inline"] == COMMANDS[:count], row
                collapsed = count < 6
    print("SwiftUI restored Add at 537 pt live and 549 pt programmed, with Keyboard Navigation off and on")
    return refs


def grade(folder, kind, refs, before=False):
    rows = trace(folder, kind == "fine")
    results = {}
    for row in rows:
        step = row["step"]
        item = rendered(folder, row, refs[kind][step])
        results[step] = item
        if before:
            continue
        if step.startswith("held-") or step == "start":
            assert row["requested"] == item["width"], (folder, row)
        assert item["inline"] == live_count(item["width"]), (folder, row)
        if not step.startswith("release-") and "same_commands" in item:
            assert item["same_commands"] and item["max_delta"] <= 3, (folder, row, item)
    print(folder, "wrong commands", [k for k, v in results.items() if v.get("same_commands") is False],
          "early images still changing", [k for k, v in results.items() if not v["pixels_match"]],
          "settled widths", [v["width"] for k, v in results.items() if k.startswith("settled-")])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=ROOT / "swiftui")
    parser.add_argument("--record", action="store_true")
    platforms = ("mac", "windows", "linux")
    for name in platforms:
        parser.add_argument("--"+name, type=Path)
    args = parser.parse_args()
    refs = reference(args.native)
    results = {"swiftui": refs}
    paths = {n: getattr(args, n) for n in platforms if getattr(args, n)}
    for platform, path in (paths or {n: ROOT / n for n in platforms}).items():
        for backend in (("x11", "wayland") if platform == "linux" else ("",)):
            name = backend or platform
            results[name] = {}
            for kind in refs:
                folder = path / backend / kind
                if name == "windows":
                    settings = read(folder / "drag.json")
                    assert settings["during"] and settings["restored"] == settings["initial"]
                results[name][kind] = grade(folder, kind, refs)
    if not paths:
        for backend in ("mac", "windows", "x11", "wayland"):
            before = grade(ROOT / "before" / backend, "edge", refs, before=True)
            assert any(v.get("same_commands") is False for v in before.values()), backend
            results[backend]["before"] = before
        summary = ROOT / "results.json"
        if args.record:
            summary.write_text(json.dumps(results, indent=2) + "\n")
        else:
            assert results == read(summary), summary


if __name__ == "__main__":
    main()
