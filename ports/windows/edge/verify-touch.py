"""Recheck the -Touch receipts and the pixels at the two moving tab locations."""
import argparse
import json
from pathlib import Path
from statistics import mean

from PIL import Image, ImageChops, ImageStat


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify(directory):
    report = json.loads((directory / "result.json").read_text(encoding="utf-8-sig"))
    require(report["mode"] in ("default-touch", "software-touch"), "Expected a touch report")
    require(report["result"] == "passed" and report["stage"] == "done" and report["exceptions"] == 0,
            "Incomplete run, fallback or page exception")
    require(len(report["steps"]) == 52 and len(report["screens"]) == 8, "Incomplete matrix")
    for percent in (100, 125, 150, 200):
        scale = percent / 100
        reduced = percent >= 150
        prefix = f"scale-{percent}"
        steps = {name.removeprefix(prefix + "-touch-"): data for name, data in report["steps"].items()
                 if name.startswith(prefix + "-touch-")}
        size = [round(390 * scale), round(720 * scale)]
        for name in ("fader", "tabs"):
            setup = steps[name]
            require(setup["viewport"] == [390, 720, scale] and setup["reduced"] is reduced and
                    setup["touchPoints"] >= 1 and setup["dark"] == (name == "fader"), f"{prefix} {name}")
            require(all(min(p["width"], p["height"]) >= 44 for p in setup["points"].values()),
                    f"{prefix} undersized control")
        for name, stage in steps.items():
            if "status" in stage:
                require(stage["status"].startswith(("WebGL 2", "WebGPU")) and stage["visible"],
                        f"{prefix} {name} absent renderer")
        require(steps["auto"]["ink"] == ["white"] * 5 and steps["reverse"]["ink"] == ["black"] * 5 and
                steps["auto"]["pixel"] != steps["reverse"]["pixel"], f"{prefix} adaptive ink")
        for name, value, cancels, lifts in [("hold", 50, 0, 0), ("high", 100, 0, 0), ("low", 0, 0, 0),
                                            ("rollback", 50, 1, 0), ("commit", 100, 1, 1)]:
            state = steps[name]
            require(state["value"] == value and state["changes"] == [100] * lifts and
                    (state["downs"], state["cancels"], state["lifts"]) == (1 + lifts, cancels, lifts),
                    f"{prefix} {name} unexpected value, change or contact count")
        for name, target, downs, cancels, lifts in [("preview", "saved", 1, 0, 0), ("cancel", "guide", 1, 1, 0),
                                                   ("return", "route", 2, 1, 0), ("release", "route", 2, 1, 1)]:
            state = steps[name]
            tab = steps["tabs"]["points"][target]
            face = state["face"]
            raised = name in ("preview", "return") and not reduced
            require(state["buffer"] == size and state["target"] == target and state["tab"] == tab and
                    state["selected"] == ("route" if lifts else "guide") and
                    (state["downs"], state["cancels"], state["lifts"]) == (downs, cancels, lifts),
                    f"{prefix} {name} panel or touch mismatch")
            require(all(abs(face[k] - tab[k]) < (12 if raised else .5) for k in ("x", "y")),
                    f"{prefix} {name} wrong center")
            for key in ("width", "height"):
                delta = face[key] - tab[key]
                require(delta > 4 if raised else abs(delta) < .5, f"{prefix} {name} wrong {key}")

        def image(stage):
            file = f"{prefix}-{stage}.png"
            require(file in report["screens"], f"Missing {file}")
            with Image.open(directory / file) as source:
                require(source.format == "PNG" and list(source.size) == size, f"Wrong dimensions in {file}")
                return source.convert("RGB")

        diff = ImageChops.difference(image("preview"), image("release"))
        for target in ("route", "saved"):
            tab = steps["tabs"]["points"][target]
            x, y, w, h = (tab[k] for k in ("x", "y", "width", "height"))
            crop = tuple(round(n * scale) for n in (x - w / 2, y - h / 2, x + w / 2, y + h / 2))
            require(mean(ImageStat.Stat(diff.crop(crop)).mean) > 1, f"{prefix} stale pixels on {target}")
    print(f"{report['mode']} passed 52 states and eight captures at four emulated scales")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
