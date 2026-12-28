"""Compare desktop menu tracking, actions, focus, colors and live accessibility trees."""
import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
WINDOWS = runpy.run_path(str(HERE / "verify-windows-overlays.py"))
MENU = WINDOWS["MENU"]
TREE = runpy.run_path(str(HERE / "verify-menu-tree.py"))
ROOT = HERE.parent / "evidence/interaction/menu"
RECORDED = HERE.parent / "evidence/verification/menu-desktop"
COMMANDS = WINDOWS["COMMANDS"]
CLIENT = ["client-open", "client-focus", "client-return", "client-reopen", "client-choose"]
STOPS = [*MENU["STOPS"], *CLIENT]
ROWS = dict(zip(COMMANDS, (122, 146, 170, 205), strict=True))
read = WINDOWS["read"]


def pack(raw, destination):
    """Preserve every screen and log. Equal frames share a tile in the stack."""
    folder, desktop = destination.parent, destination.name
    folder.mkdir(exist_ok=True, parents=True)
    data = read(raw/"tracking.json")
    data["trace"] = (raw/"window.log").read_text().splitlines()
    data["adapter"] = [line.strip() for line in (raw/"vulkan.txt").read_text().splitlines()
                       if line.strip().startswith(("deviceName", "driverInfo"))]
    tiles = {}
    for stage, row in data["steps"].items():
        with Image.open(raw/f"{stage}.png") as image:
            image = image.convert("RGB")
            assert image.size == (360*data["scale"], 340*data["scale"])
            digest = sha256(image.tobytes()).hexdigest()
            tiles.setdefault(digest, np.asarray(image))
            row["rgb"] = digest
    Image.fromarray(np.vstack(list(tiles.values()))).save(folder/f"{desktop}.png")
    (folder/f"{desktop}.json").write_text(json.dumps(data, separators=(",", ":"))+"\n")


def check_tree(stage, row, expected):
    assert row["status"] == expected["receipt"], (stage, row["status"])
    controls = row["controls"]
    target, name = expected["focus"]
    role = {"Menu": "menu", "MenuItem": "menu item", "Button": "button"}[target]
    order = [("button", "Layers")]
    if role != "button":
        order += [("menu", "Layers"), *(("menu item", label) for label in COMMANDS)]
    assert [(c["role"], c["name"]) for c in controls] == order, stage
    for c in controls:
        label = c["name"]
        focused = (c["role"], label) == (role, name)
        assert c["focused"] == focused and c["selected"] == (focused and role == "menu item"), (stage, c)
        if c["role"] != "menu":
            enabled = label != "Currents"
            assert c["enabled"] == c["sensitive"] == enabled, (stage, label)
            assert c["actions"] == (["click"] if enabled else []), (stage, label)
        if c["role"] == "menu item":
            assert c["rect"] == [134, ROWS[label]-12, 123, 24], (stage, label)
        elif c["role"] == "button":
            assert c["rect"] == [134, 78, 92, 24], stage
        else:
            assert c["rect"] == [129, 105, 133, 117], stage
    return role != "button"


def check_frame(stage, image, rest, expected, opened):
    # All measurements are in points, with 2x RGB samples area averaged.
    r, g, b = np.median(image[76, 145:208], axis=0)
    assert b-r > 80 and b-g > 28, (stage, "focus ring")
    changed = abs(image-rest)[110:220, 138:250].max(2) > 45
    # The Wayland cursor alone can change a few pixels after dismissal.
    assert (changed.sum() > 800) == opened, (stage, "visible panel", changed.sum())
    box = WINDOWS["highlight"](image)
    if expected["highlight_pt"] is None:
        assert box is None, (stage, "stale highlight")
        return
    assert box, (stage, "missing highlight")
    # Check the painted row against both the AT-SPI rect and the native stop.
    center = ROWS[expected["focus"][1]]
    assert box == [134, center-12, 123, 24], (stage, box)
    for target in (expected["highlight_pt"], expected.get("swiftui_highlight_pt", box)):
        assert target[3] == 24 and target[1]+12 == center, (stage, target)


