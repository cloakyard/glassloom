"""Replay a stepped slider reversal, interruption and the next outside release."""
from io import BytesIO
import json
import os
import subprocess
import sys
import time

from PIL import Image

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, read_frame, snapshot


def wait_for_target(log, after, value, schedule):
    """Match the paint and its own presentation, ignoring unrelated commits."""
    deadline = time.monotonic() + 2
    tags, requests = set(), set()
    partial = ""
    while time.monotonic() < deadline:
        *lines, partial = (partial + log.read()).split("\n")
        for line in lines:
            parts = line.split()
            if (len(parts) == 5 and parts[0] == "slider-trace" and parts[2] == "paint"
                    and int(parts[1]) >= after and float(parts[4]) == value):
                if schedule == "painted":
                    return
                tags.add(parts[3])
            elif parts[:2] == ["glass-presentation", "request"] and parts[3] in tags:
                requests.add(parts[2])
            elif parts[:2] == ["glass-presentation", "shown"] and parts[2] in requests:
                return
        time.sleep(.001)
    raise TimeoutError(f"missing {schedule} frame for {value}%")


pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
slider = next(n for n in descendants(app) if n.get_role() == Atspi.Role.SLIDER
              and n.get_name() == "Glass strength")
value = slider.get_value_iface()
events = []


def record(name, expected, capture=False):
    eventually(lambda: value.get_current_value() == expected, f"{name} expected {expected}")
    time.sleep(.2)
    focused = slider.get_state_set().contains(Atspi.StateType.FOCUSED)
    actual = value.get_current_value()
    assert actual == expected and focused, (name, actual, focused)
    events.append(dict(event=name, value=actual, focused=focused))
    if capture:
        snapshot(backend, geometry, f"{out}/{name}.png")


with fixture_pointer(backend, int(scale), geometry) as pointer:
    pointer("move", 242, 90)
    pointer("press")
    record("press", 75, True)
    pointer("move", 130, 90)
    record("reverse", 30)
    pointer("move", 345, 90)
    record("past-right", 100)
    pointer("move", 15, 90)
    record("past-left", 0)
    pointer("move", 147, 90)
    record("return", 35, True)
    escape = ["xdotool", "key", "Escape"] if backend == "x11" else ["wtype", "-k", "Escape"]
    subprocess.run(escape, check=True)
    record("escape", 35, True)
    pointer("move", 255, 90)
    record("late-move", 35)
    pointer("release")
    record("late-up", 35, True)
    pointer("press")
    record("repress", 80)
    pointer("move", 205, 35)
    record("outside", 60)
    pointer("release")
    record("release", 60, True)
    pointer("move", 55, 90)
    record("idle-move", 60, True)

    # Compare the moving silhouette with the same thumb at rest. Keep the
    # app and AT-SPI out of the timed path until each set of frames is captured.
    samples = []
    captures = {}
    pointer("move", 205, 90)
    pointer("press")
    time.sleep(.4)
    load = os.environ.get("GLASS_SLIDER_LOAD") == "1"
    trace = os.environ.get("GLASS_SLIDER_TRACE") == "1"
    schedule = os.environ.get("GLASS_SLIDER_TRACE_SCHEDULE", "standard")
    early = schedule in ("early", "painted", "presented")
    legs = [("left", 205, 105), ("right", 105, 205)]
    for leg, (direction, start, end) in enumerate(legs * (4 if load else 1)):
        prefix = str(leg) if load else direction
        moves = []
        for i in range(1, 11):
            moves.append(time.monotonic())
            pointer("move", start + (end - start) * i // 10, 90,
                    delay=0 if early and i == 10 else .016)
        last = moves[-1]
        if schedule in ("painted", "presented"):
            with open(f"{out}/window.log") as log:
                wait_for_target(log, round(last * 1_000_000_000), 20 if direction == "left" else 60, schedule)
        shots = []
        for offset in (0 if early else .032, .060, .155, .205, .440):
            time.sleep(max(0, last + offset - time.monotonic()))
            before = time.monotonic()
            path = f"{out}/{prefix}-{len(shots)}.png"
            if load:
                captures[path] = read_frame(backend, geometry)
            else:
                snapshot(backend, geometry, path)
            shots.append([round((t-last)*1000, 2) for t in (before, time.monotonic())])
        samples.append(dict(direction=direction, moves=[round((t-last)*1000, 2) for t in moves],
                            shots=shots, value=value.get_current_value()))
        if trace:
            samples[-1]["last_command_ns"] = round(last * 1_000_000_000)
    pointer("release")
    time.sleep(.35)
    snapshot(backend, geometry, f"{out}/settled.png")
    if load:
        # Compare the same settled view through both capture paths. Keep the
        # original PNG as the endpoint control. Only timed frames are deferred.
        with Image.open(BytesIO(read_frame(backend, geometry))) as raw, Image.open(f"{out}/settled.png") as png:
            assert raw.size == png.size and raw.tobytes() == png.convert("RGB").tobytes()
        for path, frame in captures.items():
            with Image.open(BytesIO(frame)) as image:
                image.save(path)
    with open(f"{out}/motion.json", "w") as file:
        report = dict(samples=samples, value=value.get_current_value())
        if trace:
            report["schedule"] = schedule
        if load:
            report.update(capture="ppm", cpus=sorted(os.sched_getaffinity(int(pid))),
                          appearance=os.environ["GLASS_APPEARANCE"],
                          focused=slider.get_state_set().contains(Atspi.StateType.FOCUSED))
        json.dump(report, file, indent=2)
        file.write("\n")

print(json.dumps(dict(backend=backend, scale=int(scale), events=events), indent=2))
