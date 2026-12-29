"""Compare drag work in two revisions of GlassSlider using the macOS inspector."""

import argparse
import hashlib
import json
import platform
import runpy
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = "250e72321"
REVISED = "4595574e6"
REPEATS = 120


def replace(text, original, replacement):
    if text.count(original) != 1:
        raise ValueError(original)
    return text.replace(original, replacement)


def instrument(files, revision):
    files = files.copy()
    prefix = "crates/glassloom/src/"
    for name in ("slider.rs", "slider_control.rs", "value_range.rs"):
        path = prefix + name
        files[path] = subprocess.check_output(
            ["git", "show", f"{revision}:{path}"], cwd=ROOT
        )

    # Count only the slider entity updates and notifications issued while
    # the injected motion is being handled, excluding the surrounding paint.
    path = prefix + "slider_control.rs"
    control = (
        files[path]
        .decode()
        .replace(
            ".update(cx, |s, cx| {", '.update(cx, |s, cx| { eprintln!("slider.update");'
        )
        .replace("cx.notify();", 'eprintln!("slider.notify"); cx.notify();')
    )
    files[path] = control.encode()

    path = "reference/inspection/scenes.rs"
    scenes = files[path].decode()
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
    mark = "let events = input.apply(window, cx, contacts, timestamp);"
    scenes = replace(
        scenes,
        mark,
        f'eprintln!("slider.begin"); {mark} '
        'eprintln!("slider.end {}", events.join(","));',
    )
    files[path] = scenes.encode()
    return files


def run(binary, scenario):
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        raw = subprocess.check_output(
            [binary, "native/strength", scenario, "always"],
            cwd=tmp,
            stderr=subprocess.STDOUT,
            timeout=25,
            text=True,
        )
        report = json.loads((Path(tmp) / "report.json").read_bytes())
        assert not report["failures"], report["failures"]
        with Image.open(Path(tmp) / "final.png") as img:
            final = hashlib.sha256(img.convert("RGBA").tobytes()).hexdigest()

    counts = {kind: Counter() for kind in ["stop", "repeat", "stretch"]}
    events = 0
    in_move = False
    for line in raw.splitlines():
        if line == "slider.begin":
            assert not in_move
            index = events % (REPEATS + 3)
            kind = "stop" if index == 0 else "repeat" if index <= REPEATS else "stretch"
            in_move = True
        elif line.startswith("slider.end "):
            assert in_move
            assert line.strip() == (
                "slider.end drag-moved" if scenario == "touch-reverse" else "slider.end"
            )
            in_move = False
            events += 1
            counts[kind]["events"] += 1
        elif in_move and line in ("slider.update", "slider.notify"):
            counts[kind][line.split(".")[1]] += 1
    assert events == 2 * (REPEATS + 3) and not in_move
    profile = {
        k: {n: c[n] for n in ["events", "update", "notify"]} for k, c in counts.items()
    }
    steps = [
        [c["stage"], c["value"], c["changes"]]
        for c in report["observations"]["checkpoints"]
    ]
    return {
        "settings": report["settings"],
        "work": profile,
        "checkpoints": steps,
        "rgba": final,
        "checks": report["checked"],
    }


def measure():
    import fcntl

    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(parents=True, exist_ok=True)
    revisions = {}
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _, clean = inspector["sources"]()
        with tempfile.TemporaryFile() as log:
            try:
                for revision in [BASE, REVISED]:
                    inspector["prepare"](instrument(clean, revision), log)
                    binary = inspector["build"](log)
                    revisions[revision] = {
                        case: run(binary, case)
                        for case in ("drag-return", "touch-reverse")
                    }
            except subprocess.CalledProcessError:
                log.seek(0)
                print(log.read().decode()[-4000:])
                raise
            finally:
                inspector["prepare"](clean, log)
    return {"macOS": platform.mac_ver()[0], "revisions": revisions}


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
