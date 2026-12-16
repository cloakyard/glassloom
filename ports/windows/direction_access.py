"""Check logical text and painted mixed-direction selection through UI Automation."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from desktop import desktop
from field_provider import FieldProvider


def replay(example, out):
    with desktop(example, out, arguments=["--study", "--mixed"]) as (capture, _, click, *_):
        def frame(name):
            return capture(name, "Trail notes", 1, witness_pixels=[((4, 4), (242, 244, 245))])

        hwnd = frame("initial")
        click(hwnd, 210, 84)
        field = FieldProvider(hwnd, "Trail name", "Gate code")
        text = "A אבג B"
        results = {}
        for name, start, end in [("first", 2, 3), ("middle", 3, 4), ("last", 4, 5),
                                 ("word", 2, 5), ("disjoint", 0, 3), ("suffix", 4, 7)]:
            field.select(start, text[start:end], end - start)
            assert frame(name) == hwnd
            row = field.read()
            results[name] = row
            (out / "selections.json").write_text(json.dumps(results, indent=2) + "\n")
            assert (row["value"], row["selected"], row["start_utf16"]) == (text, text[start:end], start), row
            assert row["password"] == dict(protected=True, has_text_pattern=False,
                                           has_value_pattern=False, children=0)
            rects = row["rectangles"]
            assert len(rects) == (2 if name in ("disjoint", "suffix") else 1), row
            # Look across the entire line so an extra highlight in the gap
            # fails even when both endpoints of the range are correct.
            with Image.open(out / f"{name}.png") as image:
                crop = np.array(image.convert("RGB"), dtype=np.int16)[74:94, 20:376]
            columns = np.flatnonzero((np.max(abs(crop - (186, 214, 251)), axis=2) < 10).sum(axis=0) >= 3)
            actual = [(part[0], part[-1]+1) for part in np.split(columns, np.flatnonzero(np.diff(columns)>1)+1)
                      if len(part)]
            expected = sorted((r["x"], r["x"] + r["w"]) for r in rects)
            assert len(actual) == len(expected) and np.allclose(actual, expected, atol=1.5), (name, actual, expected)
        xs = [results[k]["rectangles"][0]["x"] for k in ("first", "middle", "last")]
        assert xs[0] > xs[1] > xs[2], xs
        print("Six UI Automation selections matched the visible fragments.")


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
