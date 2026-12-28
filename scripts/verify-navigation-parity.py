#!/usr/bin/env python3
"""Regrade photo navigation, keyboard transfer, pane reflow and saved sizes."""
from pathlib import Path
import argparse
import json
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
PROOF = HERE.parent / "evidence/verification/navigation"
rings = runpy.run_path(str(HERE / "verify-navigation-focus.py"))
windows = rings["replay"]
nav = rings["navigation"]
ROOT = nav["REFERENCE"]
motion = runpy.run_path(str(HERE / "verify-navigation-motion.py"))
mac = runpy.run_path(str(HERE / "compare-split-access"))
waypoints = runpy.run_path(str(HERE / "verify-waypoints.py"))
# Equivalent visible destinations. The second Back on Linux retains the
# disabled button's focus. AX on the Mac returns it to the window.
MATCH = {"root":"root", "focus-open":"focused-open", "opened":"opened-space",
         "focus-photo":"focused-photo", "photo":"photo-space", "focus-back":"photo-space",
         "back":"focused-back", "closed":"back-space"}
ENGINES = {"chromium", "webkit", "firefox"}


def read(path):
    return json.loads(path.read_text())


def access(mac_path, linux_path, native, swift_rings):
    transitions = ["tab=0 path=" + route + " folder=0 split=all" for route in ("1","1/2","1","")]
    events = (mac_path / "events.txt").read_text().splitlines()
    assert [s.removeprefix("navigation event ") for s in events if s.startswith("navigation event ")] == transitions
    for step, reference in MATCH.items():
        state = read(mac_path / (step+".json"))
        expected = native["states"][reference]
        buttons = [(c["name"],c["enabled"]) for c in state["controls"] if c["role"]=="AXButton" and c["name"]]
        assert len(buttons) == 4 and dict(buttons) == expected["buttons"]
        focused = state["focused"]
        if step in ("root","closed"):
            assert focused["role"] == "AXWindow"
        else:
            assert [focused["role"], focused["name"]] == expected["focus"], step
    for backend in ("x11","wayland"):
        path = linux_path / backend
        report = read(path / "access.json")
        assert report["backend"] == backend and report["scale"] == 2
        assert report["events"] == transitions
        for row, (step, reference) in zip(report["states"],MATCH.items(),strict=True):
            assert row["step"] == step
            expected = native["states"][reference]
            controls = row["controls"]
            assert len(controls)==4 and all(c["role"]=="button" for c in controls)
            assert {c["name"]:c["enabled"] for c in controls} == expected["buttons"]
            assert [c["name"] for c in controls if c["focused"]] == ([expected["focus"][1]] if step!="root" else [])
            image = nav["read"](path / (step+".png"),2)
            measured = nav["measure"](image,2,"light",reference,windows["focus_states"](True)[reference])
            assert nav["error"](measured["card_pt"],expected["card_pt"]) <= 1
            # Exclude the colored subpixel text fringes in the middle of the
            # buttons. The painted outline must still cross the upper and lower bands.
            for center in (242,365):
                image[(center-9)*2:(center+9)*2] = 0
            for target, rect in rings["TARGETS"].items():
                actual = rings["ring"](image,2,rect)
                edge = swift_rings[reference]["rings_pt"][target]
                assert (actual is None) == (edge is None), (backend,step,target)
                if edge:
                    assert nav["error"](actual,edge) <= 5, (backend,step,target,actual,edge)
    print("Navigation · 8 AX and 16 AT-SPI samples, 32 Linux focus probes")


def panes():
    folder = mac["ARCHIVE"]
    mac["verify"]("waypoints",read(folder/"waypoints.json"))
    mac["verify_persistence"](folder/"persistence.json")
    focus = {step["step"]:name for step, _, name in mac["NAVIGATION"]}
    for backend, scales in (("windows",["1"]),("x11",["1","1.25","1.5","2"]),("wayland",["1","2"])):
        folder = ROOT / ("windows" if backend=="windows" else "linux")
        run = read(folder / ("wayland-columns.json" if backend=="wayland" else "columns.json"))
        assert run["stateCount"] == 20*len(scales) and run["dividerCount"] == 27*len(scales)
        assert set(run["maxDividerErrorPixels"]) == set(scales)
        assert all(0 <= e <= 1 for e in run["maxDividerErrorPixels"].values())
        assert list(run["states"]) == list(waypoints["STAGES"])
        for key, widths in waypoints["STAGES"].items():
            actual, label = run["states"][key]
            assert actual == list(widths)
            if key in ("compact","pages","note","back","journal","entry","pair","restored"):
                assert label == focus[key]
            elif key == "mirrored":
                assert label == focus["restored"]
            elif key == "initial":
                assert label == "Waypoints"
            else:
                pages = key in ("dragging","cancelled","step") or (key=="accessible" and backend=="windows")
                assert label == ("Resize pages" if pages else "Resize journals")
        phases = read(folder / (backend+"-persistence.json"))["phases"]
        assert phases["save"]["panes"]["cancelled"] == phases["restore"]["panes"]["initial"] == [189,305]
        assert phases["restore"]["panes"]["wide"] == [189,305]
        assert phases["future"]["panes"]["initial"] == [181,239]
        for phase in phases.values():
            assert set(phase["runs"]) == set(scales)
            assert all(0 <= r["maxDividerErrorPixels"] <= 1 for r in phase["runs"].values())
    print("Waypoints · 21 AX states, 140 Linux and Windows states, committed widths restored")


