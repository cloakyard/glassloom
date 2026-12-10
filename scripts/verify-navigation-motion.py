#!/usr/bin/env python3
"""Check sparse post-release navigation samples, without inferring presentation latency."""
import argparse
import json
import runpy
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-navigation.py")))
STEPS = ("album", "back", "collapsed", "expanded")
DELAYS = (20, 100, 200, 350)


def inspect(folder, theme, native):
    swift = json.loads((folder.parent/"swiftui/conditions.json").read_text())
    assert swift["scale"] == 2 and swift["keyWindow"]
    assert swift["appearance"] == ("NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua")
    assert not any(swift[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"conditions.json").read_text())
    samples = (folder/"samples.txt").read_text().splitlines()
    result = {}
    for (name, delay), sample in zip(((a, t) for a in STEPS for t in DELAYS), samples, strict=True):
        frame, start, end = sample.split()
        assert frame == f"{name}-{delay}" and delay-1 <= float(start) < float(end)
        if not native:
            w = windows[frame+".png"]
            assert w["applicationActive"] and w["mainWindow"] and all(w[k] == v for k, v in swift.items())
        image = study["read"](folder/(frame+".png"), 2, not native)
        card = study["measure"](image, 2, theme, name)["card_pt"]
        result[frame] = dict(request_ms=round(float(start), 2), returned_ms=round(float(end), 2), card_pt=card)
    return result


def compare(root, theme):
    native = inspect(root/theme/"swiftui", theme, True)
    trial = inspect(root/theme/"gpui", theme, False)
    error = max(study["error"](native[k]["card_pt"], trial[k]["card_pt"]) for k in native)
    assert error <= 1
    return dict(swiftui=native, gpui=trial, max_card_edge_error_pt=error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    results = {theme: compare(args.root, theme) for theme in ("light", "dark")}
    path = args.root/"motion.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == results
    else:
        path.write_text(json.dumps(results, indent=2)+"\n")
    print("Verified 32 paired navigation samples across four transitions")
