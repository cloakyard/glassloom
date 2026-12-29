#!/usr/bin/env python3
"""Score ordered slider releases at every recorded binding write and display callback."""

import argparse
import gzip
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

SCRUB = runpy.run_path(str(Path(__file__).with_name("compare-slider-scrubbing.py")))
INSPECTION = SCRUB["ROOT"] / "evidence/macos/inspection"


def metrics(errors):
    return dict(count=len(errors), **SCRUB["errors"](errors))


def timeline(binary, docs):
    # The probe accepts two elapsed times. Replay the four strokes in order
    # repeatedly, changing only those times. Retain the model's own grip and
    # landing on each pass, including when a stroke has no more observations.
    cases = []
    for doc in docs:
        for _, stroke, line in SCRUB["inputs"](doc):
            up = stroke["contacts"][-1][1]
            frames = stroke["frames"] + stroke["settlingFrames"]
            readings = [(kind, t - up, value)
                        for kind, rows in (("writes", stroke["writes"]), ("callbacks", frames))
                        for t, value, _ in rows if t >= up]
            cases.append((stroke, line.split(), readings))
    groups = {}
    inputs, expected = [], []
    for i in range(0, max(len(rows) for _, _, rows in cases), 2):
        for stroke, fields, rows in cases:
            pair = rows[i:i+2]
            fields[3:5] = [str(r[1]) for r in pair] + ["0"] * (2 - len(pair))
            inputs.append(" ".join(fields))
            expected.append((stroke, pair))
    result = subprocess.check_output([binary], text=True, input="\n".join(inputs) + "\n")
    lines = result.splitlines()
    if len(lines) != 2 * len(expected):
        raise ValueError("Expected both absolute and relative tracking on each replay")
    for tracked, (stroke, pair) in zip(lines[1::2], expected, strict=True):
        _, values, _ = SCRUB["prediction"](tracked, len(stroke["contacts"]))
        speed = stroke["requestedPtPerSecond"]
        for (kind, _, value), estimate in zip(pair, values[-2:]):
            groups.setdefault(f"{speed} {kind}", []).append(abs(estimate - value) * SCRUB["RAIL"])
    return {name: metrics(errors) for name, errors in groups.items()}


def score(probe, temp):
    binary = temp / "probe"
    subprocess.run(["rustc", "--edition=2024", "-Adead_code", probe, "-o", binary], check=True)
    paths = {**SCRUB["DEFAULTS"], "dispatch": INSPECTION / "handoff/traces.json"}
    docs = json.loads(gzip.decompress((INSPECTION / "cadence/traces.json.gz").read_bytes()))
    for doc in docs:
        name = f'cadence-{doc["trial"]}'
        paths[name] = temp / f"{name}.json"
        paths[name].write_text(json.dumps(doc))
    recordings, rows = {}, []
    for name, path in paths.items():
        result = SCRUB["replay"](binary, path)
        rows.extend(result["strokes"])
        recordings[name] = dict(after100=result["summary"]["after100"]["rust"],
                                violations=result["violations"])
    return dict(recordings=recordings, summary=SCRUB["summary"](rows),
                after100={speed: metrics([r["after100"]["rustErrorPt"] for r in rows
                                          if r["requestedPtPerSecond"] == speed]) for speed in (120, 320)},
                cadence=timeline(binary, docs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, default=SCRUB["MODEL"], help="alternate Rust probe source")
    with TemporaryDirectory() as folder:
        print(json.dumps(score(parser.parse_args().probe, Path(folder)), indent=2, allow_nan=False))
