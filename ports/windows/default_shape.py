"""Record the Windows shape study with forward, reversed and delayed backdrop inputs."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
from time import perf_counter

# Name, keys, expected shift, pause between keys in the same burst (seconds).
# Positions are clamped at the edges; C still cycles the original motion study.
TURNS = (
    ("start", "", 0, 0),
    *((f"forward-{i}", "R", i, 0) for i in range(1, 5)),
    ("right-edge", "R", 4, 0),
    *((f"back-{i}", "L", i, 0) for i in reversed(range(4))),
    ("left-edge", "L", 0, 0),
    ("rapid", "RRLR", 2, 0),
    ("delayed", "LLR", 1, .08),
    ("return", "L", 0, 0),
)


def reverse(executable, folder, theme):
    from desktop import control_reader, desktop
    from drawing import witnesses

    def inspect(hwnd, origin):
        return reader(hwnd, origin, True, None)

    inputs = []
    with control_reader() as reader, desktop(
        executable, folder, arguments=["--motion"], inspect_controls=inspect
    ) as (capture, key, _, _, _):
        hwnd = None
        for name, keys, _, pause in TURNS:
            times = []
            for i, direction in enumerate(keys):
                times.append(perf_counter())
                key(hwnd, {"L": 0x25, "R": 0x27}[direction], settle=pause if i + 1 < len(keys) else .12)
            inputs.append(dict(state=name, keys=keys, times=times))
            pixels = witnesses("shapes", "shift-0", theme == "dark")
            current = capture(name, "Glass shapes", 1, witness_pixels=pixels)
            if hwnd is None:
                hwnd = current
                key(hwnd, 0x09)
                tab = capture("tab", "Glass shapes", 1, witness_pixels=pixels)
                assert tab == hwnd
            assert hwnd == current
    (folder / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run the capture with Python assertions enabled.")
    from appearance import dark_apps
    from drawing import replay

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            folder = args.output / f"shapes-{theme}"
            replay("shapes", args.executable, folder, theme)
            replay("shapes", args.executable, folder / "clipped", theme, clipped=True)
            reverse(args.executable, folder / "turns", theme)
