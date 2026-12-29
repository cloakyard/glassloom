#!/usr/bin/env python3
"""Mirror Rust's reveal clock and phases into the packaged Web implementation."""

import argparse
import difflib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUST = ROOT / "crates/glassloom/src/menu/motion.rs"
WEB = ROOT / "ports/web/menu-motion.mjs"
BEGIN = "// BEGIN shared menu timing\n"
END = "// END shared menu timing\n"
SCALARS = {"REVEAL_MS": "u64", "PERIOD_MS": "u64", "BOUNCE": "f64"}
PHASES = {"CARRY", "LEAD", "ACROSS", "NEAR", "ROUND", "DIFFUSION", "INK"}


def region(source):
    if source.count(BEGIN) != 1 or source.count(END) != 1 or source.index(BEGIN) >= source.index(END):
        raise ValueError("Expected exactly one shared menu timing block")
    return source.split(BEGIN)[1].split(END)[0]


def generate(rust):
    lines = ["// Generated from crates/glassloom/src/menu/motion.rs by scripts/check-menu-motion.py --write"]
    remaining = set(SCALARS) | PHASES
    for line in region(rust).splitlines():
        match = re.fullmatch(r"(?:pub\(super\) )?const (\w+): (.+) = (.+);", line)
        if not match or match[1] not in remaining:
            raise ValueError(f"Unexpected or repeated timing constant: {line}")
        name, kind, raw = match.groups()
        remaining.remove(name)
        if kind != SCALARS.get(name, "(f64, f64)"):
            raise ValueError(f"Unexpected timing type: {line}")
        if name in PHASES:
            if not re.fullmatch(r"\([0-9.]+, [0-9.]+\)", raw):
                raise ValueError(f"Expected delay and span: {line}")
            value = [float(x) for x in raw[1:-1].split(", ")]
            if not all(map(math.isfinite, value)) or value[1] <= 0:
                raise ValueError(f"Invalid phase: {line}")
        elif name == "BOUNCE":
            value = float(raw)
            if not 0 <= value < 1:
                raise ValueError(f"Invalid spring bounce: {line}")
        else:
            value = int(raw)
            if value <= 0:
                raise ValueError(f"Expected positive timing: {line}")
        lines.append(f"const {name} = {json.dumps(value)};")
    if remaining:
        raise ValueError(f"Missing timing constants: {sorted(remaining)}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh the Web constants")
    args = parser.parse_args()
    source = WEB.read_text(encoding="utf-8")
    before = region(source)
    after = generate(RUST.read_text(encoding="utf-8"))
    if before == after:
        print("Menu reveal timing matches Rust")
    elif args.write:
        WEB.write_text(source.replace(BEGIN + before + END, BEGIN + after + END), encoding="utf-8")
    else:
        print("".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                           fromfile="Web", tofile="Rust")))
        raise SystemExit("Run python3 scripts/check-menu-motion.py --write")


if __name__ == "__main__":
    main()
