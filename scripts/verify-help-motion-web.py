"""Check pressed faces, interrupted Help transitions and keyboard focus in the Web preview."""
import argparse
import json
import math
from pathlib import Path
import re

from PIL import Image

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/help-web/motion"


def face_change(images):
    # A threshold of eight mean RGB levels separates the actual press
    # from the much smaller difference around the shadow.
    rest, held, opened = images
    assert all(image.size == (70, 72) for image in images)
    changes, ring = [], []
    for y in range(72):
        for x in range(70):
            values = [sum(image.getpixel((x, y))) / 3 for image in (rest, held, opened)]
            if values[0] - values[1] >= 8:
                changes.append((x, y))
            if 6 <= math.hypot(x - 34.5, y - 35.5) < 10:
                ring.append(values)
    assert len(changes) > 300
    assert [(min(axis), max(axis)) for axis in zip(*changes)] == [(23, 46), (24, 47)]
    base, down, lifted = [sum(v) / len(v) for v in zip(*ring)]
    assert base - down > 15 and abs(base - lifted) < 2
    return base, base - down


def grade_faces(path, module):
    with Image.open(ARCHIVE.parents[1] / "help-routing/motion/swiftui/faces.png") as strip:
        assert strip.size == (210, 72)
        reference = face_change([strip.crop((x, 0, x + 70, 72)).convert("RGB") for x in (0, 70, 140)])
    report = json.loads((path / "faces.json").read_text())
    assert report["module"] == module
    assert [row["backend"] for row in report["runs"]] == ["WebGPU", "WebGL 2"]
    for row, api in zip(report["runs"], ("webgpu", "webgl")):
        if api == "webgpu":
            assert row["driver"]["isFallbackAdapter"] is False
        else:
            assert not re.search(r"swiftshader|llvmpipe|software", row["driver"], re.I)
        images = []
        for name in ("rest", "held", "open"):
            file = f"{api}-{name}.png"
            assert row["states"][name] == dict(file=file, width=24, height=24, radius=12, live=True,
                                               open=name == "open", pressed=name == "held")
            with Image.open(path / file) as image:
                images.append(image.convert("RGB"))
        base, drop = face_change(images)
        assert abs(base - reference[0]) < 15 and abs(drop - reference[1]) < 5
        opening, closing = row["opening"], row["closing"]
        assert opening["open"] and opening["focus"] == "Done" and not opening["inert"]
        assert opening["animations"] == [195] and 0 < opening["opacity"] < 1
        assert not closing["open"] and closing["focus"] == "help" and closing["inert"]
        assert closing["animations"] == [135]
        print(f'{row["backend"]} 24 × 24 px hold darkened by {drop:.2f} levels, SwiftUI by {reference[1]:.2f}.')


def trace(samples, animated, entering):
    start, end = (0, 1) if entering else (1, 0)
    last = -1
    levels = []
    for when, level in samples:
        assert math.isfinite(when) and when >= last and 0 <= level <= 1, samples
        last = when
        levels.append(level)
    assert levels[-1] == end, samples
    if animated:
        assert levels[0] == start and any(0 < level < 1 for level in levels), samples
        assert sorted(levels, reverse=not entering) == levels, samples
    else:
        assert levels == [end], samples


def interval(samples, entering):
    progress = [(t, level if entering else 1 - level) for t, level in samples]
    def crossing(threshold):
        return next(t for t, level in progress if level >= threshold)
    return round(crossing(.9) - crossing(.1))


def closed(state, fading=False):
    assert state["open"] is state["hittable"] is False, state
    assert state["focus"] == "help" and state["expanded"] == "false", state
    assert state["visible"] is state["inert"] is fading, state
    assert state["animations"] == ([135] if fading else []), state
    assert 0 < state["opacity"] <= 1 if fading else state["opacity"] == 0, state


def grade_hosts(report, *, before=False):
    assert re.fullmatch(r"glassloom-[0-9a-f]{16}", report["module"])
    runs = [row for row in report["runs"] if not row.get("reduced")]
    assert [(r["engine"], r["touch"]) for r in runs] == [
        (engine, touch) for engine in ("chromium", "firefox", "webkit") for touch in (False, True)
    ]
    for row in runs:
        for mode in ("transformed", "locked", "destroyed"):
            case = row["host"][mode]
            original, exit_state = case["before"], case["exit"]
            assert original[2:] == [306, 222] and exit_state["reason"] == "escape", case
            displaced = mode == "transformed"
            closed(exit_state, before or not displaced)
            if displaced and before:
                assert exit_state["box"][:2] != original[:2], case
            else:
                assert exit_state["box"] == ([0] * 4 if displaced else original), case
            assert case["locked"] is (not displaced and not before), case
    return [(r["engine"], r["version"]) for r in runs]


