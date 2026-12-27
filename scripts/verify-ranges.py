"""Compare linked control pixels, edit lifetimes and retained UIA or AT-SPI values."""
import argparse
import json
from pathlib import Path

import numpy as np

from fixture import read_rgb

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/ranges"
SLIDER, STEPPER, GAUGE = "Glass strength", "Fine adjustment", "Current strength"
# Windows control type, orientation and hit area in points, Linux role.
CONTROLS = {
    SLIDER: (50015, 1, (280, 26), "slider"),
    STEPPER: (50016, 2, (20, 24), "spin button"),
    GAUGE: (50012, 0, (320, 16), "level bar"),
}
SCALES = (1.25, 1.5, 2, 1)
# Expected value, keyboard target and unavailable control, independently of
# the recorded pixels, callbacks, and accessible values.
EDITS = {
    "initial": (50, None, ()),
    "tab": (50, SLIDER, ()),
    "disabled-slider": (20, STEPPER, (SLIDER,)),
    "blocked-slider": (20, STEPPER, (SLIDER,)),
    "keyboard": (25, STEPPER, ()),
    "disabled-stepper": (30, SLIDER, (STEPPER,)),
    "stopped": (30, SLIDER, ()),
    "blocked-stepper": (30, SLIDER, (STEPPER,)),
    "linked": (50, SLIDER, ()),
    "escape": (80, SLIDER, ()),
    "all-disabled": (50, None, (SLIDER, STEPPER)),
    "resumed-stepper": (55, STEPPER, (SLIDER,)),
    "resumed-slider": (50, SLIDER, ()),
}
DRAG = {"middle": 50, "high": 80, "low": 20, "increment": 25, "restored": 50}


def geometry(scale):
    return [round(n * scale) for n in (400, 260)]


def slider_end(track, state, value, scale, disabled, *, dark, archived):
    # Only the high sample is held. The earlier archived examples used
    # the resting blue throughout a drag. New captures must show both tones.
    rest, held = ((10, 132, 255), (34, 144, 255)) if dark else ((0, 122, 255), (0, 110, 231))
    pressed = state.endswith("high")
    expected_color = held if pressed and not archived else rest
    rail = np.abs(track - expected_color).max(axis=1) <= 2
    if SLIDER in disabled:
        assert not rail.any() and not np.any(np.abs(track - held).max(axis=1) <= 2), (state, "slider still active")
        return None

    sample = round(73 * scale)
    assert rail[sample], (state, "slider color")
    center = (55 + 2.5 * value) * scale
    half = 13.5 if pressed else (9.5 if archived else 10)
    expected = center - half * scale
    if not archived and not pressed:
        # paint_thumb_cap casts a 14% black shadow with a 4 pt blur. Only
        # near the cap, allow the two resting blues (B=255) to darken by
        # the same factor on every channel. Keep the rail continuous.
        shade = track[:, 2] / 255
        nearby = np.abs(np.arange(len(track)) - expected) <= 3 * 4 * scale
        rail |= nearby & (shade >= .86) & (np.abs(track - shade[:, None] * rest).max(axis=1) <= 2)
        # The white cap itself must still be centered and 20 pt wide.
        cap = np.flatnonzero(track.min(axis=1) >= 250)
        assert len(cap) and np.all(np.diff(cap) == 1), (state, "slider cap")
        assert abs(cap[0] - expected) <= 2, (state, "slider cap left")
        assert abs(cap[-1] + 1 - (center + half * scale)) <= 2, (state, "slider cap right")
    end = int(np.flatnonzero(rail)[-1]) + 1
    assert abs(end - expected) <= 2, (state, "slider", end, expected)
    if not archived:  # Earlier tick marks crossed the rail.
        assert rail[sample:end].all(), (state, "slider gap")
    return end


def pixels(folder, state, value, scale, disabled, *, dark, archived):
    image = read_rgb(folder, state)
    assert list(image.shape[1::-1]) == geometry(scale), (state, image.shape)
    assert np.abs(image[8, 8] - (56, 143, 163)).max() <= 2, state
    # The gauge fills 320 pt. The thumb travels 250 pt and grows from
    # 20 to 27 pt wide while held. Measure each independently.
    line = image[round(116 * scale)]
    fill = np.flatnonzero(np.abs(line - (255, 182, 94)).max(axis=1) <= 2)
    assert len(fill) and abs(fill[0] - 40 * scale) <= 1, (state, "gauge start")
    gauge = int(fill[-1]) + 1
    assert abs(gauge - (40 + 3.2 * value) * scale) <= 1, (state, "gauge", gauge)
    track = image[round(77 * scale), :round(315 * scale)]
    end = slider_end(track, state, value, scale, disabled, dark=dark, archived=archived)

    # The orange stripe behind the material loses contrast as strength rises.
    def patch(left, right):
        return image[round(152 * scale):round(188 * scale),
                     round(left * scale):round(right * scale)].mean(axis=(0, 1))

    background = patch(102, 114)
    contrast = float(np.abs(patch(85, 91) - background).mean())
    return dict(gauge_end_px=gauge, slider_end_px=end, stripe_contrast=round(contrast, 2),
                preview_red=round(float(background[0]), 2))


