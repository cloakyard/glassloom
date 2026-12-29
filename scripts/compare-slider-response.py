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


def observations(stroke):
    """Pair each post-up read with the latest setter that could have supplied it."""
    up = stroke["contacts"][-1][1]
    writes = stroke["writes"]
    if any(a[0] > b[0] for a, b in zip(writes, writes[1:])):
        raise ValueError("unordered slider writes")
    for t, value, _ in writes:
        if t >= up:
            yield "writes", t - up, t - up, value
    reads = {"callbacks": stroke["frames"] + stroke["settlingFrames"]}
    for key in ("after100", "after600"):
        elapsed, value, editing = stroke[key]
        reads[key] = [(stroke["releaseStartMs"] + elapsed, value, editing)]
    for kind, readings in reads.items():
        for t, value, editing in readings:
            if t < up:
                continue
            latest = next((row for row in reversed(writes) if row[0] <= t), None)
            if latest is None or latest[1:] != [value, editing]:
                raise ValueError(f"{kind} disagrees with last slider write")
            # Before the first release setter, the callback holds the lift value.
            yield kind, t - up, max(0, latest[0] - up), value


def timeline(binary, docs, plan=None):
    # The probe accepts two elapsed times. Replay the four strokes in order
    # repeatedly, changing only those times. Retain the model's own grip and
    # landing on each pass, including when a stroke has no more observations.
    cases = []
    for doc in docs:
        for run, stroke, line in SCRUB["inputs"](doc):
            rows = list(observations(stroke))
            # Every post-up setter is a row. Earlier writes map to the lift.
            times = sorted({0} | {row[1] for row in rows})
            cases.append((doc["trial"], run, stroke, line.split(), rows, times, {}))
    inputs, expected = [], []
    for i in range(0, max(len(times) for *_, times, predictions in cases), 2):
        for _, _, stroke, fields, _, times, predictions in cases:
            pair = times[i:i+2]
            fields[3:5] = list(map(str, pair)) + ["0"] * (2 - len(pair))
            inputs.append(" ".join(fields))
            expected.append((len(stroke["contacts"]), pair, predictions))
    result = subprocess.check_output([binary], text=True, input="\n".join(inputs) + "\n")
    lines = result.splitlines()
    if len(lines) != 2 * len(expected):
        raise ValueError("Expected both absolute and relative tracking on each replay")
    for tracked, (count, pair, predictions) in zip(lines[1::2], expected, strict=True):
        grip, values, active = SCRUB["prediction"](tracked, count)
        if plan and not grip:
            raise ValueError("missed a slider re-grip")
        predictions.update(zip(pair, zip(values[-2:], active)))

    groups, held, worst, runs = {}, {}, {}, []
    for trial, run, stroke, fields, rows, times, predictions in cases:
        speed = stroke["requestedPtPerSecond"]
        for kind, actual, setter, value in rows:
            key = f"{speed} {kind}"
            error = abs(predictions[actual][0] - value) * SCRUB["RAIL"]
            if kind in ("writes", "callbacks"):
                groups.setdefault(key, []).append(error)
            if kind != "writes":
                last_error = abs(predictions[setter][0] - value) * SCRUB["RAIL"]
                held.setdefault(key, []).append(last_error)
                if kind != "after600" and error > worst.get(kind, {}).get("errorPt", -1):
                    worst[kind] = dict(trial=trial, family=run["family"], appearance=run["appearance"],
                                       name=stroke["name"], observedMs=round(actual, 6),
                                       lastWriteMs=round(setter, 6), errorPt=error, heldErrorPt=last_error)
        if plan:
            if fields[0] == "1":
                runs.append(dict(trial=trial, family=run["family"], appearance=run["appearance"],
                                 width=int(fields[1]), height=int(fields[2]), strokes=[]))
            runs[-1]["strokes"].append(dict(
                name=stroke["name"],
                contacts=[point[:3] for point in stroke["contacts"]],
                coalesced=[point[:3] for point in stroke["coalesced"]],
                frames=times, expected=[predictions[t] for t in times]))
    if plan:
        plan.write_text(json.dumps(runs, allow_nan=False))
    return dict(cadence={key: metrics(values) for key, values in groups.items()},
                heldWrite={key: metrics(values) for key, values in held.items()},
                worstReadsFromUp=worst)


def cadence_recordings():
    return json.loads(gzip.decompress((INSPECTION / "cadence/traces.json.gz").read_bytes()))


def score(probe, temp, plan=None):
    binary = temp / "probe"
    subprocess.run(["rustc", "--edition=2024", "-Adead_code", probe, "-o", binary], check=True)
    paths = {**SCRUB["DEFAULTS"], "dispatch": INSPECTION / "handoff/traces.json"}
    docs = cadence_recordings()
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
                **timeline(binary, docs, plan))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument("--probe", type=Path, default=SCRUB["MODEL"], help="alternate Rust probe source")
    probes.add_argument("--cadence-probe", type=Path, help="score only cadence with a compiled Rust probe")
    parser.add_argument("--plan", type=Path, help="save contacts, clocks and Rust predictions for Web replay")
    args = parser.parse_args()
    if args.cadence_probe:
        report = timeline(args.cadence_probe, cadence_recordings(), args.plan)
    else:
        with TemporaryDirectory() as folder:
            report = score(args.probe, Path(folder), args.plan)
    print(json.dumps(report, indent=2, allow_nan=False))
