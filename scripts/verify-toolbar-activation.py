"""Classify the initial toolbar against that same window after real focus transfers."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/search"


def grade(folder, backend, scale, theme):
    report = json.loads((folder / "activation.json").read_text())
    assert (report["backend"], report["scale"]) == (backend, scale)
    phases = report["phases_us"]
    events = report["events_us"]
    frames = report["captures_us"]
    assert list(phases) == ["launch", "companion", "inactive", "restored"]
    assert all(a <= b for a, b, _ in frames)
    assert all(a[1] <= b[0] for a, b in zip(frames, frames[1:]))
    assert all(a[0] <= b[0] for a, b in zip(events, events[1:]))

    def phase(name, end, active):
        start = phases[name]
        rows = [r for r in frames if start <= r[0] and r[1] <= end]
        assert rows[-1][1] - start >= 700_000, (folder, name)
        stable = {key for a, _, key in rows if a >= rows[-1][1] - 300_000}
        assert len(stable) == 1 and "blank" not in stable, (folder, name, stable)
        renders = [value for t, event, value in events if event == "render" and t < rows[-1][0]]
        assert renders[-1] == active, (folder, name, renders)
        return next(iter(stable))

    launch = phase("launch", phases["companion"], True)
    inactive = phase("inactive", phases["restored"], False)
    restored = phase("restored", frames[-1][1], True)
    assert launch == restored and inactive != restored, (folder, launch, inactive, restored)
    transfers = [active for t, kind, active in events if kind == "focus" and t >= phases["companion"]]
    assert transfers == [False, True], (folder, transfers)

    def read(key):
        with Image.open(folder / f"{key}.png") as image:
            assert image.size == (round(520*scale), round(380*scale))
            return np.asarray(image.convert("RGB"), dtype=np.int16)

    active = read(restored)
    assert (active[round(150*scale), round(8*scale)].mean() < 100) == (theme == "dark")
    delta = abs(read(inactive) - active)
    assert not delta[:round(26*scale)].any()
    for left, right in ((20, 410), (448, 492)):
        rim = delta[round(44*scale):round(49*scale), round(left*scale):round(right*scale)]
        assert rim.mean() > 3, (folder, left, rim.mean())
    visible = [(a, b, key) for a, b, key in frames if b < phases["companion"] and key != "blank"]
    assert all(key in (inactive, restored) for _, _, key in visible)
    first = "active" if visible[0][2] == restored else "inactive"
    begin, end = next((a, b) for a, b, key in visible if key == restored)
    assert all(key == restored for a, _, key in visible if a >= begin)
    first_render = next(t for t, event, _ in events if event == "render")
    away = phases["inactive"]
    a, b = next((a, b) for a, b, key in frames if away <= a < phases["restored"] and key == inactive)
    print(backend, theme, scale, "first visible", first, "active sample vs first render (ms)",
          (begin-first_render)/1000, (end-first_render)/1000, "inactive sample vs focus transfer (ms)",
          (a-away)/1000, (b-away)/1000)
    return active, read(inactive)


def compare_start(relative, pair, scale):
    # Link the saved pre-study sweep to the two observed states. Exclude
    # the slider and swatches below the toolbar from this comparison.
    with Image.open(ROOT / "material" / relative / "start.png") as image:
        original = np.asarray(image.convert("RGB"), dtype=np.int16)
    height = round(126*scale)
    errors = [abs(frame[:height] - original[:height]).mean() for frame in pair]
    assert min(errors) == 0 and max(errors) > 2, (relative, errors)
    print(relative, "saved start", ("active", "inactive")[int(np.argmin(errors))], "MAE", *errors)



def load_trials(directory, reference=None):
    for trial in range(1, 5):
        pair = grade(directory / str(trial) / "1.5", "x11", 1.5, "light")
        if reference is None:
            reference = pair
        else:
            for a, b in zip(reference, pair, strict=True):
                np.testing.assert_array_equal(a, b)


def short_window(active):
    # The first time-limited attempt saw a render callback without a
    # corresponding inactive image. Keep that distinction in the evidence.
    folder = ROOT / "activation/short-window/x11/1.5"
    report = json.loads((folder / "activation.json").read_text())
    start, end = (report["phases_us"][s] for s in ("inactive", "restored"))
    assert any(start <= t < end and kind == "render" and not value for t, kind, value in report["events_us"])
    frames = [(b, key) for a, b, key in report["captures_us"] if start <= a and b <= end]
    assert frames[-1][0] - start >= 750_000
    key, = {key for _, key in frames}
    with Image.open(folder / f"{key}.png") as image:
        np.testing.assert_array_equal(np.asarray(image.convert("RGB")), active)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", type=Path, default=ROOT / "activation")
    mode.add_argument("--load", type=Path)
    args = parser.parse_args()
    if args.load:
        load_trials(args.load)
        raise SystemExit(0)
    x11 = {s: grade(args.linux / "x11" / str(s), "x11", s, "light") for s in (1, 1.25, 1.5, 2)}
    if args.linux == ROOT / "activation":
        short_window(x11[1.5][0])
        load_trials(args.linux / "load", x11[1.5])
        for scale, pair in x11.items():
            compare_start(Path("x11") / str(scale), pair, scale)
    for theme in ("light", "dark"):
        for scale in (1, 2):
            pair = grade(args.linux / "wayland" / theme / str(scale), "wayland", scale, theme)
            if args.linux == ROOT / "activation":
                compare_start(Path("wayland") / theme / str(scale), pair, scale)
            if theme == "light":
                for a, b in zip(x11[scale], pair, strict=True):
                    assert abs(a[:126*scale] - b[:126*scale]).mean() < 1
