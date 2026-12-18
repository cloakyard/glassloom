"""Regrade the Metal group color change and verify the moving layer comparison."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from layer_metrics import ART, VIEWS, backdrop, field_frames
from layer_travel import OFFSETS, SCENES, load, measure
from toolbar_archive import BASE, REFLECTION, THEMES, publish, read, restore, verify_layers
from toolbar_layers import OFFSETS as ANCHORS, archive
from toolbar_motion import RIM, verify_toolbar

CURRENT = BASE/"color"


def anchors(theme, earlier, latest, travel):
    # Use the same central 80 × 72 pt crop as the moving Metal sequence.
    paper = read(ART/"rocket.png")
    bare = np.stack([backdrop(paper, step) for step in ANCHORS])
    native = field_frames(theme, "swiftui")
    reference = np.stack([[native[f"rocket-{step:02}-{order}"] for order in VIEWS[2:]]
                          for step in ANCHORS])
    old, new = [archive(folder/theme/"rocket-layers.webp", bare, None)[:, :, 2:]
                for folder in (earlier, latest)]
    np.testing.assert_array_equal(new[:, :, :, 12:156, 120:280].swapaxes(0, 1),
                                  travel[[OFFSETS.index(shift) for shift in ANCHORS]])
    views = [tiles[:, :, 12:156, 120:280] for tiles in (old[0], reference, new[0])]
    return np.concatenate(views, axis=3).reshape(-1, 480, 3)


def check(theme, before, after, earlier, latest):
    # A face adjustment must not retune the standalone outer reflection.
    for scene in ("photo", "text"):
        old, new = [read(root/theme/(scene+".webp")).reshape(65, 128, 320, 3) for root in (earlier, latest)]
        np.testing.assert_array_equal(old[:, RIM], new[:, RIM])
    for key in ("single", "crossing", "order_error", "overlap"):
        def average(report):
            return np.mean([row["default"][key] for cases in report[theme].values() for row in cases.values()])
        first, last = average(before), average(after)
        print(f"{theme} {key}: {first:.3f} → {last:.3f}")
        assert last < first, (theme, key, first, last)
    for shift in ANCHORS:
        for key in ("right_front", "left_front"):
            scores = [r[theme]["rocket"][str(shift)]["default"][key] for r in (before, after)]
            assert scores[1] < scores[0], (theme, shift, key, scores)
            print(f"  {theme} {shift} {key}: {scores[0]} → {scores[1]}")


def verify(capture):
    with TemporaryDirectory(dir=BASE if capture else None) as tmp:
        earlier, latest = [Path(tmp)/name for name in ("earlier", "latest")]
        earlier.mkdir()
        latest.mkdir()
        target = CURRENT
        if capture:
            target = Path(tmp)/"color"
            target.mkdir()
        restore(earlier, None, REFLECTION)
        restore(latest, capture, target)
        verify_toolbar(latest, check_recorded=True, with_shadow=True)
        before = verify_layers(earlier, REFLECTION/"layers.json")
        after = verify_layers(latest, target/"layers.json")
        if capture:
            shutil.copyfile(capture/"travel.json", target/"travel.json")
        motion = json.loads((target/"travel.json").read_text())
        for theme in THEMES:
            check(theme, before, after, earlier, latest)
            for scene in SCENES:
                path = Path(theme)/(scene+"-travel.webp")
                if capture:
                    shutil.copyfile(capture/path, target/path)
                frames = load(target/path)
                assert measure(frames) == motion[theme][scene]
                if scene == "rocket":
                    pixels = anchors(theme, earlier, latest, frames)
                    strip = target/theme/"compare.webp"
                    if capture:
                        Image.fromarray(pixels).save(strip, lossless=True)
                    np.testing.assert_array_equal(read(strip), pixels)
        if capture:
            publish(target, CURRENT)
    print("Verified all moving crossings, both orders and all matching SwiftUI launch positions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Validate and save a fresh Metal replay")
    verify(parser.parse_args().archive)
