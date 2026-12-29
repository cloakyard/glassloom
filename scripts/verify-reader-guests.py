#!/usr/bin/env python3
"""Drive the shared stack and grid scene and grade native guest captures."""

import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "evidence/verification"
STACK = BASE / "stack-reader/swiftui"
GRID = BASE / "lazy-grid/swiftui"


def poses():
    for theme in ("light", "dark"):
        for step in ("first", "animated", "end", "start", "nearest", "missing", "restored"):
            yield dict(name=f"{theme}-{step}", kind="stack", points=[[48, 116, 1], [220, 48, 1]])
        for axis in ("vertical", "horizontal"):
            horizontal = axis == "horizontal"
            for direction in ("ltr", "rtl"):
                for lanes in (4, 2, 3, 4):
                    points = []
                    for i in (0, 14):
                        along = i // lanes * 52 + 22
                        across = i % lanes * 96 + 44
                        x, y = (along, across) if horizontal else (across, along)
                        if direction == "rtl":
                            x = (408 if horizontal else 376) - x
                        points.append([x, y, i])
                    yield dict(name=f"{axis}-{lanes}-{direction}-{theme}", kind="grid", points=points)
        for direction in ("ltr", "rtl"):
            for i in range(6):
                yield dict(name=f"{theme}-pinned-{direction}-{i}", kind="pinned", points=[])
        yield dict(name=f"{theme}-interrupt", kind="interrupt", points=[])


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_controls(folder):
    steps = (
        "initial",
        "focus-first",
        "touch",
        "type-first",
        "tab",
        "desktop",
        "type-second",
        "backtab",
    )
    observations = 0
    platform = None
    for name, reference in [("stack", STACK), ("grid", GRID)]:
        for axis in ["vertical", "horizontal"]:
            fields = read(folder / f"{axis}-{name}/fields.json")
            windows = "dpi" in fields
            host = "windows" if windows else "ubuntu"
            assert platform is None or platform == host, "Unexpected change of platform"
            platform = host
            if windows:
                assert fields["dpi"] == 96
            else:
                assert fields["scale"] == 1 and fields["crop"] == [40, 34, 440, 408]
            native = read(reference / (axis + ".json"))["states"]
            previous = None
            for step, index, state in zip(
                steps, (0, 1, 1, 2, 3, 3, 4, 5), fields["states"], strict=True
            ):
                assert state["step"] == step
                if step in ("touch", "desktop"):
                    assert previous == state["controls"], (step, axis, name)
                previous = state["controls"]
                for control, expected in zip(previous, native[index]["controls"], strict=True):
                    assert control["role"] in (("ControlType.Edit",) if windows else ("entry", "text"))
                    for attr in ("name", "enabled", "focused", "value"):
                        assert control[attr] == expected[attr], (
                            name,
                            axis,
                            step,
                            attr,
                            control,
                            expected,
                        )
                    x, y, w, h = expected["bounds"]
                    inset = int(windows)
                    want = [x + inset, y + inset, w - 2 * inset, h - 2 * inset]
                    assert control["bounds"] == want, (name, axis, step, control, want)
                    observations += 1
    assert observations == 64
    return platform, observations


def check_motion(samples, native, target):
    import numpy as np

    errors = []
    counts = []
    assert len(target) == 2
    for axis, endpoint in enumerate(target):
        times, offsets = np.array([(t, pos) for i, t, pos in samples if i == axis]).T
        assert len(times) >= 4 and times[0] >= 0 and np.all(np.diff(times) > 0)
        # Visible siblings independently reconstruct the same offset in f32.
        # Allow cancellation noise well below one physical pixel.
        assert np.all(np.diff(offsets) >= -0.0001) and offsets[-1] == endpoint, offsets
        assert 0 < offsets[0] < 260 and endpoint <= 260, offsets
        t, y = np.array([(t, pos) for i, t, pos in native if i == axis]).T
        assert len(t) >= 40 and np.all(np.diff(t) > 0)
        # Use the same zero point and bound as the hidden Mac replay.
        expected = np.interp(times, np.r_[0, t], np.r_[0, y])
        peak = float(abs(offsets - expected).max())
        assert peak < 8, (axis, peak)
        errors.append(round(peak, 3))
        counts.append(len(times))
    return dict(counts=counts, maxErrorPt=errors, endpoint=target)


def verify(folder):
    import numpy as np
    import runpy

    pixels = runpy.run_path(str(Path(__file__).with_name("verify-desktop-reader.py")))["pixels"]
    platform, controls = check_controls(folder)
    log = (folder / "tiles.log").read_text(encoding="utf-8-sig").splitlines()
    rows = iter([json.loads(line) for line in log if line.startswith("{")])
    by_theme = {theme: read(STACK / (theme + ".json")) for theme in ["light", "dark"]}
    frames, motion = [], {}
    contacts = pinned = 0
    for i, pose in enumerate(poses()):
        name, kind = pose["name"], pose["kind"]
        theme = "light" if i < 36 else "dark"
        slot = i % 36
        native = by_theme[theme]
        image = pixels(folder / (str(i) + ".png"))
        assert image.shape == (408, 440, 3), (name, image.shape)
        if kind == "interrupt":
            stopped = next(rows)["stop"]
            assert all(0 < pos < 260 for pos in stopped), (name, stopped)
        row = next(rows)
        assert row["pose"] == i
        if kind == "stack":
            assert row["hits"] == native["hits"][slot * 2 : slot * 2 + 2]
            assert row["offsets"] == [[0, 260, 904, 712, 576, 576, 0][slot]] * 2
        elif kind == "grid":
            assert row["hits"] == [name[0] + " 0", name[0] + " 14"]
        else:
            assert not row["hits"]
            if kind == "pinned":
                pos = [0, 298, 980, 712, 576, 0][(slot - 23) % 6]
                assert row["offsets"] == [pos, pos], (name, row)
                pinned += 2
            else:
                assert stopped == row["offsets"], (name, stopped, row)
        if slot in (1, 35):
            motion[name] = check_motion(row["motion"], native["axisTimeOffset"], row["offsets"])
        contacts += len(row["hits"])
        if kind in ("stack", "grid"):
            reference = (STACK if kind == "stack" else GRID) / (name + ".png")
            original = pixels(reference)
            expected = original[::2, ::2]
            # Only compare images where every 2x2 block has a single color.
            assert np.array_equal(original, expected.repeat(2, 0).repeat(2, 1)), name
            h, w = expected.shape[:2]
            error = abs(image[:h, :w] - expected)
            peak = int(error.max())
            assert peak <= 1, (i, name, peak)
            frames.append(dict(index=i, reference=name, peak=peak))
    assert next(rows, None) is None and len(frames) == 46 and contacts == 92 and pinned == 48
    return dict(
        platform=platform,
        fieldObservations=controls,
        contacts=contacts,
        pinnedOffsets=pinned,
        motion=motion,
        frames=frames,
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to validate the recordings")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--points", type=Path, help="write the list of guest inputs")
    group.add_argument("--captures", type=Path, help="check 72 native frames and the input logs")
    args = parser.parse_args()
    if args.points:
        args.points.write_text(json.dumps(list(poses())) + "\n")
    else:
        print(json.dumps(verify(args.captures), indent=2))
