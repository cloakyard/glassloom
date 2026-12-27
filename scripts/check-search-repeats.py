#!/usr/bin/env python3
"""Reproduce two iPhone expansion traces and report first-passage intervals."""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

# Reuse the original 19 scan lines, threshold, timestamps and settled layout checks.
spec = importlib.util.spec_from_file_location("search_tabs", Path(__file__).with_name("check-search-tabs.py"))
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
BASE = native.OUT
REPEATS = BASE / "repeats"


def extract(capture, first):
    with TemporaryDirectory() as tmp:
        native.OUT = Path(tmp)
        native.record_layout(capture, "phone")
        if json.loads((native.OUT / "phone.json").read_text()) != json.loads((BASE / "phone.json").read_text()):
            raise ValueError(f"Settled accessibility bounds changed in {capture}")
        movie = capture / "movie.mov"
        native.sample(movie, first)
        return {
            "phone-strips.png": (native.OUT / "phone-strips.png").read_bytes(),
            "times.json": (native.OUT / "times.json").read_bytes(),
            "expansion.csv": native.measure().encode(),
            "movie.json": (json.dumps({"firstFrame": first, "sha256": hashlib.sha256(movie.read_bytes()).hexdigest()},
                                      indent=2) + "\n").encode(),
        }


def inspect(folder):
    native.OUT = folder
    table = (folder / "expansion.csv").read_text()
    if table != native.measure():
        raise ValueError(f"Scan lines and expansion.csv disagree in {folder}")
    rows = list(csv.DictReader(table.splitlines()))
    origin = next(i for i, row in enumerate(rows) if float(row["ms"]) == 0)
    times = json.loads((folder / "times.json").read_text())
    elapsed = [1000 * (t - times[origin]) for t in times]
    if not rows[origin]["leadingRight"] or float(rows[origin]["leadingRight"]) < 300:
        raise ValueError("The anchor needs a visible uncontracted tab bank")
    print(folder.name, "anchor PTS", times[origin])
    for limit in (300, 250, 220, 200):
        index = next(i for i in range(origin+1, len(rows))
                     if rows[i]["leadingRight"] and float(rows[i]["leadingRight"]) < limit)
        previous = next(i for i in range(index-1, origin-1, -1) if rows[i]["leadingRight"])
        print(f"  leadingRight < {limit} pt in ({elapsed[previous]:.3f}, {elapsed[index]:.3f}] ms")
    outer = min(range(origin, len(rows)), key=lambda i: float(rows[i]["searchRight"]))
    print(f"  first right-edge minimum {rows[outer]['searchRight']} pt at {elapsed[outer]:.3f} ms")
    return {row["ms"]: row for row in rows[origin:] if float(row["ms"]) <= 40}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", nargs=2, action="append", metavar=("FOLDER", "FIRST_FRAME"),
                        help="replace both samples using two original movie folders and zero-based frame indices")
    args = parser.parse_args()
    if args.capture:
        if len(args.capture) != 2:
            parser.error("Supply both captures")
        samples = [extract(Path(folder), int(first)) for folder, first in args.capture]
        for n, sample in enumerate(samples, 1):
            dest = REPEATS / str(n)
            dest.mkdir(parents=True, exist_ok=True)
            for name, data in sample.items():
                (dest / name).write_bytes(data)
    traces = [inspect(folder) for folder in (BASE, REPEATS / "1", REPEATS / "2")]
    for ms in sorted(set.intersection(*(set(t) for t in traces)), key=float):
        for edge in ("leadingRight", "searchLeft", "searchRight"):
            values = [float(t[ms][edge]) for t in traces if t[ms][edge]]
            if len(values) == len(traces):
                print(f"{ms} ms {edge} {min(values):.2f} to {max(values):.2f} pt")


if __name__ == "__main__":
    main()