def grade(report, *, before=False):
    assert re.fullmatch(r"glassloom-[0-9a-f]{16}", report["module"])
    runs = report["runs"]
    assert [(r["engine"], r["touch"], r["reduced"]) for r in runs] == [
        (engine, touch, reduced)
        for engine in ("chromium", "firefox", "webkit")
        for touch in (False, True)
        for reduced in (False, True)
    ]
    for r in runs:
        touch, reduced = r["touch"], r["reduced"]
        fade = not before and not reduced
        size = 44 if touch else 24
        start = r["initial"]
        assert start["box"][2:] == [size, size] and start["face"] == size
        assert start["pressure"] == 0 and not start["open"]
        assert ("finger" in r) == (touch and r["engine"] == "chromium")
        for key in ("mouse", "space", "finger"):
            if key == "finger" and key not in r:
                continue
            held = r[key] if key == "space" else r[key]["held"]
            assert not held["open"] and held["box"] == start["box"], held
            assert .75 < held["pressure"] <= 1 and held["tint"] != start["tint"], held
            if key == "finger" and not reduced:
                assert size + 12 < held["face"] < size + 18, held
            else:
                assert held["face"] == size, held
        for key in ("mouse", "interrupt", "finger"):
            if key not in r:
                continue
            event = r[key]
            finger = touch and key != "mouse"
            first, sample, rest = (event[name] for name in ("first", "sample", "rest"))
            duration = 400 if finger and not reduced else 195 if fade else 0
            assert first["animations"] == ([duration] if duration else []), first
            assert first["opacity"] == int(not duration), first
            for state in (first, sample, rest):
                assert state["expanded"] == "true" and state["focus"] == "done", state
                assert state["touch"] is finger and state["arrow"] is touch, state
                if not finger or reduced:
                    assert state["box"] == rest["box"], state
            assert sample["ms"] >= 90 and rest["ms"] >= 520
            assert rest["box"][2:] == [306, 222] and rest["box"][1] == start["box"][1] + size + 13
            assert rest["opacity"] == 1 and not rest["animations"], rest
            closed(event["returned"], fade)
            if key == "interrupt":
                next_open = event["next"]
                assert next_open["focus"] == "done" and next_open["expanded"] == "true"
                if fade:
                    assert 0 < event["returned"]["opacity"] < 1, event
                    assert next_open["animations"] == [195] and 0 < next_open["opacity"] < 1, next_open
                    # The elapsed exit can lower opacity but must never flash back to full.
                    assert next_open["opacity"] <= event["returned"]["opacity"] + .01, event
                else:
                    assert next_open["animations"] == first["animations"]
                    assert next_open["opacity"] == first["opacity"]
                closed(event["done"])
            else:
                assert event["duration"] >= 220 and event["input"] == ("touch" if finger else "mouse")
                loading = event["loading"]
                assert loading and max(p for _, p, _ in loading) > .75
                assert all(0 <= t <= event["duration"] + 1 and 0 <= p <= 1 for t, p, _ in loading)
                if reduced or not finger:
                    assert all(face == size for _, _, face in loading)
                trace(event["entry"], bool(duration), True)
                trace(event["exit"], fade, False)
        assert r["keyboard"]["focus"] == "done" and r["keyboard"]["touch"] is False
        assert r["keyboard"]["animations"] == ([195] if fade else [])
        closed(r["keyExit"], fade)
        closed(r["outside"], fade)
        closed(r["immediate"])
        checks = ["open", "escape"]
        assert r["calls"] == checks * (2 + int("finger" in r)) + ["open", "done"] + checks + [
            "open", "outside", "open", "action", "open", "escape"]
    return [(r["engine"], r["version"]) for r in runs]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, help="Also check a fresh test-help-motion.mjs replay")
    parser.add_argument("--faces", type=Path, help="Also check live GPU face captures from test-help-faces.mjs")
    args = parser.parse_args()
    old = json.loads((ARCHIVE / "before.json").read_text())
    new = json.loads((ARCHIVE / "results.json").read_text())
    assert old["module"] != new["module"] and grade(old, before=True) == grade(new)
    print("Verified 12 paired Help motion profiles, including 6 with Reduce Motion.")
    hosts = json.loads((ARCHIVE / "hosts.json").read_text())
    assert hosts["before"]["module"] == new["module"] != hosts["after"]["module"]
    assert grade_hosts(hosts["before"], before=True) == grade_hosts(hosts["after"])
    print("Verified six paired Help host profiles for displaced panels and retained inert state.")
    for row in new["runs"]:
        if row["touch"] or row["reduced"]:
            continue
        mouse = row["mouse"]
        entry, exit_ms = interval(mouse["entry"], True), interval(mouse["exit"], False)
        print(f'{row["engine"]} desktop 10–90% entry {entry} ms, 90–10% exit {exit_ms} ms.')
    if args.web:
        fresh = json.loads(args.web.read_text())
        grade(fresh)
        grade_hosts(fresh)
        print(f"Verified 12 Help motion profiles in {fresh['module']}.")
    grade_faces(ARCHIVE, new["module"])
    if args.faces:
        grade_faces(args.faces, (fresh if args.web else new)["module"])
