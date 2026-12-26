#!/usr/bin/env python3
"""Grade settings lifetime, application state, keyboard routing and slider input."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from PIL import Image, ImageStat

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/library-settings"
LINUX = ("x11-1", "x11-2", "wayland-1", "wayland-2")
# Window count includes both libraries while the second one has Settings open.
STATES = {
    "library": 1, "opened": 2, "reused": 2, "tracking": 2, "edited": 2, "returned": 1,
    "typed": 1, "refocused": 1, "linked": 2, "closed": 1, "second": 2,
    "second-link": 3, "second-return": 2,
}
INITIAL = "Home · Previews on · Medium · 50%"
EDITED = "atlas · Previews off · Large · 100%"


def normalized(line):
    return re.sub(r"\s*[·•]\s*", " · ", line.strip())


def held_lens(image, scale):
    """Read a 6 × 2 pt area inside the upper half of the held lens."""
    rgb = image.convert("RGB")
    # Find the actual filled rail independently in each window. Titles and
    # row spacing can change its vertical position. Avoid labels and dots.
    first, last = round(rgb.height * 0.70), round(rgb.height * 0.86)
    band = rgb.crop((rgb.width // 3, first, rgb.width // 2, last))
    base = ImageStat.Stat(band).median
    stripes = []
    for i in range(band.height):
        sample = ImageStat.Stat(band.crop((0, i, band.width, i+1))).median
        if max(abs(a-b) for a, b in zip(sample, base)) > 60:
            if not stripes or stripes[-1][1] != i:
                stripes.append([i, i])
            stripes[-1][1] += 1
    # A keyboard ring can add a pair of thinner lines around the rail.
    rails = [(a, b) for a, b in stripes if 5 * scale <= b-a <= 7 * scale]
    assert len(rails) == 1, stripes
    y = first + sum(rails[0]) // 2
    # The fixture is held at 75%. The control has 16 pt page insets
    # and the resting cap is 20 pt wide.
    x = round(rgb.width * 0.75 - 13 * scale)
    return ImageStat.Stat(rgb.crop((x-3*scale, y-6*scale, x+3*scale, y-4*scale))).median


def compare_lenses(reference, observed):
    # Allow normal rim and refraction differences within 1/16 of a channel.
    assert all(abs(a-b) <= 16 for a, b in zip(reference, observed, strict=True)), (reference, observed)


def grade(folder, theme, engine, require_pixels, *, require_routing=False):
    raw = json.loads((folder / "observations.json").read_text())
    windows = engine == "windows"
    if not windows:
        assert raw["appearance"] == theme
    if engine in LINUX:
        assert raw["backend"] == engine.split("-")[0]
    elif not windows:
        assert raw["secondLinkAX"] == "AXPress 0", (folder, raw["secondLinkAX"])
        assert raw["os"] and all(isinstance(raw[k], bool) for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    states = raw["states"]
    assert [row["state"] for row in states] == list(STATES), (folder, "incomplete replay")
    by_name = {s["state"]: s for s in states}
    routing = {}
    if engine in ("swiftui", "gpui") and raw["keyboardUIMode"] == 0:
        # The archived 27.2.1 study predates the keystroke probe. Require
        # the complete sequence on a fresh run in standard keyboard mode.
        if require_routing or "profileRouting" in raw:
            checks = raw.get("profileRouting", {})
            for key in ("afterSwitch", "afterPicker", "afterEscape"):
                assert checks.get(key) == "AXTextField", (folder, key, checks)
            for name in ("opened", "reused", "tracking", "edited"):
                assert by_name[name]["focusedRole"] == "AXTextField", (folder, name)
            assert checks.get("typed") == "atlasx" and checks.get("restored") == "atlas", (folder, checks)
            routing["profile_routing"] = checks
    ocr = folder / "readback.json"
    readback = json.loads(ocr.read_text()) if ocr.exists() else {}
    if require_pixels or readback:
        assert readback.keys() == STATES.keys(), (folder, "missing screenshot readback")

    def same_window(*names):
        assert len({by_name[n]["window"] for n in names}) == 1, (folder, names)

    same_window("library", "returned", "typed", "refocused", "closed")
    same_window("opened", "reused", "tracking", "edited")
    same_window("second", "second-return")
    original = by_name["library"]["window"]
    second = by_name["second"]["window"]
    assert second != original
    for n in ("opened", "linked", "second-link"):
        assert by_name[n]["window"] not in (original, second)
    for row in states:
        state = row["state"]
        assert row["windows"] == STATES[state]
        scale = row["dpi"] / 96 if windows else row["scale"]
        expected_scale = int(engine[-1]) if engine in LINUX else (1 if windows else 2)
        assert scale == expected_scale
        is_library = row["title"] == "Place Library"
        assert is_library == (state in ("library", "returned", "typed", "refocused", "closed", "second", "second-return"))
        expected = INITIAL if state in ("library", "opened", "reused") else EDITED
        if state == "tracking":
            expected = EDITED.replace("100%", "75%")
        required = [expected]
        if is_library:
            required.append("1 place" if state in ("refocused", "closed") else "4 places")
        if not windows:
            labels = row["labels"]
            assert all(value in labels for value in required), (folder, state, required, labels)
            assert ("Still water" in labels) == (state == "library"), (folder, state, "preview visibility")
        png = folder / (state + ".png")
        with Image.open(png) as img:
            low, high = img.convert("L").getextrema()
            assert img.format == "PNG" and low < high, png
            if state == "tracking":
                if routing and not raw["increaseContrast"] and not raw["reduceTransparency"]:
                    routing["held_lens_rgb"] = held_lens(img, int(scale))
                settings_size = [v / scale for v in img.size]
                body = img.convert("RGB").crop((22, 86, img.width - 22, img.height - 24))
                background = list(max(body.getcolors(body.width * body.height))[1])
        if readback:
            image_text = [normalized(v) for v in readback[state]["lines"]]
            assert readback[state]["sha256"] == sha256(png.read_bytes()).hexdigest(), png
            assert all(v in image_text for v in required), (folder, state, required, image_text)
            assert ("Still water" in image_text) == (state == "library"), (png, image_text)
    return {
        **routing,
        "states": len(states),
        "window_size_pt": settings_size,
        "body_rgb": background,
        "second_link_action": "pointer click" if windows else ("AT-SPI click" if engine in LINUX else raw["secondLinkAX"]),
        "repeated_shortcut_reused_window": True,
        "reopen_retained_window_id": by_name["opened"]["window"] == by_name["linked"]["window"],
        "second_library_received_edits": True,
        "strength_percent": [50, 75, 100],
        "places_after_close_typing_and_find": [4, 4, 1],
        "focus_roles": None if windows else {n: by_name[n]["focusedRole"] for n in ("opened", "tracking", "returned", "refocused", "second-return")},
        "screenshots_with_confirmed_text": len(readback),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    platform = parser.add_mutually_exclusive_group()
    platform.add_argument("--linux", choices=("light", "dark"))
    platform.add_argument("--windows", action="store_true", help="check the 96 DPI desktop replay against the light SwiftUI reference")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.windows:
        report = grade(args.root, "light", "windows", True)
        reference = grade(ARCHIVE / "light/swiftui", "light", "swiftui", True)
        for field in ("states", "strength_percent", "places_after_close_typing_and_find",
                      "body_rgb", "repeated_shortcut_reused_window", "second_library_received_edits"):
            assert report[field] == reference[field], field
        # Win32 captures the client rectangle. The SwiftUI image includes the title bar.
        report["client_size_dip"] = report.pop("window_size_pt")
        assert report["client_size_dip"][0] == reference["window_size_pt"][0]
    elif args.linux:
        report = {e: grade(args.root / e, args.linux, e, args.check_recorded) for e in LINUX}
    else:
        report = {
            t: {e: grade(args.root / t / e, t, e, True, require_routing=not args.check_recorded)
                for e in ("swiftui", "gpui")} for t in ("light", "dark")
        }
    if not args.linux and not args.windows:
        for theme, runs in report.items():
            before = args.root / "before" / theme
            if before.exists():
                data = json.loads((before / "readback.json").read_text())
                for state, line in (("opened", INITIAL), ("typed", "1 place")):
                    path = before / (state + ".png")
                    assert sha256(path.read_bytes()).hexdigest() == data[state]["sha256"]
                    assert line in map(normalized, data[state]["lines"])
                with Image.open(before / "opened.png") as im:
                    runs["before"] = {"window_size_pt": [v / 2 for v in im.size], "places_after_typing": 1}
            native_size = runs["swiftui"]["window_size_pt"]
            assert all(abs(x-y) <= 1 for x,y in zip(runs["gpui"]["window_size_pt"], native_size)), theme
            assert runs["gpui"]["body_rgb"] == runs["swiftui"]["body_rgb"], theme
            if any("held_lens_rgb" in runs[e] for e in ("swiftui", "gpui")):
                compare_lenses(runs["swiftui"]["held_lens_rgb"], runs["gpui"]["held_lens_rgb"])
    output = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == report, output
    else:
        output.write_text(json.dumps(report, indent=2) + "\n")
    print("Verified 13 settings states per configuration in", args.root)


if __name__ == "__main__":
    main()
