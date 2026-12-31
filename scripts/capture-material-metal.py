#!/usr/bin/env python3
"""Capture protected text in the inspector's private Metal workspace."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = "ec873ef9f138724f1926af1dad0719abaa12a737"


def build_probes(out, compare):
    inspect = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache, build = inspect["CACHE"], inspect["CARGO"]
    cache.mkdir(exist_ok=True, parents=True)
    workspace = cache / "workspace"
    source = workspace / "crates/glassloom/examples/material_motion.rs"
    with (cache / "lock").open("a") as lock, (out / "build.log").open("wb") as log:
        fcntl.flock(lock, fcntl.LOCK_EX)
        inspect["prepare"](inspect["sources"]()[1], log)
        # Only the client's contrast reader differs. Both builds use the
        # same renderer and its production window notification observer.
        originals = {}
        shared = source.parent / "material/motion.rs"
        shared.parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "crates/glassloom/examples/material/motion.rs", shared)
        source.write_bytes((ROOT / "reference/material-motion-metal.rs").read_bytes())
        try:
            obj = out / "preferences.o"
            subprocess.run(["xcrun", "clang", "-O2", "-c", ROOT / "reference/material-motion-metal.m",
                            "-o", obj], check=True)
            for variant in (["current", "baseline"] if compare else ["current"]):
                if variant == "baseline":
                    for filename in ("button.rs", "button_access.m"):
                        relative = f"crates/glassloom/src/{filename}"
                        path = workspace / relative
                        originals[path] = path.read_bytes()
                        old = subprocess.check_output(["git", "show", f"{BASE}:{relative}"], cwd=ROOT)
                        # Restore just the old reader, not unrelated changes to the button.
                        if filename == "button.rs":
                            marker = b"pub(crate) fn standard_contrast("
                            start = originals[path].index(marker)
                            end = originals[path].index(b"\n}", start) + 2
                            previous = old[old.index(marker):]
                            path.write_bytes(originals[path][:start] + previous[:previous.index(b"\n}") + 2]
                                             + originals[path][end:])
                        else:
                            previous = old[old.index(b"bool gpg_button_increased_contrast(void)"):]
                            path.write_bytes(originals[path] + b"\n" + previous[:previous.index(b"\n}") + 2] + b"\n")
                subprocess.run(["cargo", "rustc", "--locked", "-p", "glassloom", "--example", "material_motion",
                                "--target-dir", build, "--config", "profile.dev.package.png.opt-level=2",
                                "--config", "profile.dev.package.fdeflate.opt-level=2",
                                "--config", "profile.dev.package.glassloom.opt-level=2",
                                "--config", "profile.dev.package.gpui.opt-level=2",
                                "--", "-C", f"link-arg={obj}"], cwd=workspace,
                               stdout=log, stderr=log, check=True)
                shutil.copy2(build / "debug/examples/material_motion", out / variant)
        finally:
            source.unlink(missing_ok=True)
            shared.unlink(missing_ok=True)
            for path, content in originals.items():
                path.write_bytes(content)


def capture(out, variant, folder):
    subprocess.run([out / variant], cwd=ROOT,
                   env=dict(os.environ, GLASS_OUT=str(folder), GLASS_IMAGES=str(ROOT / "reference/groups")),
                   timeout=90, check=True)
    with (folder / "frames.rgba").open("rb") as raw:
        digest = hashlib.file_digest(raw, "sha256").hexdigest()
    frames = json.loads((folder / "draws.json").read_text())
    reads = {draw.pop("reads") for draw in frames}
    if reads != {15 if variant == "baseline" else 0}:
        raise ValueError(f"Unexpected per-frame contrast calls for {variant}: {reads}")
    return digest, frames, dict(ns=json.loads((folder / "foreground.json").read_text()), reads=reads.pop())


def compare_runs(out):
    results = []
    expected = None
    for i in range(4):
        for variant in (["baseline", "current"] if i % 2 == 0 else ["current", "baseline"]):
            with tempfile.TemporaryDirectory(dir=out) as scratch:
                folder = out if variant == "current" and i == 3 else Path(scratch)
                digest, frames, timing = capture(out, variant, folder)
                if expected is None:
                    expected = digest, frames
                if (digest, frames) != expected:
                    raise ValueError(f"{variant} replay {i} changed a frame or preference")
                results.append(dict(variant=variant, **timing))
    (out / "comparison.json").write_text(json.dumps(dict(base=BASE, sha256=digest, trials=results), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare", action="store_true", help="also build the original reader from git")
    mode.add_argument("--reversal", type=Path, help="replay the stamped artwork from test-material-motion.mjs")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(exist_ok=False, parents=True)
    build_probes(output, args.compare)
    if args.reversal:
        subprocess.run([output / "current"], cwd=ROOT, timeout=90, check=True,
                       env=dict(os.environ, GLASS_OUT=str(output), GLASS_IMAGES=str(ROOT / "reference/groups"),
                                GLASS_REVERSAL=str(args.reversal.resolve(strict=True))))
    elif args.compare:
        compare_runs(output)
    else:
        capture(output, "current", output)
