"""Check each interrupted release in the Mac slider replay and compare visible widths."""
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import numpy as np
from PIL import Image

release = runpy.run_path(str(Path(__file__).with_name("verify-slider-release.py")))
review = release["review"]
thumb_row = review["motion"]["thumb_row"]
HOLDS = ((18, 44), (50, 80), (105, 110), (160, 80), (230, 44), (420, 110))
WINDOW_MS = 220


def plan():
    x = 180
    yield "rest", x, x, 1, 400
    for leg, (pause, gap) in enumerate(HOLDS):
        end = 238 if leg % 2 == 0 else 180
        yield f"press-{leg}", x, x, 1, 240
        yield f"drag-{leg}", x, end, 4, pause
        yield f"drop-{leg}", end, end, 1, gap
        yield f"catch-{leg}", end, end, 1, 260
        yield f"release-{leg}", end, end, 1, 260
        x = end


def receipt(info, theme, mode):
    if (mode not in ("swiftui", "smooth", "smooth-double") or info["schedule"] != mode
            or theme not in ("dark", "light") or info["dark"] != (theme == "dark")
            or not info["key"] or info["scale"] != 2 or info["windowHeightPx"] not in (680, 682)
            or not info["os"] or info["reduceMotion"] or info["reduceTransparency"]
            or info["increaseContrast"]):
        raise ValueError("Unexpected window, appearance or tracking mode")
    expected = [5000 if end == 180 else 7500 for _, _, end, _, _ in plan()]
    if info["phaseValues"] != expected or info["final"] != 5000:
        raise ValueError("Unexpected host values during or after a re-grip")
    if mode != "swiftui" and (info["changes"] != 24 or info["declined"] != 0):
        raise ValueError("Missing, repeated or declined edits")
    commands = {}
    previous = 0
    for event, (name, x, end, count, hold) in zip(info["events"], plan(), strict=True):
        stamps = np.asarray(event["times"], dtype=float)
        stop = event["end"]
        if (event["name"], event["from"], event["to"], stamps.shape) != (name, x, end, (count,)):
            raise ValueError(f"Unexpected pointer command at {name}")
        if (not np.isfinite(stamps).all() or not 0 <= stamps[0] - previous <= 30
                or not hold - 1 <= stop - stamps[-1] <= hold + 40
                or not np.all((np.diff(stamps) >= 17) & (np.diff(stamps) <= 48))):
            raise ValueError(f"Unexpected timing at {name}")
        commands[name] = stamps
        previous = stop
    return commands


