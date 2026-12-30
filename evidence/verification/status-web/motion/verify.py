"""Regrade Capture input and appearance against the SwiftUI recordings."""
import argparse
import json
import math
import re
from pathlib import Path
from statistics import mean

from PIL import Image, ImageChops, ImageStat

HERE = Path(__file__).resolve().parent
MAC = HERE.parents[1] / "status-mac"
LIFT = HERE.parents[2] / "interaction/convergence/menu/lift.json"


def load(path):
    return json.loads(path.read_text())


def native(folder):
    menu = {e["step"]: e for e in load(MAC / "menu.json")}
    panel = {e["step"]: e for e in load(MAC / "panel.json")}
    assert menu["menu"]["menu"][2:] == [129, 82] and "menu" not in menu["cancel"]
    assert panel["panel"]["window"][2:] == [288, 162] and "window" not in panel["cancel-panel"]
    assert menu["skip"]["selected"] == ["Scan Document"]
    assert menu["skip"]["enabled"] == [False, True, False]
    for variant in ("menu", "panel"):
        report = load(folder / f"swiftui-{variant}/events.json")
        events = {e["action"]: e for e in report["events"]}
        assert report["item"] == [71, 24] and not report["reduceMotion"]
        assert events["up"]["ms"] - events["down"]["ms"] >= 300
        for key in ("rest", "held", "open", "closed", "reopened", "finished"):
            assert events[key]["visible"] is (key in ("held", "open", "reopened"))
        if variant == "menu":
            assert events["held"]["commands"] == menu["skip"]["commands"]
            assert events["skip"]["selected"] == menu["skip"]["selected"]
            assert events["dragged"]["selected"] == menu["skip"]["selected"]
            assert events["dropped"]["visible"] is False
    return menu["skip"], panel["panel"]


def check_panel(panel, ref, *, touch=False, mac=True):
    x, y, w, h = panel["box"]
    assert [w, h] == ref["window"][2:] and panel["opacity"] == 1
    assert panel["focus"] == "next" and panel["arrow"]
    first, last = panel["buttons"]
    assert first[0] + first[2] < last[0] and first[1] == last[1]
    for rect, name in zip((first, last), ("Next device", "Done")):
        a, b, width, height = rect
        assert x <= a < a + width <= x + w and y <= b < b + height <= y + h
        assert height == (44 if touch else ref[name][3])
        if mac and not touch:
            actual = [a-x, b-y, width, height]
            r = ref[name]
            expected = [r[0]-ref["window"][0], r[1]-ref["window"][1], *r[2:]]
            assert max(abs(i-j) for i, j in zip(actual, expected)) < 0.5, rect


def check_lift(row, poses):
    model = row["model"]
    readings = row["menu"]["lift"]
    assert readings == row["panel"]["lift"]
    sizes = {t: (width, height) for t, width, height in readings}
    points = [p for record in poses[model].values() for p in record["samples"]]
    assert sorted(sizes) == sorted({p[0] for p in points}) and len(sizes) == len(readings)
    if row["reduced"]:
        assert all([w, h] == row["anchor"][2:] for w, h in sizes.values())
        return
    errors = [mean(abs(sizes[t][axis]-shape[axis]) for t, *shape in points) for axis in range(2)]
    assert len(points) == (44 if model == "iPhone" else 43)
    assert errors[0] < 1.25 and errors[1] < 0.5, errors


def check_opening(opening, focus, animated):
    assert opening["durations"] == ([400] if animated else [])
    assert opening["focus"] == focus and opening["opacity"] == (0 if animated else 1)
    times, values = zip(*opening["trace"])
    if "clock" in opening:
        assert animated and opening["clock"] == "animation"
        assert times == tuple(range(0, 401, 25)), times
    assert all(math.isfinite(t) and t >= 0 for t in times) and list(times) == sorted(times)
    assert values[0] == opening["opacity"] and values[-1] == 1 and all(0 <= v <= 1 for v in values)
    if animated:
        assert any(0 < v < 1 for v in values)
    else:
        assert values == (1,)


def state(focus="Capture", actions=None):
    return dict(open=focus != "Capture", focus=focus, panel=focus in ("next", "done"), actions=actions or [])


def check_mouse(press, dimensions, focus):
    assert press["duration"] == 320 and press["held"] == dict(open=False, size=dimensions)
    assert press["after"] == state(focus)
    assert press["events"][:2] == [["pointerdown", "mouse", True], ["pointerup", "mouse", True]]


def check_finger(row, before):
    assert [e["duration"] for e in row["holds"]] == [285, 550]
    for e in row["holds"]:
        assert not e["held"]["open"]
        if before or row["reduced"]:
            assert e["held"]["size"] == row["anchor"][2:]
        else:
            assert all(abs(v - 1.13 * x) < .1 for v, x in zip(e["held"]["size"], row["anchor"][2:]))
        assert e["after"] == (state() if before else state("next"))
        events = ["pointerdown", "pointerup"] + ([] if before else ["click"])
        assert e["events"] == [[name, "touch", True] for name in events]
    assert row["switches"] == ([state("menu"), state("next")] if before else [state(), state()])
    assert row["drag"] == dict(preview="Scan Document", after=state(actions=[["Scan Document", "scanner"]]))
    photo = state(actions=[["Take Photo", "tablet"]])
    assert row["finger"] == (photo if before else state()) and row["fresh"] == photo


