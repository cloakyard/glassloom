#!/usr/bin/env python3
"""Check desktop Settings edits, keyboard routing and rendered text across resize."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops

# State, logical width, profile, value exposed by the focused window's text entry.
STEPS = (
    ("selected", 680, "Home", "p"),
    ("compact", 580, "Home", "p"),
    ("opened", 440, "Home", "Home"),
    ("returned", 580, "atlas", "p"),
    ("guard", 580, "atlas", "p"),
    ("expanded", 680, "atlas", "p"),
    ("reopened", 440, "atlas", "atlas"),
    ("restored", 680, "shore", "p"),
    ("second-guard", 680, "shore", "p"),
    ("refocused", 680, "shore", "k"),
)
PLACES = {"Pine", "Lake", "Lagoon", "Larch"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def windows_row(row):
    state = row["state"]
    require(row["dpi"] == 96, state + " dpi")
    ui = row["automation"]
    field = "Profile" if row["title"] == "Library Settings" else "Find places"
    edits = [control for control in ui["controls"] if control["role"] == "Edit"]
    require(len(edits) == 1 and edits[0]["name"] == field, state + " edit control")
    focus = ui["focused"] or {}
    target = focus.get("role"), focus.get("name")
    require(target in (("Edit", field), ("Window", row["title"])), state + " keyboard target")
    return dict(row, labels=[control["name"] for control in ui["controls"]], scale=1,
                focusedRole="entry" if target[0] == "Edit" else "frame", entry=edits[0]["value"])


def grade(folder, backend, scale, appearance):
    report = json.loads((folder / "observations.json").read_text())
    rows = report["states"]
    mac = backend in ("gpui", "swiftui")
    if mac:
        require(report["appearance"] == appearance and report["os"], "Mac appearance or OS")
        for row in rows:
            row["focusedRole"] = {"AXWindow": "frame", "AXTextField": "entry"}.get(row["focusedRole"])
    elif backend == "windows":
        first = rows[0]
        require(first["state"] == "initial" and first["window"] == rows[1]["window"]
                and first["title"] == "Place Library" and first["windows"] == 1, "initial owner")
        initial = windows_row(first)
        require(initial["entry"] == "" and "Selected: Lake" in initial["labels"], "initial Library")
        rows = [windows_row(row) for row in rows[1:]]
    else:
        require((report["backend"], report["appearance"]) == (backend, appearance), str(folder))
    require([r["state"] for r in rows] == [s[0] for s in STEPS], "checkpoint order")
    owner = rows[0]["window"]
    handles = {owner}
    frames, digests = {}, {}
    for row, (state, width, profile, value) in zip(rows, STEPS):
        panel = state in ("opened", "reopened")
        if panel:
            # SwiftUI Settings reuses its NSWindow. Both implementations
            # must dismiss it and restore the active Library before reopening.
            require(row["window"] != owner, state + " owner cannot be the panel")
            if not mac:
                require(row["window"] not in handles, state + " reused window")
            handles.add(row["window"])
        else:
            require(row["window"] == owner, state + " wrong owner")
        require(row["window"] and row["windows"] == 1 + int(panel), state + " windows")
        title = "Library Settings" if panel else "Place Library"
        if panel and backend == "swiftui":
            require(row["title"].endswith(" Settings"), state + " title")
        else:
            require(row["title"] == title, state + " title")
        field = panel or state in ("selected", "compact", "refocused")
        require(row["focusedRole"] == ("entry" if field else "frame"), state + " focus")
        require(row["entry"] == value, state + " input")
        labels = row["labels"]
        summaries = [s for s in labels if " · Previews " in s]
        require(summaries == [profile + " · Previews on · Medium · 50%"], state + " profile")
        places = set() if panel else {"Lake" if value == "k" else "Pine"}
        require(PLACES.intersection(labels) == places, state + " results")
        if not panel:
            selected = "Selected: No selection" if value == "k" else "Selected: Pine"
            require([s for s in labels if s.startswith("Selected: ")] == [selected]
                    and "1 place" in labels, state + " selection")
        height = 218 if panel else 400
        if mac:
            # ScreenCaptureKit includes the Settings title bar. GPUI windows
            # also have a one-point divider along their lower edge.
            height += (32 if panel else 0) + int(backend == "gpui")
        require(row["scale"] == scale and row["size"] == [width, height], state + " layout")
        path = folder / (state + ".png")
        with Image.open(path) as png:
            require(png.format == "PNG" and png.size == (width * scale, height * scale), state + " pixels")
            alpha = png.convert("RGBA").getchannel("A")
            if mac:  # Ignore only the compositor's rounded window edges.
                inset = 16 * scale
                alpha = alpha.crop((inset, inset, png.width - inset, png.height - inset))
            require(alpha.getextrema() == (255, 255), state + " alpha")
            frames[state] = png.convert("RGB")
        digests[state] = hashlib.sha256(path.read_bytes()).hexdigest()

    def crop(name, box):
        return frames[name].crop(tuple(v * scale for v in box))

    def mask(a, b, box):
        delta = ImageChops.difference(crop(a, box), crop(b, box))
        r, g, b = delta.split()
        return ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda x: 255 if x > (2 if mac else 0) else 0)

    def unchanged(a, b):
        if a.size != b.size:
            return False
        if not mac:
            return a == b
        # Window compositing on dark backgrounds can round by one level.
        return all(high <= 1 for _, high in ImageChops.difference(a, b).getextrema())

    def changes(image):
        return image.histogram()[255]

    for before, after in (("returned", "guard"), ("restored", "second-guard")):
        require(unchanged(frames[before], frames[after]), after + " stray key changed pixels")
    # Read the same line in the two windows. They have different backgrounds,
    # so compare the locations of changed glyph pixels rather than RGB values.
    summary = (214, 146, 464, 166)
    edit = mask("compact", "returned", summary)
    # Register the Settings summary against the first edit. Measure the
    # vertical offset independently for each Mac app and keep it in the report.
    def agreement(top):
        other = mask("opened", "reopened", (16, top, 266, top + 20))
        union = changes(ImageChops.lighter(edit, other))
        return changes(ImageChops.darker(edit, other)) / max(1, union)

    if mac:
        overlap, top = max((agreement(y), y) for y in range(208, 221))
        require(overlap >= .95, "Settings and Library edits disagree")
    elif backend == "windows":
        # Anti-aliased glyph edges can round differently on the two backgrounds.
        require(agreement(184) >= .95, "mismatched profile pixels")
    else:
        require(agreement(184) == 1, "Settings and Library edits disagree")
    for before, after in (("selected", "compact"), ("returned", "expanded"), ("restored", "refocused")):
        require(unchanged(crop(before, summary), crop(after, summary)), after + " changed summary")
    result = (0, 95, 380, 145)
    for name in ("compact", "returned", "expanded", "restored"):
        for region in (result, (214, 74, 440, 95)):
            require(unchanged(crop(name, region), crop("selected", region)), name + " changed selection")
    background = crop("selected", summary).getpixel((0, 0))
    require((sum(background) > 3 * 128) == (appearance == "light"), "rendered appearance")
    field_y = 72 if mac else 40
    pixels = dict(firstEdit=changes(edit), secondEdit=changes(mask("expanded", "restored", summary)),
                  reopenedField=changes(mask("opened", "reopened", (20, field_y, 80, field_y + 20))),
                  filter=changes(mask("restored", "refocused", result)))
    for key, count in pixels.items():
        require(count >= 100 * scale * scale, key + " no visible change")
    result = dict(changedPixels=pixels, sha256=digests)
    if mac:
        result.update(os=report["os"], scale=scale, settingsWindowReused=len(handles) == 2,
                      summaryOffsetPt=top - 146, changedGlyphOverlap=round(overlap, 5),
                      keyboardUIMode=report["keyboardUIMode"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    platform = parser.add_mutually_exclusive_group(required=True)
    platform.add_argument("--linux", choices=("light", "dark"))
    platform.add_argument("--macos", action="store_true", help="paired SwiftUI and Glassloom 2× captures")
    platform.add_argument("--windows", action="store_true", help="96 DPI light UI Automation replay")
    args = parser.parse_args()
    if args.macos:
        results = {}
        for theme in ("light", "dark"):
            pair = {app: grade(args.root / theme / app, app, 2, theme) for app in ("swiftui", "gpui")}
            for key in ("os", "keyboardUIMode", "summaryOffsetPt"):
                require(pair["swiftui"][key] == pair["gpui"][key], "mismatched " + key)
            results[theme] = pair
        (args.root / "results.json").write_text(json.dumps(results, indent=2) + "\n")
        print("Verified 40 Mac Settings checkpoints in", args.root)
        return
    if args.windows:
        result = grade(args.root, "windows", 1, "light")
        (args.root / "results.json").write_text(json.dumps(result, indent=2) + "\n")
        print("Verified 10 Windows Settings checkpoints in", args.root)
        return
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            results[name] = grade(args.root / name, backend, scale, args.linux)
    (args.root / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Verified 40 Linux Settings checkpoints in", args.root)


if __name__ == "__main__":
    main()
