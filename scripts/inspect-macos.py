#!/usr/bin/env python3
"""Replay registered Glassloom controls through a private build of GPUI on macOS."""
import argparse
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
    "native/scroll": dict(name="Scroll behind glass", source=f"{NATIVE}/scroll.rs",
                          implementation="patches/touch_scroll.rs",
                          scenarios=["wheel-return", "touch-scroll", "touch-cancel"]),
    "native/range": dict(name="Range", source=f"{NATIVE}/scenes.rs",
                         implementation="crates/glassloom/src/picker.rs",
                         scenarios=["drag-far", "escape-burst", "lost-button", "key-commit",
                                    "touch-far", "touch-reverse", "touch-cancel", "cancel-retry"]),
    "native/command": dict(name="Soundings button", source=f"{NATIVE}/scenes.rs",
                           implementation="crates/glassloom/src/button.rs",
                           scenarios=["press-return", "press-exit", "key-press",
                                      "touch-tap", "touch-scroll", "touch-interrupt"]),
    "native/tabs": dict(name="Desktop tabs", source=f"{NATIVE}/scenes.rs",
                        implementation="crates/glassloom/src/navigation.rs",
                        scenarios=["click-mid", "edge-click", "lost-button", "drag-far"]),
    "native/views": dict(name="Destinations", source=f"{NATIVE}/scenes.rs",
                         implementation="crates/glassloom/src/navigation/dock.rs",
                         scenarios=["drag-far", "click-mid", "lost-button", "key-burst", "edge-click", "gap-click",
                                    "touch-far", "touch-reverse", "touch-cancel", "cancel-retry"]),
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


def paths():
    # Include uncommitted edits and deletions. The generated .deps tree is
    # deliberately not an input. Prepare the locked renderer independently.
    for name in ["Cargo.toml", "Cargo.lock", "crates/glassloom/Cargo.toml",
                 "crates/glassloom/build.rs", "crates/glassloom/src", "crates/glassloom/examples/slider.rs",
                 "scripts/prepare", "scripts/renderer-patches.py", "patches", "ports/windows/renderer", NATIVE]:
        item = ROOT / name
        for path in item.rglob("*") if item.is_dir() else [item]:
            if path.is_file() and not path.name.startswith("."):
                yield path


def sources():
    files = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in paths()}
    return fingerprint(files), files


def revision():
    # Watch metadata while idle. Replay and publication still hash every byte.
    try:
        return sorted((p, p.stat().st_ctime_ns) for p in paths())
    except OSError:
        return None


def wait_for_save(before, stale):
    # Agents often save as soon as they receive a result. Back off quickly
    # when idle and coalesce adjacent writes without starving a busy editor.
    current = revision()
    delay = .02
    while not stale and before == current:
        time.sleep(delay)
        delay = min(delay * 2, .15)
        current = revision()
    for _ in range(4):
        time.sleep(.02)
        latest = revision()
        if latest is not None and latest == current:
            return
        current = latest


def write_changed(dest, data):
    if not dest.is_file() or dest.read_bytes() != data:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def sync(directory, files):
    # Keep the Cargo paths and the mtimes of unchanged sources stable across edits.
    for path in directory.rglob("*"):
        if path.is_file() and path.relative_to(directory).as_posix() not in files:
            path.unlink()
    for name, data in files.items():
        write_changed(directory / name, data)


def run(args, directory, log, timeout, **env):
    subprocess.run(args, cwd=directory, env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                   stdout=log, stderr=subprocess.STDOUT, check=True, timeout=timeout)


