#!/usr/bin/env python3
"""Compare Rust releases and a fixed-at-lift baseline against SwiftUI --study probes."""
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
PROBES = ("after100", "after600")
CONTACT_COLUMNS = ["timestampMs", "deliveredMs", "xPt", "yPt", "fraction", "editing"]
RELEASE_COLUMNS = ["elapsedMs", "fraction", "editing"]
STROKES = {"slider-forward": 120, "slider-return": 120,
           "slider-repeat-forward": 320, "slider-repeat-return": 320}


def archive(root):
    """The earlier study retained contacts 8–13, without full XCTest logs."""
    stroke = runpy.run_path(str(MODEL.with_name("summary-slider-momentum.py")))["stroke"]
    runs = []
    for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
        for mode in ("light", "dark"):
            folder = root / family / mode
            c = json.loads((folder / "conditions.json").read_bytes())
            if (c["fixture"] != "controls" or not c["releaseProbe"] or c["platform"] != platform
                    or not c["device"].startswith(family) or not c["os"].startswith("Version 27.3 ")
                    or c["backdrop"] != mode or c["height"] <= c["width"]
                    or c["reduceMotion"] or c["increaseContrast"] or c["reduceTransparency"]):
                raise ValueError(f"unexpected conditions in {folder}")
            # Bound the four strokes with independent readings from adjacent contacts.
            picker = json.loads((folder / "08-picker-hold.json").read_bytes())
            switch = json.loads((folder / "13-switch-on.json").read_bytes())
            prior = picker[-1]["afterRelease"]["bindings"]["slider"]
            if prior != .25:
                raise ValueError(f"unexpected starting binding in {folder}")
            rows = []
            for i, (name, speed) in enumerate(STROKES.items(), 9):
                path = folder / f"{i:02}-{name}.json"
                points = json.loads(path.read_bytes())
                release = points[-1]["releaseMotion"]
                if (points[0]["phase"] != "down" or points[-1]["phase"] != "up"
                        or any(p["phase"] != "move" for p in points[1:-1])
                        or any(a["elapsed"] >= b["elapsed"] for a, b in zip(release, release[1:]))):
                    raise ValueError(f"invalid contact or release sequence in {path}")
                row = stroke(path, name, speed)
                down, up = row["contacts"][0], row["contacts"][-1]
                dx = 66 if name.endswith("forward") else -66
                if down[4] != prior or abs(up[2] - down[2] - dx) > 1:
                    raise ValueError(f"unexpected binding or travel in {path}")
                prior = row["after600"][1]
                rows.append(row)
            if switch[0]["bindings"]["slider"] != prior:
                raise ValueError(f"unexpected next press in {folder}")
            runs.append(dict(family=family, appearance=mode, conditions=c, strokes=rows))
    doc = dict(schema=1, fixture="SwiftUI archived contacts 9–12", railPt=252,
               contactColumns=CONTACT_COLUMNS, releaseColumns=RELEASE_COLUMNS, runs=runs)
    return json.dumps(doc, sort_keys=True, allow_nan=False).encode()


def requests(doc):
    if (doc["schema"] != 1 or doc["railPt"] != 252
            or doc["contactColumns"] != CONTACT_COLUMNS or doc["releaseColumns"] != RELEASE_COLUMNS):
        raise ValueError("expected summary-slider-momentum.py schema 1 on a 252 pt rail")
    seen = set()
    for run in doc["runs"]:
        for stroke in run["strokes"]:
            key = (run["family"], run["appearance"], stroke["name"])
            points = stroke["contacts"]
            if (key in seen or len(points) < 3 or points[0][0] != 0 or not points[-1][5]
                    or any(a[0] > b[0] or a[1] >= b[1] for a, b in zip(points, points[1:]))
                    or stroke["requestedPtPerSecond"] not in (120, 320)):
                raise ValueError(f"invalid stroke {key}")
            seen.add(key)
            for point in points:
                if len(point) != 6 or not 0 <= point[4] <= 1 or type(point[5]) is not bool:
                    raise ValueError(f"invalid contact in {key}")
            for probe, minimum in zip(PROBES, (100, 600)):
                elapsed, fraction, editing = stroke[probe]
                if elapsed < minimum or not 0 <= fraction <= 1 or type(editing) is not bool:
                    raise ValueError(f"invalid {probe} in {key}")
            fields = [doc["railPt"], points[-1][4], *(stroke[p][0] for p in PROBES)]
            for timestamp, _, x, *_ in points:
                fields.extend((timestamp, x))
            if not all(math.isfinite(value) for value in fields):
                raise ValueError(f"non-finite values in {key}")
            yield run, stroke, " ".join(map(str, fields))


