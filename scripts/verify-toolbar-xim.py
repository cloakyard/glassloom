"""Compare an X11 candidate window with the actual underline and AT-SPI edits."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

shared = runpy.run_path(str(Path(__file__).with_name("verify-toolbar-composition.py")))
ROOT = shared["ROOT"]
RESIZES = ("mark", "compact", "narrow", "restore")
BASE = {"seed": "la", **dict.fromkeys(RESIZES, "lazhong guo"), "commit": "la中国",
        "cancel": "la中国shui", "discard": "la中国", "undo": "la", "redo": "la中国"}
REPLACE = {"select": "la中国", "overwrite": "zhong guo", "replace": "中国",
           "undo-replace": "la中国", "redo-replace": "中国"}


def grade(folder, scale, before=False):
    setup = (folder / "handshake.txt").read_text().splitlines()
    expected_order = ["XIM_CONNECT", "XIM_OPEN", "XIM_GET_IM_VALUES", "XIM_CREATE_IC", "XIM_FORWARD_EVENT"]
    assert all(name in setup for name in expected_order), (folder, setup)
    positions = list(map(setup.index, expected_order))
    assert positions == sorted(positions), (folder, setup)
    assert not any(event in ("XIM_SET_IC_VALUES", "XIM_RESET_IC") for event in setup[:positions[3]])

    expected = BASE if before else BASE | REPLACE
    rows = json.loads((folder / "tree.json").read_text())
    assert [row["step"] for row in rows] == list(expected), folder
    anchors = {}
    errors = {}
    for row in rows:
        step = row["step"]
        text = expected[step]
        assert row["focused"] and row["text"] == text and row["caret"] == len(text), (folder, row)
        if not before:
            assert row["selections"] == ([[0, 4]] if step in ("select", "undo-replace") else []), row
        assert row["options"] == (["Lake", "Lagoon", "Larch"] if text == "la" else []), row
        left, top, width, height = row["window"]
        assert (width, height) == (round(shared["WIDTHS"].get(step, 640)*scale), round(240*scale)), row
        with Image.open(folder / (step+".png")) as image:
            pixels = np.asarray(image.convert("L"))
        assert pixels.shape == (height, round(640*scale)), (folder, step, pixels.shape)
        span = shared["mark_span"](pixels[:, :width], scale, False)
        marked = step in (*RESIZES, "cancel", "overwrite")
        assert bool(row["candidate"]) == bool(span) == marked, (folder, row, span)
        if marked:
            x, y, w, h = row["candidate"]
            x, y = x-left, y-top
            # Classic UI adds its own vertical margin in physical pixels.
            assert 35*scale <= y <= 36*scale + 15 and x >= 0 and x+w <= pixels.shape[1], row
            panel = pixels[y:y+h, x:x+w]
            assert w > 100 and h > 20 and panel.shape == (h, w) and np.ptp(panel) > 120, row
            anchors[step] = x/scale
            errors[step] = abs(x/scale - span[0])
            if not before:
                assert errors[step] <= 1.5, (folder, step, x/scale, span)
    assert anchors["restore"] == anchors["mark"] == anchors["compact"]
    if before:
        assert anchors["narrow"] == anchors["mark"] and errors["narrow"] > 60
    else:
        assert 8 <= anchors["mark"] - anchors["narrow"] <= 13, anchors
    print(folder, len(rows), "states, largest panel offset from mark (pt)", round(max(errors.values()), 2))


def compare_recordings(scale):
    old = ROOT / "before/x11" / str(scale)
    grade(old, scale, before=True)
    # The panel moved, but the field itself should be unchanged. Exclude
    # the candidate and everything below the field from this comparison.
    for step in BASE:
        with Image.open(old / (step+".png")) as a, Image.open(ROOT / "x11" / str(scale) / (step+".png")) as b:
            np.testing.assert_array_equal(np.asarray(a.convert("RGB"))[:round(39*scale)],
                                          np.asarray(b.convert("RGB"))[:round(39*scale)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", type=Path)
    args = parser.parse_args()
    if not args.linux:
        failed = ROOT / "before/x11-start"
        setup = (failed / "handshake.txt").read_text().splitlines()
        assert setup.index("XIM_CREATE_IC") < setup.index("XIM_OPEN")
        last = json.loads((failed / "tree.json").read_text())[-1]
        assert last["text"] == "lazhongguo" and last["candidate"] is None
    for scale in (1, 1.25, 1.5, 2):
        grade((args.linux or ROOT) / "x11" / str(scale), scale)
        if not args.linux:
            compare_recordings(scale)
