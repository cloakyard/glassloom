"""Extract stamped release widths for quick forward taps in archived iPad movies."""
import json
from pathlib import Path
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parents[5]
movie = runpy.run_path(str(ROOT / "scripts/compare-tabs"))
rim = runpy.run_path(str(ROOT / "scripts/measure-tab-press.py"))["rim"]


def touch(point):
    return {key: point[key] for key in ("x", "y", "seconds", "delivered")}


def scan(folder, theme):
    source = folder / theme
    conditions = json.loads((source / "conditions.json").read_text())
    assert conditions["fixture"] == "tabs" and conditions["platform"] == "iPadOS"
    assert conditions["tabPositionProbe"] and not conditions["reduceMotion"]
    log = (folder / f"{theme}-tests.log").read_text()
    targets = [dict(label=name, rect=list(map(float, rect.split(", "))))
               for name, rect in re.findall(r"Tab target (\w+) \(([\d., ]+)\)", log)[:3]]
    names = tuple(t["label"] for t in targets)
    assert names in [("Map", "Routes", "Saved"), ("Map", "Destinations", "Pins")]
    # The standard detector excludes widths below 95% of the shortest
    # target. The compressed Pins rim can fall outside that range.
    taps = {1: 1, 5: 2} if names[2] == "Saved" else {1: 1}
    traces = {}
    for i, target in taps.items():
        down, up = json.loads((source / f"gesture-{i}.json").read_text())
        assert (down["phase"], up["phase"]) == ("down", "up")
        assert down["bindings"]["selection"] == 0 and up["bindings"]["selection"] == target
        assert 0 < up["seconds"] < 0.1 and (down["x"], down["y"]) == (up["x"], up["y"])
        release = [dict(stamp=j, elapsed=s["elapsed"], center=None, width=None)
                   for j, s in enumerate(up["releaseMotion"])]
        traces[i] = {"capture": folder.name.partition(".")[2], "theme": theme, "gesture": i,
                     "targets": targets, "down": touch(down), "up": touch(up),
                     "from": 0, "to": target, "release": release}
    seen = set()
    study = dict(conditions=conditions, targets=targets)
    rects = [t["rect"] for t in targets]
    for rows, bar in movie["frames"](folder / f"{theme}.mp4", study):
        stamp = movie["marker"](rows, conditions["scale"])
        if not stamp or stamp in seen:
            continue
        index, phase, sample = stamp
        if index+1 not in taps or phase != "release":
            continue
        seen.add(stamp)
        point = traces[index+1]["release"][sample]
        point["center"], point["width"] = rim(bar, conditions["scale"], rects) or (None, None)
    for trace in traces.values():
        assert any(pt["width"] is not None for pt in trace["release"])
        yield trace


if __name__ == "__main__":
    entries = (entry for folder in map(Path, sys.argv[1:]) for theme in ("light", "dark")
               for entry in scan(folder, theme))
    print("[")
    print(",\n".join(json.dumps(row, separators=(",", ":")) for row in entries))
    print("]")
