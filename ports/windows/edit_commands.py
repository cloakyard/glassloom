"""Replay standalone edit shortcuts on a 96 DPI Windows desktop and regrade saved client frames."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from edit_replay import (MIXED, PROTECTED, SCENES, check_restored_paint, check_trail_selections,
                         check_uia_carets, focus_at, sequence)


def prepare_clipboard(text):
    # The recording runs in an isolated test desktop. Supply known data and
    # verify the clipboard did not rewrite the line endings before pasting.
    script = """
        $ErrorActionPreference = 'Stop'
        Add-Type -AssemblyName System.Windows.Forms
        if ($env:GLASS_TEST_TEXT) {
            [Windows.Forms.Clipboard]::SetText($env:GLASS_TEST_TEXT)
            if ([Windows.Forms.Clipboard]::GetText() -cne $env:GLASS_TEST_TEXT) { exit 1 }
        } else {
            [Windows.Forms.Clipboard]::Clear()
            if ([Windows.Forms.Clipboard]::ContainsText()) { exit 1 }
        }
    """
    subprocess.run(["powershell.exe", "-Sta", "-NoProfile", "-NonInteractive", "-Command", script],
                   check=True, timeout=10, env={**os.environ, "GLASS_TEST_TEXT": text},
                   creationflags=subprocess.CREATE_NO_WINDOW)


def check_clipboard():
    # Return only a comparison result. Never paste or log unrelated text.
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                    "if ((Get-Clipboard -Raw) -cne 'p') { exit 1 }"],
                   check=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)


def replay(app, executable, folder):
    from desktop import desktop
    from field_provider import FieldProvider, UIA

    title, _, point, _ = SCENES[app]
    notes = app == "touch_edit"
    witnesses = [((4, 4), (242, 244, 245))] if notes else []
    with desktop(executable, folder, arguments=["--study"] if notes else []) as (capture, key, click, pointer, _):
        hwnd = capture("initial", title, 1, witness_pixels=witnesses)
        click(hwnd, *point)
        pointer(hwnd, 6, 300, 0)
        label = "Trail name" if notes else "Find places"
        field = FieldProvider(hwnd, label, "Gate code" if notes else None)
        rows = {}
        for stage, chord, _, _ in sequence(app):
            if stage == "all-lines":
                click(hwnd, 210, 146)
                label = "Route"
                field = FieldProvider(hwnd, label, "Gate code")
            if stage == "masked":
                click(hwnd, 220, 276)
            if stage == "empty-paste":
                prepare_clipboard("")
            elif stage == "cut":
                # Deleting the selection without publishing it must fail even
                # when the preceding Copy exported precisely the same text.
                prepare_clipboard("before-cut")
            elif stage.endswith("-mixed"):
                single = stage == "field-mixed"
                click(hwnd, 210, 84 if single else 146)
                label = "Trail name" if single else "Route"
                field = FieldProvider(hwnd, label, "Gate code")
                key(hwnd, ord("A"), ctrl=True)
                prepare_clipboard(MIXED)
            elif chord == "Ctrl+V":
                check_clipboard()
            if chord:
                *mods, letter = chord.split("+")
                key(hwnd, ord(letter), ctrl="Ctrl" in mods, shift="Shift" in mods)
            assert capture(stage, title, 1, witness_pixels=witnesses) == hwnd
            row = rows[stage] = field.read()
            row["field"] = label
            if app == "library":
                items = field.client.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_TreeItemControlTypeId)
                matches = field.root.FindAll(UIA.TreeScope_Descendants, items)
                row["matches"] = [matches.GetElement(i).CurrentName for i in range(matches.Length)]
            if app == "search":
                lines = (folder / "app.log").read_text(encoding="utf-8").splitlines()
                row["status"] = next(line.removeprefix("search state ") for line in reversed(lines)
                                     if line.startswith("search state "))
            if chord in ("Ctrl+C", "Ctrl+X"):
                check_clipboard()
                row["systemClipboardIsP"] = True
            (folder / "ranges.json").write_text(json.dumps(rows, indent=2) + "\n")


def check_selection(stage, pixels, boxes, lines):
    # TextPattern rectangles are relative to the Edit bounds. Allow rounding
    # at each edge and holes in the blue fill where the glyphs are drawn.
    blue = np.max(abs(pixels - (186, 214, 251)), axis=2) <= 2
    allowed = np.zeros_like(blue)
    assert len(boxes) == lines, (stage, boxes)
    for box in boxes:
        x, y, w, h = (round(box[key]) for key in ("x", "y", "w", "h"))
        assert 0 <= x < x+w <= blue.shape[1] and 0 <= y < y+h <= blue.shape[0], (stage, box)
        allowed[max(0, y-1):y+h+1, max(0, x-1):x+w+1] = True
        ys, xs = np.nonzero(blue[y:y+h, x:x+w])
        assert len(xs) and xs.min() <= 1 and xs.max() >= w-2, (stage, box)
        assert ys.min() <= 1 and ys.max() >= h-2, (stage, box)
    assert not (blue & ~allowed).any(), stage


def check(app, folder):
    title, size, _, bounds = SCENES[app]
    rows = json.loads((folder / "ranges.json").read_text())
    frames = json.loads((folder / "observations.json").read_text())["states"]
    assert list(rows) == [stage for stage, *_ in sequence(app)]
    assert [f["state"] for f in frames] == ["initial", *rows]
    assert len({f["window"] for f in frames}) == 1
    for frame in frames:
        assert (frame["title"], frame["windows"], frame["dpi"], tuple(frame["size"])) == (title, 1, 96, size)
    with Image.open(folder / "initial.png") as image:
        assert image.size == size
    field = "Trail name" if app == "touch_edit" else "Find places"
    crops = {}
    for stage, chord, value, selected in sequence(app):
        if stage == "field-mixed":
            field, bounds = "Trail name", SCENES[app][3]
        if stage in ("all-lines", "document-mixed"):
            field, bounds = "Route", (21, 129, 375, 231)
        row = rows[stage]
        if chord in ("Ctrl+C", "Ctrl+X"):
            assert row["systemClipboardIsP"] is True, stage
        focus = focus_at(app, stage)
        assert (row["field"], row["focus"], row["value"]) == (field, focus, value), (stage, "field or focus")
        start = 0 if selected else len(value.encode("utf-16-le")) // 2
        assert (row["start_utf16"], row["selected"]) == (start, value if selected else ""), (stage, "selection")
        if app == "library":
            assert row["matches"] == (["Pine"] if value else ["Lake", "Lagoon", "Larch", "Pine"]), stage
        elif app == "search":
            assert row["status"] == f"query={value} scope=0 count={1 if value else 4} submits=0 presented=true", stage
        else:
            assert row["password"] == dict(protected=True, has_text_pattern=False,
                                           has_value_pattern=False, children=0), (stage, "protected field")
        with Image.open(folder / (stage + ".png")) as image:
            assert image.size == size, stage
            pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
        x, y, right, bottom = bounds
        crop = pixels[y:bottom, x:right]
        boxes = [box for box in row["rectangles"] if box["w"]]
        if selected:
            assert boxes == row["rectangles"], (stage, "unexpected collapsed range")
        check_selection(stage, crop, boxes, len(value.splitlines()) if selected else 0)
        if stage in PROTECTED:
            # A caret alone must not pass for a blocked cut. Inspect the
            # selection just above the masked glyphs and retain the full paint.
            blue = np.max(abs(pixels[268:271, 26:58] - (186, 214, 251)), axis=2) <= 2
            assert blue.sum() >= 72, stage
            crop = pixels[265:287, 21:375]
        crops[stage] = crop.copy()

    check_restored_paint(app, crops)
    check_uia_carets(rows, crops)
    if app == "touch_edit":
        lines = (folder / "app.log").read_text(encoding="utf-8").splitlines()
        check_trail_selections(lines)
    print(app, len(frames), "frames,", len(rows), "edit and focus checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("examples", nargs="?", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("checks require Python assertions")
    if args.check_recorded != (args.examples is None):
        parser.error("supply the examples directory or use --check-recorded")
    if not args.check_recorded:
        os.environ["GLASS_TRACE_FIXTURE"] = "1"
        for app in SCENES:
            replay(app, args.examples / f"{app}.exe", args.output / app)
    for app in SCENES:
        check(app, args.output / app)
