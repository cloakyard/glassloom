#!/usr/bin/env python3
"""Check the native GTK portal round trips against Folio's independent X11 run."""
import argparse
from pathlib import Path
from PIL import Image, ImageChops

LINUX = Path(__file__).resolve().parents[1] / "evidence/interaction/folio/linux"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("folder", nargs="?", type=Path, default=LINUX / "portal")
parser.add_argument("--comparison", type=Path, default=LINUX / "x11/1")
args = parser.parse_args()
folder = args.folder
panels = [line.split("\t") for line in (folder / "panels.tsv").read_text().splitlines()]
assert [(step, title) for step, title, _, _ in panels] == [
    ("cancel-open", "Open File"), ("cancel-save", "Save File"), ("save", "Save File"),
    ("cancel-move", "Open Folder"), ("move", "Open Folder"), ("open", "Open File")]
assert len({app for _, _, _, app in panels}) == 1
files = {}
for line in (folder / "disk.tsv").read_text().splitlines():
    step, relative, data = line.split("\t")
    snapshot = files.setdefault(step, {})
    assert relative not in snapshot
    snapshot[relative] = bytes.fromhex(data)
assert list(files) == [row[0] for row in panels]
expected = {"Inbox/River.txt": b"Follow the water north.", "Inbox/Ridge.md": b"Watch for the stone marker.",
            "Inbox/Map.csv": b"x,y\n1,2"}
for step, title, dialog, app in panels:
    assert int(dialog) > 0 and app != dialog
    if step == "save":
        expected["Shelf/Notes.txt"] = b"Today's observations"
    if step == "move":
        expected["Archive/Notes.txt"] = expected.pop("Shelf/Notes.txt")
    assert files[step] == expected, step
    with Image.open(folder / (step + "-panel.png")) as panel:
        assert panel.width > 400 and panel.height > 320 and panel.size != (696, 430)
        assert panel.convert("L").getextrema()[0] < 90
    with Image.open(folder / (step + "-request.png")) as request:
        assert request.convert("RGB").getpixel((12, 395)) == (67, 79, 120)
    with Image.open(folder / (step + ".png")) as image:
        frame = image.convert("RGB")
    assert frame.size == (696, 430)
    color = (82, 99, 113) if step.startswith("cancel") else (37, 99, 88)
    assert frame.getpixel((12, 395)) == color, step
    # Compare text in the preview, omitting the background that changes on save.
    with Image.open(args.comparison / ("recent.png" if step == "open" else "start.png")) as ref:
        region = (245, 148, 603, 224)
        diff = ImageChops.difference(frame.crop(region), ref.convert("RGB").crop(region))
        assert max(high for _, high in diff.getextrema()) <= 32, step
    print(step, title, sorted(k for k in expected if not k.startswith("Inbox/")))
