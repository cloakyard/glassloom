"""Replay the SwiftUI stack fixture's two arrangements and five overlap hit tests."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path

from appearance import dark_apps
from desktop import desktop


def replay(executable, output):
    with desktop(executable, output, arguments=["--study"]) as (capture, key, click, _, _):
        hwnd = capture("wide", "Glass stacks", 1)
        for state in ("compact", "restored"):
            key(hwnd, ord("C"))
            assert capture(state, "Glass stacks", 1) == hwnd
        rows = []
        for x in (260, 244, 228, 214, 260):
            click(hwnd, x, 270)
            hits = [line.removeprefix("stack hit ") for line in (output/"app.log").read_text().splitlines()
                    if line.startswith("stack hit ")]
            rows.append(dict(point=[x, 270], hits=hits))
        (output/"clicks.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dark", action="store_true", help="temporarily select dark apps and restore on exit")
    args = parser.parse_args()
    with dark_apps() if args.dark else nullcontext():
        replay(args.executable, args.output)
