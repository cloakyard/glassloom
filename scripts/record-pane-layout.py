"""Record or regrade nested splits and the inspector across fresh processes."""
import argparse
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image
from pane_replay import (COMMITS, EDITS, FILES, INTERACTION, INTERACTION_LAYOUT, LAYOUTS,
                         LIBRARY, PANEL, PREVIEW, STEPS, STROKE, TITLES)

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


def record(root, backend, examples, interaction=False):
    root.mkdir(parents=True)
    (root/"backend.txt").write_text(backend+"\n")
    cases = INTERACTION if interaction else STEPS
    for scale in (("1", "2") if interaction else SCALES[backend]):
        with TemporaryDirectory() as directory:
            profile = Path(directory)
            for name, phases in cases.items():
                exe = examples / (name + (".exe" if backend == "windows" else ""))
                for phase in phases:
                    folder = root/name/phase
                    folder.mkdir(parents=True, exist_ok=True)
                    launch(backend, scale, exe, name, phase, folder/scale, profile)
                    verify(folder/scale, name, phase)
                    print(backend, scale, name, phase, "passed", flush=True)
            # Sharing an app directory must leave the other example intact.
            for name, phases in cases.items():
                saved = root/name/next(reversed(phases))/scale/FILES[name]
                assert (profile/FILES[name]).read_bytes() == saved.read_bytes()


def measure(path, size, widths, mirrored, scale, compact):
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
        strip = [frame.getpixel((x, line)) for x in range(frame.width)]
        return strip[::-1] if mirrored else strip

    if len(widths) == 2:
        library, preview = widths
        blue = (35, 97, 125)
        center(row(38), library+.5, (24, 41, 64), blue)
        x = round(30*scale) if mirrored else frame.width-round(30*scale)
        center([frame.getpixel((x, y)) for y in range(frame.height)], preview+.5, blue, (52, 71, 100))
    else:
        line = row(141)
        violet = (101, 87, 162)
        if widths:
            center(line, size[0]-widths[0]-.5, violet, line[-round(9*scale)])
        elif compact:
            # Both margins should belong to the full-width inspector. A
            # missing divider on its own could also mean a dismissed panel.
            assert line[round(9*scale)] == line[-round(9*scale)] in ((243, 243, 245), (37, 37, 40)), path
        else:
            assert line[-round(9*scale)] == violet, path
    return errors


def verify_sweep(folder, step, start, size, scale):
    # Each frame must agree with an input already sent in this stroke.
    # Repeated or skipped positions are legal under redraw coalescing.
    rows = json.loads((folder/(step.name+".json")).read_bytes())
    trajectory = (0, *STROKE)
    axis = 1 if step.focus == PREVIEW else 0
    last = 0
    read = 0
    observed = []
    errors = []
    for i, (distance, row) in enumerate(zip(STROKE, rows, strict=True)):
        assert row["distance"] == distance and read <= row["sentMs"] <= row["readMs"], (folder, row)
        read = row["readMs"]
        actual = row["sizes"][axis]
        match = next((j for j in range(last, i+2)
                      if abs(start[axis]+trajectory[j]-actual)*scale <= 1), None)
        assert match is not None, (folder, step.name, i, row, last)
        last = match
        widths = list(start)
        widths[axis] += trajectory[last]
        assert all(abs(a-b)*scale <= 1 for a, b in zip(widths, row["sizes"], strict=True))
        errors.extend(measure(folder/f"{step.name}-{i}.png", size, widths, False, scale, False))
        observed.append(trajectory[last])
    # The settled endpoint is checked independently in verify(). Require
    # movement before release, including a visible change of direction.
    assert max(observed) > observed[-1] and max(observed) > STROKE[-1], (folder, step.name, observed)
    return dict(offsets=observed, centers=len(errors), maxErrorPixels=max(errors),
                durationMs=read, distinct=len(set(observed)))


def verify_speech(folder, name, steps, backend):
    speech = json.loads((folder/"utterances.json").read_bytes())
    assert speech["shutdown_complete"] and speech["reader"].startswith("Orca version ")
    assert speech["display"] == ("x11" if backend == "x11" else "isolated-xvfb")
    assert list(speech["states"]) == [s.name for s in steps]
    focus = {"column": "vertical splitter Library width", "row": "horizontal splitter Preview height",
             "mirrored": "vertical splitter Library width"} if name == "splits" else {
                 "open": "Done button", "panel": "vertical splitter Resize inspector",
                 "compact": "Done button", "dismiss": "Details button", "reopen": "Done button"}
    repeats = 0
    for stage, lines in speech["states"].items():
        phrases = [s.rstrip(".") for s in lines]
        if stage in focus:
            assert focus[stage] in phrases, (folder, stage, focus[stage], phrases)
        # Keep bare role echoes visible in the report. They are distinct
        # from app-generated live updates and still affect usability.
        repeats += sum(p in ("horizontal splitter", "vertical splitter") for p in phrases)
        expected = []
        if stage in EDITS[name]:
            _, label, value = EDITS[name][stage]
            expected.append(f"{label}, {value:g} points")
        assert [p for p in phrases if " point" in p] == expected, (folder, stage, phrases)
    return dict(reader=speech["reader"], states=speech["states"], focusChecks=len(focus),
                committedSizes=len(EDITS[name]), bareRoles=repeats)


