"""Check Pinyin conversion, cancellation and panel placement over mixed text."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/edit/linux/xim"
TITLE = "A אבג B"
NOTE = TITLE + "\n" + "Wind " * 15 + "end\ne\u0301cho\nNorth\nSouth"
CASES = {"title": (TITLE, 3, 4, 74.5), "note": (NOTE, 3, 4, 136),
         "wrap": (NOTE, 46, 47, 176), "scroll": (NOTE, 99, 104, 204)}
STAGES = ("selected", "marked", "committed", "undo", "pre-cancel", "cancelled", "redo", "restored")
PREEDIT = "zhong guo"


def panel_error(folder, scale, row, expected_y):
    path = folder / (row["case"] + ".png")
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("L"))
    left, top, width, height = row["window"]
    assert pixels.shape == (height, round(620 * scale)), path
    boxes = row["boxes"]
    assert len(boxes) == len(PREEDIT), path
    first, y, _, h = boxes[0]
    assert abs(y / scale - expected_y) <= 1 and h > 0, (path, boxes)
    end = first
    for bx, by, bw, bh in boxes:
        assert (by, bh) == (y, h) and bw > 0 and abs(bx - end) <= 1, (path, boxes)
        end = bx + bw

    # Measure the longest uninterrupted ink on the baseline of the mark
    # independently of the accessible character edges.
    ink = pixels[y + h - 1, :width] < 150
    spans = np.flatnonzero(np.diff(np.r_[False, ink, False])).reshape(-1, 2)
    assert len(spans), path
    underline = max(spans, key=lambda r: r[1] - r[0])
    assert tuple(underline) == (first, end), (path, underline, boxes)

    x, popup_y, w, ph = row["candidate"]
    x -= left
    popup_y -= top
    assert 0 <= popup_y - (y + h) <= 15, (path, popup_y, y, h)
    assert 0 <= x < x + w <= pixels.shape[1] and popup_y < popup_y + ph <= height, path
    assert np.ptp(pixels[popup_y:popup_y + ph, x:x + w]) > 120, path
    error = abs(x - first) / scale
    assert error <= 1, (path, x, first)
    return error


def grade(folder, scale):
    rows = json.loads((folder / "tree.json").read_text())
    assert [(r["case"], r["stage"]) for r in rows] == [(c, s) for c in CASES for s in STAGES], folder
    errors = {}
    for row in rows:
        name, stage = row["case"], row["stage"]
        value, start, end, y = CASES[name]
        preedit = stage in ("marked", "pre-cancel")
        committed = stage in ("committed", "redo")
        replacement = PREEDIT if preedit else "中国"
        if preedit or committed:
            value = value[:start] + replacement + value[end:]
        assert row["focused"] and row["value"] == value, (folder, row)
        assert row["selection"] == ([] if preedit or committed else [[start, end]]), (folder, row)
        assert row["caret"] == (start + len(replacement) if preedit or committed else end), (folder, row)
        assert row["window"] == [0, 72, round(396 * scale), round(320 * scale)], (folder, row)
        assert bool(row["candidate"]) == preedit, (folder, row)
        if stage == "marked":
            popup = row["candidate"]
            errors[name] = panel_error(folder, scale, row, y)
        else:
            assert not row["boxes"], row
            if stage == "pre-cancel":
                assert row["candidate"] == popup, (folder, row)
    print(f"{scale}×  {len(rows)} edits and selections, {len(errors)} panels, "
          f"largest horizontal offset {max(errors.values()):g} pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", type=Path, default=ROOT)
    args = parser.parse_args()
    for scale in (1, 1.25, 1.5, 2):
        grade(args.linux / str(scale), scale)
