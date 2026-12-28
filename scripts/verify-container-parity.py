#!/usr/bin/env python3
"""Check shared circular glass against the SwiftUI container, including an interrupted separation."""
import argparse
import csv
import json
from pathlib import Path
import runpy

import numpy as np
from toolbar_metrics import read_rgb, specimen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "evidence"
PAIR = ROOT / "interaction/toolbar-group"
GROUP = runpy.run_path(str(HERE / "verify-groups.py"))
WIN = runpy.run_path(str(HERE / "verify-windows-progress-groups.py"))
GAPS = [32, 20, 16, 12, 8, 4, 0, 4, 8, 12, 8, 16, 20, 32]


def read(path):
    return json.loads(path.read_bytes())


def accessibility(row, native, webkit):
    assert row["gaps"] == GAPS and row["clicks"] == native["actions"] == [[1, 0], [1, 0], [1, 1]]
    assert row["tree"].splitlines() == ['- button "Decrease"', '- button "Increase"']
    assert row["traversal"] == ("focus" if webkit else "Tab")
    assert row["focus"] == [["Decrease", 1, 1], ["Decrease", 2, 1],
                             ["Increase", 2, 1], ["Increase", 2, 2]]


def web_frames(sheet, native):
    assert sheet.shape == (len(GAPS)*128, 384, 3)
    seen = {}
    errors, overlaps = [], []
    for frame, gap in zip(np.vsplit(sheet, len(GAPS)), GAPS, strict=True):
        if gap in seen:
            assert np.array_equal(seen[gap], frame), ("changed on reversal", gap)
        seen[gap] = frame
        mask, height = WIN["inspect_group"](frame, (44, 44), (gap,), 64, 2)
        name = f"approach-{gap}" if gap else "touching"
        ref = specimen(native / f"{name}.png")
        target, expected = WIN["inspect_group"](ref, (44, 44), (gap,), 400, 2)
        errors.append(abs(height[0]-expected[0]))
        overlaps.append(GROUP["iou"](mask, target))
    assert max(errors) <= 2 and min(overlaps) >= .99
    return max(errors), round(float(min(overlaps)), 4)


def verify(folder):
    with GROUP["CASES"].open() as source:
        cases = list(csv.DictReader(source))
    buttons = read(PAIR / "ax.json")
    assert len(buttons) == 8
    for b in buttons:
        gap = int(b["button"].split()[1])
        assert b["focused"] and b["gaps_pt"] == [gap]*7
    assert [b["gaps_pt"][0] for b in buttons] == [0, 4, 8, 12, 16, 24, 32, 48]
    for theme in ("light", "dark"):
        pair = PAIR / "pair"
        native = pair / theme / "swiftui"
        conditions = read(native / "conditions.json")
        assert conditions["os"].startswith("Version 27.")
        for trio, source in ((False, pair), (True, PAIR/"three")):
            measured = GROUP["mac"](source, theme, cases, trio, False, False, False)
            assert measured == read(source / "results.json")[theme]
        linux = PAIR / "linux" / theme
        scaled = GROUP["linux"](linux, theme, True, False, False, False)
        assert scaled == read(linux/"results.json")
        # Use the same third (44 pt, 32 pt spacing) lane on SwiftUI and the guest.
        ref = read(PAIR / "three/results.json")[theme]["swiftui"]["bridge_height_pt"]
        for run in scaled[theme].values():
            for stage, sample in run["samples"].items():
                name = "approach-8" if stage in ("joined", "restored", "reset") else "approach-32"
                assert max(abs(np.subtract(sample["bridge_height_pt"], ref[name][4:6]))) <= 2
        for layout in ("pair", "horizontal", "vertical"):
            WIN["grade_layout"](ROOT / "interaction/groups/windows" / theme / layout, theme, layout)
        for engine in ("chromium", "firefox", "webkit"):
            accessibility(read(folder / f"{engine}.json"), conditions, engine == "webkit")
            print(theme, engine, "max bridge error and minimum overlap",
                  web_frames(read_rgb(folder / f"{engine}-{theme}.png"), native))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without optimization to enable verification.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=ROOT / "verification/container/web")
    verify(parser.parse_args().web)
