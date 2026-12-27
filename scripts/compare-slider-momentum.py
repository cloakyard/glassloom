#!/usr/bin/env python3
"""Compare Rust releases and a fixed-at-lift baseline against SwiftUI --study probes."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean
import subprocess
from tempfile import TemporaryDirectory

MODEL = Path(__file__).with_suffix(".rs")
PROBES = ("after100", "after600")


def requests(doc):
    if (doc["schema"] != 1 or doc["railPt"] != 252
            or doc["contactColumns"] != ["timestampMs", "deliveredMs", "xPt", "yPt", "fraction", "editing"]
            or doc["releaseColumns"] != ["elapsedMs", "fraction", "editing"]):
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
        row = dict(family=run["family"], appearance=run["appearance"], name=stroke["name"],
                   requestedPtPerSecond=stroke["requestedPtPerSecond"],
                   liftFraction=stroke["contacts"][-1][4])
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


def check_recording(doc, rows):
    """Regression limits for the paired 27.3 simulator study."""
    expected = {(family, mode) for family in ("iPhone", "iPad") for mode in ("light", "dark")}
    strokes = {"slider-forward": 120, "slider-return": 120,
               "slider-repeat-forward": 320, "slider-repeat-return": 320}
    for run in doc["runs"]:
        key = run["family"], run["appearance"]
        conditions = run["conditions"]
        if (key not in expected or not conditions["device"].startswith(key[0])
                or conditions["backdrop"] != key[1] or conditions["reduceMotion"]
                or {s["name"]: s["requestedPtPerSecond"] for s in run["strokes"]} != strokes):
            raise ValueError(f"unexpected simulator, appearance or strokes for {key}")
        for stroke in run["strokes"]:
            contacts = stroke["contacts"]
            direction = 1 if stroke["name"].endswith("forward") else -1
            if direction * (contacts[-1][2] - contacts[0][2]) <= 0:
                raise ValueError(f'wrong travel direction for {key} {stroke["name"]}')
        expected.remove(key)
    if expected:
        raise ValueError(f"missing simulator runs {sorted(expected)}")

    for probe, editing, mean_limit, peak_limit in (("after100", True, 0.8, 2.1),
                                                   ("after600", False, 0.6, 1.01)):
        for row in rows:
            sample = row[probe]
            name = f'{row["family"]} {row["appearance"]} {row["name"]} {probe}'
            if sample["rustEditing"] != editing or sample["swiftUIEditing"] != editing:
                raise ValueError(f"{name} expected editing={editing}")
            if sample["rustErrorPt"] > peak_limit:
                raise ValueError(f'{name} error {sample["rustErrorPt"]:.6f} pt exceeds {peak_limit} pt')
        mean = fmean(row[probe]["rustErrorPt"] for row in rows)
        if mean > mean_limit:
            raise ValueError(f"{probe} mean error {mean:.6f} pt exceeds {mean_limit} pt")


def compare(data, check=False):
    doc = json.loads(data)
    rows = replay(doc)
    if check:
        check_recording(doc, rows)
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
                groups=groups, strokes=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path, help="summary-slider-momentum.py JSON")
    parser.add_argument("--check", action="store_true",
                        help="require all 16 simulator strokes, editing states and release error limits")
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.traces.read_bytes(), args.check), indent=2, allow_nan=False))
    except (ValueError, KeyError) as error:
        parser.error(str(error))
