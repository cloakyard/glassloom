"""Relaunch the native journal on isolated desktops using private preference directories."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def capture(backend, exe, out, scale, profile):
    env = dict(os.environ, GLASSLOOM_WAYPOINTS_DIR=str(profile), GLASS_WAYPOINTS_PHASE=out.name)
    for name in ("GLASS_WAYPOINTS_ORCA", "DISPLAY", "WAYLAND_DISPLAY", "SWAYSOCK"):
        env.pop(name, None)
    if backend == "windows":
        command = [sys.executable, "ports/windows/waypoints.py", exe, out]
    elif backend == "x11":
        command = ["scripts/run-x11-study", exe, "ports/linux/waypoints.py", "Waypoints",
                   out, "--study", scale]
    else:
        home = profile / ("home-" + out.name)
        home.mkdir()
        env.update(HOME=str(home), GLASS_SCALE=scale, GLASS_WAYPOINTS="1",
                   GLASS_FIXTURE_POINTER=str(exe.with_name("fixture_pointer")))
        command = ["dbus-run-session", "--", "ports/linux/capture", "wayland", out/scale, exe]
    subprocess.run(command, check=True, env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=["windows", "wayland", "x11"])
    parser.add_argument("example", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    root.mkdir(parents=True)
    (root/"backend.txt").write_text(args.backend+"\n")
    scales = {"windows": ("1",), "wayland": ("1", "2"), "x11": ("1", "1.25", "1.5", "2")}
    for phase in ("save", "restore", "future"):
        (root/phase).mkdir()
    for scale in scales[args.backend]:
        with TemporaryDirectory() as temporary:
            profile = Path(temporary)
            layout = profile/"waypoints-layout.json"
            for phase in ("save", "restore", "future"):
                if phase == "future":
                    future = b'{"version":2, "sidebarWidth":215, "contentWidth":272}\n'
                    layout.write_bytes(future)
                capture(args.backend, args.example.resolve(), root/phase, scale, profile)
                data = layout.read_bytes()
                if phase == "future":
                    assert data == future, "An unsupported layout changed on disk"
                (root/phase/scale/layout.name).write_bytes(data)
    subprocess.run([sys.executable, "scripts/verify-waypoints.py", "--persistence", root], check=True)


if __name__ == "__main__":
    main()
