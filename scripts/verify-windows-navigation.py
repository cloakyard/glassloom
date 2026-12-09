#!/usr/bin/env python3
"""Compare the Windows navigation example with SwiftUI pixels, callbacks and native control trees."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-navigation.py")))
ROOT = study["REFERENCE"]
POINTER = study["STATES"]


def focus_states(keys_work):
    # No snapshot has been saved here. Back moves one level, independent of Home/Restore.
    album = "1"
    retained_path = "1/2" if keys_work else album
    def state(path):
        return (0, path, 0, "all")

    return {
        "root": state(""), "focused-open": state(""), "opened-space": state(album if keys_work else ""),
        "focused-back": state(album if keys_work else ""), "back-space": state(""),
        "reopen": state(album), "focused-photo": state(album), "photo-space": state(retained_path),
        "folders": (1, retained_path, 0, "all"), "favorites": (1, retained_path, 1, "all"),
        "library": (0, retained_path, 1, "all"), "retained": (1, retained_path, 1, "all"),
        "reselect": (1, retained_path, 1, "all"),
    }


def observations(folder, states):
    rows = json.loads((folder/"observations.json").read_text())["states"]
    assert [r["state"] for r in rows] == list(states) and len({r["window"] for r in rows}) == 1, folder
    assert all(r["title"] == "Glass navigation" and r["dpi"] == 96 and r["size"] == [620, 400]
               and r["windows"] == 1 and r["translation_px"] == [0, 0] for r in rows), folder
    return {r["state"]: r["automation"] for r in rows}


def controls(report, state, restore, native):
    tab, path, folder, split = state
    group, item, button = ("AXTabGroup", "AXRadioButton", "AXButton") if native else ("Tab", "TabItem", "Button")
    nodes = report["controls"]
    groups = [c for c in nodes if c["role"] == group]
    assert len(groups) == 1, nodes
    tabs = [(c["name"], c["selected"]) for c in nodes if c["role"] == item]
    assert tabs == [("Library", tab == 0), ("Folders", tab == 1)], tabs
    if not native:
        assert groups[0].get("selection") == [tabs[tab][0]], groups[0]
        assert all(c.get("container") == "ControlType.Tab" for c in nodes if c["role"] == item), nodes
    if tab:
        expected = {"Show sidebar" if split == "detail" else "Hide sidebar": True}
        if split == "all":
            expected.update({"Landscapes": folder != 0, "Favorites": folder != 1})
    else:
        link = {"": "Open album", "1": "View photo", "1/2": "End of album"}[path]
        expected = {link: path != "1/2", "Back": bool(path), "Home": bool(path), "Restore": restore}
    actual = [(c["name"], c["enabled"]) for c in nodes if c["role"] == button]
    assert len(actual) == len(expected) and dict(actual) == expected, (state, actual, expected)
    focused = report["focused"]
    return dict(selected=tabs[tab][0], buttons=dict(actual),
                focus=None if focused is None else [focused["role"], focused["name"]])


def focus_run(folder, theme, native, keys_work):
    states = focus_states(keys_work)
    events = study["check_trace"](folder, states)
    if native:
        conditions = json.loads((folder/"conditions.json").read_text())
        assert conditions["keyboardNavigation"] == keys_work and conditions["keyWindow"] and conditions["scale"] == 2
        assert conditions["appearance"] == ("NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua")
        assert not any(conditions[k] for k in ("reduceTransparency", "increaseContrast", "reduceMotion"))
        rows = {name: json.loads((folder/(name+".json")).read_text()) for name in states}
    else:
        rows = observations(folder, states)
    result = {}
    for name, state in states.items():
        row = controls(rows[name], state, False, native)
        scale = 2 if native else 1
        pixels = study["measure"](study["read"](folder/(name+".png"), scale), scale, theme, name, state)
        result[name] = dict(**row, card_pt=pixels["card_pt"])
    return dict(states=result, events=events)


def link_appearance(folder, scale):
    """Sample the flat face above and below the glyphs, clear of the curved ends."""
    result = {}
    for name in ("root", "album", "photo"):
        image = study["read"](folder/(name+".png"), scale)
        def sample(x, y, w, h):
            return np.median(image[y*scale:(y+h)*scale, x*scale:(x+w)*scale], axis=(0, 1)).tolist()
        result[name] = {"backdrop": sample(208, 238, 12, 4), "upper": sample(300, 233, 20, 2),
                        "lower": sample(300, 248, 20, 2)}
    return result


def windows(folder, theme):
    reference = ROOT/theme/"swiftui"
    native = study["inspect"](reference, 2, theme)
    trial = study["inspect"](folder, 1, theme)
    score = study["compare"](native, trial)
    rows = observations(folder, POINTER)
    pointer = {name: controls(rows[name], state, name == "home", native=False) for name, state in POINTER.items()}
    win = focus_run(folder/"focus", theme, native=False, keys_work=True)
    off = focus_run(ROOT/"focus/keyboard-off"/theme/"swiftui", theme, native=True, keys_work=False)
    for name, target in (("focused-open", "Open album"), ("focused-back", "Back"), ("focused-photo", "View photo")):
        assert win["states"][name]["focus"] == ["Button", target], name
        assert off["states"][name]["focus"] == ["AXWindow", ""], name
    for name in ("folders", "favorites", "retained", "reselect"):
        assert win["states"][name]["buttons"] == off["states"][name]["buttons"], name
        assert win["states"][name]["selected"] == off["states"][name]["selected"], name
    native_face = link_appearance(reference, 2)
    windows_face = link_appearance(folder, 1)
    for name in native_face:
        assert native_face[name]["backdrop"] == windows_face[name]["backdrop"], (theme, name)
    face_error = max(study["error"](native_face[name][part], windows_face[name][part])
                     for name in native_face for part in ("upper", "lower"))
    return dict(theme=theme, dpi=96, score=score, pointer=pointer,
                link_face=dict(swiftui=native_face, windows=windows_face, max_channel_error=face_error), windows=trial, focus_windows=win,
                focus_swiftui_keyboard_off=off,
                frames={name: hashlib.sha256((folder/(name+".png")).read_bytes()).hexdigest() for name in POINTER})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    folder = args.folder or ROOT/"windows"/args.theme
    result = windows(folder, args.theme)
    path = folder/"results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
    print("Windows navigation", args.theme, result["score"])
