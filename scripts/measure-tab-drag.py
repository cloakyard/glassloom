#!/usr/bin/env python3
"""Compare the moving tab rim against two replay-tab-input.mjs --drag traces.

One optical sample per identifiable delivered position on the ten full
sweeps, or the eight early changes of course with --turns. The marker and
bar share a movie frame. Simulator and browser presentation clocks differ.
"""
import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
reader = runpy.run_path(str(HERE/"measure-tab-press.py"))
movie = runpy.run_path(str(HERE/"compare-tabs"))
SWEEPS = tuple(f"{speed}-{side}" for speed in ("sweep", "flick", "medium", "repeat", "fast")
               for side in ("forward", "back"))


# Each triple gives the initial selection, touch-down tab and lift tab.
TURNS = {
    "turn-home": (0, 2, 0), "turn-middle": (0, 2, 1), "turn-right": (1, 0, 2),
    "turn-end": (2, 0, 2), "turn-center": (2, 0, 1), "turn-left": (1, 2, 0),
    "continue-right": (0, 1, 2), "continue-left": (2, 1, 0),
}


def gestures(turns):
    return dict(enumerate(TURNS, 29) if turns else enumerate(SWEEPS, 15))


def marker(rows, scale, left, turns=False):
    """Return the zero-based sweep index and window coordinate for a green movement stamp."""
    r, g, b = rows[1, 20*scale]
    if not (r < 100 and g > 140 and b < 100):
        return None
    r, g, b = rows[0, 35*scale::6*scale].T
    ids = np.flatnonzero((r < 100) & (g > 150) & (b > 150))
    if len(ids) != 1 or ids[0] not in gestures(turns):
        return None
    # The six-point magenta probe sits above the phase color. Unlike
    # the cyan identifier, its row has the same origin as the bar crop.
    r, g, b = rows[2].T
    pixels = np.flatnonzero((r > 150) & (g < 105) & (b > 145))
    if abs(len(pixels)-scale*6) > 2 or np.ptp(pixels) > scale*6+2:
        return None
    return int(ids[0]), left+float(pixels.mean()+.5)/scale


def validate(before, after, turns=False):
    if any(before[k] != after[k] for k in ("conditions", "targets")):
        raise ValueError("Expected identical conditions and targets")
    if turns and not before["conditions"].get("tabTurnProbe"):
        raise ValueError("Expected tab turn markers")
    for index, name in gestures(turns).items():
        a, b = (study["gestures"][index] for study in (before, after))
        if a["name"] != name or b["name"] != name:
            raise ValueError(f"Expected {name}")
        paths = [[(p["x"], p["delivered"]) for p in g.get("drag", [])] for g in (a, b)]
        if not paths[0] or paths[0] != paths[1]:
            raise ValueError(f"Mismatched or missing {name} --drag packets")


def match(points, x, scale):
    # Repeated coordinates do not identify an instant in a hold.
    matches = [j for j, p in enumerate(points) if abs(p["x"]-x)*scale <= 1+1e-6]
    return matches[0] if len(matches) == 1 else None


def check_turn(name, contacts, targets):
    initial, origin, destination = TURNS[name]
    centers = [x + w/2 for x, _, w, _ in targets]
    start, end = contacts[0], contacts[-1]
    if (start["phase"] != "down" or end["phase"] != "up"
            or abs(start["x"] - centers[origin]) > 1 or abs(end["x"] - centers[destination]) > 1):
        raise ValueError(f"Wrong contact path for {name}")
    down = start["bindings"]["selection"]
    if (down != initial or end["bindings"]["selection"] != destination
            or any(p["bindings"]["selection"] != initial for p in contacts[:-1] if "bindings" in p)
            or any(p["bindings"]["selection"] != initial for p in start["pressMotion"])
            or not end["releaseMotion"] or end["releaseMotion"][-1]["elapsed"] < .4
            or any(p["bindings"]["selection"] != destination for p in end["releaseMotion"])):
        raise ValueError(f"Unexpected selection during {name}")
    return 1 if centers[destination] > centers[origin] else -1


