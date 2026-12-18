"""Change desktop, app and local motion preferences in an isolated GTK session."""
import json
from pathlib import Path
import subprocess
import sys
import time

from pointer_fixture import snapshot

pid, backend, scale, geometry, folder = sys.argv[1:]
out = Path(folder)
phases = {}


def record(phase, *, desktop=None, key=None):
    if desktop is not None:
        subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "enable-animations",
                        "true" if desktop else "false"], check=True)
    if key:
        command = ["xdotool", "key", key] if backend == "x11" else ["wtype", "-P", key, "-s", "70", "-p", key]
        subprocess.run(command, check=True)
    time.sleep(.4)
    settings = subprocess.check_output([
        "gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop",
        "--object-path", "/org/freedesktop/portal/desktop", "--method",
        "org.freedesktop.portal.Settings.ReadOne", "org.gnome.desktop.interface", "enable-animations",
    ], text=True).strip()
    assert settings in ("(<false>,)", "(<true>,)"), settings
    nodes = json.loads(subprocess.check_output([sys.executable, str(Path(__file__).with_name("activity.py")), pid]))
    for index in range(3):
        snapshot(backend, geometry, str(out/f"{phase}-{index}.png"))
        if index < 2:
            time.sleep(.18)
    log = (out/"window.log").read_text().splitlines()
    frames = [line.split("=")[-1] for line in log if line.startswith("system motion reduced=")]
    assert frames
    phases[phase] = dict(animations=settings == "(<true>,)", first=frames[0], last=frames[-1],
                         frames=len(frames), nodes=nodes)


record("startup")
record("resume", desktop=True)
record("stop", desktop=False)
record("app", key="m")
record("held", desktop=True)
record("clear", key="n")
record("local", key="r")
record("release", key="w")
record("restored", desktop=False)
print(json.dumps(dict(backend=backend, scale=int(scale), phases=phases)))
