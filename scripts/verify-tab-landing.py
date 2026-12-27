"""Compare a stationary Library press before and after tab redraw suppression."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def check(folder, theme, build):
    records = json.loads((folder / "conditions.json").read_text())
    states = (folder / "states.txt").read_text().splitlines()
    assert len(states) == 2 and states[0] == "rest tab=0 path= folder=0 split=all"
    assert states[1] == states[0].replace("rest", "library")
    samples = [line.split() for line in (folder / "samples.txt").read_text().splitlines()]
    assert [name for name, *_ in samples] == ["held", "library-80", "library-300", "library-500", "library-800"]
    for name, start, end in samples:
        target = 400 if name == "held" else int(name.split("-")[1])
        assert target <= float(start) <= float(end) < target + 150, name

    def bar(name):
        key = name + ".png"
        record = records[key]
        assert record["scale"] == 2 and record["applicationActive"] and record["keyWindow"]
        assert record["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
        assert not any(record[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
        with Image.open(folder / key) as image:
            assert image.size == (1240, 866)
            return np.asarray(image.convert("RGB"))[64:124, 440:800]

    start = bar("rest")
    changes = {name: int((bar(name) != start).any(axis=2).sum()) for name, *_ in samples}
    assert changes["held"] > 1000 and changes["library-80"] > 1000
    for key in ("library-300", "library-500"):
        assert (changes[key] == 0) == (build == "after"), (key, changes)
    assert changes["library-800"] == 0 and np.array_equal(bar("library"), start)
    assert all(r["os"] == records["rest.png"]["os"] for r in records.values())
    return records["rest.png"]["os"], start, changes


def verify(root):
    systems, report = set(), {}
    for theme in ("light", "dark"):
        rows = {}
        for build in ("before", "after"):
            system, plate, changes = check(root / build / theme, theme, build)
            systems.add(system)
            if build == "before":
                original = plate
            else:
                np.testing.assert_array_equal(original, plate)
            rows[build] = changes
        report[theme] = rows
    assert len(systems) == 1
    return dict(os=systems.pop(), input="Synthetic AppKit pointer down and up on selected Library",
                crop_px=[440, 64, 360, 60], changed_rgb_pixels_from_rest=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = verify(args.root)
    output = args.root / "results.json"
    if args.check_recorded:
        assert result == json.loads(output.read_text())
    else:
        output.write_text(json.dumps(result, indent=2) + "\n")
    print("Verified the stationary tab release in light and dark appearances")
