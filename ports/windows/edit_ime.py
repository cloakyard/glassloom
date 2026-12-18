"""Compare IMM's client coordinates with the painted caret and UI Automation."""
import argparse
import json
from math import ceil
from pathlib import Path
import time

import numpy as np
from PIL import Image

from direction_access import ROUTE, TEXT, TRANSITIONS

LONG = "🌊東京湾 North South West Return"
START, END, COMPOSITION = 0x10D, 0x10E, 0x10F
TRIALS = (("title", "Trail name", TEXT, 3, 84), ("wrap", "Route", ROUTE, 43, 146))


def replay(example, folder, trial):
    import ctypes
    from ctypes import wintypes
    from desktop import desktop
    from field_provider import FieldProvider

    name, label, source, start, y = trial
    user = ctypes.WinDLL("user32")
    user.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user.SendMessageW.restype = wintypes.LPARAM
    user.GetForegroundWindow.restype = wintypes.HWND
    with desktop(example, folder, arguments=["--study", "--mixed", "--ime-study"]) as (capture, key, click, *_):
        def frame(stage):
            return capture(stage, "Trail notes", 1, witness_pixels=[((4, 4), (242, 244, 245))])

        hwnd = frame("initial")
        click(hwnd, 210, y)
        field = FieldProvider(hwnd, label, None)
        field.select(start, source[start:start+1], 1)
        rows = {}

        def send(message):
            assert user.GetForegroundWindow() == hwnd
            user.SendMessageW(hwnd, message, 0, 0)

        def sample(stage, *, inspect=False):
            assert frame(stage) == hwnd
            row = field.read()
            if inspect:
                def reports():
                    return [line[4:] for line in (folder / "app.log").read_text(errors="replace").splitlines()
                            if line.startswith("ime ")]

                before = len(reports())
                key(hwnd, 0x78)  # F9 reads IMM on the owning thread.
                deadline = time.monotonic() + 4
                while len(reports()) == before and time.monotonic() < deadline:
                    time.sleep(.05)
                result = reports()
                assert len(result) == before + 1, (name, stage, result)
                row["imm"] = json.loads(result[-1])
            rows[stage] = row
            (folder / "ime.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        sample("selected")
        # Clearing a composition before any marked text arrives must be inert.
        send(START)
        send(COMPOSITION)
        send(END)
        sample("empty")
        send(START)
        for index, stage in enumerate(("short", "long", "inside")):
            key(hwnd, 0x70 + index)
            sample(stage, inspect=True)
        for code, dpi in TRANSITIONS:
            key(hwnd, code, settle=.5)
            sample(f"dpi-{dpi}", inspect=True)
        key(hwnd, 0x73)
        send(END)
        sample("commit")
        key(hwnd, ord("Z"), ctrl=True)
        sample("undo")
        for stage in ("cancel", "end-only"):
            send(START)
            key(hwnd, 0x71)
            sample(stage + "-marked", inspect=True)
            if stage == "cancel":
                send(COMPOSITION)
            send(END)
            sample(stage)
        key(hwnd, ord("Y"), ctrl=True)
        sample("redo")


def check_restored_frames(folder):
    # Compare decoded client pixels in the same session. A correct UIA value
    # alone cannot rule out a stale underline, scroll offset or selection.
    groups = {
        "selected": ("empty", "undo", "cancel", "end-only"),
        "commit": ("redo",),
        "long": ("cancel-marked", "end-only-marked"),
        "inside": ("dpi-96",),
    }
    for original, restored in groups.items():
        with Image.open(folder / f"{original}.png") as image:
            baseline = np.asarray(image.convert("RGB"))
        for stage in restored:
            with Image.open(folder / f"{stage}.png") as image:
                assert np.array_equal(baseline, image.convert("RGB")), (folder, original, stage)


def check(folder, trial):
    name, label, source, start, _ = trial
    rows = json.loads((folder / "ime.json").read_text(encoding="utf-8"))
    frames = json.loads((folder / "observations.json").read_text())["states"]
    expected = ["selected", "empty", "short", "long", "inside", *(f"dpi-{dpi}" for _, dpi in TRANSITIONS),
                "commit", "undo", "cancel-marked", "cancel", "end-only-marked", "end-only", "redo"]
    assert list(rows) == expected and [s["state"] for s in frames] == ["initial", *expected]
    assert len({s["window"] for s in frames}) == 1
    areas = {}
    for (stage, row), frame in zip(rows.items(), frames[1:], strict=True):
        held = stage == "inside" or stage.startswith("dpi-")
        marking = held or stage in ("short", "long", "cancel-marked", "end-only-marked")
        committed = stage in ("commit", "redo")
        text = ("みず" if stage == "short" else LONG) if marking else "東京"
        value = source[:start] + text + source[start+1:] if marking or committed else source
        size = 2 if held else len(text.encode("utf-16-le")) // 2
        expected_range = (start + size, "") if marking or committed else (start, source[start:start+1])
        assert row["focus"] == label and row["value"] == value, (name, stage, row)
        assert (row["start_utf16"], row["selected"]) == expected_range, (name, stage, row)
        if not marking:
            continue
        scale = int(stage[4:]) / 96 if stage.startswith("dpi-") else 1
        assert frame["size"] == [round(396 * scale), round(320 * scale)], (stage, frame)
        form = row["imm"]
        assert form and all(form[k] for k in ("candidate", "composition", "exclude", "point")), (stage, form)
        left, top, right, bottom = areas[stage] = form["area"]
        assert form["panel"] == [left, bottom] and form["mark"] == [left, top], (stage, form)
        assert 1 <= right-left <= 1 + ceil(scale) and abs(bottom-top - (19 if name == "title" else 20)*scale) < 2
        with Image.open(folder / (stage + ".png")) as image:
            pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
        # Only the caret fills a vertical blue stroke inside the text line.
        # The blue focus ring can cross the upper and lower edges of the edit.
        line = pixels[top:bottom, max(0, left-1):right+2]
        ink = (abs(line - [0, 122, 255]) <= 5).all(axis=2)
        assert ink.any(axis=1).sum() >= 12 * scale, (name, stage, form, ink.sum())
    assert areas["inside"] == areas["dpi-96"] and areas["long"] == areas["cancel-marked"] == areas["end-only-marked"]
    assert areas["inside"] != areas["long"], name
    if name == "wrap":
        assert areas["long"][1] > areas["inside"][1], areas
    check_restored_frames(folder)
    print(name, len(rows), "selection and value checks,", len(areas), "IMM forms against painted carets")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--example", type=Path)
    args = parser.parse_args()
    for trial in TRIALS:
        folder = args.out / trial[0]
        if args.example:
            replay(args.example, folder, trial)
        check(folder, trial)
