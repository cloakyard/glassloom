"""Grade ordinary, bordered, plain and default actions from paired desktop windows."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/button/variants"
NAMES = ("Browse", "Details", "Remove", "Save")


def events(linux, navigation):
    # Each action adds a different power of two. Compare every transition,
    # including stages where a misplaced action would leave the final sum unchanged.
    yield "rest", 0
    yield "return", 8
    yield "shift-return", 8
    if not linux:
        yield "repeat-return", 16
    for i, title in enumerate(NAMES):
        for suffix in ("held", "outside", "cancel", "back", "release", "ax"):
            yield title+"-"+suffix, (1 << i) if suffix in ("release", "ax") else 0
    if not linux:
        yield from [("plain-side", 0), ("plain-top", 0), ("plain-inside", 2),
                    ("border-corner", 0), ("border-inside", 1)]
    if navigation:
        for i, title in enumerate(NAMES):
            yield title+"-focus", 0
            yield title+"-space", 1 << i
            yield title+"-return", 8
    yield "disabled", 0
    for title in NAMES:
        yield title+"-blocked", 0
    yield "disabled-return", 0
    yield "plum", 0
    yield "restored-return", 8


def check_events(phases, linux, navigation):
    expected = list(events(linux, navigation))
    assert [p["name"] for p in phases] == [name for name, _ in expected]
    count, focused = 0, (0 if navigation and not linux else -1)
    for step, (name, delta) in zip(phases, expected):
        count += delta
        assert step["actions"] == count, (step, count)
        if name.endswith("-focus"):
            focused = NAMES.index(name.split("-")[0])
        if linux:
            if name == "disabled":
                focused = -1
            disabled = name.startswith("disabled") or name.endswith("-blocked")
            assert step["names"] == list(NAMES)
            assert step["clickable"] == ([] if disabled else list(range(4))), step
            assert step["focused"] == ([] if focused < 0 else [focused]), step
        else:
            assert step["focus"] == focused, step


def read(path, name, scale):
    with Image.open(path / (name+".png")) as raw:
        assert raw.width == 360*scale and raw.height in (340*scale, 341*scale)
        rgb = raw.convert("RGB")
        if profile := raw.info.get("icc_profile"):
            rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                            ImageCms.createProfile("sRGB"))
        return np.asarray(rgb, dtype=np.int16)


def sample(frame, i, s):
    # The left half avoids the Wayland cursor. The upper strip is clear of
    # glyphs. Choose dense strokes independently of the platform's text layout.
    y, x = (50+80*i)*s, 180*s
    fill = np.median(frame[y-11*s:y-9*s, x-10*s:x-4*s], (0, 1))
    text = frame[y-6*s:y+6*s, x-15*s:x-2*s].reshape(-1, 3)
    ink = text[np.argsort(abs(text-fill).sum(1))[-s*s:]].mean(0)
    return np.array([fill, ink])


def study(path, theme, linux=False, require_navigation=False):
    data = json.loads((path / ("focus.json" if linux else "variants.json")).read_text())
    s = data["scale"]
    if linux:
        assert path.name == f"{data['backend']}-{s}"
    else:
        assert s == 2 and not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
        assert not require_navigation or data["keyboardNavigation"]
    nav = linux or data["keyboardNavigation"]
    check_events(data["phases"], linux, nav)
    samples = {title: {} for title in NAMES}
    for step in data["phases"]:
        name = step["name"]
        frame = read(path, name, s)
        for i, title in enumerate(NAMES):
            if name in ("rest", "disabled", "plum") or name.startswith(title+"-"):
                samples[title][name.removeprefix(title+"-")] = sample(frame, i, s)
    rings = {}
    if nav:
        for i, title in enumerate(NAMES):
            # The opposite focus stop leaves this button in its resting state.
            y, x = (50+80*i)*s, 180*s
            area = np.s_[y-25*s:y+25*s, x-60*s:x+60*s]
            current, idle = [read(path, label+"-focus", s)[area] for label in (title, NAMES[i^1])]
            yy, xx = np.where(abs(current-idle).max(2) > 14)
            assert len(xx) > 40*s, (path, title, "missing ring")
            rings[title] = [(int(np.ptp(axis))+1)/s for axis in (xx, yy)]
    report = {}
    for i, (title, states) in enumerate(samples.items()):
        rest, held = states["rest"], states["held"]
        for phase in ("outside", "cancel", "back", "release", "ax"):
            expected = held if phase == "back" else rest
            assert abs(states[phase]-expected).max() <= 5, (path, title, phase)
        sign = 1 if theme == "dark" else -1
        if i == 1:
            assert abs(held[0]-rest[0]).max() <= 3
            assert (rest[1, 1]-held[1, 1])*sign > 14, (path, title, held, rest)
        else:
            assert (held[0, 1]-rest[0, 1])*sign > 6, (path, title, held, rest)
        disabled = states["disabled"]
        assert abs(disabled[1]-disabled[0]).mean() < abs(rest[1]-rest[0]).mean()*.8
        report[title] = {p: states[p].tolist() for p in ("rest", "held", "disabled", "plum")}
    return dict(checkpoints=len(data["phases"]), keyboardNavigation=nav, focusBoundsPt=rings,
                actions={p["name"]: p["actions"] for p in data["phases"]},
                os=data.get("os", "Linux"), faceAndInkRGB=report)


def errors(ref, actual):
    rows = {}
    for title in NAMES:
        a, b = [r["faceAndInkRGB"][title] for r in (ref, actual)]
        delta = np.array([abs(np.subtract(a[p], b[p])).mean(1) for p in a])
        fill, text = delta.max(0)
        assert fill < 9 and text < 15, (title, delta)
        rows[title] = dict(worstFillMAE=round(float(fill), 2), worstInkMAE=round(float(text), 2))
    return rows


def grade(root, linux=None, require_navigation=False):
    result = {}
    if linux:
        ref = study(ROOT / linux / "swiftui", linux)
        for backend in ("x11", "wayland"):
            for scale in (1, 2):
                folder = f"{backend}-{scale}"
                app = study(root / folder, linux, True)
                early = {}
                if backend == "wayland":
                    for phase, index in (("Browse-held", 0), ("disabled", 1)):
                        first, settled = [read(root / folder, prefix+phase, scale) for prefix in ("early-", "")]
                        delta = abs(sample(first, index, scale)-sample(settled, index, scale))
                        early[phase] = float(delta.max())
                result[folder] = dict(**app, errors=errors(ref, app), earlyToSettledPeak=early)
    else:
        for theme in ("light", "dark"):
            ref, app = [study(root / theme / src, theme, require_navigation=require_navigation)
                        for src in ("swiftui", "gpui")]
            for key in ("os", "keyboardNavigation", "actions"):
                assert ref[key] == app[key], key
            for name, bounds in ref["focusBoundsPt"].items():
                assert abs(np.subtract(bounds, app["focusBoundsPt"][name])).max() <= 1, name
            result[theme] = dict(swiftui=ref, gpui=app, errors=errors(ref, app))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", choices=("light", "dark"))
    mode.add_argument("--require-navigation", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = grade(args.root, args.linux, args.require_navigation)
    output = args.root / "results.json"
    if args.check_recorded:
        assert result == json.loads(output.read_text()), output
    else:
        output.write_text(json.dumps(result, indent=2)+"\n")
    print("Button variant comparisons passed", args.root)
