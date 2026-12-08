"""Measure a continuously mounted button independently of the reinsertion replay."""
import argparse
import json
from pathlib import Path
import numpy as np
from fixture import read_rgb

SCENES = ("teal", "graphite", "ivory", "plum", "gray", "gold", "blue")
PHASES = ("rest", "idle", "held", "early", "settled", "released")
INACTIVE = ("idle", "early", "settled")
ARCHIVE = Path(__file__).resolve().parents[1]/"evidence/interaction/button/inactive"


def verify(root):
    result = {}
    y, x = np.indices((56, 180)) + .5
    dist = np.hypot(np.maximum(abs(x-90)-59, 0), y-28)-28
    masks = {"face": (dist < -4) & ((abs(y-28) >= 17) | (abs(x-90) >= 68)),
             "rim": (dist >= -4) & (dist <= 0)}
    for theme in ("light", "dark"):
        folders = {key: root/theme/key for key in ("swiftui", "gpui", "before")}
        if not folders["before"].exists():
            folders["before"] = ARCHIVE/theme/"before"
        settings = []
        for d in folders.values():
            data = json.loads((d/"faces.json").read_text())
            settings.append((data["os"], data["keyboardNavigation"]))
            assert data["scale"] == 2 and not any(data[k] for k in
                ("increaseContrast", "reduceMotion", "reduceTransparency"))
            for i, scene in enumerate(SCENES):
                for phase in PHASES:
                    assert data["phases"][scene+"-"+phase] == dict(key=int(phase not in INACTIVE),
                        actions=i+int(phase == "released")), (d, scene, phase)
        assert len(set(settings)) == 1
        errors = {}
        backdrops = set()
        for scene in SCENES:
            for phase in PHASES:
                key = scene+"-"+phase
                frames = {name: read_rgb(d, key) for name, d in folders.items()}
                background = frames["swiftui"][180, 140]
                backdrops.add(tuple(background))
                assert all(abs(f[180, 140]-background).max() <= 2 for f in frames.values()), key
                if phase not in INACTIVE:
                    assert np.array_equal(frames["gpui"], frames["before"]), (theme, key)
                    continue
                diff = {name: abs(frame[152:208,270:450]-frames["swiftui"][152:208,270:450])
                        for name, frame in frames.items() if name != "swiftui"}
                errors[key] = {name: {part: round(float(values[mask].mean()), 3)
                                      for part, mask in masks.items()} for name, values in diff.items()}
        assert len(backdrops) == len(SCENES)
        summaries = {}
        for group, scenes in (("calibration", SCENES[:4]), ("validation", SCENES[4:])):
            means = {name: {part: round(float(np.mean([errors[scene+"-"+phase][name][part]
                for scene in scenes for phase in INACTIVE])), 3) for part in masks}
                for name in ("before", "gpui")}
            assert means["gpui"]["face"] < means["before"]["face"], (theme, group, means)
            summaries[group] = means
        result[theme] = dict(scores=errors, **summaries)
        print(theme, summaries)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = verify(args.root)
    path = args.root/"results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