def side_samples(contacts, before, after, direction):
    """Align stamped press and release clocks separately from movement positions."""
    for phase, contact in (("press", contacts[0]), ("release", contacts[-1])):
        times = [p["elapsed"] for p in contact[phase+"Motion"]]
        if any([p["elapsed"] for p in g[phase]] != times for g in (before, after)):
            raise ValueError(f"Wrong {phase} clock for {before['name']}")
        name = before["name"]
        if phase == "press" and name in SWEEPS:
            # These presses begin on the selected tab. Only their
            # post-sweep releases involve travel to another slot.
            continue
        if name in TURNS:
            initial, origin, _ = TURNS[name]
            press_direction = 1 if origin > initial else -1
        else:
            press_direction = direction
        for j, elapsed in enumerate(times):
            if (phase == "press" and elapsed > .1) or (phase == "release" and j >= 9):
                break
            sample = dict(sweep=before["name"], phase=phase, packet=j, elapsed=elapsed,
                          delivered=contact["delivered"]+elapsed, x=contact["x"],
                          direction=direction if phase == "release" else press_direction)
            for key, trace in (("before", before), ("after", after)):
                lens = trace[phase][j]["lens"]
                if lens is not None:
                    sample[key] = (lens[0]+lens[2]/2, lens[2])
            yield sample


def side_summary(rows, builds):
    return {phase: reader["summary"]([s for s in rows if s["phase"] == phase], builds)
            for phase in ("press", "release")}


def measure(recording, before, after, counts, turns=False, crops=None, sides=None, guard_release=False):
    validate(before, after, turns)
    theme = before["conditions"]["backdrop"]
    if before["conditions"] != json.loads((recording/theme/"conditions.json").read_text()):
        raise ValueError("Movie and contact conditions differ")
    targets = [t["rect"] for t in before["targets"]]
    directions, stamps = {}, {}
    trials = gestures(turns)
    if sides is not None and not turns:
        trials.update(enumerate(reader["SWITCHES"], 25))
    for i, name in trials.items():
        contacts = json.loads((recording/theme/f"gesture-{i+1}.json").read_text())
        a, b = (study["gestures"][i] for study in (before, after))
        if a["name"] != name or b["name"] != name:
            raise ValueError(f"Expected {name}")
        path = [(p["x"], p["delivered"]) for p in contacts if p["phase"] == "move" and "delivered" in p]
        if any(path != [(p["x"], p["delivered"]) for p in g.get("drag", [])] for g in (a, b)):
            raise ValueError(f"Replay and recording have different {name} packets")
        if turns:
            directions[name] = check_turn(name, contacts, targets)
        else:
            trip = name if name in reader["TRIPS"] else "press-last" if name.endswith("forward") else "press-first"
            directions[name] = reader["direction"](trip, targets)
        if sides is not None:
            for sample in side_samples(contacts, a, b, directions[name]):
                sample["theme"] = theme
                stamps[i, sample["phase"], sample["packet"]] = sample
                sides.append(sample)
    scale = before["conditions"]["scale"]
    hits = set()
    if crops:
        (crops/theme).mkdir(parents=True, exist_ok=True)
    for frame, (markers, bar) in enumerate(movie["frames"](recording/f"{theme}.mp4", before)):
        if stamps and (key := movie["marker"](markers, scale)) in stamps:
            row = stamps.pop(key)
            row["frame"] = frame
            # A missing browser lens must not erase a native reference
            # point for the next release stamp. Keep it out of the MAEs.
            paired = "before" in row and "after" in row
            if paired or (guard_release and row["phase"] == "release"):
                native = reader["rim"](bar, scale, targets)
                if native is not None:
                    row["native" if paired else "nativeOnly"] = native
                # The top and bottom can remain readable after either
                # shoulder disappears. Preserve the stamped release for
                # independent height checks without inventing a center.
                if crops and paired and (native is not None or row["phase"] == "release"):
                    name = "-".join(map(str, key))
                    Image.fromarray(bar).save(crops/theme/f"{name}.webp", lossless=True)
            continue
        stamp = marker(markers, scale, before["crop"][0], turns)
        if stamp is None:
            continue
        i, x = stamp
        a, b = (study["gestures"][i] for study in (before, after))
        j = match(a["drag"], x, scale)
        if j is None:
            counts["unmatched frames"] += 1
            continue
        if (i, j) in hits:
            counts["repeated frames"] += 1
            continue
        hits.add((i, j))
        native = reader["rim"](bar, scale, targets)
        lenses = [g["drag"][j]["lens"] for g in (a, b)]
        if native is None or None in lenses:
            counts["unreadable pairs"] += 1
            continue
        name = a["name"]
        row = dict(theme=theme, sweep=name, packet=j, direction=directions[name], native=native)
        for key, (left, _, width, _) in zip(("before", "after"), lenses):
            row[key] = (left+width/2, width)
        if turns:
            point = a["drag"][j]
            row.update(frame=frame, x=point["x"], delivered=point["delivered"])
        if crops and turns:
            Image.fromarray(bar).save(crops/theme/f"{i}-{j}.webp", lossless=True)
        yield row


