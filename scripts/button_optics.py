"""Compare 2× button readbacks to matching positions in native SwiftUI recordings."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from button_scroll_metrics import SIDE, X, Y, mae, positions_for, reference
from toolbar_metrics import recorded_frames

ROOT = Path(__file__).resolve().parents[1]
SCROLL = ROOT / "evidence/interaction/button/scroll"
LAST = {"stripes": 384, "camera": 48, "brick": 48}
LIMITS = {"face": 7., "face_change": 2.7, "side": 8., "side_change": 1.5}


def recording(folder, expected, display):
    timeline = json.loads((folder / "timeline.json").read_text())
    assert timeline["scale"] == 2 and timeline["key"] and not timeline["increaseContrast"]
    count = len(timeline["display_ms" if display else "frames_ms"])
    raw = recorded_frames(folder / "display" if display else folder, count,
                          compact=True, dimensions=(224, 80))
    positions, _ = positions_for(raw, expected, folder)
    # Only first presentations of new positions are comparable. Preserve
    # missing positions and both legs of a reversal in the native sequence.
    changed = np.flatnonzero(np.diff(positions)) + 1
    assert positions[0] == 0
    if display:
        assert positions[-1] == 384 and np.all(np.diff(positions) >= 0)
    else:
        turn = positions.argmax()
        assert positions[turn] == 48 and positions[-1] == 0
        assert np.all(np.diff(positions[:turn+1]) >= 0) and np.all(np.diff(positions[turn:]) <= 0)
    return positions[changed], raw[changed]


def score(frames, native, offsets, face):
    # The shader leaves the label to the host. Exclude all glyph strokes.
    adjacent = abs(np.diff(offsets)) == 1
    result = dict(positions=len(offsets), adjacent=int(adjacent.sum()))
    matched = frames[offsets]
    for region, mask in (("face", face), ("side", SIDE)):
        delta = matched[:, mask].astype(np.int16) - native[:, mask]
        result[region] = mae(delta)
        result[region + "_change"] = mae(np.diff(delta, axis=0)[adjacent])
    return result


def compare(frames, theme, scene):
    expected = reference(scene)
    offsets, _ = positions_for(frames, expected, scene)
    np.testing.assert_array_equal(offsets, np.arange(LAST[scene] + 1))
    stripes = scene == "stripes"
    path = SCROLL / ("paired/stripes" if stripes else "exposure/photos") / theme
    face = (abs(X) < 72) & (abs(Y) < 21)
    for app in ("swiftui", "gpui"):
        with Image.open(path / app / "enabled.crop.png") as enabled, Image.open(path / app / "disabled.crop.png") as disabled:
            face &= (np.asarray(enabled.convert("RGB")) == np.asarray(disabled.convert("RGB"))).all(-1)
    assert face.sum() > 2500
    results = {}
    runs = {"stripes": ("60", "120"), "camera": ("wheel", "drag"), "brick": ("brick",)}
    for run in runs[scene]:
        indexes, native = recording(path / "swiftui" / run, expected, stripes)
        result = score(frames, native, indexes, face)
        assert result["adjacent"] >= (100 if stripes else 70), (theme, scene, run, result)
        print(theme, scene, run, result)
        for key, limit in LIMITS.items():
            assert result[key] < limit, (theme, scene, run, key, result)
        results[run] = result
    return results


def verify(directory, check_recorded):
    results = {}
    for theme in ("light", "dark"):
        results[theme] = {}
        for scene, last in LAST.items():
            with Image.open(directory / theme / (scene + ".png")) as image:
                assert image.size == (2240, 80 * (last // 10 + 1))
                grid = np.asarray(image.convert("RGB")).reshape(-1, 80, 10, 224, 3)
            frames = grid.transpose(0, 2, 1, 3, 4).reshape(-1, 80, 224, 3)[:last+1]
            results[theme][scene] = compare(frames, theme, scene)
    path = directory / "results.json"
    if check_recorded:
        assert results == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    verify(args.directory, args.check_recorded)
