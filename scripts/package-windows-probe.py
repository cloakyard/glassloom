#!/usr/bin/env python3
"""Bundle a compiled Glassloom D3D11 readback test for an offline Windows run."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]

# Match crates/glassloom/tests/d3d11.rs. Standard light is at the macos root.
FIXTURES = [
    Path("reference/fixtures/macos", appearance, f"{chart}.png")
    for appearance in ("", "dark", "contrast/increased/light", "contrast/increased/dark")
    for chart in ("steps-backdrop", "backdrop", "backdrop-shifted")
] + [Path("reference/groups", f"{scene}.png") for scene in ("camera", "brick", "stripes")]

RUNNER = r"""@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "GLASSLOOM_D3D_FIXTURES=%~dp0"
set "GLASSLOOM_WARP_OUTPUT=%~dp0warp"
set "GLASSLOOM_ADAPTER_OUTPUT=%~dp0adapter"
if not "%~2"=="" goto usage
if /i "%~1"=="adapter" goto adapter
if not "%~1"=="" goto usage
"%~dp0d3d11.exe" --test-threads=1 --nocapture
exit /b %errorlevel%
:adapter
"%~dp0d3d11.exe" --ignored adapter_ --test-threads=1 --nocapture
exit /b %errorlevel%
:usage
echo Usage: Run-Glassloom.cmd [adapter] 1>&2
exit /b 2
""".replace("\n", "\r\n").encode("ascii")


def package(executable, destination):
    binary = executable.read_bytes()
    # An older WARP-only test would pass the adapter filter with zero tests.
    markers = (b"GLASSLOOM_D3D_FIXTURES", b"GLASSLOOM_WARP_OUTPUT", b"GLASSLOOM_ADAPTER_OUTPUT")
    if not binary.startswith(b"MZ") or not all(marker in binary for marker in markers):
        raise ValueError(f"{executable} is missing the portable D3D11 test interface")
    files = {"d3d11.exe": binary, "Run-Glassloom.cmd": RUNNER}
    files.update((path.as_posix(), (ROOT / path).read_bytes()) for path in FIXTURES)
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name)  # Fixed timestamp, independent of checkout time.
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(buffer.getvalue())
    return sha256(buffer.getvalue()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="compiled d3d11 test executable")
    parser.add_argument("output", type=Path, help="new ZIP file")
    args = parser.parse_args()
    try:
        digest = package(args.executable, args.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"{digest}  {args.output}")
