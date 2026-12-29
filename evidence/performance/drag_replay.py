"""Staged GPUI drag comparisons shared by switch and slider performance evidence."""

import hashlib
import json
import platform
import runpy
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def replace(text, original, replacement):
    if text.count(original) != 1:
        raise ValueError(original)
    return text.replace(original, replacement)


def staged(files, revision, names, instrument):
    files = files.copy()
    for name in names:
        path = f"crates/glassloom/src/{name}.rs"
        files[path] = subprocess.check_output(
            ["git", "show", f"{revision}:{path}"], cwd=ROOT
        )
    path = "reference/inspection/scenes.rs"
    scenes = instrument(files, files[path].decode())
    mark = "let events = input.apply(window, cx, contacts, timestamp);"
    files[path] = replace(
        scenes,
        mark,
        f'eprintln!("drag.begin"); {mark} '
        'eprintln!("drag.end {}", events.join(","));',
    ).encode()
    return files


def run(binary, scene, scenario, kinds):
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        raw = subprocess.check_output(
            [binary, scene, scenario, "always"],
            cwd=tmp,
            stderr=subprocess.STDOUT,
            timeout=25,
            text=True,
        )
        report = json.loads((Path(tmp) / "report.json").read_bytes())
        assert not report["failures"], report["failures"]
        with Image.open(Path(tmp) / "final.png") as img:
            final = hashlib.sha256(img.convert("RGBA").tobytes()).hexdigest()

    # The inspector dispatches each burst synchronously before the next paint.
    counts = defaultdict(lambda: {"events": 0, "update": 0, "notify": 0})
    events = 0
    group = None
    for line in raw.splitlines():
        if line == "drag.begin":
            assert group is None
            group = counts[kinds[events]]
        elif line.startswith("drag.end "):
            assert group is not None
            assert line.strip() == (
                "drag.end drag-moved" if scenario.startswith("touch-") else "drag.end"
            )
            events += 1
            group["events"] += 1
            group = None
        elif group is not None and line in ("drag.update", "drag.notify"):
            group[line.split(".")[1]] += 1
    assert events == len(kinds) and group is None
    steps = [
        [c["stage"], c["value"], c["changes"]]
        for c in report["observations"]["checkpoints"]
    ]
    return {
        "settings": report["settings"],
        "work": dict(counts),
        "checkpoints": steps,
        "rgba": final,
        "checks": report["checked"],
    }


def measure(scene, cases, versions, names, instrument, kinds):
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
                for revision in versions:
                    inspector["prepare"](
                        staged(clean, revision, names, instrument), log
                    )
                    binary = inspector["build"](log)
                    revisions[revision] = {
                        case: run(binary, scene, case, kinds(case)) for case in cases
                    }
            except subprocess.CalledProcessError:
                log.seek(0)
                print(log.read().decode()[-4000:])
                raise
            finally:
                inspector["prepare"](clean, log)
    return {"macOS": platform.mac_ver()[0], "revisions": revisions}
