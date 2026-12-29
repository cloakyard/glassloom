#!/usr/bin/env python3
"""Check real editor accessibility records, builder choices and adaptive hit paths."""
import argparse
from itertools import groupby
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

probe = runpy.run_path(str(Path(__file__).with_name("verify-adaptive.py")))
recorded = probe["ROOT"] / "evidence/verification/adaptive-layout/desktop"
stages = ["initial", "focus-first", "type-first", "tab", "type-second", "backtab"]
guests = [*stages[:2], "touch", *stages[2:4], "desktop", *stages[4:]]
slots = {"slot 46 108 348 96": "row", "slot 27 92 346 96": "column"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def builders(path, eager, switches):
    lines = path.read_text().splitlines()
    expected = ["profile Touch", "profile Desktop"] if switches else []
    assert [s for s in lines if s.startswith("profile ")] == expected, path
    choices, calls = [], []
    for line in lines:
        if line.startswith("profile "):
            assert choices and choices[-1] == ("row" if line == "profile Touch" else "column")
        elif line in slots:
            choices.append(slots[line])
            calls.append([])
        else:
            assert line in ("build row", "build column") and calls, (path, line)
            calls[-1].append(line.split()[1])
    assert [k for k, _ in groupby(choices)] == ["row", "column", "row"], (path, choices)
    for choice, actual in zip(choices, calls):
        assert actual == (["row", "column"] if eager else [choice]), (path, choice, actual)
    return dict(passes=len(choices), builders=sum(map(len, calls)), switches=len(expected))


def editors(root):
    mac = root / "mac"
    stable = read(mac / "stable.json")
    branch = read(mac / "branches.json")
    assert stable["os"] == branch["os"]
    assert [s["appFocus"] for s in stable["states"]] == [-1, 0, 0, 1, 1, 0]
    assert [[c["value"] for c in s["controls"]] for s in stable["states"]] == [
        ["", ""], ["", ""], ["a", ""], ["a", ""], ["a", "b"], ["a", "b"]]
    stats = {}
    for label, folder, stem, role, dx, dy, inset in (
        ("stable", mac, "stable", "AXTextField", 0, 0, 0),
        ("eager", mac, "eager", "AXTextField", 40, 34, 1),
        ("lazy", mac, "lazy", "AXTextField", 40, 34, 1),
        ("linux", root / "linux", "fields", "entry", 0, 0, 0),
        ("windows", root / "windows", "fields", "ControlType.Edit", 0, 0, 1),
    ):
        data = read(folder / f"{stem}.json")
        guest = stem == "fields"
        if not guest:
            assert data["scale"] == 2 and data["os"] == stable["os"]
            assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
        states = data["states"]
        assert [s["step"] for s in states] == (guests if guest else stages)
        for state in states:
            step = state["step"]
            idx = stages.index({"touch": "focus-first", "desktop": "tab"}.get(step, step))
            ref = stable["states"][idx]
            if not guest:
                assert state["appFocus"] == ref["appFocus"], (label, step)
            assert len(state["controls"]) == 2, (label, step)
            positions = [(116, 112), (116, 144)] if idx in (2, 3) else [(46, 144), (226, 144)]
            for i, field in enumerate(state["controls"]):
                x, y = positions[i]
                assert field["role"] == role and field["enabled"] is True, (label, step, field)
                assert field["name"] == ("Enter name", "Enter city")[i]
                assert field["value"] == ref["controls"][i]["value"], (label, step, field)
                assert field["focused"] is (ref["appFocus"] == i), (label, step, field)
                assert field["bounds"] == [x + dx + inset, y + dy + inset,
                                           168 - 2 * inset, 24 - 2 * inset], (label, step, field)
        if label != "stable":
            stats[label] = dict(fields=2 * len(states),
                                **builders(folder / f"{stem}.log", stem == "eager", guest))
    # Observe the separate copies, without requiring SwiftUI to keep losing focus.
    assert [s["step"] for s in branch["states"]] == stages
    for original, duplicated in zip(stable["states"][:3], branch["states"][:3]):
        assert len(duplicated["controls"]) == 2
        for a, b in zip(original["controls"], duplicated["controls"]):
            assert all(a[k] == b[k] for k in ("bounds", "name", "value", "role", "enabled"))
    return dict(swiftui=stable["os"], branch_focus=[s["appFocus"] for s in branch["states"]], runs=stats)


def compare(root):
    report = dict(editors=editors(root), sweeps={}, archived={})
    archive = probe["REFERENCE"]
    for theme in ("light", "dark"):
        mac = probe["mac"](root / "mac", theme)
        assert report["editors"]["swiftui"] == mac["os"]
        ref = mac["swiftui"]
        report["sweeps"]["mac-" + theme] = mac["score"]
        for host, folder in (("linux", root / "linux" / theme), ("windows", root / "windows")):
            if host == "windows" and theme != "light":
                continue
            run = probe["inspect"](folder, 1, theme)
            report["sweeps"][host + "-" + theme] = probe["compare"](ref, run, 1)
        saved = archive / "linux" / theme
        trials = probe["linux"](saved, theme, root / "mac")
        assert trials == read(saved / "results.json")
        for key, trial in trials.items():
            report["archived"][key + "-" + theme] = trial["score"]
        windows = probe["inspect"](archive / "windows" / theme, 1, theme)
        report["archived"]["windows-" + theme] = probe["compare"](ref, windows, 1)
        for name in probe["STATES"]:
            with Image.open(saved / "x11-1" / (name + ".png")) as old, \
                    Image.open(root / "linux" / theme / (name + ".png")) as new:
                assert np.array_equal(np.asarray(old.convert("RGB")), np.asarray(new.convert("RGB"))), name
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=recorded)
    parser.add_argument("--editors-only", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without Python optimization so all comparisons execute")
    print(json.dumps((editors if args.editors_only else compare)(args.root), indent=2))
