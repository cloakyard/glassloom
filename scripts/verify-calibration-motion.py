"""Measure one paused 2× calibration window against its two archived Mac frames."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

from switch_recording import edge_error, rim
from toolbar_metrics import recorded_frames

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "evidence/interaction/slider/motion"
STUDY = HERE.parent / "evidence/linux/calibration/motion"
SWITCH = HERE.parent / "evidence/interaction/switch/interruptions"
SWITCH_STUDY = STUDY.parent / "switch"
thumb_row = runpy.run_path(str(HERE / "verify-slider-motion.py"))["thumb_row"]


def lanes(window, *, switch=False):
    # The left column has a fixed 24 pt inset. Locate the three bands
    # from the blue track and teal paper so font metrics can move them vertically.
    width, height = (160, 104) if switch else (400, 80)
    column = window[:, 48:48 + width]
    if column.shape[1] != width:
        raise ValueError("Expected the full 2× calibration window")
    r, g, b = column[:, 1 if switch else 6].astype(int).T
    rows = np.flatnonzero((b - r > 50) & (g - r > 30))
    bands = [column[band[0]:band[-1] + 1] for band in np.split(rows, np.where(np.diff(rows) > 1)[0] + 1)
             if len(band) == height]
    if len(bands) != 3:
        raise ValueError("Expected three unobscured 2× motion rows. Capture the client area at native size.")
    return bands


def matching_frames(folder, tile, *, compact=False):
    count = len(json.loads((folder / "timeline.json").read_text())["frames_ms"])
    frames = recorded_frames(folder, count, compact=compact, dimensions=tile.shape[1::-1])
    # Several consecutive presentations can have the same pixels.
    matches = [i + 1 for i, frame in enumerate(frames) if np.array_equal(frame, tile)]
    if not matches:
        raise ValueError(f"No exact {folder.name} frame in {folder.parent.name}. Check scale, crop and color conversion.")
    return matches


def switch_section(tile, *, live=False):
    white = np.flatnonzero(tile[52].min(axis=1) > 235)
    if len(white):
        if 60 <= len(white) <= 68:
            return dict(feature="white", width_pt=len(white) / 2,
                        center_pt=float((white[0] + white[-1] + 1 - 160) / 4))
    else:
        try:
            center, span = rim(tile)
        except AssertionError:
            return dict(feature="unavailable")
        # Keep the matching 2× Mac bounds in sync with calibration/atlas.rs.
        if 47 <= span <= 56 or (live and 28 <= span <= 74):
            return dict(feature="rim", width_pt=span, center_pt=center)
    return dict(feature="unavailable")


def settled_lift(folder, matches, right):
    # The white-to-glass transition takes 205 ms. A passing span alone could
    # also come from a moving thumb as it crosses an endpoint.
    info = json.loads((folder / "timeline.json").read_text())
    times = [info["frames_ms"][i - 1] for i in matches]
    names = {"lift-on"} if right else {"lift", "lift-again"}
    return any(event["ms"] + 205 <= t <= event["end"]
               for event in info["events"] if event["name"] in names for t in times)


def read_tiles(path, switch):
    with Image.open(path) as image:
        return lanes(np.asarray(image.convert("RGB")), switch=switch)


def measure(path, appearance, study="slider", *, held=False):
    switch = study != "slider"
    if held and study != "switch":
        raise ValueError("Held color scores require a standard switch recording")
    archive = SWITCH / ("reduced" if study == "reduced-switch" else "standard") if switch else ARCHIVE
    tiles = read_tiles(path, switch)
    result = {}
    for label, tile in zip(("swiftui", "gpui", "live"), tiles, strict=True):
        if switch:
            row = switch_section(tile, live=label == "live")
        else:
            # Edited growth and stretch can exceed the native study's 15–35 pt range.
            options = {"width_limits": (12, 42)} if label == "live" else {}
            width, center = thumb_row(tile[32], **options)
            row = {"width_pt": width, "center_pt": center}
        if label != "live":
            row["matching_frames"] = matching_frames(archive / appearance / label, tile, compact=switch)
        if label != "swiftui":
            native = result["swiftui"]
            if row.get("feature") == native.get("feature") and "width_pt" in row:
                for field in ("width", "center"):
                    row[field + "_delta_pt"] = row[field + "_pt"] - native[field + "_pt"]
        result[label] = row
    if held:
        # A fixed capsule mask is meaningful only for the lifted, settled switch.
        right = result["swiftui"].get("center_pt", 0) > 0
        for row in result.values():
            if (row["feature"] != "rim" or abs(row["center_pt"] - (9 if right else -9)) > 1
                    or not 48 <= row["width_pt"] <= 53):
                raise ValueError("Expected three settled 52 × 32 pt lenses at the same end of the track")
        for label in ("swiftui", "gpui"):
            if not settled_lift(archive / appearance / label, result[label]["matching_frames"], right):
                raise ValueError("Pause during a settled lift before the first drag")
        for label, tile in zip(("gpui", "live"), tiles[1:], strict=True):
            result[label]["color_mae_255"] = edge_error(tiles[0], tile, right)
    return result


def recorded_switch():
    cases = {}
    for name in ("light", "edited", "reduced", "dark", "dark-reduced",
                 "light-held", "light-finish", "dark-held", "dark-finish"):
        theme = "dark" if name.startswith("dark") else "light"
        study = "reduced-switch" if name.endswith("reduced") else "switch"
        cases[name] = measure(SWITCH_STUDY / f"{name}.png", theme, study,
                              held=name.endswith(("-held", "-finish")))
    for before, after in (("light", "edited"), ("light-held", "light-finish"), ("dark-held", "dark-finish")):
        a, b = (read_tiles(SWITCH_STUDY / f"{name}.png", True) for name in (before, after))
        changes = [int(np.any(x != y, axis=2).sum()) for x, y in zip(a, b, strict=True)]
        assert changes[:2] == [0, 0] and changes[2] > 0, (before, after, changes)
        cases[after]["changed_live_pixels"] = changes[2]
    assert cases["light"]["live"]["width_pt"] < cases["edited"]["live"]["width_pt"]
    return cases


def recorded():
    cases = {name: measure(STUDY / f"{name}.png", "dark" if name == "dark" else "light")
             for name in ("light", "edited", "dark")}
    for lane in ("swiftui", "gpui"):
        assert cases["light"][lane] == cases["edited"][lane], "Reference changed during the edit"
    assert cases["light"]["live"]["center_pt"] == cases["edited"]["live"]["center_pt"]
    assert cases["light"]["live"]["width_pt"] < cases["edited"]["live"]["width_pt"]
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="full-size PNG of the paused motion view")
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--appearance", choices=("light", "dark"), default="light")
    parser.add_argument("--study", choices=("slider", "switch", "reduced-switch"), default="slider")
    parser.add_argument("--held", action="store_true", help="score colors on a settled, lifted switch")
    args = parser.parse_args()
    if args.check_recorded:
        results = recorded()
        assert results == json.loads((STUDY / "results.json").read_text()), "Recorded slider measurements changed"
        assert recorded_switch() == json.loads((SWITCH_STUDY / "results.json").read_text()), "Recorded switch measurements changed"
        print("Passed slider and switch edits, both appearances, reduced travel and held switch colors")
    else:
        print(json.dumps(measure(args.capture, args.appearance, args.study, held=args.held), indent=2))