def queue_summary(report):
    """Only compare late delivery where both Web lenses and the same native stamp survived."""
    phases = {}
    rows = report["samples"] + report["clocks"]
    for phase in ("press", "drag", "release"):
        eligible = [s for s in rows if s.get("phase", "drag") == phase and "native" in s]
        pairs = [dict(native=s["native"], direction=s["direction"], **s["queued"])
                 for s in eligible if s.get("queued")]
        phases[phase] = dict(reader["summary"](pairs, report["builds"]), total=len(eligible))
    return phases


def pair_queue(report, before, after):
    for theme in ("light", "dark"):
        validate(before[theme], after[theme], True)
        for key, trace in (("before", before[theme]), ("after", after[theme])):
            if (trace.get("queuedMs") != 80 or trace["build"] != report["builds"][key] or
                    trace["conditions"] != dict(report["conditions"], backdrop=theme) or
                    trace["targets"] != report["targets"]):
                raise ValueError("Queued replay must use the same fixture, targets and Web builds")
    index = {name: i for i, name in gestures(True).items()}
    for row in report["samples"] + report["clocks"]:
        if "native" not in row:
            continue
        phase = row.get("phase", "drag")
        times = ("x", "delivered") if phase == "drag" else ("elapsed",)
        pair = {}
        for key, replay in (("before", before), ("after", after)):
            gesture = replay[row["theme"]]["gestures"][index[row["sweep"]]]
            point = gesture[phase][row["packet"]]
            if any(point[k] != row[k] for k in times):
                raise ValueError(f"Changed {phase} time or coordinate on queued delivery")
            if point["lens"] is not None and not point.get("skipped"):
                x, _, width, _ = point["lens"]
                pair[key] = [x+width/2, width]
        if len(pair) == 2:
            row["queued"] = pair
    report["queue"] = dict(maxMs=80, phases=queue_summary(report))


def landing_summary(sides, builds):
    held = [s for s in sides if s["sweep"] in reader["TRIPS"]]
    release = [s for s in sides if s["sweep"] in SWEEPS]
    return dict(held=side_summary(held, builds), sweepRelease=reader["summary"](release, builds))


