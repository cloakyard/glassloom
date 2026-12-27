#!/usr/bin/env python3
"""Compare absolute and relative thumb tracking over ordered SwiftUI slider drags."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import runpy
from statistics import fmean
import subprocess
from tempfile import TemporaryDirectory

MODEL = Path(__file__).with_suffix(".rs")
ROOT = MODEL.resolve().parents[1]
STUDY = ROOT / "evidence/macos/inspection/momentum"
ARCHIVE = ROOT / "evidence/interaction/apple-27/sliders"
DEFAULTS = {"original": ARCHIVE, "repeat": ARCHIVE / "repeat",
            "study": STUDY / "traces.json", "validation": STUDY / "validation.json"}
RELEASE = runpy.run_path(str(MODEL.with_name("compare-slider-momentum.py")))
HANDOFF = runpy.run_path(str(MODEL.with_name("summary-slider-handoff.py")))
PROBES = RELEASE["PROBES"]
RAIL = 252


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def inputs(doc):
    # Reuse the release checks, but never forward the lift-anchored request.
    RELEASE["check_coverage"](doc)
    # Legacy recordings have no pre-dispatch or display-link observations.
    # A partial handoff export must not be mistaken for a legacy recording.
    if (any(k in doc for k in ("beforeColumns", "coalescedColumns", "frameColumns"))
            or any(k in stroke for run in doc["runs"] for stroke in run["strokes"]
                   for k in ("beforeDispatch", "coalesced", "frames"))):
        if HANDOFF["verify"](doc) != doc.get("summary"):
            raise ValueError("handoff summary mismatch")
    for run in doc["runs"]:
        c = run["conditions"]
        if (not all(finite(c[k]) and c[k] > 0 for k in ("width", "height", "scale"))
                or not c["height"] > c["width"] >= RAIL
                or (c["platform"], c["device"]) != HANDOFF["DEVICES"][run["family"]]
                or not c["os"].startswith("Version 27.3 ")
                or any(c[k] is not False for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))):
            raise ValueError("unexpected simulator conditions for the portrait slider study")
        if [s["name"] for s in run["strokes"]] != list(RELEASE["STROKES"]):
            raise ValueError("expected four consecutive gestures 9–12 in order")
        previous = .25
        for stroke in run["strokes"]:
            points = stroke["contacts"]
            dx = 66 if stroke["name"].endswith("forward") else -66
            # Controls.swift places the slider 80 pt below the center of
            # the full viewport. Allow the simulator to round the touch.
            center_y = c["height"] / 2 + 80
            if (len(points) < 3 or any(len(p) != 6 or not all(map(finite, p[:5]))
                                       or p[1] < p[0] or not 0 <= p[2] <= c["width"]
                                       or abs(p[3] - center_y) > 1 or p[3] != points[0][3]
                                       for p in points)
                    or abs(points[-1][2] - points[0][2] - dx) > 1
                    or any((b[2] - a[2]) * dx < 0 for a, b in zip(points, points[1:]))
                    or points[-1][2] != points[-2][2]):
                raise ValueError(f'{stroke["name"]} requires a horizontal drag with stationary lift')
            for index, _, x, y in stroke.get("coalesced", []):
                if (not finite(x) or not finite(y) or y != points[0][3]
                        or (x - points[index-1][2]) * dx < 0 or (points[index][2] - x) * dx < 0):
                    raise ValueError(f'invalid coalesced travel in {stroke["name"]}')
            if (points[0][4] != previous or points[0][5]
                    or any(not all(map(finite, stroke[probe][:2])) for probe in PROBES)
                    or stroke["after100"][0] >= stroke["after600"][0]):
                raise ValueError(f'invalid binding continuity or probes in {stroke["name"]}')
            previous = stroke["after600"][1]
    for run, stroke, _ in RELEASE["requests"](doc):
        conditions = run["conditions"]
        reset = stroke["name"] == "slider-forward"
        fields = [int(reset), conditions["width"], conditions["height"],
                  *(stroke[p][0] for p in PROBES)]
        # Touch time and position only. Coalesced points are unavailable
        # to GPUI and SwiftUI bindings remain on this side of the pipe.
        for timestamp, _, x, *_ in stroke["contacts"]:
            fields.extend((timestamp, x))
        yield run, stroke, " ".join(map(str, fields))


def prediction(line, count):
    grip, *fields = line.split()
    values = list(map(float, fields[:count]))
    values.extend(map(float, fields[count::2]))
    flags = fields[count + 1::2]
    if (len(fields) != count + 4 or any(v not in ("true", "false") for v in [grip, *flags])
            or any(not 0 <= value <= 1 for value in values)):
        raise ValueError(f"invalid Rust replay result {line}")
    return grip == "true", values, [flag == "true" for flag in flags]


def errors(values):
    return dict(meanAbsolutePt=round(fmean(values), 6), maximumPt=round(max(values), 6))


def summary(rows):
    report = dict(strokes=len(rows), landingsWithinHalfPt=sum(r["after600"]["rustErrorPt"] < .5 for r in rows))
    report["grips"] = {model: sum(r[model + "Grip"] for r in rows) for model in ("direct", "rust")}
    for phase in ("down", "lift", *PROBES):
        sample = [row[phase] for row in rows]
        report[phase] = {model: errors([p[model + "ErrorPt"] for p in sample]) for model in ("direct", "rust")}
        if phase in PROBES:
            report[phase]["editingMatches"] = sum(p["swiftUIEditing"] == p["rustEditing"] for p in sample)
    count = sum(row["moves"] for row in rows)
    report["moves"] = count
    report["previousMoveMisses"] = sum(row["previousMoveMisses"] for row in rows)
    report["firstPickupMisses"] = sum(row["firstPickupMisses"] for row in rows)
    for key in ("sameMove", "previousMove"):
        report[key] = dict(meanAbsolutePt=round(sum(row[key]["meanAbsolutePt"] * row["moves"]
                                                    for row in rows) / count, 6),
                           maximumPt=max(row[key]["maximumPt"] for row in rows))
    return report


def replay(binary, path):
    data = RELEASE["archive"](path) if path.is_dir() else path.read_bytes()
    cases = list(inputs(json.loads(data)))
    lines = subprocess.check_output([binary], text=True,
                                    input="".join(line + "\n" for _, _, line in cases)).splitlines()
    rows = []
    for (run, stroke, _), raw, tracked in zip(cases, lines[::2], lines[1::2], strict=True):
        points = stroke["contacts"]
        direct_grip, direct, _ = prediction(raw, len(points))
        rust_grip, rust, editing = prediction(tracked, len(points))
        before, move, up = points[-3:]
        row = dict(family=run["family"], appearance=run["appearance"], name=stroke["name"],
                   requestedPtPerSecond=stroke["requestedPtPerSecond"], moves=len(points) - 2,
                   directGrip=direct_grip, rustGrip=rust_grip,
                   lastMoveDxPt=move[2] - before[2], liftGapMs=round(up[0] - move[0], 6),
                   bindingChangeAtLiftPt=(up[4] - move[4]) * RAIL)
        # Diagnose delayed observation without shifting the scored probes.
        for key, offset in (("sameMove", 1), ("previousMove", 0)):
            row[key] = errors([abs(rust[i + offset] - p[4]) * RAIL for i, p in enumerate(points[1:-1])])
        # Separate the first change at pickup from later tracking differences.
        first_change = next((i for i, v in enumerate(rust[1:len(points)-1], 1) if v != rust[0]), None)
        misses = [i for i, p in enumerate(points[1:-1]) if abs(rust[i] - p[4]) * RAIL > .001]
        row["previousMoveMisses"] = len(misses)
        row["firstPickupMisses"] = int(first_change in misses)
        for phase, index, reference in (("down", 0, points[0][4]), ("lift", -3, up[4]),
                                        ("after100", -2, stroke["after100"][1]),
                                        ("after600", -1, stroke["after600"][1])):
            row[phase] = dict(swiftUIFraction=reference, directFraction=direct[index], rustFraction=rust[index],
                              directErrorPt=abs(direct[index] - reference) * RAIL,
                              rustErrorPt=abs(rust[index] - reference) * RAIL)
            if phase in PROBES:
                row[phase].update(elapsedMs=stroke[phase][0], swiftUIEditing=stroke[phase][2],
                                  rustEditing=editing[index])
        rows.append(row)
    violations = list(RELEASE["violations"](rows))
    for row in rows:
        if row["after600"]["rustErrorPt"] >= .5:
            label = f'{row["family"]} {row["appearance"]} {row["name"]} after600'
            violations.append(dict(label=label, check="landingBelowPt",
                                   actual=row["after600"]["rustErrorPt"], limit=.5))
    return dict(traceSHA256=sha256(data).hexdigest(), summary=summary(rows), violations=violations, strokes=rows)


def compare(paths):
    with TemporaryDirectory() as tmp:
        binary = Path(tmp) / "scrubbing"
        subprocess.run(["rustc", "--edition=2024", "-Adead_code", MODEL, "-o", binary], check=True)
        results = {name: replay(binary, path) for name, path in paths.items()}
    return dict(schema=1, railPt=RAIL,
                method="Centered 252 pt travel. Both models start at 0.25 and carry their own landing "
                       "through each set of four drags. Direct uses absolute x and Rust uses relative "
                       "pickup. Thumb grips enable momentum. Bare rail contacts use direct tracking "
                       "without momentum. Only delivered samples enter the model. Previous-move "
                       "comparisons are diagnostic only.",
                summary=summary([row for result in results.values() for row in result["strokes"]]),
                recordings=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", type=Path, help="replace the four recordings with one study JSON or archive")
    parser.add_argument("--check", action="store_true", help="check release probes and landings within 0.5 pt")
    args = parser.parse_args()
    try:
        report = compare({"custom": args.traces} if args.traces else DEFAULTS)
        print(json.dumps(report, indent=2, allow_nan=False))
        failures = [f"{name} " + "{label} {check}: {actual} (limit {limit})".format(**v)
                    for name, result in report["recordings"].items() for v in result["violations"]]
        if args.check and failures:
            parser.error("\n".join(failures))
    except (ValueError, KeyError, OSError, StopIteration, IndexError, TypeError, OverflowError) as error:
        parser.error(str(error))