def fingerprint(files):
    digest = hashlib.sha256()
    for path, data in sorted(files.items()):
        digest.update(path.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


def tree(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def prepare(files, log):
    # Keep Rust sources in a stable tree for incremental builds. A changed
    # patch stack always starts from the pinned archive, even after a deletion.
    workspace = CACHE / "workspace"
    inputs = {k: v for k, v in files.items() if k.startswith(("scripts/", "patches/", "ports/"))
              or k.endswith(".patch")}
    key = fingerprint(inputs)
    renderer = workspace / ".deps/gpui"
    stamp = CACHE / "renderer"
    cached = stamp.read_text().split() if stamp.exists() else []
    if not cached or cached[0] != key or cached[1:] != [fingerprint(tree(renderer))]:
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            stage = Path(tmp)
            sync(stage, inputs)
            run(["sh", "scripts/prepare"], stage, log, 120, GLASS_DEPS_DIR=str(stage / ".deps"),
                GLASS_PYTHON=sys.executable)
            gpui = stage / ".deps/gpui"
            run([sys.executable, "scripts/renderer-patches.py", "--pristine", gpui,
                 f"{NATIVE}/window.patch", f"{NATIVE}/metal.patch", f"{NATIVE}/contact.patch"], stage, log, 30)
            patched = tree(gpui)
            sync(renderer, patched)
            stamp.write_text(f"{key} {fingerprint(patched)}\n")
    sync(workspace / "crates", {
        **{k.removeprefix("crates/"): v for k, v in files.items() if k.startswith("crates/")},
        **{f"glassloom/examples/inspection/{name}": files[f"{NATIVE}/{name}"]
           for name in ("main.rs", "scenes.rs", "scroll.rs")},
    })
    for name in ("Cargo.toml", "Cargo.lock"):
        write_changed(workspace / name, files[name])
    write_changed(workspace / "src/main.rs", b"fn main() {}\n")


def build(log):
    # Ask Cargo which binary it built. Never guess a path that might point
    # to a different target, a previous generation or a stale example.
    output = subprocess.run(["cargo", "build", "--locked", "--quiet", "-p", "glassloom",
                             "--example", "inspection", "--target-dir", CARGO,
                             "--message-format=json-render-diagnostics",
                             "--config", "profile.dev.package.png.opt-level=2",
                             "--config", "profile.dev.package.fdeflate.opt-level=2"],
                            cwd=CACHE / "workspace", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=log, check=True, timeout=900)
    binary, = [Path(m["executable"]) for m in map(json.loads, output.stdout.splitlines())
               if m.get("executable") and m["target"]["name"] == "inspection"]
    return binary


def matching_digest(binary, candidate):
    # Compare every byte while hashing the Cargo product. Equal paths, sizes
    # or mtimes alone cannot establish which build an agent is inspecting.
    digest = hashlib.sha256()
    with binary.open("rb") as exe, candidate.open("rb") as copy:
        for chunk in iter(lambda: exe.read(1024 * 1024), b""):
            if chunk != copy.read(len(chunk)):
                return None
            digest.update(chunk)
        return None if copy.read(1) else digest.hexdigest()


def stable_binary(binary):
    # Cargo can replace the executable even for an unchanged build. macOS
    # spends extra time launching a new file. Keep one verified copy under
    # the build lock so unchanged replays can launch the same file.
    cached = CARGO / "inspection-replay"
    if not cached.is_symlink() and cached.is_file() and cached.stat().st_mode & 0o7777 == 0o700:
        digest = matching_digest(binary, cached)
        if digest is not None:
            return cached, digest
    with tempfile.TemporaryDirectory(dir=CARGO) as tmp:
        staged = Path(tmp) / cached.name
        shutil.copyfile(binary, staged)
        staged.chmod(0o700)
        digest = matching_digest(binary, staged)
        if digest is None:
            raise ValueError("inspection executable changed while staging")
        staged.replace(cached)
    return cached, digest


def current_input():
    try:
        return sources()[0]
    except OSError:
        return None


def replay(args, directory, generation):
    import fcntl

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
            wait = time.monotonic()
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() - wait > 120:
                        raise subprocess.TimeoutExpired(step, 120)
                    time.sleep(.05)
            result["lockMs"] = elapsed(wait)
            step = "prepare"
            before = time.monotonic()
            prepare(files, log)
            result["prepareMs"] = elapsed(before)
            step = "cargo-build"
            before = time.monotonic()
            binary = build(log)
            result["buildMs"] = elapsed(before)
            if result["input"] != current_input():
                result.update(status="stale", reason="sources-changed")
            else:
                step = "stage-executable"
                binary, result["build"] = stable_binary(binary)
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
    if "input" in result and result["input"] != current_input():
        shutil.rmtree(output / "replay", ignore_errors=True)
        result = {k: v for k, v in result.items() if k not in ("observations", "checked", "failures")}
        result.update(status="stale", reason="sources-changed", artifacts=[])
    if result["status"] in ("failed", "timeout") and (output / "diagnostics.log").exists():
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
    base.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="session-", dir=base))
    generation = 0
    while True:
        generation += 1
        if generation > 8:
            shutil.rmtree(directory / str(generation - 8))
        before = revision()
        result = replay(args, directory, generation)
        if args.command == "run":
            return 0 if result["status"] == "passed" else 1
        wait_for_save(before, result["status"] == "stale")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