def link_pixels(folder):
    # The browser clip is 160 × 48 at 2× centered on the button. Use the
    # same area around the SwiftUI link center at (310,242) for all routes.
    def pixels(path):
        with Image.open(path) as image:
            assert image.size == (320,96)
            return np.asarray(image.convert("RGB"),dtype=np.int16)

    def edges(image):
        mask = np.abs(image - image[48,1]).max(axis=2) > 12
        values = []
        for y in (27,31,38,48,58,65,69):
            indices = np.flatnonzero(mask[y])
            assert indices.size
            values.extend((indices[0],indices[-1]))
        return np.array(values)/2

    def strips(image):
        return np.array([np.median(image[y:y+4,140:180],axis=(0,1)) for y in (30,60)])

    boundary = paint = 0
    for engine in ENGINES:
        for theme in ("light","dark"):
            path = folder / engine / theme
            log = read(path/"states.json")
            for name, label in (("root","Open album"),("album","View photo"),("photo","End of album")):
                state = log[name]
                assert state["label"] == label and min(state["hit"])>=44 and state["face"][1]==24
                native = nav["read"](ROOT/theme/"swiftui"/(name+".png"),2)[436:532,460:780]
                sample = pixels(path/(name+".png"))
                assert np.array_equal(sample[48,1],native[48,1])
                boundary = max(boundary,np.abs(edges(sample)-edges(native)).max())
                paint = max(paint,np.abs(strips(sample)-strips(native)).max())
                # Check for readable glyphs in the center, clear of the rim.
                ink = np.abs(sample[32:64,80:240]-sample[48,1]).max(axis=2)
                assert (ink > 60).sum() > 250
            root = pixels(path/"root.png")
            direction = -1 if theme=="light" else 1
            for key in ("held","outside","return","cancel"):
                frame = pixels(path/(key+".png"))
                assert np.abs(edges(frame)-edges(root)).max() <= 2
                delta = direction * (strips(frame)-strips(root))
                if key in ("held","return"):
                    assert delta.min() >= 15
                else:
                    assert np.abs(delta).max() <= 1
    assert boundary <= 2 and paint <= 5, (boundary, paint)
    print(f"Web · 18 link faces, 24 press samples, largest edge error {boundary} pt, face error {paint}/255")


def web(path):
    reports = read(path)["engines"]
    assert set(reports) == ENGINES
    saved = read(HERE.parent/"evidence/web/pane-persistence.json")
    for engine, report in reports.items():
        assert report["surface"] == "WebGL 2"
        assert saved[engine]["exactNavigation"] == dict(version=1,sidebarWidth=198.5,contentWidth=243)
        for theme in ("light","dark"):
            trial = report[theme]
            trace = (ROOT/theme/"swiftui/states.txt").read_text().splitlines()
            assert [k+" "+v for k,v in trial["samples"].items()] == trace
            assert trial["events"] == 12 and abs(trial["shift"]-88)<=.5
            assert all(trial[k] for k in ("history","reload","emulatedTouch"))
            assert trial["focus"] == {"root":"", "focused-open":"Open album", "opened-space":"View photo",
                "focused-back":"Back", "back-space":"Open album", "reopen":"View photo",
                "focused-photo":"View photo", "photo-space":"Back", "folders":"Folders",
                "favorites":"Hide sidebar", "library":"Library", "retained":"Folders", "reselect":"Folders"}
            for section, expected in (
                ("stack", {"Open album":["Landscapes","View photo"], "Back":["Library","Open album"]}),
                ("motion", {"Hide sidebar":[True,"false","Alpine lake"], "Show sidebar":[True,"true","Alpine lake"]}),
            ):
                steps = [(mode, action) for mode in ("no-preference","reduce") for action in expected]
                for row, (mode, action) in zip(trial[section],steps,strict=True):
                    assert row["action"] == action and row["reducedMotion"] == mode
                    assert len(row["samples"]) == 4
                    for offset, *state in row["samples"]:
                        assert state == expected[action] and abs(offset-(88 if action=="Show sidebar" else 0))<=.5
    print("Web · 102 pointer states, 78 keyboard states and 192 layout samples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac", type=Path, default=PROOF/"mac")
    parser.add_argument("--linux", type=Path, default=PROOF)
    parser.add_argument("--web", type=Path, default=PROOF/"web.json")
    parser.add_argument("--links", type=Path, default=PROOF/"links")
    args = parser.parse_args()
    for theme in ("light","dark"):
        assert nav["mac"](ROOT,theme) == read(ROOT/"results.json")[theme]
        assert motion["compare"](ROOT/"motion",theme) == read(ROOT/"motion/motion.json")[theme]
        assert nav["linux"](ROOT/"linux"/theme,theme) == read(ROOT/"linux"/theme/"results.json")
        win = ROOT/"windows"/theme
        trial = windows["windows"](win,theme)
        assert trial == read(win/"results.json") and trial["link_face"]["max_channel_error"] <= 5
        ref = ROOT/"focus/keyboard-on"/theme/"swiftui"
        matched = rings["compare"](win/"focus",ref,theme,require_match=True)
        assert matched == read(win/"focus/rings-keyboard-on.json")
        if theme=="light":
            access(args.mac,args.linux,windows["focus_run"](ref,theme,True,True),matched["swiftui"])
    panes()
    web(args.web)
    link_pixels(args.links)
