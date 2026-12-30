"""Check the archived Lightbox reports or the output of a fresh provider replay."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOSTS = {"mac": "macos", "windows": "windows", "linux": "linux"}


def check(path, host, arch):
    rows = path.read_text(encoding="utf-8-sig").splitlines()
    # UTM's Windows graphics driver logs its initialization before GPUI starts.
    if host == "windows":
        while rows and rows[0].startswith("neptune: "):
            rows.pop(0)
    expected = [
        "Scanner imported Field record once",
        "Tablet imported Contour study once",
        "Camera imported Delta survey once",
        "Access denied, prior photo retained",
        "Import cancelled, prior photo retained",
        "Import failed, prior photo retained",
        *(f"{stage} {action}, stale command rejected and retry committed"
          for stage in ("prompt", "transfer")
          for action in ("cancel", "reconnect", "replace", "clear")),
        "Late scan discarded after switching to Camera",
        "Closing the owner released the pending provider",
        f"Passed Lightbox imports on {HOSTS[host]} {arch}",
    ]
    if rows != expected:
        raise ValueError(f"{path} has an incomplete or unexpected import sequence\n{rows}")
    print(f"{host} {arch} passed all {len(expected)-1} import checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="one file captured with --verify-imports")
    parser.add_argument("--host", choices=HOSTS)
    parser.add_argument("--arch", default="aarch64", choices=("aarch64", "x86_64"))
    args = parser.parse_args()
    if args.report and args.host:
        check(args.report, args.host, args.arch)
    elif args.report or args.host or args.arch != "aarch64":
        parser.error("Pass both --report and --host for a separate replay")
    else:
        for name in HOSTS:
            check(ROOT / f"{name}.txt", name, "aarch64")
