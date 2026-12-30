"""Recheck live parent tint and disclosure placement without relaxing the tree grader."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
tree = runpy.run_path(str(ROOT / 'scripts/verify-menu-native-tree.py'))


def sample(first, child, theme):
    # The Style row has no text or pointer at x=165..180. Measure the
    # composited change from its own unhighlighted face, in captured RGB.
    assert first.shape == child.shape == (680, 1280, 3)
    assert tree["highlights"](child, 2) == [[250, 182, 96, 24]]
    def face(frame):
        return np.median(frame[324:352, 330:360], axis=(0, 1))

    tip = child[326:354, 402:482]
    mask = tip.min(axis=2) > 205 if theme == "dark" else tip.max(axis=2) < 115
    y, x = np.nonzero(mask)
    assert 10 < len(x) < 160 and np.ptp(y) >= 10
    center = 201 + (x.min()+x.max()+1)/4
    return face(child) - face(first), center


def read(theme, key):
    def image(stage):
        with Image.open(HERE / f"{theme}-{key}-{stage}.png") as im:
            assert im.size in ((1280, 680), (1280, 682))
            return np.asarray(im.convert("RGB"), dtype=np.int16)[:680]
    return sample(image("first"), image("child"), theme)


def check(theme, expected, actual):
    delta, center = actual
    sign = 1 if theme == "dark" else -1
    assert np.all(expected[0]*sign > 8)
    assert np.max(np.abs(delta-expected[0])) <= 3, (theme, delta, expected[0])
    assert abs(center - expected[1]) <= .5, (theme, center, expected[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="directory from compare-menu --tree --keyboard-navigation")
    args = parser.parse_args()
    before, after = [json.loads((HERE / f"{key}.json").read_text()) for key in ("before", "after")]
    for theme in ("light", "dark"):
        expected, previous, current = [read(theme, key) for key in ("swiftui", "before", "after")]
        assert abs(previous[1]-expected[1]) > 5
        assert np.max(abs(previous[0]-expected[0])) > 40
        check(theme, expected, current)
        for run in (before[theme], after[theme]):
            assert run["scale"] == 2 and not run["reduced"] and run["typing"] == "quartz"
            assert list(run["stages"]) == tree["STOPS"]
            for row in run["stages"].values():
                assert row["gpui"] == row["swiftui"] and tree["check_event"](row["gpui"])
                assert row["gpui_ring"] and row["swiftui_ring"]
        assert after[theme]["mean_open_rgb_mae"] < before[theme]["mean_open_rgb_mae"]
        print(theme, "parent RGB change", current[0].tolist(), "chevron center", current[1])
        if args.capture:
            pair = []
            for name in ("swiftui", "gpui"):
                _, frames = tree["load"](args.capture / theme / name, theme)
                pair.append(sample(frames["first"], frames["child"], theme))
            check(theme, *pair)


if __name__ == "__main__":
    main()
