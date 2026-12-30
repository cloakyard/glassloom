"""Recheck single-move submenu capture, including changes of input ownership."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
STOPS = ("rest", "early", "edge", "settled", "leave", "key", "down", "closed")


def check(folder, theme, baseline=False):
    receipt = json.loads((folder / "events.json").read_text())
    assert receipt["dark"] == (theme == "dark") and receipt["key"] and receipt["scale"] == 2
    assert not any(receipt[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    events = receipt["events"]
    assert [row["name"] for row in events] == list(STOPS)
    assert all(row["actions"] == row["selection"] == 0 for row in events)
    frames = {}
    for name in STOPS:
        with Image.open(folder / f"{name}.png") as raw:
            assert raw.width == 1280 and raw.height in (680, 682)
            frames[name] = np.asarray(raw.convert("RGB"), dtype=np.int16)
    # Three disjoint regions inside the command panels. Stay away from
    # shadows and the top of the window, which can reflect system focus.
    expected = [0, 2 if baseline else 3, 2 if baseline else 3, 3, 2, 1, 2, 0]
    for name, depth in zip(STOPS, expected, strict=True):
        changes = abs(frames[name] - frames["rest"])
        for level, (x, y) in enumerate(((300, 393), (539, 340), (730, 455)), 1):
            delta = changes[y:y + 86, x:x + 80].mean()
            assert (delta > 5 if level <= depth else delta < 2), (folder, name, level, delta)
    # The two early stops must reproduce the full settled appearance.
    reference = frames["leave" if baseline else "settled"]
    for name in ("early", "edge"):
        assert np.array_equal(reference, frames[name]), (folder, name)
    print(folder, "panel depths", *expected, "no actions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Fresh directory with light and dark subfolders")
    args = parser.parse_args()
    for theme in ("light", "dark"):
        check(HERE / "before" / theme, theme, baseline=True)
        check((args.capture or HERE / "after") / theme, theme)


if __name__ == "__main__":
    main()
