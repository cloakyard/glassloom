"""Compare the press response separately from the residual color in SwiftUI glass."""
import argparse
import json
from pathlib import Path
from runpy import run_path

import numpy as np
from PIL import Image

from fixture import contrast

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/button/opaque"
button = run_path(str(Path(__file__).with_name("verify-button.py")))
PHASES = (*button["PHASES"], "alternate-rest", "alternate-held", "alternate-released")
PRESSED = button["PRESSED"] | {"alternate-held"}
STOPS = (0, 10, 15, 50, 100)
# Independent expectations for the two samples either side of the ink change and three anchors.
TONES = {"light": (79, 113, 130, 248, 243), "dark": (14, 22, 25, 52, 52)}


def read(path):
    with Image.open(path) as source:
        return np.array(source.convert("RGB"))


def check_paint(image, scale, y, theme, stop, held, name, disabled=False):
    idle = TONES[theme][STOPS.index(stop)]
    ink = 255 if idle < 118 else 0
    tone = idle
    if held:
        tone += 20 if theme == "dark" else -20
        if ink == 0:
            tone = max(tone, 117)
    s = scale
    assert image.shape[1] == 360*s, name
    for offset in (-11, 9):
        face = image[(y+offset)*s:(y+offset+2)*s, 168*s:192*s]
        assert face.size and np.all(face == tone), (name, stop, tone, np.unique(face)[:8])
    label = image[(y-7)*s:(y+7)*s, 153*s:207*s].mean(axis=2)
    # At 1x subpixel rasterization leaves no fully covered glyph cores.
    if disabled:
        expected = tone + (ink-tone)*(.4 if ink else 1/3)
        extreme = label.max() if ink else label.min()
        assert abs(extreme-expected) <= 1, (name, extreme, expected)
        return
    assert np.count_nonzero(abs(label-ink) <= (25 if s == 1 else 0)) >= 8*s*s, (name, stop, ink)
    assert label.min() >= min(tone, ink) and label.max() <= max(tone, ink), (name, stop)
    ratio = contrast(tone, ink)
    assert ratio >= 4.5, (name, ratio)
    return dict(tone=tone, ink=ink, contrast=round(ratio, 3))


def mac_run(folder, theme, style):
    native = isinstance(style, str)
    receipt = json.loads((folder/"input.json").read_text())
    button["check_input"](receipt, "swiftui" if native else "gpui", reduced=native)
    assert receipt["actions"]["alternate-rest"] == receipt["actions"]["disabled-input"]
    if native:
        assert receipt["material"] == style and receipt["swiftuiReduced"] == 1
    else:
        assert receipt["opaquePercent"] == style
    if receipt["keyboardNavigation"] or not native:
        assert receipt["accessibility"]["keyboardFocused"]
    values = {}
    for phase in PHASES:
        path = folder/(phase+".png")
        image = read(path)
        backdrop = [154, 100, 121] if phase.startswith("alternate") else [80, 141, 160]
        assert np.max(abs(image[180, 140]-backdrop)) <= 2, (path, "wrong backdrop")
        width, face = button["measurements"](path)
        base = "alternate-rest" if phase.startswith("alternate") else "rest"
        values[phase] = dict(widthPt=width, medianRGB=face.tolist())
        assert abs(width-values[base]["widthPt"]) <= 2, (path, width)
        if native:
            shift = (20 if theme == "dark" else -20) if phase in PRESSED else 0
            assert np.max(abs(face-values[base]["medianRGB"]-shift)) <= (4 if shift else 1), path
        else:
            values[phase].update(check_paint(image, 2, 90, theme, style, phase in PRESSED, path))
    if not native:
        for phase in ("disabled", "disabled-ax", "disabled-pointer", "disabled-input"):
            path = folder/(phase+".png")
            check_paint(read(path), 2, 90, theme, style, False, path, disabled=True)
    return receipt, values


def compare(native, actual):
    def rgb(run, phase):
        return np.array(run[phase]["medianRGB"])
    def delta(run, prefix):
        return rgb(run, prefix+"held")-rgb(run, prefix+"rest")
    width = max(abs(native[p]["widthPt"]-actual[p]["widthPt"]) for p in PHASES)
    assert width <= 2, width
    errors = {}
    for prefix, scene in (("", "teal"), ("alternate-", "plum")):
        error = abs(delta(native, prefix)-delta(actual, prefix))
        assert error.max() <= 4, error
        errors[scene] = dict(pressMeanError=round(float(error.mean()), 3),
                             restMeanError=round(float(abs(rgb(native, prefix+"rest")-
                                                          rgb(actual, prefix+"rest")).mean()), 3))
    return dict(maxWidthErrorPt=width, **errors)


def verify(root, reference=None):
    ref = reference or (root if (root/"swiftui").exists() else REFERENCE)
    assert json.loads((ref/"settings.json").read_text()) == {"before": "off", "after": "off"}
    results = {}
    os_build = None
    for theme in TONES:
        native, actual, errors = {}, {}, {}
        for style in ("clear", "regular", *STOPS):
            swift = isinstance(style, str)
            folder = (ref/"swiftui" if swift else root/"gpui")/theme/str(style)
            receipt, values = mac_run(folder, theme, style)
            os_build = os_build or receipt["os"]
            assert receipt["os"] == os_build, (folder, "different macOS build")
            (native if swift else actual)[str(style)] = values
        for style, stop in (("clear", "0"), ("regular", "50")):
            errors[style] = compare(native[style], actual[stop])
        ratios = [v["contrast"] for run in actual.values() for v in run.values()]
        results[theme] = dict(os=os_build, swiftui=native, gpui=actual, error=errors,
                              minimumContrast=min(ratios))
    return results


def linux(root, theme):
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            receipt = json.loads((folder/"input.json").read_text())
            assert receipt["backend"] == backend and receipt["scale"] == scale
            assert receipt["names"] == ["Soundings"]*5
            counts = dict(rest=0, outside=0, reentered=0, cancelled=1, click=32)
            for i, stop in enumerate(STOPS):
                counts[f"held-{stop}"] = (1 << i)-1
                counts[f"released-{stop}"] = (2 << i)-1
            assert receipt["counts"] == counts, folder
            samples = {}
            for phase in sorted(counts.keys()-{"click"}):
                path = folder/(phase+".png")
                image = read(path)
                for i, stop in enumerate(STOPS):
                    held = phase == f"held-{stop}" or (phase == "reentered" and stop == 0)
                    value = check_paint(image, scale, 40+62*i, theme, stop, held, path)
                    if phase == "rest" or phase == f"held-{stop}":
                        samples.setdefault(str(stop), {})["held" if held else "rest"] = value
            results[folder.name] = dict(samples=samples, actions=counts)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", choices=TONES)
    mode.add_argument("--reference", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else verify(args.root, args.reference)
    output = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, output
    else:
        output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print("Opaque button press, cancellation, label and actions passed", args.linux or "macOS")