def grade_linux(path, theme, windows, native):
    backend, scale = path.name.split("-")
    scale = int(scale)
    data = read(path.with_suffix(".json"))
    assert (data["backend"], data["scale"], data["appearance"]) == (backend, scale, theme)
    assert any("llvmpipe" in line for line in data["adapter"])
    trace = data["trace"]
    assert "glass-ready true" in trace and f"glass-target {360*scale}x{340*scale} direct=true" in trace
    values = [l.removeprefix("menu state ") for l in trace if l.startswith("menu state ")]
    expected = windows["results"]
    assert [v for v, _ in groupby(values)] == [v for v, _ in groupby(expected[s]["receipt"] for s in STOPS)]
    assert list(data["steps"]) == STOPS
    digests = list(dict.fromkeys(r["rgb"] for r in data["steps"].values()))
    atlas = TREE["read"](path.with_suffix(".png"))
    assert atlas.shape == (340*scale*len(digests), 360*scale, 3)
    frames = {}
    for digest, raw in zip(digests, np.vsplit(atlas, len(digests)), strict=True):
        assert sha256(raw.tobytes()).hexdigest() == digest
        frames[digest] = raw.reshape(340, scale, 360, scale, 3).mean(axis=(1, 3))
    rest = frames[data["steps"]["rest"]["rgb"]]
    assert (rest[78:102, 134:226].max() > 230) == (theme == "dark"), (path, "appearance")
    errors = []
    for stage, row in data["steps"].items():
        opened = check_tree(stage, row, expected[stage])
        image = frames[row["rgb"]]
        check_frame(stage, image, rest, expected[stage], opened)
        if stage in MENU["OPEN"]:
            errors.append(WINDOWS["mean_error"](abs(image-native[stage]), [131, 105, 126, 117]))
    return dict(os=data["os"], machine=data["machine"], states=len(STOPS),
                triggerMAE=WINDOWS["mean_error"](abs(rest-native["rest"]), [128, 73, 104, 32]),
                meanOpenPanelMAE=round(float(np.mean(errors)), 3), maxOpenPanelMAE=max(errors))


def verify(output, capture=None):
    result = {}
    tree = ROOT/"tree/previews"
    for theme in ("light", "dark"):
        # Validate the Windows UIA results and SwiftUI keyboard, pointer and
        # hold receipts from the source events and PNGs before comparing Linux.
        windows = WINDOWS["menu"](ROOT/"windows"/theme, theme)
        assert windows == read(ROOT/"windows"/theme/"results.json")
        assert windows["matched_states"] == 30 and windows["max_highlight_center_error_pt"] == 0
        assert TREE["grade_windows"](tree/"windows"/theme, theme, previews=True)
        native = {s: WINDOWS["native_rgb"](ROOT/theme/"swiftui", s) for s in MENU["STOPS"]}
        linux = {}
        for desktop in TREE["DESKTOPS"]:
            path = output/theme/desktop
            if capture:
                pack(capture/theme/desktop, path)
            linux[desktop] = grade_linux(path, theme, windows, native)
            folder = tree/"linux"/theme
            TREE["grade"](folder, desktop, theme, read(folder/f"{desktop}.json"), previews=True)
        result[theme] = dict(swiftui=windows["swiftui_os"], linux=linux,
                             windowsPanelMAE=windows["mean_open_panel_rgb_mae"])
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="both Linux appearance directories")
    args = parser.parse_args()
    target = args.capture/"tracking" if args.capture else RECORDED
    result = verify(target, args.capture)
    if args.capture:
        (target/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    else:
        assert result == read(target/"results.json")
    print("Layers · 300 SwiftUI comparisons, 50 desktop client steps and 190 nested menu checks")
