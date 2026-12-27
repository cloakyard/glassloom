#!/usr/bin/env python3
"""Replay paired SwiftUI sweeps against two revisions of the Rust tab controller."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import runpy
import shutil
from statistics import mean
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
BEFORE = "0c8b6e91b8af274a3235589292efe858b26b6cfc"
AFTER = "0862403d79b46210db1eb00dec95d73f14e24587"


def extract(captures, checked):
    probe = runpy.run_path(str(ROOT / "scripts/measure-tab-drag.py"))
    reader = probe["reader"]
    result = {}
    for family in ("iPhone", "iPad"):
        source = captures / family
        a, b = [reader["load"](checked / v / f"{family}-webkit-normal.json")
                for v in ("earlier", "current")]
        clocks, counts = [], Counter()
        rows = [r for mode in a for r in probe["measure"](source, a[mode], b[mode], counts, sides=clocks)]
        after = [p for p in clocks if p["sweep"] in probe["SWEEPS"]]
        report = json.loads((checked / "report" / f"{family}-landings.json").read_text())
        for sample, expected in [(rows, report["summary"]["all"]), (after, report["phases"]["sweepRelease"])]:
            score = reader["summary"](sample, report["builds"])
            if score["used"] != expected["used"] or any(score[k] != expected[k] for k in report["builds"]):
                raise ValueError(f"{family} paired observations differ from the Web report")
        runs = []
        for mode in sorted(a):
            if a[mode]["targets"] != report["targets"]:
                raise ValueError("Changed layout")
            for i, name in probe["gestures"](False).items():
                contacts = json.loads((source / mode / f"gesture-{i+1}.json").read_text())
                points = [p for p in contacts if "delivered" in p]
                center = {r["packet"]: round(r["native"][0], 4) for r in rows
                          if r["theme"] == mode and r["sweep"] == name}
                packets = [[round(p["delivered"]*1e9), round(p["x"], 6), center.get(j-1)]
                           for j, p in enumerate(points)]
                released = [[round(p["delivered"]*1e9), round(p["native"][0], 4)]
                            for p in after if p["theme"] == mode and p["sweep"] == name and "native" in p]
                runs.append(dict(theme=mode, sweep=name, contacts=packets, release=released))
        result[family] = dict(boxes=[t["rect"] for t in report["targets"]], runs=runs)
        print(family, len(rows), sum(len(r['release']) for r in runs), flush=True)
    return result


def dependencies():
    # Use Cargo's own artifact list so this works with split build directories too.
    output = subprocess.check_output([
        "cargo", "test", "--locked", "-q", "-p", "glassloom", "--lib",
        "--no-run", "--message-format", "json"], cwd=ROOT)
    paths = set()
    gpui = None
    for line in output.splitlines():
        item = json.loads(line)
        if item["reason"] != "compiler-artifact":
            continue
        for file in item["filenames"]:
            path = Path(file)
            paths.add(path.parent)
            if item["target"]["name"] == "gpui" and path.suffix == ".rlib":
                gpui = path
    if not gpui:
        raise ValueError("Missing GPUI library in Cargo build")
    return ["--extern", f"gpui={gpui}", *(f"-Ldependency={path}" for path in sorted(paths))]


def replay(revision, flags, commands):
    def source(file):
        path = f"{revision}:crates/glassloom/src/{file}"
        return subprocess.check_output(["git", "show", path], cwd=ROOT, text=True)

    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        shutil.copy(HERE/"probe.rs", work)
        (work/"spring.rs").write_text(source("spring.rs"))
        (work/"elasticity.rs").write_text(source("navigation/elasticity.rs"))
        # Keep Motion, Grip and all of their methods unchanged. Skip only
        # rendering, GPUI callbacks, UI colors and the in-crate test module.
        lens = source("navigation/lens.rs")
        imports = next(line for line in lens.splitlines() if line.startswith("use super::elasticity"))
        start = lens.index("/// Optical size")
        hit = lens.index("// The floating lens", start)
        frame = lens.index("#[derive(Clone, Copy, Debug, PartialEq)]", hit)
        bar = lens.index("pub(super) struct BarLens", frame)
        (work/"controller.rs").write_text(imports.replace("super::", "")+"\n"+lens[start:hit]+lens[frame:bar])
        subprocess.run(["rustc", "--edition=2024", "probe.rs", *flags], cwd=work, check=True)
        return subprocess.check_output([str(work/"probe")], input=commands, text=True).splitlines()


def score(data):
    flags = dependencies()
    lines, points = [], []
    for family, study in data.items():
        for run in study["runs"]:
            lines.append("reset")
            for box in study["boxes"]:
                lines.append("box "+" ".join(map(str, box)))
            contacts = run["contacts"]
            for i, (ns, x, native) in enumerate(contacts):
                phase = "down" if i == 0 else "up" if i == len(contacts)-1 else "move"
                lines.append(f"{phase} {ns} {x}")
                points.append((family, run["sweep"], "drag", native))
            for ns, native in run["release"]:
                lines.append(f"sample {ns} {contacts[-1][1]}")
                points.append((family, run["sweep"], "release", native))
    commands = "\n".join(lines)+"\n"
    before, after = (replay(rev, flags, commands) for rev in (BEFORE, AFTER))
    rows = []
    for (device, sweep, phase, x), a, b in zip(points, before, after, strict=True):
        if x is not None:
            rows.append((device, sweep.split("-")[0], phase, abs(float(a)-x), abs(float(b)-x)))
    print("device  phase   speed    count    mean old/new      p95 old/new")
    for family in data:
        for phase in ("drag", "release"):
            for speed in ("sweep", "medium", "flick", "repeat", "fast", "all"):
                selected = [(a, b) for d, s, p, a, b in rows
                            if d == family and p == phase and speed in ("all", s)]
                a, b = zip(*selected)
                i = math.ceil(0.95*len(a))-1
                print(f"{family:7} {phase:7} {speed:7} {len(a):5} "
                      f"{mean(a):8.3f} {mean(b):7.3f} {sorted(a)[i]:8.3f} {sorted(b)[i]:7.3f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-movies", type=Path, nargs=2, metavar=("CAPTURES", "CHECKED"))
    args = parser.parse_args()
    samples = json.loads((HERE/"samples.json").read_text())
    if args.verify_movies and extract(*args.verify_movies) != samples:
        raise ValueError("Movie measurements differ from archived samples")
    score(samples)
