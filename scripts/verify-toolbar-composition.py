"""Compare native text positions with the painted mark before and after real window resizes."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/search/composition"
LONG = "la🌊とうきょうわんのちかくのみずうみ"
WIDTHS = {"compact": 240, "narrow": 180}
COMMON = {**dict.fromkeys(("mark", "compact", "narrow", "restore"), LONG),
          "convert": "la🌊東京湾", "commit": "la東京"}
MAC = {"seed": "lake", **COMMON, "undo": "lake", "redo": "la東京", "preedit": "la東京みず",
       "unmark": "la東京みず", "undo-unmark": "la東京", "ax-value": "🌊Lake", "ax-range": "🌊Lake",
       "ax-replace": "🌊g"}
WAYLAND = {"seed": "la", **COMMON, "cancel": "la東京みず", "discard": "la東京", "undo": "la", "redo": "la東京"}


def underline(folder, step, scale, dark):
    with Image.open(folder / f"{step}.png") as source:
        pixels = np.asarray(source.convert("L"))[-240*scale:]
    assert pixels.shape == (240*scale, WIDTHS.get(step, 640)*scale), (folder, step, pixels.shape)
    return mark_span(pixels, scale, dark)


def mark_span(pixels, scale, dark):
    # Read the continuous baseline below the glyphs. A focus ring, an emoji
    # or an insertion caret may contribute a few isolated pixels.
    ink = pixels[round(34*scale):round(36*scale), :round(310*scale)]
    ink = ink > 150 if dark else ink < 150
    row = ink[ink.sum(axis=1).argmax()]
    edges = np.flatnonzero(np.diff(np.r_[False, row, False])).reshape(-1, 2)
    start, end = max(edges, key=lambda e: e[1] - e[0], default=(0, 0))
    return (start/scale, end/scale) if end - start > 12*scale else None


def mac_state(row, text, span):
    step = row["step"]
    assert row["key"] and row["clientWidth"] == WIDTHS.get(step, 640)
    # NSString, AX and NSTextInputClient all count UTF-16 code units.
    end = len(text.encode("utf-16-le")) // 2
    start = {"convert": 4, "undo": 2, "ax-range": 2}.get(step, end)
    assert row["editor"] == dict(value=text, start=start, end=end), row["editor"]
    field, = [n for n in row["controls"] if n["role"] == "AXTextField"]
    assert field["focused"] and field["value"] == text and field["range"] == [start, end], field
    assert field["selection"] == text.encode("utf-16-le")[2*start:].decode("utf-16-le")
    x, y, width, height = row["selectionRect"]
    assert 45 <= x and x+width <= min(row["clientWidth"]-90, 320) and 15 <= y <= 18 and height == 19
    if span:
        assert row["marked"] == [4 if step == "preedit" else 2, end]
        left, top, length, h = row["markedRect"]
        assert abs(left - span[0]) <= 1.5 and abs(left+length - span[1]) <= 1.5, (row["markedRect"], span)
        assert (top, h) == (y, height)
        assert abs(x + width - span[1]) <= 2
    else:
        assert "marked" not in row and "markedRect" not in row


def grade(folder, mac, scale, dark):
    rows = json.loads((folder / "tree.json").read_text())
    expected = MAC if mac else WAYLAND
    assert [r["step"] for r in rows] == list(expected), folder
    for row in rows:
        step = row["step"]
        text = expected[step]
        try:
            span = underline(folder, step, scale, dark)
            composing = (step in COMMON and step != "commit") or step in ("preedit", "cancel")
            assert bool(span) == composing, span
            if mac:
                mac_state(row, text, span)
            else:
                assert row["width"] == WIDTHS.get(step, 640)
                assert row["focused"] and row["text"] == text and row["caret"] == len(text)
                assert row["options"] == (["Lake", "Lagoon", "Larch"] if text == "la" else [])
                x, y, width, height = row["rect"]
                assert 15 <= y <= 18 and (width, height) == (1, 19)
                if span:
                    assert abs(x - span[0]) <= 1.5, (x, span)
        except AssertionError as error:
            raise AssertionError((folder, step, error)) from error
    if not mac:
        keyed = {r["step"]: r for r in rows}
        for first, second in (("mark", "compact"), ("narrow", "restore"), ("convert", "commit"),
                              ("discard", "undo"), ("undo", "redo")):
            a, b = keyed[first], keyed[second]
            assert a["commits"] < b["commits"] and a["rect"] != b["rect"], (folder, first, second)
        assert keyed["seed"]["rect"] == keyed["undo"]["rect"]
        assert keyed["commit"]["rect"] == keyed["redo"]["rect"]
    print(folder, len(rows), "composition and anchor observations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", type=Path)
    parser.add_argument("--mac", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        if args.mac or not args.linux:
            grade((args.mac or ROOT/"mac")/theme/"composition", True, 1, theme == "dark")
        if args.linux or not args.mac:
            for scale in (1, 2):
                grade((args.linux or ROOT)/"wayland"/theme/str(scale), False, scale, theme == "dark")
