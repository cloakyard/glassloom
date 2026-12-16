"""Independent pixel, accessibility and callback checks for Win32 contacts.

This module deliberately has no Windows dependencies. Run it against the
archived frames on any platform with Pillow.
"""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2] / "evidence/interaction/touch/windows"
COLUMN, ROW = "Column width", "Row height"
# Expected leading sizes in logical pixels, with the focused resize axis.
SPLITS = {
    "initial": (199.5, 103.5, None),
    "outside": (199.5, 103.5, None),
    "parallel": (199.5, 103.5, None),
    "column-preview": (231.5, 103.5, COLUMN),
    "column-cancel": (199.5, 103.5, COLUMN),
    "column-limit": (287, 103.5, COLUMN),
    "column-reverse": (231.5, 103.5, COLUMN),
    "column-release": (231.5, 103.5, COLUMN),
    "row-preview": (231.5, 68.5, ROW),
    "row-escape": (231.5, 103.5, ROW),
    "row-limit": (231.5, 48, ROW),
    "row-release": (231.5, 68.5, ROW),
    "second-preview": (191.5, 68.5, COLUMN),
    "second-cancel": (231.5, 68.5, COLUMN),
    "late-release": (231.5, 68.5, COLUMN),
    "keyboard": (239.5, 68.5, COLUMN),
}

# Thumb position, committed TogglePattern value and enabled state. An
# in-progress switch drag previews one side without publishing a change.
SWITCH = {
    "initial": (False, False, True),
    "vertical": (False, False, True),
    "preview": (True, False, True),
    "reversed": (False, False, True),
    "unchanged": (False, False, True),
    "before-escape": (True, False, True),
    "escape": (False, False, True),
    "before-second": (True, False, True),
    "second-finger": (False, False, True),
    "drag-on": (True, True, True),
    "space-off": (False, False, True),
    "space-on": (True, True, True),
    "tap-off": (False, False, True),
    "before-disable": (True, False, True),
    "disabled": (False, False, False),
    "blocked": (False, False, False),
    "finish-preview": (True, False, False),
    "finish-on": (True, True, False),
    "mouse-off": (False, False, True),
    "ax-focus": (False, False, True),
    "keyboard-on": (True, True, True),
}


def rule(profile):
    # The divider is a single grey pixel, blue-grey when keyboard focus is visible.
    colors = [(229, 229, 229), (137, 186, 239)]
    positions = [i for i, rgb in enumerate(profile)
                 if any(max(abs(a-b) for a, b in zip(rgb, color)) <= 3 for color in colors)]
    assert len(positions) == 1, ("divider pixels", positions)
    return positions[0]


def check_split(stage, image, nodes):
    width, height, focus = SPLITS[stage]
    assert image.size == (448, 352)
    # Sample away from the actual contact and the center grip.
    boundaries = (rule(image.getpixel((x, 28)) for x in range(24, 424)),
                  rule(image.getpixel((48, y)) for y in range(128, 336)))
    assert set(nodes) == {COLUMN, ROW}
    for name, expected, edge, orientation, size, limits in (
        (COLUMN, width, boundaries[0], 1, [7, 88], [88, 287, 8]),
        (ROW, height, boundaries[1], 2, [400, 7], [48, 143, 8]),
    ):
        node = nodes[name]
        assert abs(expected-edge) <= .5, (stage, name, expected, edge)
        assert node["value"] == expected and node["focused"] == (name == focus), (stage, node)
        assert node["enabled"] and not node["read_only"] and node["limits"] == limits
        assert node["orientation"] == orientation and node["size"] == size and node["role"] == "splitter"
    return boundaries


def check_switch(stage, image, node):
    right, checked, enabled = SWITCH[stage]
    assert image.size == (360, 200)
    # Reduced motion leaves a white thumb over the colored track, including
    # while held. Measure its whole central span independently of UI Automation.
    span = [x for x in range(150, 210) if min(image.getpixel((x, 100))) >= 245]
    assert span and span == list(range(span[0], span[-1]+1)), (stage, "thumb", span)
    center = (span[0] + span[-1] + 1) / 2
    assert abs(center - (189 if right else 171)) <= 1, (stage, center)
    assert node["toggle"] == int(checked) and node["enabled"] == enabled, (stage, node)
    assert node["size"] == [54, 24], (stage, node)
    focused = enabled and stage not in ("initial", "vertical", "mouse-off")
    assert node["focused"] == focused, (stage, node)
    return center


def verify(root):
    for name, stages, check, data, prefix, events in (
        ("splits", SPLITS, check_split, "ranges.json", ("column ", "row "),
         ["column 231.5", "row 68.5", "column 239.5"]),
        ("switch", SWITCH, check_switch, "toggle.json", ("switch change ",),
         ["switch change " + value for value in ("true", "false", "true", "false", "true", "false", "true")]),
    ):
        folder = root / name
        readings = json.loads((folder/data).read_text())
        assert list(readings) == list(stages), (name, list(readings))
        for stage, nodes in readings.items():
            with Image.open(folder/(stage+".png")) as image:
                check(stage, image, nodes)
        log = (folder/"app.log").read_text().splitlines()
        actual = [line for line in log if line.startswith(prefix)]
        assert actual == events, (name, "callbacks", actual)
        print(name, len(readings), "matched frames and UIA states,", len(events), "callbacks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?", default=ROOT)
    verify(parser.parse_args().capture)