def replay(doc):
    cases = list(requests(doc))
    if not cases:
        raise ValueError("no strokes to replay")
    with TemporaryDirectory() as tmp:
        binary = Path(tmp) / "replay"
        subprocess.run(["rustc", "--edition=2024", "-Adead_code", MODEL, "-o", binary], check=True)
        output = subprocess.check_output([binary], text=True,
                                         input="".join(line + "\n" for _, _, line in cases))
    rows = []
    for (run, stroke, _), result in zip(cases, output.splitlines(), strict=True):
        fields = result.split()
        if len(fields) != 4 or any(flag not in ("true", "false") for flag in fields[1::2]):
            raise ValueError(f"invalid replay result {result}")
        # Retain signed distances. The last independently delivered move
        # can contain several physical samples and reach the binding later.
        previous, move, up = stroke["contacts"][-3:]
        row = dict(family=run["family"], appearance=run["appearance"], name=stroke["name"],
                   requestedPtPerSecond=stroke["requestedPtPerSecond"],
                   liftFraction=up[4], lastMoveDxPt=move[2] - previous[2],
                   liftGapMs=round(up[0] - move[0], 6),
                   bindingChangeAtLiftPt=(up[4] - move[4]) * doc["railPt"])
        for index, probe in enumerate(PROBES):
            elapsed, reference, editing = stroke[probe]
            fraction = float(fields[2 * index])
            if not 0 <= fraction <= 1:
                raise ValueError(f"invalid Rust fraction {fraction}")
            row[probe] = dict(elapsedMs=elapsed, swiftUIFraction=reference, rustFraction=fraction,
                              fixedAtLiftErrorPt=abs(row["liftFraction"] - reference) * doc["railPt"],
                              rustErrorPt=abs(fraction - reference) * doc["railPt"],
                              swiftUIEditing=editing, rustEditing=fields[2 * index + 1] == "true")
        rows.append(row)
    return rows


def summary(rows):
    report = dict(strokes=len(rows))
    for probe in PROBES:
        readings = [row[probe] for row in rows]
        result = dict(editingMatches=sum(r["swiftUIEditing"] == r["rustEditing"] for r in readings))
        for model in ("fixedAtLift", "rust"):
            errors = [r[model + "ErrorPt"] for r in readings]
            result[model] = dict(meanAbsolutePt=round(fmean(errors), 6), maximumPt=round(max(errors), 6))
        report[probe] = result
    return report


def check_coverage(doc):
    """Require the paired 27.3 simulator study when checking a recording."""
    expected = {(family, mode) for family in ("iPhone", "iPad") for mode in ("light", "dark")}
    for run in doc["runs"]:
        key = run["family"], run["appearance"]
        conditions = run["conditions"]
        if (key not in expected or not conditions["device"].startswith(key[0])
                or conditions["backdrop"] != key[1] or conditions["reduceMotion"]
                or {s["name"]: s["requestedPtPerSecond"] for s in run["strokes"]} != STROKES):
            raise ValueError(f"unexpected simulator, appearance or strokes for {key}")
        for stroke in run["strokes"]:
            contacts = stroke["contacts"]
            direction = 1 if stroke["name"].endswith("forward") else -1
            if direction * (contacts[-1][2] - contacts[0][2]) <= 0:
                raise ValueError(f'wrong travel direction for {key} {stroke["name"]}')
        expected.remove(key)
    if expected:
        raise ValueError(f"missing simulator runs {sorted(expected)}")


def violations(rows):
    """Report every failed probe, using unrounded errors for all limits."""
    for probe, editing, mean_limit, peak_limit in (("after100", True, 0.8, 2.1),
                                                   ("after600", False, 0.6, 1.01)):
        for row in rows:
            sample = row[probe]
            name = f'{row["family"]} {row["appearance"]} {row["name"]} {probe}'
            for field in ("rustEditing", "swiftUIEditing"):
                if sample[field] != editing:
                    yield dict(label=name, check=field, actual=sample[field], limit=editing)
            if sample["rustErrorPt"] > peak_limit:
                yield dict(label=name, check="maximumPt", actual=sample["rustErrorPt"], limit=peak_limit)
        mean = fmean(row[probe]["rustErrorPt"] for row in rows)
        if mean > mean_limit:
            yield dict(label=probe, check="meanAbsolutePt", actual=mean, limit=mean_limit)


def compare(data, check=False):
    doc = json.loads(data)
    rows = replay(doc)
    if check:
        check_coverage(doc)
    groups = []
    for family in (None, "iPhone", "iPad"):
        for speed in (None, 120, 320):
            selected = [r for r in rows if (family is None or r["family"] == family)
                        and (speed is None or r["requestedPtPerSecond"] == speed)]
            if selected:
                groups.append(dict(family=family or "all", requestedPtPerSecond=speed or "all",
                                   **summary(selected)))
    return dict(schema=1, traceSHA256=sha256(data).hexdigest(), railPt=doc["railPt"],
                method="Absolute rail anchored at observed lift x and fraction. "
                       "Delivered touch timestamps, actual elapsed probe times. "
                       "Release only, excluding pickup, rendering and dispatch delay.",
                violations=list(violations(rows)), groups=groups, strokes=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path, help="summary-slider-momentum.py JSON or slider archive directory")
    parser.add_argument("--check", action="store_true",
                        help="require all 16 simulator strokes, editing states and release error limits")
    args = parser.parse_args()
    try:
        data = archive(args.traces) if args.traces.is_dir() else args.traces.read_bytes()
        report = compare(data, args.check)
        print(json.dumps(report, indent=2, allow_nan=False))
        if args.check and report["violations"]:
            parser.error("\n".join("{label} {check}: {actual} (limit {limit})".format(**v)
                                   for v in report["violations"]))
    except (ValueError, KeyError, OSError, StopIteration, IndexError) as error:
        parser.error(str(error))
