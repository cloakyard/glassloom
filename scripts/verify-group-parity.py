#!/usr/bin/env python3
"""Compare transparent Group layout and conditional AppKit accessibility traversal."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
PROOF = HERE.parent / "evidence/verification/group"
WINDOWS = runpy.run_path(str(HERE / "verify-windows-layouts.py"))
FORM = WINDOWS["FORM"]
MARKERS = ["group-a", "group-b", "sibling"]
CHILDREN = ["First", "Second", "Outside"]
NATIVE = "start first-on second-on omit reinsert empty outside-on restored reverse normal".split()
# Each traversal step without a SwiftUI edit must keep the preceding AX tree.
STEPS = ("start first-on next second-on outside omit back out reinsert empty alone "
         "outside-on restored prev reverse normal first wrap-back wrap-next").split()
FOCUS = [0, 0, 1, 1, 2, 2, 0, 2, 2, 2, 2, 2, 2, 1, 1, 1, 0, 2, 0]


def markers():
    root = FORM["REFERENCE"]
    web = json.loads((PROOF.parent / "collections/web.json").read_bytes())
    assert set(web) == {"chromium", "firefox", "webkit"}
    for theme in ("light", "dark"):
        # Recompute edges and pointer ownership from images and callback logs.
        mac = FORM["mac"](root, theme)
        assert mac["os"].startswith("Version 27.")
        linux = FORM["linux"](root / "linux" / theme, theme)
        assert set(linux) == {"x11-1", "x11-2", "wayland-1", "wayland-2"}
        if theme == "light":
            WINDOWS["form"](root / "windows/light", root / "light/swiftui")
        native = mac["swiftui"]
        assert native["hits"][5:9] == ["group-a", *MARKERS]
        expected = {}
        for state, record in native["states"].items():
            boxes = {key: record["tiles"][key] for key in MARKERS}
            a, b, c = boxes.values()
            gaps = [a[0] - b[2], b[0] - c[2]] if state == "mirrored" else [b[0] - a[2], c[0] - b[2]]
            assert gaps == [14, 10], (state, boxes)
            expected[state] = boxes
        expected["restored"] = expected["wide"]
        for run in web.values():
            group = run[theme]["groups"]
            assert group["result"] == expected and group["focus"] == [*MARKERS, "group-b"]


def trace(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def reference(rows):
    assert rows[0]["os"].startswith("Version 27.") and rows[0]["scale"] in (1, 2)
    result = {}
    checked = set()
    for step, row in zip(NATIVE, rows, strict=True):
        assert row["step"] == step
        if step.endswith("-on"):
            checked.add(step.removesuffix("-on").capitalize())
        names, left = CHILDREN, [4, 40, 72]
        if step == "omit":
            names, left = ["First", "Outside"], [4, 36]
        elif step in ("empty", "outside-on"):
            names, left = ["Outside"], [0]
        elif step == "reverse":
            left = [4, 48, 88]
        assert row["controls"] == [
            dict(label=name, x=x, role="AXCheckBox", value=int(name in checked), focused=False)
            for name, x in zip(names, left, strict=True)
        ], step
        result[step] = row["controls"]
    return result


def compare(native, rows):
    expected = reference(native)
    assert all(rows[0][k] == native[0][k] for k in ("os", "scale"))
    misplaced = []
    for step, index, row in zip(STEPS, FOCUS, rows, strict=True):
        assert row["step"] == step and row["gpuiFocus"] == CHILDREN[index], row
        if step in expected:
            controls = expected[step]
        if row["controls"] != controls:
            # Retain order failures separately. A corrupt value, missing child
            # or redundant container must also fail on the negative control.
            assert len(row["controls"]) == len(controls) and all(c in row["controls"] for c in controls), row
            misplaced.append(step)
    return misplaced


def reject_corruptions(native, rows):
    def mutate(step, edit):
        trial = deepcopy(rows)
        edit(trial[STEPS.index(step)])
        try:
            if compare(native, trial):
                return
        except AssertionError:
            return
        raise AssertionError(f"accepted damaged observation at {step}")

    mutate("omit", lambda r: r["controls"].append(rows[0]["controls"][1]))
    mutate("empty", lambda r: r["controls"].insert(0, {"role": "AXGroup"}))
    mutate("back", lambda r: r.update(gpuiFocus="Second"))
    mutate("restored", lambda r: r["controls"][1].update(value=0))
    mutate("prev", lambda r: r["controls"].reverse())
    mutate("reverse", lambda r: r["controls"][2].update(x=72))
    mutate("normal", lambda r: r["controls"][0].update(role="AXButton"))
    mutate("wrap-back", lambda r: r.update(gpuiFocus=""))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--swiftui", type=Path, default=PROOF / "swiftui.jsonl")
    parser.add_argument("--mac", type=Path, default=PROOF / "mac.jsonl")
    args = parser.parse_args()
    recorded = trace(PROOF / "swiftui.jsonl")
    assert compare(recorded, trace(PROOF / "before.jsonl")) == ["reinsert", *STEPS[12:]]
    swiftui, mac = trace(args.swiftui), trace(args.mac)
    failures = compare(swiftui, mac)
    assert not failures, ("AX child order", failures)
    reject_corruptions(swiftui, mac)
    markers()
    print("Group · 11 desktop and 6 Web layouts with reflow, 10 SwiftUI and 19 GPUI states on Mac")
    print("AppKit order · 8 mismatches before, 0 after. Rejected 8 altered states.")
