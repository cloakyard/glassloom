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


# F6 through F8 deliver WM_DPICHANGED to the example only. F5 returns to
# the original scale. A transition re-reads the previous selection unchanged.
TRANSITIONS = [(0x75, 120), (0x76, 144), (0x77, 192), (0x74, 96)]


def cases(document, dpi):
    source = DOCUMENT if document else RANGES
    if not dpi:
        for item in source:
            yield item[0], item, None, 96
        return
    held = source[-1] if document else source[-2]
    yield "original", held, None, 96
    for key, scale in TRANSITIONS:
        yield f"{scale}-retained", held, key, scale
        if document:
            for item in DOCUMENT:
                yield f"{scale}-{item[0]}", item, None, scale


def replay(example, out, *, document=False, dpi=False):
    from desktop import desktop
    from field_provider import FieldProvider

    with desktop(example, out, arguments=["--study", "--mixed"], inspect_controls=True) as (capture, key, click, *_):
        def frame(name):
            return capture(name, "Trail notes", 1, witness_pixels=[((4, 4), (242, 244, 245))])

        hwnd = frame("initial")
        click(hwnd, 210, 146 if document else 84)
        field = FieldProvider(hwnd, "Route" if document else "Trail name", "Gate code")
        text = ROUTE if document else TEXT
        results = {}
        for name, (_, start, end), transition, _ in cases(document, dpi):
            # TextPattern moves in graphemes. Captured offsets are UTF-16.
            def units(part):
                return len(part) - part.count("\u0301")
            if transition:
                key(hwnd, transition, settle=.5)
            else:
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
    # Use the solid selection fill. At 125% the antialiased focus ring
    # also reaches (184, 208, 244) in the corners of the Edit bounds.
    return np.max(abs(crop - (186, 214, 251)), axis=2) <= 2


def check(out, *, document=False, dpi=False):
    results = json.loads((out / "selections.json").read_text())
    states = json.loads((out / "observations.json").read_text())["states"]
    sequence = list(cases(document, dpi))
    label = "Route" if document else "Trail name"
    text = ROUTE if document else TEXT
    assert [s["state"] for s in states] == ["initial", *(name for name, *_ in sequence)]
    assert len({s["window"] for s in states}) == 1, "Window was replaced"
    fragments = 0
    for (name, (kind, start, end), _, scale), state in zip(sequence, states[1:], strict=True):
        row = results[name]
        assert (row["value"], row["selected"], row["start_utf16"]) == (text, text[start:end], start), row
        assert row["password"] == dict(protected=True, has_text_pattern=False,
                                       has_value_pattern=False, children=0)
        if dpi:
            # The runner's physical monitor stays at 96 DPI. Confirm that the
            # real client changed size and that the selected control kept focus.
            assert state["dpi"] == 96 and state["size"] == [396*scale//96, 320*scale//96], (name, state)
            assert row["focus"] == label, (name, row)
        boxes = row["rectangles"]
        fragments += len(boxes)
        assert len(boxes) == (2 if kind in ("mixed", "hard", "wrap", "disjoint", "suffix") else 1), row
        assert len({r["y"] for r in boxes}) == (2 if kind in ("hard", "wrap") else 1), row
        # Check every visible fragment against the actual blue pixels. Allow
        # one pixel at each rasterized edge and holes where ink covers the fill.
        blue = mask(out / f"{name}.png", state["automation"]["controls"], label)
        allowed = np.zeros_like(blue)
        for r in boxes:
            x, y, w, h = (round(r[key]) for key in ("x", "y", "w", "h"))
            assert 0 <= x < x + w <= blue.shape[1] and 0 <= y < y + h <= blue.shape[0], (name, r)
            allowed[max(y-1, 0):y+h+1, max(x-1, 0):x+w+1] = True
            ys, xs = np.nonzero(blue[y:y+h, x:x+w])
            assert len(xs) and xs.min() <= 1 and xs.max() >= w-2, (name, r)
            assert ys.min() <= 1 and ys.max() >= h-2, (name, r)
        assert not (blue & ~allowed).any(), (name, boxes)
    if not document and not dpi:
        xs = [results[k]["rectangles"][0]["x"] for k in ("first", "middle", "last")]
        assert xs[0] > xs[1] > xs[2], xs
    if dpi:
        assert results["96-retained"]["rectangles"] == results["original"]["rectangles"]
    print(label, len(sequence), "selections matched", fragments, "visible fragments")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dpi", action="store_true", help="simulate DPI transitions in one window per control")
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("example", type=Path, nargs="?")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.check_recorded != (args.example is None):
        parser.error("supply an example executable or use --check-recorded")
    # Keep both recordings available for diagnosis if a comparison fails.
    folders = [args.output, args.output / "document"]
    if not args.check_recorded:
        for output in folders:
            replay(args.example, output, document=output != args.output, dpi=args.dpi)
    for output in folders:
        check(output, document=output != args.output, dpi=args.dpi)
