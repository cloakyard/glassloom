"""Regenerate the D3D11 and WebGL 2 translations of shaders/glass.wgsl."""
import argparse
from pathlib import Path
import runpy
import subprocess

NAGA_VERSION = "31.0.1"


def check_naga():
    try:
        version = subprocess.check_output(["naga", "--version"], text=True).strip()
    except FileNotFoundError:
        version = None
    if version != NAGA_VERSION:
        raise SystemExit(f"Run cargo install naga-cli --locked --version {NAGA_VERSION}")


def main(targets=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report stale outputs without writing files")
    parser.add_argument("--naga-version", action="version", version=NAGA_VERSION)
    args = parser.parse_args()
    check_naga()

    # Single-target checks run in sparse CI checkouts. Locally, finish
    # both translations before writing either one in case a compiler fails.
    if targets is None:
        targets = []
        for name in ("webgl-shader.py", "windows-shader.py"):
            module = runpy.run_path(str(Path(__file__).with_name(name)))
            targets.append((module["OUTPUT"], module["generate"]))
    generated = [(path, generate()) for path, generate in targets]
    changes = [(path, text) for path, text in generated if not path.exists() or path.read_text() != text]
    if args.check and changes:
        names = ", ".join(path.name for path, _ in changes)
        raise SystemExit(f"Stale shaders ({names}). Run python3 scripts/shaders.py")
    for path, text in changes:
        path.write_text(text)
        print(f"Updated {path.name}")


if __name__ == "__main__":
    main()
