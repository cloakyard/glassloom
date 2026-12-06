"""Replay pointer gestures inside the isolated X11 or Sway test session."""
import json
import subprocess
import sys
import time

from atspi_fixture import Atspi, descendants, example_application

pid, backend, scale, geometry = sys.argv[1:]
app = example_application(int(pid))
scale = int(scale)
if backend == "wayland":
    window = json.loads(geometry)
    device = subprocess.Popen(["/build/debug/examples/fixture_pointer"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True)
    assert device.stdout.readline().strip() == "ready"
    time.sleep(.2)


def pointer(action, x=0, y=0):
    if backend == "x11":
        args = (["mousemove", "--window", geometry, str(x*scale), str(y*scale)]
                if action == "move" else ["mousedown" if action == "press" else "mouseup", "1"])
        subprocess.run(["xdotool", *args], check=True)
    else:
        cmd = f"move {window['x']+x} {window['y']+y}" if action == "move" else action
        print(cmd, file=device.stdin, flush=True)
        assert device.stdout.readline().strip() == "ok"
    time.sleep(.05)


def counter():
    return next(n.get_name() for n in descendants(app)
                if n.get_role() == Atspi.Role.LABEL and (n.get_name() or "").startswith("Actions "))


# Start after the ten Space activations. These are the Linux Soundings
# widths measured from the fixture's 1× and 2× rings, with DejaVu Sans.
count = 1023
assert counter() == f"Actions {count}"
checks = []
for i, (width, height) in enumerate(zip((63, 78, 92, 96, 104), (13, 20, 24, 28, 36))):
    center = (270, 46+62*i)
    corner = (270-(width-1)//2, center[1]-(height-1)//2)
    outside = (270+width//2+8, center[1])
    for name, path, fires in [
        ("corner-in", [corner, center], False),
        ("center-corner", [center, corner], True),
        ("cancel", [center, outside], False),
        ("reenter", [center, outside, center], True),
    ]:
        pointer("move", *path[0])
        pointer("press")
        for point in path[1:]:
            pointer("move", *point)
        pointer("release")
        time.sleep(.1)
        count += (1 << (2*i+1)) if fires else 0
        actual = counter()
        assert actual == f"Actions {count}", (backend, scale, i, name, actual, count)
        checks.append(dict(row=i, gesture=name, path=path, status=actual))
if backend == "wayland":
    device.stdin.close()
    assert device.wait(timeout=3) == 0
print(json.dumps(dict(backend=backend, scale=scale, checks=checks), indent=2))
