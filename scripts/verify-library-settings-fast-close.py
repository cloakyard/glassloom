#!/usr/bin/env python3
"""Check Linux Settings edits, keyboard routing and rendered text across resize."""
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


def grade(folder, backend, scale, appearance):
    report = json.loads((folder / "observations.json").read_text())
    require((report["backend"], report["appearance"]) == (backend, appearance), str(folder))
    rows = report["states"]
    require([r["state"] for r in rows] == [s[0] for s in STEPS], "checkpoint order")
    owner = rows[0]["window"]
    handles = {owner}
    frames, digests = {}, {}
    for row, (state, width, profile, value) in zip(rows, STEPS):
        panel = state in ("opened", "reopened")
        if panel:
            require(row["window"] not in handles, state + " reused window")
            handles.add(row["window"])
        else:
            require(row["window"] == owner, state + " wrong owner")
        require(row["window"] and row["windows"] == 1 + int(panel), state + " windows")
        require(row["title"] == ("Library Settings" if panel else "Place Library"), state + " title")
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
        require(row["scale"] == scale and row["size"] == [width, height], state + " layout")
        path = folder / (state + ".png")
        with Image.open(path) as png:
            require(png.format == "PNG" and png.size == (width * scale, height * scale), state + " pixels")
            require(png.convert("RGBA").getchannel("A").getextrema() == (255, 255), state + " alpha")
            frames[state] = png.convert("RGB")
        digests[state] = hashlib.sha256(path.read_bytes()).hexdigest()

    def crop(name, box):
        return frames[name].crop(tuple(v * scale for v in box))

    def mask(a, b, box):
        delta = ImageChops.difference(crop(a, box), crop(b, box))
        r, g, b = delta.split()
        return ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda x: 255 if x else 0)

    def changes(image):
        return image.histogram()[255]

    for before, after in (("returned", "guard"), ("restored", "second-guard")):
        require(frames[before] == frames[after], after + " stray key changed pixels")
    # Read the same line in the two windows. They have different backgrounds,
    # so compare the locations of changed glyph pixels rather than RGB values.
    summary = (214, 146, 464, 166)
    edit = mask("compact", "returned", summary)
    reopen = mask("opened", "reopened", (16, 180, 266, 200))
    require(edit == reopen, "Settings and Library edits disagree")
    for before, after in (("selected", "compact"), ("returned", "expanded"), ("restored", "refocused")):
        require(crop(before, summary) == crop(after, summary), after + " changed summary")
    result = (0, 95, 380, 145)
    for name in ("compact", "returned", "expanded", "restored"):
        for region in (result, (214, 74, 440, 95)):
            require(crop(name, region) == crop("selected", region), name + " changed selection")
    background = crop("selected", summary).getpixel((0, 0))
    require((sum(background) > 3 * 128) == (appearance == "light"), "rendered appearance")
    pixels = dict(firstEdit=changes(edit), secondEdit=changes(mask("expanded", "restored", summary)),
                  reopenedField=changes(mask("opened", "reopened", (20, 40, 80, 60))),
                  filter=changes(mask("restored", "refocused", result)))
    for key, count in pixels.items():
        require(count >= 100 * scale * scale, key + " no visible change")
    return dict(changedPixels=pixels, sha256=digests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"), required=True)
    args = parser.parse_args()
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            results[name] = grade(args.root / name, backend, scale, args.linux)
    (args.root / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Verified 40 Linux Settings checkpoints in", args.root)


if __name__ == "__main__":
    main()