def check_nodes(state, nodes, scale, expected, windows):
    value, target, disabled = expected
    assert nodes.keys() == CONTROLS.keys(), (state, nodes.keys())
    for name, (kind, orientation, size, role) in CONTROLS.items():
        row = nodes[name]
        enabled = name not in disabled
        assert row["value"] == value and row["limits"] == [0, 100, 5], (state, name, row)
        assert row["enabled"] == enabled and row["focused"] == (name == target), (state, name, row)
        if windows:
            assert row["read_only"] == (not enabled or name == GAUGE), (state, name, row)
            assert (row["control_type"], row["orientation"]) == (kind, orientation), (state, name, row)
            assert row["size"] == [int(d * scale + .5) for d in size], (state, name, row)
        else:
            assert row["role"] == role and row["sensitive"] == enabled, (state, name, row)
            assert row["editable"] == (enabled and name == STEPPER), (state, name, row)
            assert row["focusable"] == (enabled and name != GAUGE), (state, name, row)


def verify_touch(folder):
    """Regrade the retained providers and the host log independently of injection."""
    nodes = json.loads((folder / "ranges.json").read_text())
    stages = {
        "initial": (50, None), "pending": (50, None), "vertical": (50, None),
        "preview": (80, SLIDER), "cancelled": (50, SLIDER), "one-tap": (55, SLIDER),
        "keyboard": (60, SLIDER), "mouse": (55, SLIDER),
        "before-automation": (80, SLIDER), "automation": (30, SLIDER), "late-up": (30, SLIDER),
        "before-arrow": (60, SLIDER), "arrow": (55, SLIDER), "late-cancel": (55, SLIDER),
        "same-preview": (80, SLIDER), "same-confirmed": (80, SLIDER), "double-scale": (20, SLIDER),
    }
    assert list(nodes) == list(stages), (folder, list(nodes))
    for name, (value, focus) in stages.items():
        scale = 2 if name == "double-scale" else 1
        check_nodes(name, nodes[name], scale, (value, focus, ()), windows=True)

    # The slider keeps keyboard focus while the stepper handles the tap.
    # A second click or an edit before the vertical swipe would add an event.
    log = (folder / "app.log").read_text().splitlines()
    actual = [s for s in log if s.startswith(("scale ", "edit ", "slider ", "stepper "))]
    assert actual == [
        "scale 1", "edit true", "slider 80", "slider 50", "edit false",
        "stepper 55", "slider 60", "stepper 55",
        "edit true", "slider 80", "edit false", "slider 30",
        "edit true", "slider 60", "edit false", "slider 55",
        "edit true", "slider 80", "edit false",
        "scale 2", "edit true", "slider 20", "edit false",
    ], (folder, "callbacks", actual)
    return len(nodes)


def verify_pen(folder):
    nodes = json.loads((folder / "ranges.json").read_text())
    report = json.loads((folder / "pen.json").read_text())
    log = (folder / "app.log").read_text().splitlines()
    samples = [line.split() for line in log if line.startswith("pen ")]
    assert samples == report["samples"] and report["source"] == "InjectSyntheticPointerInput"
    # A late UP can obscure an incorrect commit followed by rollback.
    # Require the original value and editing callback before the first lift.
    lift = next(i for i, line in enumerate(log) if line.startswith("pen Ended "))
    assert log.index("slider 80") < log.index("slider 50") < log.index("edit false") < lift
    _, _, pointer, message = next(s for s in reversed(samples) if s[1] == "Ended")
    cancelled = bool((int(pointer) | int(message)) & 0x8000)
    assert report["cancelled_up"] == cancelled
    stages = {"hover": 50, "preview": 80, "cancel": 50, "late-up": 50,
              "tip-preview": 20, "barrel": 50, "tip-lift": 50, "tap": 55,
              "keyboard": 60, "mouse": 55, "double-scale": 20, "before-up": 80}
    second = log.index("edit true", lift)
    release = next(i for i in range(second, len(log)) if log[i].startswith("pen Ended "))
    assert log.index("slider 20", second) < log.index("slider 50", second) < log.index("edit false", second) < release
    stages["flagged-up" if cancelled else "ordinary-up"] = 20 if cancelled else 80
    assert list(stages) == list(nodes) == report["stages"]
    for stage, value in stages.items():
        focus = None if stage == "hover" else SLIDER
        scale = 2 if stage in ("double-scale", "before-up", "ordinary-up", "flagged-up") else 1
        check_nodes(stage, nodes[stage], scale, (value, focus, ()), windows=True)
    callbacks = [line for line in log if line.startswith(("edit ", "slider ", "stepper "))]
    assert callbacks == report["events"]
    assert callbacks.count("stepper 55") == 2
    assert callbacks.count("edit true") == callbacks.count("edit false") == 4
    return len(nodes)


