"""Regrade Windows Help frames, UI Automation focus and held Escape."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
MAC = runpy.run_path(str(HERE.parents[5] / "scripts/verify-help-motion.py"))
require, project = MAC["require"], MAC["project"]
PROFILES = ("desktop", "touch", "reduced")
CAL, SESSION = "Calendar help", "Session help"
ESC, DONE = "Dismiss Escape", "Dismiss Action"


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def save(file, rows):
    file.write_text("[\n  " + ",\n  ".join(json.dumps(row) for row in rows) + "\n]\n")


def strip(events, times, faces):
    at = {e["action"]: e["ms"] for e in events}
    return np.concatenate([faces[np.searchsorted(times, at[s]) - 1]
                           for s in ("down", "held", "opened")], axis=1)


def compact(raw, out, initial=False):
    """Retain every sampled RGB value. The pilot used plain BGRA and wrapped strings."""
    out.mkdir()
    (out / "host.json").write_text(json.dumps(read(raw / "host.json"), indent=2) + "\n")
    for name in (*PROFILES, "nested-desktop", "nested-touch"):
        events = read(raw / (name + ".json"))
        if initial:
            for e in events:
                if "actions" in e:
                    e["actions"] = [a["value"] for a in e["actions"]]
        log = (raw / (name + ".log")).read_text(encoding="utf-8-sig").splitlines()
        require(events[-1]["actions"] == [s for s in log if s in (CAL, SESSION)
                                         or s.startswith("Dismiss ")], name, "final log")
        save(out / (name + ".json"), events)
        if name.startswith("nested"):
            continue
        data = np.fromfile(raw / (name + ".bgra"),
                           dtype=[("t", "<f8"), ("b", "u1", (80 * 88 + 64 * 80, 4))])
        rgb = data["b"][:, :, 2::-1]
        if not initial:
            rgb = np.bitwise_xor.accumulate(rgb, axis=0)
        times = data["t"]
        Image.fromarray(rgb).save(out / (name + "-samples.png"))
        (out / (name + "-times.json")).write_text(json.dumps(times.tolist()) + "\n")
        faces = rgb[:, 80 * 88:].reshape(len(times), 64, 80, 3)
        Image.fromarray(strip(events, times, faces)).save(out / (name + "-faces.png"))


def face_stats(faces, diameter):
    rest, held, released = np.split(faces.astype(np.int16), 3, axis=1)
    y, x = np.where(abs(held - rest).max(axis=2) > 6)
    require(len(x), "no feedback")
    extent = [int(np.ptp(v)) + 1 for v in (x, y)]
    # Side patches exclude the rim and question mark. The strongest central
    # stroke is a contrast estimate, not the ratio of every glyph pixel.
    cy, cx = ((v.min() + v.max()) / 2 for v in (y, x))
    yy, xx = np.indices(rest.shape[:2])
    radius = diameter / 2
    r = np.hypot(xx - cx, yy - cy)
    patch = (abs(xx - cx) > radius * .47) & (r <= radius - 2)

    def lum(pixel):
        v = pixel / 255
        return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4) @ [.2126, .7152, .0722]

    ratios, tones = [], []
    for frame in rest, held, released:
        color = np.median(frame[patch], axis=0)
        tones.append(color.tolist())
        luma = lum(color)
        ink = lum(frame[r <= radius * .53])
        stroke = ink[np.argmax(abs(ink - luma))]
        ratios.append(round(float((max(stroke, luma) + .05) / (min(stroke, luma) + .05)), 2))
    return dict(changed=len(x), extent=extent, interior=tones, contrast=ratios,
                delta=round(float((held - rest)[y, x].mean()), 2))


def model(faces, bounds, white_ink):
    """Test whether GPUI rounded quad coverage and the ink overlay explain the loss."""
    x, y, w, h = bounds
    x -= 608
    rest, held, lifted = [a[y:y+h, x:x+w].astype(int) for a in np.split(faces, 3, axis=1)]
    yy, xx = np.indices((h, w))
    coverage = np.clip(w / 2 + .5 - np.hypot(xx + .5 - w / 2, yy + .5 - h / 2), 0, 1)
    ink = 255 if white_ink else 0
    predicted = rest + np.rint((ink - rest) * coverage[:, :, None] * 34 / 255)
    error = abs(predicted - held)
    change = abs(held - rest).max(axis=2)
    return dict(maxError=int(error.max()), meanError=round(float(error.mean()), 4),
                predictedArea=int(np.count_nonzero(abs(predicted - rest).max(axis=2) > 6)),
                topBottom=[int(change[row].max()) for row in (0, -1)],
                releaseError=int(abs(lifted - rest).max()))


def state(event, focus, actions, names, diameter):
    require(event["focus"] == focus and event["actions"] == actions, event, focus, actions)
    buttons = event["buttons"]
    require(set(buttons) == set(names), "UIA hierarchy", event)
    for name, (x, y, w, h) in buttons.items():
        require(0 <= x < x+w <= 688 and 0 <= y < y+h <= 484, name, "bounds")
        if name in (CAL, SESSION):
            require(w == h == diameter, name, w, h)


def nested(rows, diameter):
    # Compare the Windows sequence to the two Glassloom Mac traces. UIA
    # Invoke corresponds to AXPress. Explicit counts catch repeat dismissal.
    name = "desktop" if diameter == 24 else "touch"
    native = read(HERE.parents[2] / "nested" / f"nested-{name}.json")
    log = []
    require(len(rows) == len(native) == 20, name)
    for i, (event, ref) in enumerate(zip(rows, native)):
        step = ref["step"].replace("AXPress ", "invoke ")
        require(event["action"] == ("Escape down" if i == 5 else step), i, step)
        if i in (1, 3, 8, 12):
            log.append(CAL)
        elif i in (4, 9, 15):
            log.append(SESSION)
        elif i in (2, 7, 11, 19):
            log.append(ESC if i < 8 else DONE)
        state(event, ref["focus"][1] if i else "other", log, ref["buttons"], diameter)
    require(all(b["ms"] - a["ms"] >= 390 for a, b in zip(rows, rows[1:])), name, "hold clock")
    return len(rows)


def inspect(directory, profile, reference, white_ink):
    reduced = profile == "reduced"
    diameter = 44 if profile == "touch" else 24
    events = read(directory / (profile + ".json"))
    actions = ["rest", "down", "held", "lift", "opened", "escape", "closed", "early", "interrupt",
               "interrupted", "again", "reopened"]
    if not reduced:
        actions += ["leave", "resume", "resumed"]
    actions += ["dismiss", "finished"]
    require([e["action"] for e in events] == actions, profile, "steps")
    at = {e["action"]: e["ms"] for e in events}
    log = []
    for e in events:
        s = e["action"]
        if s in ("opened", "reopened", "resumed"):
            log.append(CAL)
            state(e, "Done", log, [CAL, "Done"], diameter)
        elif s in ("closed", "interrupted", "finished"):
            log += [CAL, ESC] if s == "interrupted" else [ESC if s == "closed" else DONE]
            state(e, CAL, log, [CAL], diameter)
        elif s in ("rest", "held"):
            state(e, "other", [], [CAL], diameter)
        if "buttons" in e:
            require(e["buttons"][CAL] == events[0]["buttons"][CAL], "opener shifted")
    times = np.array(read(directory / (profile + "-times.json")))
    require(np.all(np.diff(times) > 0) and np.all(np.diff(list(at.values())) > 0)
            and times[0] < at["rest"] and times[-1] > at["dismiss"], profile, "sample clock")
    require(210 < at["lift"] - at["down"] < 350 and 70 < at["interrupt"] - at["early"] < 160,
            profile, "input timing")
    with Image.open(directory / (profile + "-samples.png")) as f:
        rgb = np.asarray(f)
    require(rgb.shape == (len(times), 80 * 88 + 64 * 80, 3), profile, "frame count")
    grid = rgb[:, :80 * 88].reshape(len(times), 80, 88, 3)
    faces = rgb[:, 80 * 88:].reshape(len(times), 64, 80, 3)
    summary = strip(events, times, faces)
    with Image.open(directory / (profile + "-faces.png")) as f:
        require(np.array_equal(summary, np.asarray(f)), profile, "strip disagrees with frames")
    result = face_stats(summary, diameter)
    result["model"] = model(summary, events[0]["buttons"][CAL], white_ink)
    direction = result["delta"] > 0 if white_ink else result["delta"] < 0
    require(direction and all(abs(v - diameter) <= 2 for v in result["extent"]),
            profile, "press feedback")
    require(result["model"]["releaseError"] <= 2, profile, "stale press")
    issues = []
    if abs(result["changed"] / (np.pi * (diameter / 2) ** 2) - 1) >= .12:
        issues.append("press area")
    if min(result["contrast"]) < 4.5:
        issues.append("icon contrast")
    face = project(faces[:, :, 32:], times, at["down"], at["held"])
    panel = project(grid[:, 17:76], times, at["lift"], at["opened"])

    def interval(series, start, end):
        m = (times >= at[start]) & (times < at[end])
        require(m.sum() >= 3, profile, start, "insufficient samples")
        return times[m] - at[start], series[m]

    t, held = interval(face, "down", "held")
    require(np.any(held[t < 130] >= .8), profile, "delayed feedback")
    require(interval(panel, "down", "lift")[1].max() < .08, profile, "opened before lift")
    result["heldMs"] = round(float(t[held >= .8][0]))
    for start, end in (("lift", "opened"), ("escape", "closed"), ("again", "reopened"),
                       ("dismiss", "finished")):
        t, value = interval(panel, start, end)
        if start in ("escape", "dismiss"):
            value = 1 - value
        require(value[-1] > .94, profile, start, "incomplete")
        middle = value[(value >= .1) & (value < .9)]
        count = len(np.unique((middle * 100).round()))
        span = float(t[value >= .9][0] - t[value >= .1][0])
        if reduced or start == "dismiss":
            require(count == 0, profile, start, "expected synchronous change")
        else:
            if count < 3:
                issues.append(start + " samples")
            if not (25 <= span <= 210 and abs(round(span) - reference[start][1]) <= 65):
                issues.append(start + " timing")
        result[start] = [count, round(span)]
    _, interrupted = interval(panel, "early", "interrupted")
    peak = interrupted.max()
    require(interrupted[-1] < .05, profile, "failed cancellation")
    if peak <= .1 or (not reduced and peak >= .95):
        issues.append("entry interruption")
    result["interruptPeak"] = round(float(peak), 3)
    if not reduced:
        _, reopening = interval(panel, "leave", "resumed")
        require(.05 < reopening.min() < .95 and reopening[-1] > .94, profile, "exit interruption")
        result["resumeMinimum"] = round(float(reopening.min()), 3)
    result["openChecks"] = issues
    return result


def grade(directory):
    host = read(directory / "host.json")
    require(host["arch"] == "ARM64" and host["dpi"] == 96 and host["appsUseLightTheme"] == 0, host)
    results = {}
    for profile in ("swiftui", "dark", "desktop"):
        samples = MAC["load"](HERE.parents[1] / profile)
        ref = MAC["check"](profile, *samples)
        if profile == "dark":
            dark = ref
        results["mac-" + profile] = {**face_stats(samples[-1], 24), **ref}
    # The original test used white glyphs in dark apps. The paired toolbar
    # uses a dark glyph on the known bright background, even in a dark window.
    before = host["binary"] == read(HERE / "host.json")["binary"]
    for folder in [directory] + ([directory / "first"] if (directory / "first").is_dir() else []):
        require(read(folder / "host.json")["binary"] == host["binary"], "different applications")
        prefix = "" if folder == directory else "first-"
        for name in ("desktop", "touch"):
            results[prefix + "nested-" + name] = nested(read(folder / ("nested-" + name + ".json")),
                                                      24 if name == "desktop" else 44)
        for profile in PROFILES:
            results[prefix + profile] = inspect(folder, profile, dark, before)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact", type=Path, metavar="RAW")
    parser.add_argument("--strict", action="store_true", help="require every visual check to pass")
    parser.add_argument("directory", type=Path, nargs="?", default=HERE)
    args = parser.parse_args()
    if args.compact:
        compact(args.compact, args.directory)
    report = grade(args.directory)
    if args.directory.resolve() in (HERE / "paired", HERE / "cold"):
        require(read(HERE / "paired/host.json") == read(HERE / "cold/host.json"),
                "different applications or guest settings")
    if args.directory.resolve() in (HERE, HERE / "paired", HERE / "cold"):
        require(read(args.directory / "report.json") == report, "measurements changed")
    issues = {k: v["openChecks"] for k, v in report.items() if isinstance(v, dict) and v.get("openChecks")}
    if issues:
        print("Windows Help measurements reproduced. Pending visual checks", issues)
    else:
        print("Windows Help checks passed")
    if args.strict and issues:
        raise SystemExit(1)
