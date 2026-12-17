"""Check logical text and painted mixed-direction selection through UI Automation."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


TEXT = "A אבג B"
ROUTE = TEXT + "\n" + "Wind " * 15 + "end\ne\u0301cho\nNorth\nSouth"
DOCUMENT = [("mixed", 0, 3), ("hard", 6, 12), ("wrap", 8, ROUTE.index("end") + 3),
            ("accent", ROUTE.index("e\u0301"), ROUTE.index("e\u0301") + 2),
            ("scroll", ROUTE.index("South"), len(ROUTE))]
RANGES = [("first", 2, 3), ("middle", 3, 4), ("last", 4, 5),
          ("word", 2, 5), ("disjoint", 0, 3), ("suffix", 4, 7)]


def replay(example, out, *, document=False):
    from desktop import desktop
    from field_provider import FieldProvider

    with desktop(example, out, arguments=["--study", "--mixed"], inspect_controls=True) as (capture, _, click, *_):
        def frame(name):
            return capture(name, "Trail notes", 1, witness_pixels=[((4, 4), (242, 244, 245))])

        hwnd = frame("initial")
        click(hwnd, 210, 146 if document else 84)
        field = FieldProvider(hwnd, "Route" if document else "Trail name", "Gate code")
        text = ROUTE if document else TEXT
        results = {}
        for name, start, end in (DOCUMENT if document else RANGES):
            # TextPattern moves in graphemes. Captured offsets are UTF-16.
            def units(part):
                return len(part) - part.count("\u0301")
            field.select(units(text[:start]), text[start:end], units(text[start:end]))
            assert frame(name) == hwnd
            results[name] = field.read()
            (out / "selections.json").write_text(json.dumps(results, indent=2) + "\n")


def mask(path, controls, label):
    # TextPattern coordinates are relative to the Edit control. Its bounds
    # can be inset from the visible border by a different amount at each DPI.
    [rect] = [c["rect"] for c in controls if c["role"] == "Edit" and c["name"] == label]
    x, y, width, height = map(round, rect)
    with Image.open(path) as image:
        assert 0 <= x < x + width <= image.width and 0 <= y < y + height <= image.height, rect
        crop = np.array(image.convert("RGB"), dtype=np.int16)[y:y + height, x:x + width]
    return np.max(abs(crop - (186, 214, 251)), axis=2) < 10


def highlights(path, controls):
    # Scan the full line to catch extra highlights between selected fragments.
    columns = np.flatnonzero(mask(path, controls, "Trail name").sum(axis=0) >= 3)
    return [(int(part[0]), int(part[-1]) + 1)
            for part in np.split(columns, np.flatnonzero(np.diff(columns) > 1) + 1) if len(part)]


def check(out):
    results = json.loads((out / "selections.json").read_text())
    states = json.loads((out / "observations.json").read_text())["states"]
    assert [s["state"] for s in states] == ["initial", *(name for name, _, _ in RANGES)]
    for (name, start, end), state in zip(RANGES, states[1:], strict=True):
        row = results[name]
        assert (row["value"], row["selected"], row["start_utf16"]) == (TEXT, TEXT[start:end], start), row
        assert row["password"] == dict(protected=True, has_text_pattern=False,
                                       has_value_pattern=False, children=0)
        rects = row["rectangles"]
        assert len(rects) == (2 if name in ("disjoint", "suffix") else 1), row
        actual = highlights(out / f"{name}.png", state["automation"]["controls"])
        expected = sorted((r["x"], r["x"] + r["w"]) for r in rects)
        assert len(actual) == len(expected) and np.allclose(actual, expected, atol=1.5), (name, actual, expected)
    xs = [results[k]["rectangles"][0]["x"] for k in ("first", "middle", "last")]
    assert xs[0] > xs[1] > xs[2], xs
    print("Six UI Automation selections matched the visible fragments.")


def check_document(out):
    results = json.loads((out / "selections.json").read_text())
    states = json.loads((out / "observations.json").read_text())["states"]
    assert [s["state"] for s in states] == ["initial", *(name for name, _, _ in DOCUMENT)]
    for (name, start, end), state in zip(DOCUMENT, states[1:], strict=True):
        row = results[name]
        assert (row["value"], row["selected"], row["start_utf16"]) == (ROUTE, ROUTE[start:end], start), row
        assert row["password"] == dict(protected=True, has_text_pattern=False,
                                       has_value_pattern=False, children=0)
        boxes = row["rectangles"]
        assert len(boxes) == (2 if name in ("mixed", "hard", "wrap") else 1), row
        assert len({r["y"] for r in boxes}) == (2 if name in ("hard", "wrap") else 1), row
        # Check every visible fragment against the actual blue pixels. Allow
        # one pixel at each rasterized edge and holes where ink covers the fill.
        blue = mask(out / f"{name}.png", state["automation"]["controls"], "Route")
        allowed = np.zeros_like(blue)
        for r in boxes:
            x, y, w, h = (round(r[key]) for key in ("x", "y", "w", "h"))
            assert 0 <= x < x + w <= blue.shape[1] and 0 <= y < y + h <= blue.shape[0], (name, r)
            allowed[max(y-1, 0):y+h+1, max(x-1, 0):x+w+1] = True
            ys, xs = np.nonzero(blue[y:y+h, x:x+w])
            assert len(xs) and xs.min() <= 1 and xs.max() >= w-2, (name, r)
            assert ys.min() <= 1 and ys.max() >= h-2, (name, r)
        assert not (blue & ~allowed).any(), (name, boxes)
    print("Five multiline selections matched painted rows, including a scroll and a combining mark.")


if __name__ == "__main__":
    output = Path(sys.argv[2])
    if sys.argv[1] != "--check-recorded":
        replay(Path(sys.argv[1]), output)
        replay(Path(sys.argv[1]), output / "document", document=True)
    check(output)
    if sys.argv[1] != "--check-recorded" or (output / "document").is_dir():
        check_document(output / "document")
