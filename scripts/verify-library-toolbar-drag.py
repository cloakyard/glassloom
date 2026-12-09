#!/usr/bin/env python3
"""Grade selection, window movement and settled face luminance across a toolbar drag."""
import argparse
from hashlib import sha256
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/library-toolbar-drag"
STATES = ("rest", "pressed", "dragged", "outside", "cancelled", "outside-again", "reentered", "committed")


def grade(folder, *, windows=False, before=False):
    if windows:
        reader = Path(__file__).resolve().parents[1] / "ports/windows/window_pixels.py"
        missing_client_band = runpy.run_path(str(reader))["missing_client_band"]
    events = json.loads((folder / "observations.json").read_text())
    readback = json.loads((folder / "readback.json").read_text())
    rows = events["states"]
    labels = (("initial",) if windows else ()) + STATES
    assert tuple(r["state"] for r in rows) == labels and set(readback) == set(labels), folder
    assert len({r["window"] for r in rows}) == 1, folder
    if windows and "automation" in rows[0]:
        button, = rows[0]["automation"]["controls"]
        assert button["name"] == "Next" and button["enabled"]
        x, y, width, height = button["rect"]
        center = (round(x + width/2), round(y + height/2))
    else:
        center = (547, 26) if windows else events["center"]
    output = {}
    for row in rows:
        name = row["state"]
        scale = row["dpi"] / 96 if windows else row["scale"]
        assert scale == (1 if windows else 2)
        png = folder / (name + ".png")
        record = readback[name]
        assert sha256(png.read_bytes()).hexdigest() == record["sha256"], png
        selected = "Lagoon" if name == "committed" else "Lake"
        assert "Selected: " + selected in record["lines"] and "4 places" in record["lines"], (png, record)
        dx, dy = row["translation_px" if windows else "translation_pt"]
        if not before:
            assert [dx, dy] == [0, 0], (name, dx, dy)
        with Image.open(png) as im:
            if windows:
                assert not missing_client_band(im), (png, "incomplete client pixels")
            assert list(im.size) == [int(v * scale) for v in row["size"]], png
            if name == "initial":
                continue
            lum = np.asarray(im.convert("L"))
        # Two four-point patches on either side of the arrow, away from the glyph and rim.
        x, y = center
        pts = [lum[round((y-2)*scale):round((y+2)*scale), round((x+a)*scale):round((x+b)*scale)]
               for a, b in ((-10, -6), (6, 10))]
        output[name] = dict(selected=selected, face_luma=float(np.median(np.concatenate(pts, axis=1))),
                            window_translation_pt=[dx/scale if windows else dx, dy/scale if windows else dy])
    for released in ("cancelled", "committed"):
        assert abs(output[released]["face_luma"] - output["rest"]["face_luma"]) <= 2, (folder, released, "stuck pressed face")
    assert abs(output["pressed"]["face_luma"] - output["rest"]["face_luma"]) > 2, (folder, "missing pressed face")
    report = dict(states=output, pressed_luma_delta=output["pressed"]["face_luma"]-output["rest"]["face_luma"])
    if before:
        assert max(abs(y["window_translation_pt"][1]) for y in output.values()) >= 50, "missing original failure"
    elif not windows:
        blank = events["blank_titlebar_translation_pt"]
        assert max(abs(a-b) for a, b in zip(blank, (24, 18))) <= 2, (folder, blank)
        report["blank_titlebar_translation_pt"] = blank
    if "previous_center" in events or (windows and "automation" in rows[0]):
        report["center_pt"] = list(center)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ARCHIVE)
    parser.add_argument("--windows", action="store_true")
    parser.add_argument("--reference", type=Path, default=ARCHIVE, help="Mac comparison directory for a Windows replay")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    path = args.directory
    if args.windows:
        report = {"windows": grade(path, windows=True), "swiftui": grade(args.reference / "light/swiftui")}
    else:
        report = {theme: {engine: grade(path / theme / engine) for engine in ("swiftui", "gpui")}
                  for theme in ("light", "dark")}
        if (path / "before/light/gpui").is_dir():
            report["before"] = grade(path / "before/light/gpui", before=True)
    out = path / "results.json"
    if args.check_recorded:
        assert json.loads(out.read_text()) == report, out
    else:
        out.write_text(json.dumps(report, indent=2) + "\n")
    print("Graded toolbar drag cancellation, re-entry and window movement in", path)


if __name__ == "__main__":
    main()