def release_guard(report, landing=False):
    """Report a second score without discontinuous native fits, preserving the raw pairs."""
    if not report.get("clocks"):
        raise ValueError("The release guard needs recorded clocks")
    # After lift, allow a whole slot for residual travel and a further
    # twice the fastest commanded stroke in TouchTests.swift (520 pt/s).
    # This conservative bound is specific to the recorded test protocol.
    slot = min(t["rect"][2] for t in report["targets"])
    speed = 2 * 520
    history = defaultdict(lambda: deque(maxlen=2))
    rejected, kept = [], []
    omitted = 0
    for row in report["clocks"]:
        native = row.get("native", row.get("nativeOnly"))
        if row["phase"] != "release" or native is None:
            kept.append(row)
            continue
        previous = history[row["theme"], row["sweep"]]
        checks = []
        for frame, elapsed, center in previous:
            gap = row["elapsed"] - elapsed
            if gap <= 0 or frame >= row["frame"]:
                raise ValueError("Release frames and clocks must advance together")
            checks.append(dict(frame=frame, gapMs=1000*gap, deltaPt=native[0]-center,
                               limitPt=slot+speed*gap))
        # Require two independent references on the same side. Never
        # anchor the next test to a rejected fit, even across a gap.
        if len(checks) == 2 and any(all(sign*c["deltaPt"] > c["limitPt"] for c in checks)
                                    for sign in (-1, 1)):
            rejected.append(dict(theme=row["theme"], sweep=row["sweep"], packet=row["packet"],
                                 frame=row["frame"], reason="release rim outside both native travel bounds",
                                 checks=checks))
            omitted += int("native" in row)
            kept.append({k: v for k, v in row.items() if k != "native"})
        else:
            previous.append((row["frame"], row["elapsed"], native[0]))
            kept.append(row)
    summarize = landing_summary if landing else side_summary
    result = dict(slotPt=slot, speedPtPerSecond=speed, omitted=omitted, rejected=rejected,
                  phases=summarize(kept, report["builds"]))
    if "queue" in report:
        result["queue"] = dict(maxMs=report["queue"]["maxMs"], phases=queue_summary(dict(report, clocks=kept)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("recording", "before", "after"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--json", type=Path)
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--landings", action="store_true",
                       help="Also compare the first release frames on sweeps and the four held switches")
    study.add_argument("--turns", action="store_true", help="Use the six reversals and two continuing strokes")
    parser.add_argument("--crops", type=Path, help="Save the matched SwiftUI images for review-tab-turns.py")
    parser.add_argument("--queued", type=Path, nargs=2, metavar=("EARLIER", "CURRENT"),
                        help="Add the same builds with --drag --queued at the matched turn frames")
    parser.add_argument("--guard-release", action="store_true",
                        help="Keep clocks and add separate scores screening discontinuous native release fits")
    parser.add_argument("--held-out", action="store_true", help="independent recording unused for tuning")
    args = parser.parse_args()
    if args.crops and not ((args.turns or args.landings) and args.json):
        parser.error("--crops requires --json and either --turns or --landings")
    if args.queued and not (args.turns and args.json):
        parser.error("--queued requires --turns and --json")
    if args.guard_release and not (args.json and (args.turns or args.landings)):
        parser.error("--guard-release requires --json and either --turns or --landings")
    a, b = reader["load"](args.before), reader["load"](args.after)
    if any("queuedMs" in study for replay in (a, b) for study in replay.values()):
        parser.error("Pass delayed replays through --queued")
    counts, sides = Counter(), [] if args.turns or args.landings else None
    rows = [r for theme in a for r in measure(args.recording, a[theme], b[theme], counts,
                                             args.turns, args.crops, sides, args.guard_release)]
    builds = {"before": a["dark"]["build"], "after": b["dark"]["build"]}
    totals = {}
    trials = tuple(gestures(args.turns).values())
    groups = {"reversals": trials[:6], "continuations": trials[6:]} if args.turns else {}
    for key in ("all", "light", "dark", *groups, *trials):
        names = (key,) if key in trials else groups.get(key, trials)
        themes = (key,) if key in a else tuple(a)
        data = reader["summary"]([r for r in rows if r["sweep"] in names and r["theme"] in themes], builds)
        data["total"] = sum(len(g["drag"]) for t in themes for g in a[t]["gestures"] if g["name"] in names)
        totals[key] = data
        print(key, data)
    if not all(d["used"] for d in totals.values()):
        parser.error("Missing a whole sweep")
    if args.landings:
        phases = landing_summary(sides, builds)
        if not all(r["used"] for r in (*phases["held"].values(), phases["sweepRelease"])):
            parser.error("No paired observations in a landing phase")
        print("landings", phases)
    if args.json:
        report = dict(role="held-out" if args.held_out else "calibration", conditions=a["dark"]["conditions"],
                      builds=builds, excluded=counts, summary=totals)
        if args.turns or args.crops or args.guard_release:
            if a["dark"]["crop"] != a["light"]["crop"] or a["dark"]["targets"] != a["light"]["targets"]:
                raise ValueError("Tab geometry changed across appearances")
            report.update(crop=a["dark"]["crop"], targets=a["dark"]["targets"], clocks=sides)
        if args.turns:
            report.update(samples=rows, phases=side_summary(sides, builds))
        if args.queued:
            pair_queue(report, *(reader["load"](path) for path in args.queued))
        if args.landings:
            report.update(targets=a["dark"]["targets"], phases=phases)
        if args.guard_release:
            report["releaseGuard"] = release_guard(report, args.landings)
            print("releaseGuard", report["releaseGuard"])
        args.json.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
