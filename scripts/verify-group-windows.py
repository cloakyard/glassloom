#!/usr/bin/env python3
"""Recheck Group's keyboard and UI Automation paths against the SwiftUI child order."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image


CHECK = runpy.run_path(str(Path(__file__).with_name("verify-group-linux.py")))
GROUP = CHECK["GROUP"]
ROOT = GROUP["PROOF"] / "windows"


def verify(folder):
    native = GROUP["reference"](GROUP["trace"](ROOT.parent / "swiftui.jsonl"))
    rows = json.loads((folder / "observations.json").read_text())["states"]
    assert len({row["window"] for row in rows}) == 1
    trace = (folder / "app.log").read_text().splitlines()
    assert [s for s in trace if s.startswith("group change ")] == [
        f"group change {label} true" for label in GROUP["CHILDREN"]]
    total = 0
    for step, focus, row in zip(GROUP["STEPS"], GROUP["FOCUS"], rows, strict=True):
        if step in native:
            children = native[step]
        assert row["state"] == step and row["title"] == "Group probe" and row["windows"] == 1
        assert row["dpi"] == 96 and row["size"] == [360, 200] and row["translation_px"] == [0, 0]
        tree = row["automation"]
        assert tree["root"]["role"] == "Window" and tree["root"]["name"] == row["title"]
        expected = [dict(role="CheckBox", name=item["label"], enabled=True,
                         rect=[32 + item["x"], 92, 16, 16], toggle=("Off", "On")[item["value"]])
                    for item in children]
        assert tree["controls"] == expected, (step, tree)
        selected = next(c for c in expected if c["name"] == GROUP["CHILDREN"][focus])
        assert tree["focused"] == selected, (step, tree["focused"])
        total += len(expected)
        # Use the same pixel tests on both desktops, independently of the accessibility API.
        sample = [dict(c, checked=c["toggle"] == "On", focused=c == selected) for c in expected]
        with Image.open(folder / f"{step}.png") as image:
            # The Windows rasterizer leaves 13 bright core pixels in the tick at 96 DPI.
            CHECK["check_frame"](step, sample, np.asarray(image.convert("RGB")), 1, "light",
                                 checkmark_ink=(12, 14))
    return len(rows), total


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization to enable verification.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ROOT)
    stops, controls = verify(parser.parse_args().folder)
    print(f"Group · {stops} keyboard stops and {controls} UI Automation checkboxes matched on Windows")
