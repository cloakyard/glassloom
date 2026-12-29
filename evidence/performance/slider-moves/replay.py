"""Compare drag work in two revisions of GlassSlider using the macOS inspector."""

import argparse
import json
import runpy
from pathlib import Path

replay = runpy.run_path(str(Path(__file__).resolve().parents[1] / "drag_replay.py"))
replace = replay["replace"]
BASE = "250e72321"
REVISED = "4595574e6"
REPEATS = 120


def instrument(files, scenes):
    # Count only the slider entity updates and notifications issued while
    # the injected motion is being handled, excluding the surrounding paint.
    path = "crates/glassloom/src/slider_control.rs"
    control = (
        files[path]
        .decode()
        .replace(
            ".update(cx, |s, cx| {", '.update(cx, |s, cx| { eprintln!("drag.update");'
        )
        .replace("cx.notify();", 'eprintln!("drag.notify"); cx.notify();')
    )
    files[path] = control.encode()

    for touch, stage, x in [
        (False, "beyond", 340),
        (False, "return", 180),
        (True, "cross", 340),
        (True, "reverse", 180),
    ]:

        def event(x, y, touch=touch):
            return (
                f'sample(1, Move, {x}, {y}, &["drag-moved"])'
                if touch
                else f"Drag({x}, {y})"
            )

        # Change the stop, repeat x while varying y, stretch over 2 pt and return.
        inputs = [event(x, 90)]
        inputs.extend(event(x, 91 + i % 2) for i in range(REPEATS))
        inputs.extend([event(x + 2, 90), event(x, 90)])
        start = f'slider("{stage}", '
        scenes = replace(
            scenes,
            start + inputs[0],
            start + f"Burst(&const {{ [{','.join(inputs)}] }})",
        )
    return scenes


def measure():
    return replay["measure"](
        "native/strength",
        ("drag-return", "touch-reverse"),
        (BASE, REVISED),
        ("slider", "slider_control", "value_range"),
        instrument,
        lambda _: (["stop"] + ["repeat"] * REPEATS + ["stretch"] * 2) * 2,
    )


def validate(record):
    revisions = record["revisions"]
    for case in ("drag-return", "touch-reverse"):
        previous = revisions[BASE][case]
        current = revisions[REVISED][case]
        assert current["settings"]["renderer"] == "metal"
        assert len(bytes.fromhex(current["rgba"])) == 32
        assert len(current["checkpoints"]) == (8 if case == "drag-return" else 10)
        assert current["checks"] > 0
        assert current["checkpoints"][-1] == [
            "final",
            50.0,
            2 if case == "drag-return" else 3,
        ]
        for field in ["checkpoints", "rgba", "checks", "settings"]:
            assert current[field] == previous[field], field
        for kind, count in {"stop": 2, "stretch": 4, "repeat": 2 * REPEATS}.items():
            group = current["work"][kind]
            assert group["events"] == previous["work"][kind]["events"] == count
            assert previous["work"][kind]["update"] == 2 * count
            assert (
                previous["work"][kind]["notify"] == (2 if kind == "stop" else 1) * count
            )
            assert group["update"] == (
                0 if kind == "repeat" and case == "drag-return" else count
            )
            assert group["notify"] == (0 if kind == "repeat" else count)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="regrade the saved report offline"
    )
    if parser.parse_args().check:
        results = json.loads(Path(__file__).with_name("results.json").read_bytes())
    else:
        results = measure()
    validate(results)
    print(json.dumps(results, indent=2))
