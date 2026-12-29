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
RUNS = {"stripes": ("60", "120"), "camera": ("wheel", "drag"), "brick": ("brick",)}
# Mean RGB and one-point change errors on the inner 2 pt. A separate
# limit per background keeps the textured photo from masking a regression.
RIM_LIMITS = {
    "light": {"stripes": (8.5, 3.9), "camera": (9., 2.3), "brick": (6.6, 1.5)},
    "dark": {"stripes": (9., 3.95), "camera": (10.6, 2.4), "brick": (5.5, 1.6)},
}
DISTANCE = np.hypot(np.maximum(abs(X) - 64, 0), Y) - 28
RIM = (DISTANCE >= -4) & (DISTANCE < 0)


def grid_frames(directory, theme, scene):
    last = LAST[scene]
    with Image.open(directory / theme / (scene + ".png")) as image:
        assert image.size == (2240, 80 * (last // 10 + 1))
        grid = np.asarray(image.convert("RGB")).reshape(-1, 80, 10, 224, 3)
    return grid.transpose(0, 2, 1, 3, 4).reshape(-1, 80, 224, 3)[:last+1]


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


def score(frames, native, offsets, face, *, include_rim=True):
    # The shader leaves the label to the host. Exclude all glyph strokes.
    adjacent = abs(np.diff(offsets)) == 1
    result = dict(positions=len(offsets), adjacent=int(adjacent.sum()))
    matched = frames[offsets]
    regions = {"face": face, "side": SIDE}
    if include_rim:
        regions["rim"] = RIM
    for region, mask in regions.items():
        delta = matched[:, mask].astype(np.int16) - native[:, mask]
        result[region] = mae(delta)
        result[region + "_change"] = mae(np.diff(delta, axis=0)[adjacent])
    return result


def compare(frames, theme, scene, *, include_rim=True):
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
    limits = LIMITS.copy()
    if include_rim:
        limits["rim"], limits["rim_change"] = RIM_LIMITS[theme][scene]
    for run in RUNS[scene]:
        indexes, native = recording(path / "swiftui" / run, expected, stripes)
        result = score(frames, native, indexes, face, include_rim=include_rim)
        assert result["adjacent"] >= (100 if stripes else 70), (theme, scene, run, result)
        print(theme, scene, run, result)
        for key, limit in limits.items():
            assert result[key] < limit, (theme, scene, run, key, result)
        results[run] = result
    return results


def verify(directory, check_recorded):
    path = directory / "results.json"
    expected = json.loads(path.read_text()) if check_recorded else None
    # Preserve the schema of historical Metal and WARP receipts. Fresh
    # runs always exercise the full rim, including its rounded ends.
    include_rim = expected is None or "rim" in expected["light"]["stripes"]["60"]
    results = {}
    for theme in ("light", "dark"):
        results[theme] = {}
        for scene in LAST:
            frames = grid_frames(directory, theme, scene)
            results[theme][scene] = compare(frames, theme, scene, include_rim=include_rim)
    if check_recorded:
        assert results == expected, path
    else:
        path.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    verify(args.directory, args.check_recorded)