def verify(folder, *, x11_scale=None, dark=False, archived=False):
    windows = x11_scale is None
    nodes = json.loads((folder / "ranges.json").read_text())
    initial = x11_scale or 1
    stages = {k: (initial, v) for k, v in EDITS.items()}
    # Windows UIA can focus an enabled range when setting it. AT-SPI preserves
    # keyboard focus on the slider. Disabled clicks must never steal focus.
    if windows:
        stages["linked"] = (1, (50, STEPPER, ()))
    events = [f"scale {initial}", "edit true", "slider 20", "edit false", "stepper 25",
              "stepper 30", "stepper 50", "edit true", "slider 80", "edit false", "slider 50",
              "stepper 55", "slider 50"]
    no_frame = {"tab", "keyboard", "stopped", "resumed-stepper"}
    cycles = {}
    focus = SLIDER
    for scale in SCALES if windows else [initial]:
        prefix = f"{int(96 * scale)}-" if windows else ""
        if windows:
            events.append(f"scale {scale}")
        events.extend(["edit true", "slider 80", "slider 20", "edit false", "stepper 25", "stepper 50"])
        for state, value in DRAG.items():
            if state == "high":
                focus = SLIDER
            elif state == "restored" and windows:
                focus = STEPPER
            stages[prefix + state] = (scale, (value, focus, ()))
        no_frame.add(prefix + "increment")
        cycles[prefix] = scale
    assert list(nodes) == list(stages), (folder, list(nodes))
    frames = {}
    for name, (scale, expected) in stages.items():
        check_nodes(name, nodes[name], scale, expected, windows)
        if name in no_frame:
            continue
        frames[name] = pixels(folder, name, expected[0], scale, expected[2], dark=dark, archived=archived)
    log = (folder / "app.log").read_text().splitlines()
    actual = [s for s in log if s.startswith(("scale ", "edit ", "slider ", "stepper "))]
    assert actual == events, (folder, "callbacks", actual)
    if windows:
        rows = json.loads((folder / "observations.json").read_text())["states"]
        assert [r["state"] for r in rows] == list(frames) and len({r["window"] for r in rows}) == 1
        for r in rows:
            assert r["title"] == "Glass ranges" and r["windows"] == 1 and r["dpi"] == 96, r
            assert r["size"] == geometry(stages[r["state"]][0]), r
    for prefix, scale in cycles.items():
        middle, high, low, restored = [frames[prefix + s] for s in ("middle", "high", "low", "restored")]
        assert low["stripe_contrast"] > middle["stripe_contrast"] + 8, (folder, scale, "clear")
        assert middle["stripe_contrast"] > high["stripe_contrast"] + 20, (folder, scale, "frosted")
        assert (high["preview_red"] < 100) == dark, (folder, scale, "appearance")
        assert restored == middle, (folder, scale, "restore")
    return dict(backend="UI Automation" if windows else "AT-SPI", scales=list(cycles.values()),
                observations=len(nodes), edits=events.count("edit true"), frames=frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--check-recorded", action="store_true")
    source.add_argument("--windows", type=Path)
    source.add_argument("--x11", type=Path)
    args = parser.parse_args()
    runs = []
    if args.windows or args.check_recorded:
        windows = args.windows or ROOT / "windows"
        print("UI Automation touch", verify_touch(windows / "touch"), "observations")
        if args.check_recorded or (windows / "pen").is_dir():
            print("UI Automation pen", verify_pen(windows / "pen"), "observations")
        runs.extend((windows / theme, dict(dark=theme == "dark"))
                    for theme in ("light", "dark"))
    if args.x11 or args.check_recorded:
        runs.extend(((args.x11 or ROOT / "x11") / str(scale), dict(x11_scale=scale))
                    for scale in sorted(SCALES))
    for folder, options in runs:
        result = verify(folder, archived=args.check_recorded, **options)
        path = folder / "results.json"
        if args.check_recorded:
            assert json.loads(path.read_text()) == result, path
        else:
            path.write_text(json.dumps(result, indent=2) + "\n")
        print(result["backend"], folder.name, result["observations"], "observations,",
              len(result["frames"]), "frames,", result["edits"], "edits")
