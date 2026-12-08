"""Regrade the SwiftUI, GPUI and Linux checkbox replays, including held frames."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/checkbox"
HELD = ["pressed", "outside", "mixed-down", "mixed-out", "mixed-back"]
LINUX = {
    "off": 0, "pressed": 0, "outside": 0, "cancel": 0, "on": 1, "off-again": 0,
    "mixed": 2, "mixed-down": 2, "mixed-out": 2, "mixed-back": 2, "mixed-release": 1,
    "reverse": 2, "reverse-release": 1, "ax": 2, "ax-release": 1, "focus": 2,
    "space": 1, "disabled": 2, "blocked": 2, "label": 2, "label-release": 1,
}


def expected(navigation, disabled_space):
    after = 7 + int(navigation)
    final = after + int(disabled_space)
    return {
        "off": (0, 0), "cancel": (0, 0), "on": (3, 2), "off-again": (0, 4),
        "mixed": (1, 4), "mixed-release": (3, 5), "reverse": (2, 5), "reverse-release": (3, 6),
        "ax": (1, 6), "ax-release": (3, 7), "mixed-again": (2, 7), "focus": (2, 7),
        "space": (3 if navigation else 2, after), "disabled": (1, after),
        "disabled-ax": (1, after), "disabled-click": (1, after),
        "blocked": (3 if disabled_space else 1, final),
        "disabled-off": (0, final), "disabled-on": (3, final),
        "plum-off": (0, final), "plum-on": (3, final), "plum-mixed": (1, final),
    }


def crop(folder, phase, scale, button=False):
    with Image.open(folder / f"{phase}.png") as image:
        height = {"gpui": 341, "swiftui": 340}.get(folder.name, 200)
        assert image.size == (360*scale, height*scale), (folder, phase, image.size)
        x, y = image.width//2, image.height//2
        r = scale*(56 if button else 14)
        profile = image.info.get("icc_profile")
        tile = image.crop((x-r, y-r, x+r, y+r)).convert("RGB")
        if profile:
            tile = ImageCms.profileToProfile(tile, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                             ImageCms.createProfile("sRGB"))
        return np.asarray(tile, dtype=float)


def face(tile):
    s = len(tile)//28
    return tile[6*s:-6*s, 6*s:-6*s]


def ring(tile):
    s = len(tile)//28
    return bool(np.max(abs(tile[14*s, 4*s]-tile[0, 0])) > 15)


def visible(tile, name, scale, wayland):
    # Sway keeps the cursor sprite on screen during a held press. Its hotspot
    # starts one point left of center and extends down and right.
    mask = np.ones(tile.shape[:2], dtype=bool)
    if wayland and name in ("pressed", "mixed-down", "mixed-back"):
        r = len(tile)//2
        mask[r:, r-scale:] = False
    return mask


def gestures(frames, theme, scale, wayland=False):
    sign = 1 if theme == "dark" else -1
    for start, end in [("off", "pressed"), ("mixed", "mixed-down")]:
        # Sample the flat fill, away from both the mark and the curved corners.
        def patch(phase):
            return face(frames[phase])[2*scale:4*scale, 5*scale:10*scale]
        assert sign*(patch(end)-patch(start)).mean() > 6, (theme, end)
    for first, again in [("off", "outside"), ("off", "cancel"), ("mixed", "mixed-out"),
                         ("mixed-down", "mixed-back")]:
        assert abs(frames[first]-frames[again]).mean() < 1, (first, again)
    for name in ["off", "pressed", "mixed", "mixed-down", "mixed-back", "on"]:
        tile = frames[name]
        # The entire face stays at 16 pt. Check both axes, including held frames.
        if not ring(tile):
            y, x = np.where((abs(tile-tile[0, 0]).max(axis=2) > 6) & visible(tile, name, scale, wayland))
            assert (x.min(), y.min(), x.max()+1, y.max()+1) == (6*scale, 6*scale, 22*scale, 22*scale), name


BUTTON_HELD = ["on-down", "on-out", "on-back"]


def button_role_frames(frames, theme, scale):
    """Check the glass and accent independently of the platform font."""
    sign = 1 if theme == "dark" else -1
    for start, end in [("off", "pressed"), ("mixed", "mixed-down"), ("on", "on-down")]:
        def sample(phase):
            return frames[phase][51*scale:61*scale, 17*scale:21*scale]
        assert sign*(sample(end)-sample(start)).mean() > 6, (theme, end)
    for first, again in [("off", "mixed"), ("off", "reverse"), ("off", "outside"),
                         ("off", "cancel"), ("mixed", "mixed-out"), ("mixed-down", "mixed-back"),
                         ("on", "on-out"), ("on-down", "on-back"), ("on", "mixed-release")]:
        assert abs(frames[first]-frames[again]).mean() < 1, (first, again)
    assert abs(sample("on")-sample("off")).mean() > 30

    def focused(name):
        tile = frames[name]
        return bool(abs(tile[42*scale, 36*scale]-tile[0, 0]).max() > 15)
    # Both retain the visible focus ring after becoming disabled, even
    # though SwiftUI stops reporting AXFocused on the disabled element.
    assert focused("focus") == focused("space") == focused("disabled")
    return focused("focus")


def button_errors(frames, references, scale, wayland=False):
    """Central 88 × 24 pt, two glass samples and the horizontal highlights."""
    y, x = (np.indices((112*scale, 112*scale))+.5)/scale-56
    masks = {
        "face": (abs(x) < 44) & (abs(y) < 12),
        "fill": (abs(x) > 35) & (abs(x) < 40) & (abs(y) < 7),
        "rim": (abs(x) < 32) & (abs(y) >= 11) & (abs(y) < 12),
    }
    result = {}
    for phase, reference in references.items():
        if scale == 1:
            reference = reference.reshape(112, 2, 112, 2, 3).mean(axis=(1, 3))
        visible = np.ones_like(x, dtype=bool)
        if wayland and phase in ("pressed", "mixed-down", "mixed-back", "on-down", "on-back"):
            visible &= ~((x >= -1) & (x < 14) & (y >= 0))
        error = abs(frames[phase]-reference)
        scores = {key: round(float(error[mask & visible].mean()), 3) for key, mask in masks.items()}
        assert scores["fill"] < 8 and scores["rim"] < 28, (phase, scores)
        result[phase] = scores
    return result


def mac(folder, theme, button=False):
    frames = {}
    for source in ("swiftui", "gpui"):
        d = folder/source
        data = json.loads((d/"input.json").read_text())
        assert data["scale"] == 2 and data["dark"] == (theme == "dark"), d
        assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency")), d
        assert data.get("buttonStyle", False) == button, d
        nav = data["keyboardNavigation"]
        # On this Mac a focused SwiftUI checkbox still accepts Space after
        # disablement. Preserve that observation separately from our contract.
        disabled_space = nav and source == "swiftui" and data["states"]["blocked"]["mask"] == 3
        states = expected(nav, disabled_space)
        # The first navigation-off baseline grouped the three disabled
        # inputs. The follow-up with navigation on isolates each one.
        if not button and not nav and "disabled-ax" not in data["states"]:
            del states["disabled-ax"], states["disabled-click"]
        assert data["states"] == {k: dict(mask=m, changedItems=n) for k, (m, n) in states.items()}, d
        if source == "swiftui":
            native = data
        else:
            assert native["states"].keys() == data["states"].keys()
            assert {k: v for k, v in native.items() if k != "states"} == {
                k: v for k, v in data.items() if k != "states"}, d
        for name, value in dict(off=0, on=1, mixed=2, ax=2, focus=2, disabled=2).items():
            nodes = json.loads((d/f"check-{name}-ax.json").read_text())
            node, = [n for n in nodes if n["name"] == "Soundings"]
            assert node["role"] == "AXCheckBox" and node.get("subrole") == ("AXToggle" if button else None), node
            assert node["value"] == value and node["enabled"] == (name != "disabled"), node
            retains_focus = button and source == "gpui"
            assert node.get("focused", False) == (nav and (name != "disabled" or retains_focus)), (d, name, node)
        held = HELD + BUTTON_HELD if button else HELD
        tiles = {k: crop(d, k, 2, button) for k in [*states, *held]}
        if button:
            assert button_role_frames(tiles, theme, 2) == nav, d
        else:
            gestures(tiles, theme, 2)
            assert ring(tiles["focus"]) == nav and ring(tiles["space"]) == nav
        for name in ("disabled-ax", "disabled-click", "blocked"):
            if name not in states:
                continue
            match = "disabled-on" if name == "blocked" and disabled_space else "disabled"
            assert abs(tiles[match]-tiles[name]).mean() < 1, (d, name)
        frames[source] = tiles
    swift, rust = frames.values()
    differences = [k for k in states if native["states"][k]["mask"] != data["states"][k]["mask"]]
    if button:
        scores = button_errors(rust, {k: v for k, v in swift.items() if k not in differences}, 2)
        assert max(row["face"] for row in scores.values()) < 16, scores
        return dict(os=data["os"], keyboardNavigation=nav, swiftui=native["states"], gpui=data["states"],
                    selectionDifferences=differences, axChecks=6, errors=scores)
    errors = {k: round(float(abs(face(swift[k])-face(rust[k])).mean()), 3) for k in swift if k not in differences}
    ring_diff = [k for k in swift if ring(swift[k]) != ring(rust[k])]
    assert set(ring_diff) <= {"disabled", "disabled-ax", "disabled-click", "disabled-off", "disabled-on", "blocked",
                              "plum-off", "plum-mixed", "plum-on"}, ring_diff
    # Keep unlike focus treatments in the report without mixing them into
    # the equal-state color comparison.
    unmatched = {k: errors.pop(k) for k in ring_diff if k in errors}
    assert max(errors.values()) < 6, errors
    return dict(os=data["os"], keyboardNavigation=nav, swiftui=native["states"], gpui=data["states"],
                selectionDifferences=differences, axChecks=6,
                faceMeanAbsoluteError=errors, ringPresenceDifferences=ring_diff, differentRingError=unmatched,
                focusCropError=round(float(abs(swift["focus"]-rust["focus"]).mean()), 3))


def linux(folder, theme, backend, scale, button=False):
    data = json.loads((folder/"input.json").read_text())
    assert data["backend"] == backend and data["scale"] == scale
    assert (data["role"], data["name"]) == ("toggle button" if button else "check box", "Soundings")
    expected_states = LINUX.copy()
    if button:
        expected_states.update(dict.fromkeys(BUTTON_HELD, 1))
        expected_states.update({"disabled-on": 1, "disabled-off": 0})
    assert data["states"].keys() == expected_states.keys()
    focused = {"focus", "space"}
    if button:
        focused.update(("disabled", "blocked", "disabled-on", "disabled-off", "label", "label-release"))
    for name, value in expected_states.items():
        enabled = not name.startswith("disabled") and name != "blocked"
        assert data["states"][name] == dict(checked=value == 1, mixed=value == 2, enabled=enabled,
                                            click=enabled, focused=name in focused), (folder, name)
    changes = (folder/"changes.txt").read_text().splitlines()
    assert changes == ["checkbox change " + v for v in ["true", "false"] + ["true"]*5], changes
    tiles = {k: crop(folder, k, scale, button) for k in expected_states if not k.startswith("label")}
    adapter, = [line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                if "deviceName" in line]
    if button:
        assert button_role_frames(tiles, theme, scale)
        assert abs(tiles["disabled"]-tiles["blocked"]).mean() < 1
        reference = ARCHIVE.parent/"toggle-button"/theme/"swiftui"
        refs = {k: crop(reference, {"focus": "mixed", "space": "on"}.get(k, k), 2, True) for k in tiles}
        scores = button_errors(tiles, refs, scale, backend == "wayland")
        return dict(adapter=adapter, heldCursorMasked=backend == "wayland", states=data["states"],
                    callbacks=len(changes), errors=scores)
    gestures(tiles, theme, scale, backend == "wayland")
    assert abs(tiles["disabled"]-tiles["blocked"]).mean() < 1
    assert ring(tiles["focus"]) and ring(tiles["space"]) and not ring(tiles["disabled"])
    errors = {}
    for name, tile in tiles.items():
        phase = {"focus": "mixed", "space": "on"}.get(name, name)
        reference = face(crop(ARCHIVE/theme/"swiftui", phase, 2))
        if scale == 1:
            reference = reference.reshape(16, 2, 16, 2, 3).mean(axis=(1, 3))
        mask = visible(face(tile), name, scale, backend == "wayland")
        errors[name] = round(float(abs(face(tile)-reference)[mask].mean()), 3)
    assert max(errors.values()) < 8, (folder, errors)
    return dict(adapter=adapter, heldCursorMasked=backend == "wayland", states=data["states"],
                callbacks=len(changes), faceMeanAbsoluteError=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--button", action="store_true")
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--require-navigation", action="store_true")
    args = parser.parse_args()
    d = args.folder
    if args.linux:
        results = {f"{b}-{s}": linux(d/f"{b}-{s}", args.linux, b, s, args.button)
                   for b in ("x11", "wayland") for s in (1, 2)}
    else:
        results = {theme: mac(d/theme, theme, args.button) for theme in ("light", "dark")}
        assert results["light"]["keyboardNavigation"] == results["dark"]["keyboardNavigation"]
        if args.require_navigation:
            assert results["light"]["keyboardNavigation"], "Keyboard Navigation was not active"
    output = d/"results.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == results, output
    else:
        output.write_text(json.dumps(results, indent=2) + "\n")
    for name, run in results.items():
        count = len(run["states"] if args.linux else run["gpui"])
        if args.button:
            peaks = {part: max(row[part] for row in run["errors"].values()) for part in ("face", "fill", "rim")}
            print(f"Toggle button {name}: {count} states, peak MAE {peaks}")
        else:
            worst = max(run["faceMeanAbsoluteError"].values())
            print(f"Checkbox {name}: {count} states, worst matched face MAE {worst}")
        if run.get("selectionDifferences"):
            print("Different SwiftUI and Glassloom selections:", run["selectionDifferences"])


if __name__ == "__main__":
    main()