def verify(folder, name, phase):
    scale = float(folder.name)
    layout = json.loads((folder/FILES[name]).read_bytes())
    # Pointer conversion on X11 can add a fraction of a hundredth of a
    # point. Compare input geometry within that tolerance, then check the
    # stored file against the exact committed values from the app.
    lines = (folder/"app.log").read_text().splitlines()
    changes = [line.split() for line in lines if line.startswith("resized ")]
    interactive = phase == "interaction"
    expected = COMMITS[name] if phase == "save" else []
    if interactive:
        expected = [(label, value) for label, _, value in EDITS[name].values()]
    assert len(changes) == len(expected), (folder, changes)
    for (_, label, value), (target, points) in zip(changes, expected):
        assert label == target and abs(float(value)-points) < .01, (folder, changes)
    saved = (INTERACTION_LAYOUT[name] if interactive else LAYOUTS[name][phase]).copy()
    if interactive and name == "scroll_bars":
        saved.update(width=float(changes[-1][2]))
    if phase == "save":
        if name == "splits":
            saved.update(libraryWidth=float(changes[0][2]), previewHeight=float(changes[1][2]))
        else:
            saved.update(width=float(changes[1][2]))
    assert layout == saved, (folder, layout, saved)
    history = json.loads((folder/"states.json").read_bytes())
    steps = (INTERACTION if interactive else STEPS)[name][phase]
    assert list(history) == [s.name for s in steps], (folder, list(history))
    size = (720, 480 if name == "splits" else 400)
    mirrored = False
    errors = []
    first_paints = {}
    backend = (folder.parents[2]/"backend.txt").read_text().strip()
    linux = backend != "windows"
    sweeps = {}
    for index, step in enumerate(steps):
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
        compact = name == "scroll_bars" and size[0] < 325 and step.focus == "Done"
        errors.extend(measure(folder/(step.name+".png"), size, step.sizes, mirrored, scale, compact))
        if linux:
            samples = row["samples"]
            times = [s["ms"] for s in samples]
            assert len(times) >= 2 and 0 <= times[0] and times == sorted(times), (folder, step.name)
            final = samples[-1]["sizes"]
            assert samples[-2]["sizes"] == final and len(final) == len(step.sizes)
            assert all(abs(round((a+.5)*scale*2)-(b+.5)*scale*2) <= 2 for a,b in zip(final, step.sizes))
            if isinstance(step.action, tuple) and step.action[0] == "sweep":
                sweeps[step.name] = verify_sweep(folder, step, steps[index-1].sizes, size, scale)
            if isinstance(step.action, tuple) and step.action[0] == "drag":
                first = next(i for i, s in enumerate(samples) if s["sizes"] == final)
                if samples[0]["sizes"] is None:
                    assert (folder/(step.name+"-first.png")).is_file()
                first_paints[step.name] = times[first]
    result = dict(states=len(steps), centers=len(errors), maxErrorPixels=max(errors), layout=layout)
    if linux:
        result["dragReadbackMs"] = first_paints
        if interactive:
            result.update(motion=sweeps, speech=verify_speech(folder, name, steps, backend))
    else:
        frames = json.loads((folder/"observations.json").read_bytes())["states"]
        assert [f["state"] for f in frames] == ["ready", *history]
        assert all(f["dpi"] == 96 and f["window"] == frames[0]["window"] for f in frames)
    return result


def grade(root, interaction=False):
    backend = (root/"backend.txt").read_text().strip()
    results = {}
    if interaction and backend not in ("x11", "wayland"):
        raise ValueError("The Orca replay requires X11 or Wayland")
    scales = ("1", "2") if interaction else SCALES[backend]
    for name, phases in (INTERACTION if interaction else STEPS).items():
        results[name] = {}
        for phase in phases:
            results[name][phase] = dict(runs={
                scale: verify(root/name/phase/scale, name, phase) for scale in scales})
    return dict(backend=backend, examples=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--record", choices=SCALES)
    parser.add_argument("--examples", type=Path, help="directory holding the two examples and Linux pointer fixture")
    parser.add_argument("--interaction", action="store_true",
                        help="check moving frames and Orca utterances at 1× and 2× on Linux")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.record:
        if not args.examples:
            parser.error("Supply --examples when recording")
        if args.interaction:
            reader = shutil.which(os.getenv("GLASS_PANE_ORCA", "orca"))
            if not reader or args.record == "windows":
                parser.error("Recording interactions requires an Orca executable on Linux")
            os.environ["GLASS_PANE_ORCA"] = reader
        record(root, args.record, args.examples.resolve(), args.interaction)
    summary = grade(root, args.interaction)
    if args.write:
        suffix = "-motion.json" if args.interaction else "-panes.json"
        path = ROOT/"evidence/interaction/splits"/(summary["backend"]+suffix)
        path.write_text(json.dumps(summary, indent=2)+"\n")
    if args.interaction:
        print(summary["backend"], "verified moving panes and Orca at 1× and 2×")
    else:
        print(summary["backend"], "verified nested and inspector preferences at", SCALES[summary["backend"]])
