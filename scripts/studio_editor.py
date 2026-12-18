"""Shared SwiftUI TextEditor comparison."""
import numpy as np

from studio_capture import ROOT, load, rgb

NOTE = (ROOT / "crates/glassloom/examples/quill/note.txt").read_text(encoding="utf-8")
NATIVE = ("start", "title", "lineend", "newline", "typex", "typexy", "two", "cut")


def title_bounds(start, selected, scale=1):
    """Bounds of the first-line change, including the removed caret."""
    box = np.s_[:32*scale, :152*scale]
    y, x = np.where(abs(start[box].astype(np.int16)-selected[box]).max(2) > 15)
    assert x.size > 400 * scale**2
    values = [int(x.min()), int(y.min()), int(np.ptp(x)+1), int(np.ptp(y)+1)]
    return values if scale == 1 else [i/scale for i in values]


def compare_swiftui(folder, selections, expected, origin):
    native = folder / "swiftui"
    meta = load(native / "conditions.json")
    conditions = load(folder / "conditions.json")
    assert set(meta["states"]) == set(NATIVE)
    report = {}
    for step in NATIVE:
        info = meta["states"][step]
        assert info["selection"] == selections[step] and info["text"] == expected(step), step
        for key in ("os", "appearance", "scale", "keyWindow", "reduceTransparency", "increaseContrast", "reduceMotion"):
            assert conditions[step + ".png"][key] == meta[key], (step, key)
        ref = rgb(native / (step + ".png"))
        assert ref.shape == (216, 592, 3)
        assert (ref.max(2) < 150).sum() > 500
        report[step] = dict(selectionUTF16=info["selection"], paragraphs=info["text"].count("\n")+1)

    report["title"]["swiftuiBoundsPt"] = title_bounds(*(rgb(native/(s+".png")) for s in ("start", "title")))
    x, y = origin
    report["title"]["glassloomBoundsPt"] = title_bounds(*(rgb(folder/(s+".png"))[y:y+216, x:x+592] for s in ("start", "title")))
    return report
