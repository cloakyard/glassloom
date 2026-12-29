"""Compare repeated motion and direction changes in two GlassSwitch revisions."""

import argparse
import json
import runpy
from pathlib import Path

replay = runpy.run_path(str(Path(__file__).resolve().parents[1] / "drag_replay.py"))
replace = replay["replace"]
BASE = "d35792268"
REVISED = "ca2049ed6"
CASES = ("drag-on", "drag-reverse", "touch-on", "touch-reverse")
REPEATS = 120


def instrument(files, scenes):
    # During a captured move each call to State::track is one switch entity
    # update. The spring itself is sampled outside the measured dispatches.
    path = "crates/glassloom/src/switch.rs"
    track = "fn track(&mut self, gesture: Gesture, cx: &mut Context<Self>) {"
    source = replace(files[path].decode(), track, track + ' eprintln!("drag.update");')
    files[path] = source.replace(
        "cx.notify();", 'eprintln!("drag.notify"); cx.notify();'
    ).encode()

    for touch in [False, True]:

        def event(x, y, touch=touch):
            if touch:
                return f'sample(1, Move, {x}, {y}, &["drag-moved"])'
            return f"Drag({x}, {y})"

        def burst(x, *, cross=False, event=event):
            # Alternate y at fixed x, then vary both axes within this side.
            inputs = [event(x, 100)] if cross else []
            inputs.extend(event(x, 101 + i % 2) for i in range(REPEATS))
            inputs.extend(event(x + i % 4, 101 + i % 2) for i in range(REPEATS - 1))
            # Preserve the original lift point so GPUI need not send an
            # extra coalesced move just before the release.
            inputs.append(event(x, 100))
            return f"Burst(&const {{ [{','.join(inputs)}] }})"

        preview = f'switch("preview", WaitMs({180 if touch else 160}), false)'
        scenes = replace(
            scenes, preview, f'{preview}, switch("coast", {burst(196)}, false)'
        )
        crossing = event(164, 100)
        # The first event still has to move the thumb back immediately.
        reverse = burst(164, cross=True)
        start = 'switch("reverse", '
        scenes = replace(scenes, start + crossing, start + reverse)
    return scenes


def kinds(case):
    repeat = ["fixed"] * REPEATS + ["varying"] * REPEATS
    return repeat + (["cross"] + repeat if case.endswith("reverse") else [])


def measure():
    return replay["measure"](
        "native/soundings", CASES, (BASE, REVISED), ("switch",), instrument, kinds
    )


def validate(record):
    revisions = record["revisions"]
    for case in CASES:
        previous = revisions[BASE][case]
        current = revisions[REVISED][case]
        commit = case.endswith("-on")
        assert current["settings"]["renderer"] == "metal"
        assert len(bytes.fromhex(current["rgba"])) == 32
        assert current["checks"] > 0
        for field in ["checkpoints", "rgba", "checks", "settings"]:
            assert current[field] == previous[field], field
        stages = ["initial", "press", "hold", "drag", "preview", "coast"]
        if not commit:
            stages.extend(["reverse", "return"])
        expected = [[stage, False, 0] for stage in stages]
        expected.extend(
            [[stage, commit, int(commit)] for stage in ["release", "final"]]
        )
        assert current["checkpoints"] == expected
        for kind in set(kinds(case)):
            count = kinds(case).count(kind)
            cross = int(kind == "cross")
            assert previous["work"][kind] == {
                "events": count,
                "update": count,
                "notify": cross,
            }
            assert current["work"][kind] == {
                "events": count,
                "update": cross,
                "notify": cross,
            }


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
