#!/usr/bin/env python3
"""Reproduce the two recorded revisions without instrumenting the checkout."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
VERSIONS = {"current": "a06ff668", "earlier": "9188f74a"}


def inputs():
    # Soundings is centred horizontally in a 360 x 200 pt window.
    def contact(phase, delay, finger=1):
        return [phase, 180, 82, finger, delay]

    for gap in (1, 16, 33):
        yield contact("down", 149)
        yield contact("cancel", gap)
        yield contact("down", 61)
        yield contact("up", 550)
    for delay in (1, 1, 550):
        yield contact("down", 60)
        yield contact("up", delay)
    yield contact("down", 180)
    yield contact("down", 40, 2)
    yield contact("up", 70)
    yield contact("up", 550, 2)
    yield contact("down", 300)
    yield contact("cancel", 510)
    yield contact("down", 320)
    yield contact("up", 610)


def check(text, version):
    rows = text.splitlines()
    assert "replay complete" in rows
    assert [x for x in rows if x.startswith("sample ")] == [f"sample {i}" for i, _ in enumerate(inputs())]
    assert [x for x in rows if x.startswith("activated ")] == [f"activated {i}" for i in range(1, 8)]
    assert sum(x.startswith("turn tapped=true") for x in rows) == 7
    assert sum(x.startswith("turn tapped=false") for x in rows) == (5 if version == "current" else 2)
    grips = [x.split()[1] for x in rows if x.startswith("regrip ")]
    assert grips == (["released=true" if version == "current" else "released=false"] * 3
                     + ["released=true"] * 2), grips


def prepare(folder, revision):
    folder.mkdir()
    archive = subprocess.check_output(["git", "archive", revision, "Cargo.toml", "Cargo.lock", "src",
                                       "build.rs", "crates/glassloom", "reference/interaction/DirectTouch.m"],
                                      cwd=ROOT)
    subprocess.run(["tar", "-x", "-C", folder], input=archive, check=True)
    subprocess.run(["git", "apply", "--no-index", "--unidiff-zero", HERE/"trace.patch"],
                   cwd=folder, check=True)
    (folder/".deps").symlink_to(ROOT/".deps", target_is_directory=True)


def measure(folder, target, version, output):
    obj = folder/"touch.o"
    subprocess.run(["xcrun", "clang", "-fobjc-arc", "-fmodules", "-c", "reference/interaction/DirectTouch.m",
                    "-o", obj], cwd=folder, check=True)
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), CARGO_INCREMENTAL="0")
    subprocess.run(["cargo", "rustc", "--locked", "-p", "glassloom", "--example", "button",
                    "--", "-C", f"link-arg={obj}"], cwd=folder, env=env, check=True)
    env["GLASSLOOM_APPKIT_REPLAY"] = json.dumps(list(inputs()))
    for mode in ("Light", "Dark"):
        result = subprocess.run([target/"debug/examples/button", "--scroll-controls", "-AppleInterfaceStyle", mode],
                                cwd=folder, env=env, capture_output=True, text=True, timeout=30)
        log = result.stdout+"\n"+result.stderr
        (output/f"{version}-{mode}.txt").write_text(log)
        result.check_returncode()
        check(log, version)
        print(version, mode, "passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Run the Mac apps and save logs to a new directory")
    args = parser.parse_args()
    if args.output is None:
        for version in VERSIONS:
            for mode in ("Light", "Dark"):
                check((HERE/f"{version}-{mode}.txt").read_text(), version)
        print("Four archived runs passed")
    else:
        args.output.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as temp:
            for version, revision in VERSIONS.items():
                folder = Path(temp)/version
                prepare(folder, revision)
                measure(folder, Path(temp)/"cargo", version, args.output)
