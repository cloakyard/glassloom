"""Check link routing, focus and ink alongside the three SwiftUI label presentations."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/links"
TITLES = ["Field notes", "Bookmarks", "Downloads", "Favorites"]
FIRST = "https://example.invalid/notes"
SECOND = "https://example.invalid/second?view=map#top"
STEPS = ("rest hover held outside cancel back release beyond labels first-ax focus space return "
         "disabled disabled-ax disabled-click disabled-space changed changed-ax reopened").split()


def check_events(phases, linux, navigation):
    names = [name for name in STEPS if not linux or name not in ("beyond", "disabled-ax")]
    assert [p["name"] for p in phases] == names
    total = 0
    for step in phases:
        name = step["name"]
        if name in ("release", "first-ax") or (navigation and name == "space"):
            total += 1
        if name in ("changed-ax", "reopened"):
            total += 100
        assert step["actions"] == total, step
        focused = navigation and name in ("focus", "space", "return")
        if linux:
            assert step["focused"] == focused, step
            assert step["destination"] == (SECOND if name in names[-3:] else FIRST), step
            assert step["roles"] == [[t, "label" if i else "link"] for i, t in enumerate(TITLES)], step
            assert step["verbs"] == ([] if name.startswith("disabled") else ["click"]), step
        else:
            assert step["focus"] == (0 if focused else -1), step
    # Expose actual opens to readers, keeping the weighted score in the raw receipt.
    second, first = divmod(total, 100)
    return {"initial": first, "replacement": second}


def check_ax(path):
    icon = "AXUnknown" if path.name == "swiftui" else "AXStaticText"
    for name in ("first-ax", "disabled-ax", "changed-ax"):
        rows = json.loads((path / (name+".json")).read_text())
        assert [r["name"] for r in rows] == TITLES
        assert [r["role"] for r in rows] == ["AXLink", "AXStaticText", "AXStaticText", icon]
        link = rows[0]
        assert link["actions"] == ["AXPress"] and link["enabled"] == (name != "disabled-ax")
        assert link["url"] == (SECOND if name == "changed-ax" else FIRST)
    return icon


def read(path, name, scale):
    with Image.open(path / (name+".png")) as raw:
        assert raw.width == 360*scale and raw.height in (340*scale, 341*scale)
        rgb = raw.convert("RGB")
        if profile := raw.info.get("icc_profile"):
            rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                            ImageCms.createProfile("sRGB"))
        return np.asarray(rgb, dtype=np.int16)


def bounds(mask, scale):
    y, x = np.where(mask)
    assert len(x), "missing ink"
    return ([float(v)/scale-60 for v in (x.min(), x.max()+1)] +
            [float(v)/scale-20 for v in (y.min(), y.max()+1)])


def row(frame, scale, index):
    y = 50 + index*70
    return frame[(y-20)*scale:(y+20)*scale, 120*scale:240*scale]


def labels(frame, scale):
    result = {}
    for i, title in enumerate(TITLES[1:], 1):
        tile = row(frame, scale, i)
        mask = abs(tile-tile[0, 0]).max(2) > 22
        # Linux subpixel text has colored fringes. Detect the orange core,
        # then exclude its antialiased perimeter from the title bounds.
        icon = mask & (tile[:, :, 0]-tile[:, :, 1] > 90) & (tile[:, :, 1]-tile[:, :, 2] > 22)
        text = mask.copy()
        if icon.any():
            _, x = np.where(icon)
            text[:, x.min()-2*scale:x.max()+2*scale+1] = False
        assert icon.any() == (i != 2) and text.any() == (i != 3), title
        if icon.any():
            left, right, top, bottom = bounds(icon, scale)
            assert max(abs(right-left-14), abs(bottom-top-14)) <= 1
            result[title+"Icon"] = bounds(icon, scale)
        if text.any():
            result[title+"Title"] = bounds(text, scale)
        if i == 1:
            assert 7 <= result[title+"Title"][0]-right <= 11
    return result


def ink(frame, scale):
    # The compositor can include the pointer near the end of the title.
    patch = frame[46*scale:54*scale, 153*scale:175*scale].reshape(-1, 3)
    dist = abs(patch-frame[50*scale, 120*scale]).sum(1)
    return patch[np.argsort(dist)[-scale*scale:]].mean(0).round(1).tolist()


def peak(a, b):
    return float(abs(np.subtract(a, b)).max().round(2))


def study(path, theme, linux=False, require_navigation=False):
    d = json.loads((path / ("focus.json" if linux else "links.json")).read_text())
    scale = d["scale"]
    nav = linux or d["keyboardNavigation"]
    assert nav or not require_navigation
    result = dict(keyboardNavigation=nav, steps=len(d["phases"]),
                  opens=check_events(d["phases"], linux, nav))
    if linux:
        assert path.name == f"{d['backend']}-{scale}"
    else:
        assert scale == 2 and not any(d[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        result.update(os=d["os"], iconRole=check_ax(path))
    colors = {}
    for phase in d["phases"]:
        name = phase["name"]
        frame = read(path, name, scale)
        tile = row(frame, scale, 0)
        if name == "rest":
            assert (tile[0, 0].mean() < 128) == (theme == "dark")
            result["labelBoundsPt"] = labels(frame, scale)
        if name in ("rest", "focus", "disabled"):
            box = bounds(abs(tile-tile[0, 0]).max(2) > 22, scale)
            assert (box[3]-box[2] >= 18) == (nav and name == "focus"), (path, name, box)
            if name == "focus":
                result["focusBoundsPt"] = box
        colors[name] = ink(frame, scale)
    for name, rgb in colors.items():
        expected = "held" if name in ("held", "back") else "disabled" if name.startswith("disabled") else "rest"
        assert peak(rgb, colors[expected]) <= 4, (path, name, rgb, colors[expected])
    assert peak(colors["rest"], colors["held"]) > 20
    assert peak(colors["rest"], colors["disabled"]) > 60
    result["sRGB"] = {name: colors[name] for name in ("rest", "held", "disabled")}
    if linux and d["backend"] == "wayland":
        result["earlyToSettledPeak"] = {
            n: peak(ink(read(path, "early-"+n, scale), scale), colors[n]) for n in ("held", "disabled")}
    return result


def errors(ref, app, max_bounds_error=1):
    rgb = {k: peak(value, app["sRGB"][k]) for k, value in ref["sRGB"].items()}
    geometry = max(peak(value, app["labelBoundsPt"][k]) for k, value in ref["labelBoundsPt"].items())
    focus = peak(ref["focusBoundsPt"], app["focusBoundsPt"])
    assert max(rgb.values()) <= 5 and max(geometry, focus) <= max_bounds_error, (rgb, geometry, focus)
    return dict(peakChannel=rgb, labelBoundsPt=geometry, focusBoundsPt=focus)


def grade(root, linux=None, require_navigation=False):
    result = {}
    if linux:
        ref = study(ROOT / "navigation" / linux / "swiftui", linux, require_navigation=True)
        for name in ("x11-1", "x11-2", "wayland-1", "wayland-2"):
            app = study(root / name, linux, True)
            result[name] = dict(**app, errors=errors(ref, app, max_bounds_error=5))
    else:
        for theme in ("light", "dark"):
            ref, app = [study(root / theme / src, theme, require_navigation=require_navigation)
                        for src in ("swiftui", "gpui")]
            assert ref["os"] == app["os"] and ref["keyboardNavigation"] == app["keyboardNavigation"]
            result[theme] = dict(swiftui=ref, gpui=app, errors=errors(ref, app))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", choices=("light", "dark"))
    mode.add_argument("--require-navigation", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = grade(args.root, args.linux, args.require_navigation)
    output = args.root / "results.json"
    if args.check_recorded:
        assert result == json.loads(output.read_text()), output
    else:
        output.write_text(json.dumps(result, indent=2)+"\n")
    print("Link and label comparisons passed", args.root)
