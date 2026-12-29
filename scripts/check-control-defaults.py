#!/usr/bin/env python3
"""Check shared control defaults or mirror Rust scalar literals into Web modules."""

import argparse
import difflib
import math
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = {
    "material": ("adaptive_material.rs", "luminance.mjs"),
    "slider": ("slider_control/momentum.rs", "slider.mjs"),
    "refresh": ("refresh/motion.rs", "refresh.mjs"),
}
RUST = re.compile(r"const ([A-Z][A-Z0-9_]*): (u64|f32|f64) = (.+);")
WEB = re.compile(r"const ([A-Z][A-Z0-9_]*) = (.+);")
INTEGER = r"(?:0|[1-9][0-9]*)"
MAX_SAFE_INTEGER = 2**53 - 1


def scalar(kind, raw):
    """Keep decimal spelling across the language boundary without evaluating code."""
    number = INTEGER if kind == "u64" else rf"-?{INTEGER}\.[0-9]*"
    if kind == "Web":
        number = rf"-?{INTEGER}(?:\.[0-9]*)?"
    if not re.fullmatch(number, raw):
        raise ValueError(f"Invalid {kind} decimal literal {raw!r}")
    value = float(raw)
    if not math.isfinite(value) or abs(value) > MAX_SAFE_INTEGER:
        raise ValueError(f"Outside the safe JavaScript number range {raw!r}")
    if kind == "f32":
        value, = struct.unpack("f", struct.pack("f", value))
    if value == 0 and any(c in "123456789" for c in raw):
        raise ValueError(f"Literal underflows {kind} precision {raw!r}")
    # Preserve negative zero and avoid rewriting fine-grained f32 thresholds
    # into expanded binary approximations in the JavaScript source.
    return raw.rstrip("0").rstrip(".") if "." in raw else raw


def block(path, control, pattern):
    lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)
    markers = [f"// {edge} shared {control} defaults" for edge in ("BEGIN", "END")]
    indices = [i for i, line in enumerate(lines) if any(marker in line for marker in markers)]
    if [lines[i].rstrip("\r\n") for i in indices] != markers:
        raise ValueError(f"{path} needs exactly one ordered pair of {control} markers")
    begin, end = indices
    values = {}
    for index in range(begin + 1, end):
        line = lines[index].rstrip("\r\n")
        match = pattern.fullmatch(line)
        if not match or match[1] in values:
            raise ValueError(f"{path} line {index+1} has an invalid or repeated constant {line!r}")
        kind, raw = match.groups()[1:] if pattern is RUST else ("Web", match[2])
        try:
            values[match[1]] = scalar(kind, raw)
        except ValueError as error:
            raise ValueError(f"{path} line {index+1} — {error}") from error
    if pattern is RUST and not values:
        raise ValueError(f"{path} has no {control} defaults")
    return lines, begin + 1, end, values


def changes():
    for control, (source, module) in CONTROLS.items():
        rust = ROOT / "crates/glassloom/src" / source
        web = ROOT / "ports/web" / module
        _, _, _, values = block(rust, control, RUST)
        lines, start, end, _ = block(web, control, WEB)
        newline = "\r\n" if lines[start-1].endswith("\r\n") else "\n"
        expected = [f"const {name} = {raw};{newline}" for name, raw in values.items()]
        if lines[start:end] != expected:
            updated = lines[:start] + expected + lines[end:]
            diff = difflib.unified_diff(lines, updated, fromfile=str(web.relative_to(ROOT)),
                                        tofile=f"generated from {rust.relative_to(ROOT)}")
            yield web, "".join(updated), "".join(diff)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update only the marked Web blocks")
    args = parser.parse_args()
    try:
        # Validate every pair before writing, even if the first one is stale.
        pending = list(changes())
        for path, updated, diff in pending:
            if args.write:
                path.write_bytes(updated.encode("utf-8"))
                print("Updated", path.relative_to(ROOT))
            else:
                print(diff, end="")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if pending and not args.write:
        raise SystemExit("Run python3 scripts/check-control-defaults.py --write")
    print("Web defaults match Rust for " + ", ".join(CONTROLS))


if __name__ == "__main__":
    main()
