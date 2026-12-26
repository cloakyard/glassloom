#!/usr/bin/env python3
"""Verify native SwiftUI touch delivery inside a ScrollView and on its fixed overlay."""
import argparse
import json
import math
from pathlib import Path
import runpy
import subprocess

import numpy as np


def plan():
    # One entry per UIKit contact, including the two halves of a double tap.
    for control in ("fixed", "scrolling"):
        for name, count in (("double", 2), ("triple", 3), ("shortHold", 1)):
            for tap in range(1, count+1):
                yield control, name, tap
    for name, count in (("tap", 1), ("coordinateDouble", 2), ("hold", 1)):
        for tap in range(1, count+1):
            yield "scrolling", name, tap
    for delay in ("early", "held"):
        yield "scrolling", delay, 1
        yield "background", "reset", 1
        yield "scrolling", "recovery", 1
        yield "scrolling", "recovery", 2
    for control in ("plus", "minus"):
        for name, count in (("tap", 1), ("double", 2), ("hold", 1), ("cross", 1), ("reverse", 1)):
            for tap in range(1, count+1):
                yield control, name, tap
        for drag in ("early", "slow", "delayed", "held"):
            yield control, drag, 1
            yield "background", "reset", 1
            yield control, "recovery", 1


def require(valid, message):
    if not valid:
        raise ValueError(message)


def ms(seconds):
    return round(seconds*1000, 3)


def contact(points, previous):
    down, up = points[0], points[-1]
    require(down["phase"] == "down" and up["phase"] == "up" and
            all(p["phase"] == "move" for p in points[1:-1]), "Incomplete contact")
    times = [p["seconds"] for p in points]
    require(times[0] == 0 < times[-1] and all(a <= b for a, b in zip(times, times[1:])),
            "Unordered input")
    events = [p for p in points if "bindings" in p]
    press, release = down["pressMotion"], up["releaseMotion"]
    for clock in (press, release):
        require(all(p["elapsed"] > 0 for p in clock) and
                all(a["elapsed"] < b["elapsed"] for a, b in zip(clock, clock[1:])), "Unordered readings")
    start, end = down["bindings"], up["bindings"]
    readings = [p["bindings"] for p in [down] + press + events[1:] + release]
    require(all(p["bindings"]["actions"] == start["actions"] for p in events[:-1] + press),
            "Action before lift")
    require(all(p["bindings"][field] == end[field] for field in ("actions", "quantity") for p in release),
            "Action or repeat continued after lift")
    stamp = down["origin"]
    gap = stamp - previous[-1] if previous else None
    delivery_gap = stamp + down["delivered"] - previous[0] if previous else None
    previous[:] = [stamp + up["delivered"], stamp + up["seconds"]]
    # Distinguish input samples from observations after UIEvent dispatch.
    # The first delivered packet past 10 pt can include coalesced samples.
    def past_ten(p):
        return math.hypot(p["x"]-down["x"], p["y"]-down["y"]) >= 10
    offset = [p["scrollY"] for p in readings]
    return dict(tapCount=down["tapCount"], gapMs=ms(gap) if gap is not None else None,
                deliveryGapMs=ms(delivery_gap) if delivery_gap is not None else None,
                start=[round(down[k], 3) for k in ("x", "y")],
                travel=[round(up[k]-down[k], 3) for k in ("x", "y")],
                durationMs=ms(times[-1]), liftDeliveredMs=ms(up["delivered"]),
                moveMs=ms(times[1]) if len(times) > 2 else None,
                tenPtMs=next((ms(p["seconds"]) for p in points if past_ten(p)), None),
                tenPtDeliveredMs=next((ms(p["delivered"]) for p in events if past_ten(p)), None),
                releaseMs=ms(release[-1]["elapsed"]) if release else 0,
                scroll=[round(x, 3) for x in (offset[0], min(offset), max(offset), end["scrollY"], offset[-1])],
                actions=[start["actions"], end["actions"]], quantity=[start["quantity"], end["quantity"]],
                steps=[[ms(p["elapsed"]), p["value"]] for p in up["steps"]])


