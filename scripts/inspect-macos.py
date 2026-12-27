#!/usr/bin/env python3
"""Replay registered Glassloom controls through a private build of GPUI on macOS."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "target/inspect-macos"
CARGO = ROOT / "target/inspect-rust"
NATIVE = "reference/inspection"
CATALOG = {
    "native/strength": dict(name="Glass strength", source="crates/glassloom/examples/slider.rs",
                            implementation="crates/glassloom/src/slider_control.rs",
                            scenarios=["step-right", "drag-return"]),
    "native/soundings": dict(name="Soundings", source=f"{NATIVE}/scenes.rs",
                             implementation="crates/glassloom/src/switch.rs",
                             scenarios=["drag-on", "drag-reverse", "deactivate"]),
}


def emit(**fields):
    print(json.dumps(dict(schema=1, **fields), separators=(",", ":"), allow_nan=False), flush=True)


def elapsed(start):
    return round(1000 * (time.monotonic() - start), 2)


def sources():
    # Include uncommitted edits and deletions. The generated .deps tree is
    # deliberately not an input. Prepare the locked renderer independently.
    files = {}
    for name in ["Cargo.toml", "Cargo.lock", "crates/glassloom/Cargo.toml",
                 "crates/glassloom/build.rs", "crates/glassloom/src", "crates/glassloom/examples/slider.rs",
                 "scripts/prepare", "scripts/renderer-patches.py", "patches", "ports/windows/renderer", NATIVE]:
        item = ROOT / name
        for path in item.rglob("*") if item.is_dir() else [item]:
            if path.is_file() and not path.name.startswith("."):
                files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    digest = hashlib.sha256()
    for path, data in sorted(files.items()):
        digest.update(path.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest(), files


def sync(directory, files):
    # Keep the Cargo paths and the mtimes of unchanged sources stable across edits.
    for path in directory.rglob("*"):
        if path.is_file() and path.relative_to(directory).as_posix() not in files:
            path.unlink()
    for name, data in files.items():
        dest = directory / name
        if not dest.is_file() or dest.read_bytes() != data:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)


def run(args, directory, log, timeout, **env):
    subprocess.run(args, cwd=directory, env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                   stdout=log, stderr=subprocess.STDOUT, check=True, timeout=timeout)


def prepare(files, log):
    # Run the repository patch stack and the two inspection patches in separate
    # trees. No inspection methods or AppKit policy changes reach a normal build.
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        stage = Path(tmp)
        sync(stage, files)
        run(["sh", "scripts/prepare"], stage, log, 120, GLASS_DEPS_DIR=str(CACHE / "base"),
            GLASS_PYTHON=sys.executable)
        gpui = stage / ".deps/gpui"
        shutil.copytree(CACHE / "base/gpui", gpui)
        run([sys.executable, "scripts/renderer-patches.py", "--pristine", gpui,
             f"{NATIVE}/window.patch", f"{NATIVE}/metal.patch"], stage, log, 30)
        workspace = {name: data for name, data in files.items()
                     if name.startswith(("Cargo.", "crates/"))}
        workspace["src/main.rs"] = b"fn main() {}\n"
        for path in gpui.rglob("*"):
            if path.is_file():
                workspace[path.relative_to(stage).as_posix()] = path.read_bytes()
        for name in ("main.rs", "scenes.rs"):
            workspace[f"crates/glassloom/examples/inspection/{name}"] = files[f"{NATIVE}/{name}"]
        sync(CACHE / "workspace", workspace)


def replay(args, directory, generation):
    start = time.monotonic()
    scene = CATALOG[args.scene]
    output = directory / str(generation)
    output.mkdir()
    result = dict(session=directory.name, generation=generation, phase="replay", backend="macos",
                  scene=args.scene, scenario=args.scenario, source=scene["source"],
                  implementation=scene["implementation"], artifacts=[])
    step = "source-read"
    try:
        result["input"], files = sources()
        with (output / "diagnostics.log").open("wb") as log, (CACHE / "lock").open("a") as lock:
            # Serialize staging and execution so a second agent cannot replace
            # sources, an executable or a diagnostic while it is being read.
            step = "build-lock"
            fcntl.flock(lock, fcntl.LOCK_EX)
            step = "prepare"
            before = time.monotonic()
            prepare(files, log)
            result["prepareMs"] = elapsed(before)
            step = "cargo-build"
            before = time.monotonic()
            run(["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example", "inspection",
                 "--target-dir", CARGO], CACHE / "workspace", log, 900)
            result["buildMs"] = elapsed(before)
            binary = CARGO / "debug/examples/inspection"
            with binary.open("rb") as exe:
                result["build"] = hashlib.file_digest(exe, "sha256").hexdigest()
            step = "metal-replay"
            before = time.monotonic()
            with tempfile.TemporaryDirectory(dir=output) as tmp:
                scratch = Path(tmp)
                run([binary, args.scene, args.scenario, args.capture], scratch, log, 20)
                result["replayMs"] = elapsed(before)
                step = "report"
                data = json.loads((scratch / "report.json").read_bytes())
                data["settings"].update(backend="macos", os="macOS " + platform.mac_ver()[0],
                                        capture=args.capture, watch=args.command == "watch")
                for stage in data.pop("images"):
                    if not re.fullmatch(r"[a-z][a-z0-9-]*", stage):
                        raise ValueError("invalid stage")
                    path = scratch / (stage + ".png")
                    image = path.read_bytes()
                    width, height = struct.unpack(">II", image[16:24])
                    dest = output / "replay" / path.name
                    dest.parent.mkdir(exist_ok=True)
                    path.rename(dest)
                    result["artifacts"].append(dict(stage=stage, path=str(dest.relative_to(ROOT)),
                                                    sha256=hashlib.sha256(image).hexdigest(),
                                                    width=width, height=height))
                result.update(data, status="failed" if data["failures"] else "passed")
    except subprocess.TimeoutExpired:
        result.update(status="timeout", reason=step)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, struct.error):
        result.update(status="failed", reason=step)
    if result.get("input") != sources()[0]:
        shutil.rmtree(output / "replay", ignore_errors=True)
        result = {k: v for k, v in result.items() if k not in ("observations", "checked", "failures")}
        result.update(status="stale", reason="sources-changed", artifacts=[])
    if result["status"] != "passed" and (output / "diagnostics.log").exists():
        result["diagnostics"] = str((output / "diagnostics.log").relative_to(ROOT))
    else:
        (output / "diagnostics.log").unlink(missing_ok=True)
    emit(**result, elapsedMs=elapsed(start))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("list", "run", "watch"))
    parser.add_argument("scene", nargs="?", choices=CATALOG)
    parser.add_argument("--backend", choices=["macos"])
    parser.add_argument("--scenario")
    parser.add_argument("--capture", choices=["always", "frames", "failure", "never"])
    parser.add_argument("--json", "--jsonl", action="store_true")
    args = parser.parse_args()
    if args.command == "list":
        if args.scene or args.scenario is not None or args.capture:
            parser.error("list takes no replay options")
        emit(backend="macos", scenes=CATALOG)
        return 0
    if not args.scene:
        parser.error("a scene is required")
    scenarios = CATALOG[args.scene]["scenarios"]
    if args.scenario is None:
        args.scenario = scenarios[0]
    if args.scenario not in scenarios:
        parser.error("unknown scenario")
    args.capture = args.capture or "always"
    if sys.platform != "darwin":
        emit(backend="macos", status="unsupported", reason="macos-required")
        return 2
    os.umask(0o077)
    CACHE.mkdir(parents=True, exist_ok=True)
    base = ROOT / "target/inspect"
    base.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="session-", dir=base))
    generation = 0
    while True:
        generation += 1
        if generation > 8:
            shutil.rmtree(directory / str(generation - 8))
        result = replay(args, directory, generation)
        if args.command == "run":
            return 0 if result["status"] == "passed" else 1
        while result.get("input") == sources()[0]:
            time.sleep(.3)
        time.sleep(.08)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