def recording(folder, theme, mode):
    info = json.loads((folder / "timeline.json").read_text())
    events = receipt(info, theme, mode)
    times = np.asarray(info["frames_ms"], dtype=float)
    if (times.ndim != 1 or len(times) < 2 or not np.isfinite(times).all()
            or not (np.diff(times) > 0).all() or times[0] >= 150
            or times[-1] < events["release-5"][0] + WINDOW_MS):
        raise ValueError(f"Invalid frame clock or incomplete stream in {folder}")
    rows = review["measurement_rows"](folder, len(times))
    if (folder / "frames.bgra").exists() and (folder / "sections.png").exists():
        raw = np.memmap(folder / "frames.bgra", mode="r", dtype=np.uint8).reshape(len(times), 80, 400, 4)
        if not np.array_equal(rows, raw[:, 32, :, 2::-1]):
            raise ValueError("Packed rows differ from the recording")
    width, center = np.array([thumb_row(row, width_limits=(17, 31)) for row in rows]).T
    if center.min() < -2 or center.max() > 60:
        raise ValueError("Thumb left the recorded path")
    with Image.open(folder / "settled.png") as image:
        if image.size != (720, info["windowHeightPx"]):
            raise ValueError("Unexpected settled window dimensions")
        still = thumb_row(np.asarray(image.convert("RGB"))[-348, 160:560])
    if still != (width[-1], center[-1]) or abs(still[0] - 19) > 1 or abs(still[1]) > 0.5:
        raise ValueError("Final stream or independent still did not return to rest")

    def at(stamp):
        return np.searchsorted(times, stamp, side="right") - 1

    def settled(stamp, target, span):
        index = at(stamp)
        if index < 0 or abs(center[index] - target) > 1 or abs(width[index] - span) > 1:
            raise ValueError(f"Unsettled thumb at {stamp:.1f} ms in {folder}")

    run = SimpleNamespace(rows=rows, times=times, width=width, center=center, events=events,
                          os=info["os"], theme=theme, mode=mode, legs=[])
    legs = []
    settled(events["press-0"][0] - 1, 0, 19)
    for i in range(len(HOLDS)):
        press, drag, drop, catch, up = (events[f"{name}-{i}"] for name in
                                        ("press", "drag", "drop", "catch", "release"))
        start, end = (0, 58) if i % 2 == 0 else (58, 0)
        settled(drag[0] - 1, start, 26)
        settled(catch[0] + WINDOW_MS, end, 26)
        settled(up[0] - 1, end, 26)
        settled(up[0] + WINDOW_MS, end, 19)
        if i + 1 < len(HOLDS):
            settled(events[f"press-{i+1}"][0] - 1, end, 19)
        for stamp in (press[0], up[0]):
            moving = width[(times >= stamp) & (times <= stamp + WINDOW_MS)]
            if not np.any((moving > 20) & (moving < 25)):
                raise ValueError(f"Missing partial lift or release on leg {i}")
        travel = center[(times >= drag[0]) & (times < catch[0])]
        if len(np.unique(travel[(travel > 4) & (travel < 54)])) < 2:
            raise ValueError(f"Missing intermediate travel on leg {i}")
        # Do not borrow an old presentation across a missed drop or catch.
        visible = times[(times >= drop[0]) & (times < catch[0])]
        if not len(visible) or abs(center[at(catch[0])] - end) > 2:
            raise ValueError(f"Missing drop or wrong catch position on leg {i}")
        if not np.any((times >= catch[0]) & (times <= catch[0] + WINDOW_MS)):
            raise ValueError(f"Missing recovery on leg {i}")
        region = slice(at(drop[0]), at(catch[0] + WINDOW_MS) + 1)
        trough = float(width[region].min())
        # An early catch can interrupt the drop before reaching the middle.
        # On the longest two gaps the thumb must visibly leave the held state.
        if HOLDS[i][1] == 110 and trough >= 25:
            raise ValueError(f"No visible release before recovery on leg {i}")
        gap = float(catch[0] - drop[0])
        run.legs.append(dict(drop=drop[0], catch=catch[0], release=up[0], gap=gap, trough=trough))
        legs.append(dict(pause_ms=round(float(drop[0] - drag[-1]), 3), gap_ms=round(gap, 3),
                         drop_pt=float(width[at(drop[0])]), catch_pt=float(width[at(catch[0])]),
                         trough_pt=trough))
    row = dict(os=run.os, frames=len(times), phase_values=info["phaseValues"], legs=legs)
    if mode != "swiftui":
        row["changes"] = info["changes"]
    return run, row


def compare(ref, measured):
    if (ref.os != measured.os or ref.theme != measured.theme
            or ref.mode != "swiftui" or measured.mode == "swiftui"):
        raise ValueError("Expected a matching SwiftUI reference and GPUI recording")
    legs = []
    for native, other in zip(ref.legs, measured.legs, strict=True):
        errors = {}
        for phase in ("drop", "catch", "release"):
            # Stop the first comparison at the earlier actual catch. Each
            # subsequent window starts at that run's own pointer command.
            duration = min(native["gap"], other["gap"]) if phase == "drop" else WINDOW_MS
            profiles = [(run.times - leg[phase], run.center, run.width)
                        for run, leg in ((ref, native), (measured, other))]
            errors[phase] = float(release["profile_mae"](*profiles, duration)["width_mae_pt"])
        errors["trough"] = abs(native["trough"] - other["trough"])
        legs.append(errors)
    summary = {f"{phase}_mae_pt": round(float(np.mean([leg[phase] for leg in legs])), 3)
               for phase in ("drop", "catch", "release", "trough")}
    summary["max_gap_difference_ms"] = round(max(abs(a["gap"] - b["gap"])
                                                for a, b in zip(ref.legs, measured.legs)), 3)
    summary["leg_errors"] = [{key + "_pt": round(value, 3) for key, value in leg.items()}
                             for leg in legs]
    return summary