def check(mode, record):
    settings, rows = record["conditions"], record["contacts"]
    require(settings["fixture"] == "handoff" and settings["backdrop"] == mode and settings["releaseProbe"]
            and not any(settings[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast")),
            "Wrong fixture, appearance or accessibility settings")
    actions = quantity = 0
    mid_x, mid_y = settings["width"]/2, settings["height"]/2
    sequence = list(plan())
    for i, (row, expected) in enumerate(zip(rows, sequence, strict=True)):
        control, name, taps = expected
        def test(ok, message):
            require(ok, f"{mode} #{i+1} {control}/{name}: {message}")
        test((row["control"], row["gesture"], row["tapCount"]) == expected, "Unexpected contact")
        test(0 < row["durationMs"] <= row["liftDeliveredMs"], "Impossible lift delivery")
        if i:
            for key in ("gapMs", "deliveryGapMs"):
                test(0 <= row[key] < 100 if taps > 1 else row[key] >= 400, "Wrong tap spacing")
        if i+1 == len(sequence) or sequence[i+1][2] == 1:
            test(row["releaseMs"] >= 400, "Incomplete independent release")
        else:
            test(row["releaseMs"] < rows[i+1]["deliveryGapMs"], "Release overlaps next press")
        sign = {"plus": 1, "minus": -1}.get(control, 0)
        x, y = row["start"]
        dx, dy = row["travel"]
        initial, minimum, maximum, lift, _ = row["scroll"]
        if control == "background":
            test(abs(x-42) <= 1 and abs(y-mid_y+130) <= 1, "Wrong reset origin")
        else:
            test(abs(x-mid_x-sign*23) <= 1 and
                 abs(y-mid_y-{"fixed": -250, "scrolling": 0}.get(control, 100)) <= 1, "Wrong target")
            test(abs(initial) <= 1, "Viewport still moving from previous drag")
        if name == "reset":
            test(abs(dx) <= 1 and abs(dy-208) <= 1, "Missing downward reset")
        elif name in ("early", "slow", "delayed", "held"):
            test(abs(dx) <= 1 and abs(dy+148) <= 1, "Missing upward drag")
            test((row["moveMs"] <= 140) == (name in ("early", "slow")), "Wrong initial dwell")
            if name in ("early", "slow"):
                test((row["tenPtMs"] < 180) == (name == "early"), "Unexpected drag speed")
            if not sign or name == "early":
                test(lift >= 100, "Missing scroll handoff")
            else:
                test(max(abs(minimum), abs(maximum)) <= 1, "Viewport moved during stepper tracking")
        else:
            test(max(abs(minimum), abs(maximum)) <= 1, "Unintended scroll")
            if name in ("cross", "reverse"):
                test(abs(dx + sign*46) < 2 and abs(dy) <= 1, "Wrong crossing direction")
            else:
                test(not dx and not dy and row["moveMs"] is None, "Expected stationary contact")
                if name == "shortHold":
                    test(200 <= row["durationMs"] <= 300, "Wrong short hold")
                elif name == "hold":
                    test(row["durationMs"] >= (1300 if sign else 700), "Truncated hold")
        fires = control == "fixed" or (control == "scrolling" and name not in ("early", "held") and taps != 2)
        test(row["actions"] == [actions, actions+fires], "Unexpected glass button dispatch")
        actions += fires
        values = [quantity] + [v for _, v in row["steps"]]
        changes = [b-a for a, b in zip(values, values[1:])]
        times = [t for t, _ in row["steps"]]
        test(row["quantity"] == [quantity, values[-1]], "Binding differs from setter history")
        test(all(a < b for a, b in zip([0]+times, times)) and
             all(t <= row["liftDeliveredMs"] for t in times), "Unordered or late repeat")
        quantity = values[-1]
        if not sign or name in ("early", "slow", "delayed"):
            test(not changes, "Unexpected step")
        elif name in ("tap", "double", "recovery"):
            test(changes == [sign], "Missed or duplicated single step")
        else:
            before = sum(t < row["moveMs"] for t in times) if row["moveMs"] else len(times)
            test(before == (0 if name == "cross" else 2), "Unexpected repeats before travel")
            after = len(times)-before
            test(after >= 2 if name in ("cross", "reverse") else after == 0, "Unexpected repeats after travel")
            test(changes == [sign]*before + [-sign]*after, "Wrong repeat direction")
            test(500 < times[0] < 850 and 400 < times[1]-times[0] < 600, "Unexpected repeat timing")


def capture(folder):
    settings = json.loads((folder/"conditions.json").read_text())
    require(len(list(folder.glob("gesture-*.json"))) == len(list(plan())), "Unexpected contact count")
    previous, contacts, buttons = [], [], []
    for i, (control, name, _) in enumerate(plan(), 1):
        points = json.loads((folder/f"gesture-{i}.json").read_text())
        contacts.append(dict(control=control, gesture=name, **contact(points, previous)))
        if i <= 16:
            buttons.append(points)
    result = dict(conditions=settings, contacts=contacts)
    check(folder.name, result)
    result["optics"], result["frames"] = widths(folder.with_suffix(".mp4"), settings, buttons)
    return result


def sheet(movie, scale, ids, colors, indices):
    # One fixed and one scrolling hold, then the two stepper reversals.
    # Use only native frames. Decode phase markers before cropping them off.
    rows = []
    for i in (5, 11, 29, 47):
        marked = ids == i
        rest = np.flatnonzero(marked)
        hold = np.flatnonzero(marked & (colors == 0) & (indices >= 0))
        end = np.flatnonzero(marked & (colors == (2 if i < 12 else 1)))
        require(len(rest) and rest[0] > 0 and len(hold) and len(end), f"No frames for contact {i+1}")
        rows.append([int(rest[0])-1, int(hold[-1]), int(end[-1])])
    frames = [i for row in rows for i in row]
    require(frames == sorted(set(frames)), "Out-of-order crop frames")
    select = "+".join(f"eq(n,{i})" for i in frames)
    y = f"ih/2-oh/2+{scale}*if(lt(n,3),-250,if(lt(n,6),0,100))"
    graph = (f"select='{select}',format=rgb24,crop={160*scale}:{72*scale}:(iw-ow)/2:'{y}':exact=1,"
             "tile=3x4")
    output = movie.with_name(movie.stem+"-handoff.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", movie, "-vf", graph,
                    "-frames:v", "1", output], check=True)
    return rows


def widths(movie, settings, buttons):
    # The first sixteen contacts stay in place. Reuse the existing edge
    # detector and the cyan contact / magenta phase clocks. Never infer a
    # release frame when the second touch beat the display refresh.
    optical = runpy.run_path(str(Path(__file__).with_name("measure-button-press.py")))
    stream = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "json", movie]))["streams"][0]
    scale, y = optical["touch"]["recording_geometry"](settings, stream["width"], stream["height"])
    # Read every cyan cell even though only the first 16 share fixed
    # sample rows. A bouncing label can cross earlier cells during resets.
    count = len(list(plan()))
    require(32+6*count <= settings["width"], "Contact markers exceed screen width")
    ids = optical["sequence_ids"](movie, scale, y, count)
    phase, indices, strips = optical["touch"]["probe_rows"](
        ["ffmpeg", "-v", "fatal", "-i", movie], scale, y, (-250, 0))
    require(len(ids) == len(phase), "Movie and probes differ")
    colors = np.where(np.ptp(phase, axis=1) > 150, np.argmax(phase, axis=1), -1)
    fixed, scrolling = np.split(strips, 2, axis=1)
    result = []
    for i, points in enumerate(buttons):
        lines = fixed if i < 6 else scrolling
        frames = np.flatnonzero(ids == i)
        before = optical["width"](lines[frames[0]-1], scale) if len(frames) and frames[0] > 0 else None
        sample = dict(beforePt=before)
        for color, name, event in ((0, "press", points[0]), (2, "release", points[-1])):
            mask = (ids == i) & (colors == color)
            sample[name] = optical["readings"](lines[mask], scale, indices[mask], event[name+"Motion"])
        result.append(sample)
    return result, sheet(movie, scale, ids, colors, indices)


