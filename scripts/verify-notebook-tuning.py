#!/usr/bin/env python3
"""Measure a shared material change independently of focus, text, and menu contents."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/notebook/tuning"
PRESETS = {"regular": 0.5, "clear": 0, "frosted": 1, "return": 0}
# Logical client coordinates. The slider moves, so exclude the entire track and label.
REGIONS = {
    "menu": (353, 42, 558, 102),
    "pin": (633, 60, 721, 102),
    "details": (722, 60, 798, 102),
    "sidebar": (10, 158, 166, 198),
    "done": (626, 240, 786, 280),
}


def check(folder):
    scale = float(folder.name)
    states = json.loads((folder / "tree.json").read_text())
    steps = ["start"] + [k + suffix for k in PRESETS for suffix in ("", "-menu")]
    assert [r["step"] for r in states] == steps
    images = {}
    for state in states:
        step, controls = state["step"], state["controls"]
        opened = step.endswith("-menu")
        focused = [c["name"] for c in controls if c["focused"]]
        assert focused == ["Title" if step == "start" else "Notebook" if opened else "Glass strength"], (step, focused)
        rows = [(c["name"], c["enabled"]) for c in controls if c["role"] == "menu item"]
        assert rows == ([("Pin Note", True), ("Archive Copy", False)] if opened else []), (step, rows)
        sliders = [c["value"] for c in controls if c["role"] == "slider"]
        assert sliders == ([] if step == "start" else [PRESETS[step.removesuffix("-menu")]]), (step, sliders)
        with Image.open(folder / (step + ".png")) as frame:
            assert frame.size == (800 * scale, 460 * scale)
            images[step] = np.asarray(frame.convert("RGB"))
    # Check the entire framebuffer on the return trip, including the
    # previously focused slider, shadows and pop-up when present.
    for suffix in ("", "-menu"):
        assert np.array_equal(images["clear" + suffix], images["return" + suffix]), (folder, suffix)

    def region(step, bounds):
        x, y, right, bottom = (round(v * scale) for v in bounds)
        return images[step][y:bottom, x:right].astype(np.int16)

    def changed(a, b, rect):
        diff = np.abs(region(a, rect) - region(b, rect))
        return round(float((diff.max(axis=2) > 4).sum() / scale**2), 2)

    for step in PRESETS:
        # A menu must actually appear, and the central preview must be
        # completely stationary at a fixed menu state. Its shadow reaches the note.
        assert changed(step, step + "-menu", REGIONS["menu"]) >= 1000, (folder, step)
        note = (200, 144, 580, 358)
        for suffix in ("", "-menu"):
            assert np.array_equal(region("regular" + suffix, note), region(step + suffix, note)), (folder, step)
    pairs = [("clear", "regular"), ("regular", "frosted"), ("clear", "frosted")]
    areas = {}
    for a, b in pairs:
        areas[a + "-" + b] = values = {
            name: changed(a + "-menu", b + "-menu", rect) for name, rect in REGIONS.items()
        }
        for name, value in values.items():
            assert value >= 500, (folder, a, b, name, value)
    return {"frames": len(steps), "clearRestoredExactly": True, "changedAreaPt2": areas}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", type=Path)
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folders = [f"x11/{s}" for s in (1, 1.25, 1.5, 2)]
    folders += [f"wayland/{t}/{s}" for t in ("light", "dark") for s in (1, 2)]
    results = {name: check((args.linux or ROOT) / name) for name in folders}
    path = ROOT / "results.json"
    if args.write:
        path.write_text(json.dumps(results, indent=2) + "\n")
    elif not args.linux:
        assert results == json.loads(path.read_text())
    print("Shared strength across five regions and three presets, exact Clear return in", len(results), "runs")