def grade(report, reference, *, before=False):
    menu, panel = reference
    assert re.fullmatch(r"glassloom-[0-9a-f]{16}", report["module"])
    rows = report["runs"]
    assert [(r["engine"], r["model"], r["reduced"]) for r in rows] == [
        (engine, model, reduced)
        for engine in ("chromium", "firefox", "webkit")
        for model, reduced in (("desktop", False), ("iPhone", False), ("iPad", False), ("iPhone", True))
    ]
    poses = load(LIFT)
    for r in rows:
        touch = r["model"] != "desktop"
        m, p = r["menu"], r["panel"]
        for key, focus in (("menu", "menu"), ("panel", "next")):
            mode = r[key]
            check_opening(mode["opening"], focus, touch and not r["reduced"])
            assert mode["closed"] == state() and mode["reopened"] == state(focus)
            if not touch:
                check_mouse(mode["press"], menu["status"][2:], focus)
            elif r["model"] == "iPad":
                check_mouse(mode["pointer"], r["anchor"][2:], focus)
                check_opening(mode["pointerStart"], focus, False)
                check_opening(mode["touchAgain"], focus, True)
                assert mode["pointerEnd"] == mode["touchEnd"] == state()
        assert 'menu "Capture"' in m["tree"] and 'dialog "Capture"' in p["tree"]
        assert [item[0] for item in m["items"]] == menu["commands"]
        assert [item[1] for item in m["items"]] == menu["enabled"]
        for label, enabled, height in m["items"]:
            assert f'menuitem "{label}"' + ("" if enabled else " [disabled]") in m["tree"]
            assert height >= (44 if touch else 40)
        assert m["skip"] == state(menu["selected"][0])
        assert m["finished"] == state(actions=[["Scan Document", "scanner"]])
        assert all(f'button "{name}"' in p["tree"] for name in ("Next device", "Done"))
        check_panel(p["rest"], panel, touch=touch, mac=report["platform"] == "darwin")
        assert abs(p["rest"]["box"][1] - r["anchor"][1] - r["anchor"][3] - 13) < .1
        assert p["advance"] == state("done") and p["updated"] == ["tablet", True]
        assert p["finished"] == state()
        if touch:
            check_lift(r, poses)
            if r["engine"] == "chromium":
                check_finger(r, before)
        else:
            assert r["anchor"][2:] == menu["status"][2:]
            assert m["box"][1] == r["anchor"][1] + r["anchor"][3] + 5
            success = state(actions=[["Scan Document", "replacement"]])
            for path in ("mouse", "space", "enter", "focus"):
                check = r["replacement"][path]
                assert check["fresh"] == success
                assert check["stale"] == (success if before else state("menu" if path == "enter" else "Capture")), check
    return [(r["engine"], r["version"]) for r in rows]


def compare_faces(folder, module, panel):
    report = load(folder / "faces.json")
    assert report["module"] == module
    reference = Image.open(MAC / "swiftui-panel.png").convert("RGB")
    assert [r["api"] for r in report["runs"]] == ["webgpu", "webgl"]
    for row in report["runs"]:
        api = row["api"]
        check_panel(row["panel"], panel)
        if api == "webgpu":
            assert row["backend"] == "WebGPU" and row["driver"]["isFallbackAdapter"] is False
        else:
            assert row["backend"] == "WebGL 2" and not re.search("swiftshader|llvmpipe|software", row["driver"], re.I)
        rest, held, released = [Image.open(folder / f"{api}-{s}.png").convert("RGB") for s in ("rest", "held", "released")]
        assert reference.size == rest.size == held.size == released.size == (576, 324)
        assert ImageChops.difference(rest, released).getbbox() is None
        diff = ImageChops.difference(rest, held)
        x, y, right, bottom = diff.getbbox()
        assert 35 <= x < right <= 228 and 162 <= y < bottom <= 213
        change = mean(ImageStat.Stat(diff.crop((36, 163, 226, 211))).mean)
        error = mean(ImageStat.Stat(ImageChops.difference(rest, reference)).mean)
        assert change > 10 and error < 32
        print(f"{api} held face change {change:.2f}, panel RGB error {error:.2f} out of 255.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, help="Also grade a fresh test-status-motion.mjs run")
    parser.add_argument("--faces", type=Path, help="Also grade fresh --faces hardware captures")
    parser.add_argument("--native", type=Path, default=MAC / "motion", help="Mac status replay folder")
    args = parser.parse_args()
    reference = native(args.native)
    previous, current = load(HERE / "before.json"), load(HERE / "results.json")
    assert previous["module"] != current["module"]
    assert grade(previous, reference, before=True) == grade(current, reference)
    print("12 paired status profiles. Six repaired panel holds, six cancelled mode changes and 15 revoked commands.")
    compare_faces(HERE, current["module"], reference[1])
    if args.web:
        fresh = load(args.web)
        grade(fresh, reference)
        print(f"12 status profiles passed in {fresh['module']}.")
    if args.faces:
        compare_faces(args.faces, (fresh if args.web else current)["module"], reference[1])