def check_optics(record):
    observations = record["optics"]
    require(len(observations) == 16, "Missing stationary probes")
    frames = [i for row in record["frames"] for i in row]
    require(len(frames) == 12 and frames == sorted(set(frames)), "Missing or repeated crop frames")
    for index in (5, 11, 15):
        # These three holds are isolated. Only compare actual sampled
        # widths, never an interpolated value between two marked frames.
        item = observations[index]
        rest = item["beforePt"]
        require(rest and item["press"] and item["release"], f"Missing hold {index+1}")
        require(max(w for _, w in item["press"]) > rest + 5, "No visible expansion")
        require(abs(item["release"][-1][1] - rest) <= 2, "Width did not return to rest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="folder printed by scripts/compare-touch --handoff")
    parser.add_argument("--check-recorded", action="store_true", help="check a previously exported JSON file")
    args = parser.parse_args()
    data = json.loads(args.run.read_text()) if args.check_recorded else {
        mode: capture(args.run/mode) for mode in ("light", "dark")}
    require(set(data) == {"light", "dark"}, "Expected both appearances")
    for mode, record in data.items():
        check(mode, record)
        check_optics(record)
    conditions = [{k: v for k, v in data[mode]["conditions"].items() if k != "backdrop"}
                  for mode in ("light", "dark")]
    require(conditions[0] == conditions[1], "Different device or settings")
    if not args.check_recorded:
        print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
