#!/usr/bin/env python3
"""Check both split axes against SwiftUI geometry, held drags and AX observations."""
import argparse
import json
from pathlib import Path
import runpy

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROOF = ROOT/"evidence/verification/splits"
BASE = ROOT/"evidence/interaction/splits"
split = runpy.run_path(str(HERE/"verify-splits.py"))
windows = runpy.run_path(str(HERE/"verify-windows-components.py"))
touch = runpy.run_path(str(ROOT/"ports/windows/touch_checks.py"))
mac = runpy.run_path(str(HERE/"compare-split-access"))


def read(path):
    return json.loads(path.read_text())


def reference():
    report = read(PROOF/"swiftui.json")
    assert report["scale"] == 2 and report["keyboardUIMode"] == 0
    assert not any(report[k] for k in ("reduceMotion","increaseContrast","reduceTransparency"))
    steps = ["initial"]
    held = {}
    for index, axis in enumerate(("column", "row")):
        for phase in ("half", "full", "release", "reverse"):
            key = f"{axis}-{phase}"
            steps.append(key)
            if phase in ("full", "half"):
                expected = list(split["INITIAL"])
                expected[index] += (30,18)[index] * (0.5 if phase == "half" else 1)
                held[key] = expected
    steps += ["tab","backtab","focus-0-0","arrow-0","focus-1-0","arrow-1"]
    assert [s["step"] for s in report["states"]] == steps
    for state in report["states"]:
        items = state["controls"]
        key = state["step"].replace("release","full")
        expected = held.get(key, list(split["INITIAL"]))
        assert [item["AXValue"] for item in items] == expected, key
        for i, item in enumerate(items):
            assert item["AXRole"] == "AXSplitter" and item["writable"]
            assert item["AXOrientation"] == ("AXVerticalOrientation","AXHorizontalOrientation")[i]
            assert not item["AXFocused"] and not item["AXEnabled"]
            assert item["bounds"] == ([24+expected[0],16,1,88],[24,128+expected[1],400,1])[i]
    return held


def desktop():
    # Regrade the rule, both neighboring pane colors, and keyboard tint from PNGs.
    for theme in ("light","dark"):
        assert split["mac"](BASE,theme) == read(BASE/"results.json")[theme]
        linux = BASE/"linux"/theme
        assert split["linux"](linux,theme) == read(linux/"results.json")
        win = BASE/"windows"/theme
        replay = windows["layout"]("splits",win,theme,split)
        assert dict(windows_dpi=96,appearance=theme,**replay) == read(win/"results.json")
    mac["verify"]("splits",read(BASE/"macos/accessibility/splits.json"))
    cases = read(ROOT/"evidence/macos/inspection/split-focus/replays.json")["cases"]
    for gesture, start in (("mouse-resize",180),("touch-vertical-resize",100)):
        run = cases[gesture]["after"]
        for step,expected in (("cross",(start,0,start+48)),("release",(start+64,1,start+64))):
            assert tuple(run[step][k] for k in ("value","changes","dividerPt")) == expected
    for backend in ("x11","wayland"):
        runs = read(BASE/f"{backend}-motion.json")["examples"]["splits"]["interaction"]["runs"]
        for scale in ("1","2"):
            for axis in ("column","row"):
                drag = runs[scale]["motion"][axis]
                offsets = drag["offsets"]
                assert len(offsets)==15 and len(set(offsets))>=6
                assert max(offsets)>offsets[-1]>offsets[0] and drag["maxErrorPixels"]<=0.5
    path = ROOT/"evidence/windows/arm64/desktop/contacts/splits"
    nodes = read(path/"ranges.json")
    for stage in touch["SPLITS"]:
        with Image.open(path/f"{stage}.png") as image:
            touch["check_split"](stage,image.convert("RGB"),nodes[stage])


def web(path, held):
    reports = read(path)["reports"]
    speech = read(ROOT/"evidence/web/splits-access.json")["browsers"]
    assert set(reports) == {"chromium","webkit","firefox"}
    for engine, report in reports.items():
        for theme in ("light","dark"):
            for scale in (1,2):
                key = f"{theme}-{scale}"
                assert report["held"][key] == held, (engine,key)
                score = report["scores"][key]
                assert score["checked_focus_and_values"] == 24 and score["pointer_states"] == 15
                assert score["keyboard_states"] == 7 and score["host_changes"] == 2
                assert score["divider_thickness_pt"] == 1
                for axis in ("column","row"):
                    assert 0 <= score[f"max_{axis}_error_pt"] <= (0.5 if scale==1 else 0)
        for axis in ("column","row"):
            entry = speech[engine]["steps"][axis]
            assert entry["target"] in " ".join(entry["utterances"])
    for shot, x, rgb in (("grip-before",254,(137,186,239)),("grip-after",254,(229,229,229)),
                         ("key-after",216,(137,186,239))):
        with Image.open(PROOF/f"{shot}.png") as image:
            assert image.convert("RGB").getpixel((x,58)) == rgb


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web",type=Path,default=PROOF/"web.json")
    args = parser.parse_args()
    held = reference()
    desktop()
    web(args.web,held)
    print("HSplitView and VSplitView passed on macOS, Linux, Windows and Web")
