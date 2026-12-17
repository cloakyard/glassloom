"""Record or regrade nested splits and the inspector across fresh processes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image
from pane_replay import COMMITS, FILES, LAYOUTS, LIBRARY, PANEL, PREVIEW, STEPS, TITLES

ROOT = Path(__file__).resolve().parents[1]
SCALES = {"windows": ("1",), "wayland": ("1", "2"), "x11": ("1", "1.25", "1.5", "2")}


def launch(backend, scale, exe, name, phase, out, profile):
    env = dict(os.environ, GLASSLOOM_PANES_DIR=str(profile), GLASS_PANE_LAYOUT=name, GLASS_PANE_PHASE=phase)
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "SWAYSOCK"):
        env.pop(key, None)
    if backend == "windows":
        command = [sys.executable, "ports/windows/pane_layout.py", exe, phase, out]
    elif backend == "x11":
        command = ["scripts/run-x11-study", exe, "ports/linux/pane_layout.py", TITLES[name],
                   out.parent, "--pane-layout", scale]
    else:
        home = profile / f"home-{name}-{phase}"
        home.mkdir()
        env.update(HOME=str(home), GLASS_SCALE=scale, GLASS_FIXTURE_POINTER=str(exe.with_name("fixture_pointer")))
        command = ["dbus-run-session", "--", "ports/linux/capture", "wayland", out, exe]
    subprocess.run(command, check=True, env=env, cwd=ROOT, timeout=120)
    path = profile/FILES[name]
    (out/path.name).write_bytes(path.read_bytes())


def record(root, backend, examples):
    root.mkdir(parents=True)
    (root/"backend.txt").write_text(backend+"\n")
    for scale in SCALES[backend]:
        with TemporaryDirectory() as directory:
            profile = Path(directory)
            for name, phases in STEPS.items():
                exe = examples / (name + (".exe" if backend == "windows" else ""))
                for phase in phases:
                    folder = root/name/phase
                    folder.mkdir(parents=True, exist_ok=True)
                    launch(backend, scale, exe, name, phase, folder/scale, profile)
                    verify(folder/scale, name, phase)
                    print(backend, scale, name, phase, "passed", flush=True)
            # Sharing an app directory must leave the other example intact.
            for name, phases in LAYOUTS.items():
                assert json.loads((profile/FILES[name]).read_bytes()) == phases[next(reversed(phases))]


def measure(path, size, widths, mirrored, scale):
    with Image.open(path) as image:
        frame = image.convert("RGB")
    assert frame.size == tuple(round(s*scale) for s in size), (path, frame.size)
    errors = []

    def center(strip, position, a, b):
        # The focus band extends equally on either side of the rule. Locate
        # the flat fills independently of the accessible value and color mode.
        expected = position*scale
        left = [i for i, c in enumerate(strip) if c == a and abs(i-expected) < 12*scale]
        right = [i for i, c in enumerate(strip) if c == b and abs(i-expected) < 12*scale]
        assert left and right and max(left) < min(right), (path, expected, left, right)
        observed = (max(left)+1+min(right))/2
        assert abs(observed-expected) <= 1, (path, observed, expected)
        errors.append(round(abs(observed-expected), 3))

    def row(y):
        line = round(y*scale)
        strip = list(frame.crop((0, line, frame.width, line+1)).get_flattened_data())
        return strip[::-1] if mirrored else strip

    if len(widths) == 2:
        library, preview = widths
        blue = (35, 97, 125)
        center(row(38), library+.5, (24, 41, 64), blue)
        x = round(30*scale) if mirrored else frame.width-round(30*scale)
        center(list(frame.crop((x, 0, x+1, frame.height)).get_flattened_data()), preview+.5, blue, (52, 71, 100))
    else:
        line = row(141)
        violet = (101, 87, 162)
        if widths:
            center(line, size[0]-widths[0]-.5, violet, line[-round(9*scale)])
        else:
            assert line[-round(9*scale)] == violet, path
    return errors


def verify(folder, name, phase):
    scale = float(folder.name)
    layout = json.loads((folder/FILES[name]).read_bytes())
    # Pointer conversion on X11 can add a fraction of a hundredth of a
    # point. Compare input geometry within that tolerance, then check the
    # stored file against the exact committed values from the app.
    lines = (folder/"app.log").read_text().splitlines()
    changes = [line.split() for line in lines if line.startswith("resized ")]
    expected = COMMITS[name] if phase == "save" else []
    assert len(changes) == len(expected), (folder, changes)
    for (_, label, value), (target, points) in zip(changes, expected):
        assert label == target and abs(float(value)-points) < .01, (folder, changes)
    saved = LAYOUTS[name][phase].copy()
    if phase == "save":
        if name == "splits":
            saved.update(libraryWidth=float(changes[0][2]), previewHeight=float(changes[1][2]))
        else:
            saved.update(width=float(changes[1][2]))
    assert layout == saved, (folder, layout, saved)
    history = json.loads((folder/"states.json").read_bytes())
    steps = STEPS[name][phase]
    assert list(history) == [s.name for s in steps], (folder, list(history))
    size = (720, 480 if name == "splits" else 400)
    mirrored = False
    errors = []
    for step in steps:
        row = history[step.name]
        if step.action == "r":
            mirrored = not mirrored
        elif isinstance(step.action, tuple) and step.action[0] == "resize":
            size = step.action[1:]
        if step.focus:
            assert row["focused"] == [step.focus], (folder, step.name, row)
        values = row["values"]
        ranges = {LIBRARY: (100, size[0]-181), PREVIEW: (100, size[1]-61)} if name == "splits" else (
            {PANEL: (164, min(280, size[0]-161))} if step.sizes else {})
        assert set(values) == set(ranges), (folder, step.name, values)
        for label, expected in zip(ranges, step.sizes, strict=True):
            current, low, high = values[label]
            assert abs(current-expected) < .01 and (low, high) == ranges[label], (folder, step.name, values)
        errors.extend(measure(folder/(step.name+".png"), size, step.sizes, mirrored, scale))
    return dict(states=len(steps), centers=len(errors), maxErrorPixels=max(errors), layout=layout)


def grade(root):
    backend = (root/"backend.txt").read_text().strip()
    results = {}
    for name, phases in STEPS.items():
        results[name] = {}
        for phase in phases:
            results[name][phase] = dict(runs={
                scale: verify(root/name/phase/scale, name, phase) for scale in SCALES[backend]})
    return dict(backend=backend, examples=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--record", choices=SCALES)
    parser.add_argument("--examples", type=Path, help="directory holding the two examples and Linux pointer fixture")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.record:
        if not args.examples:
            parser.error("Supply --examples when recording")
        record(root, args.record, args.examples.resolve())
    summary = grade(root)
    if args.write:
        path = ROOT/"evidence/interaction/splits"/(summary["backend"]+"-panes.json")
        path.write_text(json.dumps(summary, indent=2)+"\n")
    print(summary["backend"], "verified nested and inspector preferences at", SCALES[summary["backend"]])
