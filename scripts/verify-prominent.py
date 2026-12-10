"""Compare glassProminent action receipts, accent patches and focus rings."""
import argparse
import io
import json
from pathlib import Path
from runpy import run_path

import numpy as np
from PIL import Image, ImageCms

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "evidence/interaction/button/prominent"
BUTTON = run_path(str(HERE / "verify-button.py"))
SIZES = run_path(str(HERE / "verify-button-sizes.py"))
TONES = run_path(str(HERE / "verify-button-tones.py"))
# The ten grid actions add 1 << index. Large Soundings is the eighth button.
EVENTS = {
    "held": 0, "drag-out": 0, "reentered": 0, "released": 128, "cancelled": 128,
    "focused": 128, "space": 129, "accessible": 257, "disabled-input": 257,
}


def image(path, phase, scale):
    with Image.open(path / (phase + ".png")) as raw:
        assert raw.width == 360*scale and raw.height in (340*scale, 341*scale)
        profile = raw.info.get("icc_profile")
        rgb = raw.convert("RGB")
        if profile:
            rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                            ImageCms.createProfile("sRGB"))
        return np.asarray(rgb, dtype=np.int16)


def face(frame, x, y, offset, scale):
    # Sample inside the left cap, clear of both text and the pressed pointer.
    x, y = round((x-offset)*scale), y*scale
    return np.median(frame[y-scale:y+scale, x-scale:x+scale], axis=(0, 1))


def press(colors, theme):
    delta = colors["held"] - colors["rest"]
    assert 16 <= delta[1] * (1 if theme == "dark" else -1) <= 25, delta
    for phase in ("drag-out", "released", "cancelled", "drag-inside", "reentered"):
        if phase in colors:
            expected = colors["held" if phase in BUTTON["PRESSED"] else "rest"]
            assert abs(colors[phase]-expected).max() <= 3, (phase, colors)
    return delta.tolist()


def actions(root, theme, require_navigation):
    report, patches = {}, {}
    for source in ("swiftui", "gpui"):
        path = root / theme / source
        data = json.loads((path / "input.json").read_text())
        BUTTON["check_input"](data, source)
        nav = data["keyboardNavigation"]
        assert not require_navigation or nav
        assert data["accessibility"]["keyboardFocused"] == (nav or source == "gpui")
        if report:
            assert (data["os"], nav) == (report["swiftui"]["os"], report["swiftui"]["navigation"])
        colors, dimensions = {}, []
        assert len(data["actions"]) == 21
        for phase in data["actions"]:
            frame = image(path, phase, 2)
            if phase in BUTTON["PHASES"] or phase.startswith("alternate-") or phase == "disabled":
                colors[phase] = face(frame, 180, 90, 37, 2)
            if phase in BUTTON["PHASES"]:
                # A focused replay includes the outer halo. Compare like with like.
                tile = frame[130:230, 240:480]
                y, x = np.where(abs(tile-tile[0, 0]).max(2) > 20)
                dimensions.append([(int(np.ptp(axis))+1)/2 for axis in (x, y)])
                assert tile[40:60, 80:160].min(2).max() > 200
        expected = [99, 35] if nav else [93, 28 if theme == "dark" else 29]
        assert abs(np.subtract(dimensions, expected)).max() <= .5, dimensions
        assert np.ptp(dimensions, axis=0).max() <= .5, dimensions
        patches[source] = colors
        counts = data["actions"]
        report[source] = dict(os=data["os"], navigation=nav, actions=counts,
                              disabledSpace=counts["disabled-input"]-counts["disabled"],
                              boundsPt=dimensions[0], pressDeltaRGB=press(colors, theme),
                              faceRGB={p: rgb.tolist() for p, rgb in colors.items()})
    assert max(abs(np.subtract(report["swiftui"]["boundsPt"], report["gpui"]["boundsPt"]))) <= 1
    errors = {p: round(float(abs(rgb-patches["gpui"][p]).mean()), 2)
              for p, rgb in patches["swiftui"].items()}
    assert max(errors.values()) < 10, errors
    return dict(**report, faceMAE=errors)


def sizes(root, theme):
    paths = [root / theme / s for s in ("swiftui", "gpui")]
    versions = [json.loads((p / "sizes.json").read_text())["os"] for p in paths]
    assert versions[0] == versions[1]
    records = [SIZES["record"](p, theme, prominent=True) for p in paths]
    result = SIZES["compare"](*records, *(SIZES["image"](p / "alternate.png", 2) for p in paths))
    for row in result["rows"].values():
        assert abs(np.subtract(row["swiftui_pt"], row["gpui_pt"])).max() <= 1, row
        assert row["ring_iou"] > .85, row
    assert result["ring_rgb_mae"] < 8, result
    assert max(result["rim_rgb_mae"], result["plum_rim_rgb_mae"]) < (16 if theme == "light" else 12)
    return dict(os=versions[0], activations=10, **result)


def grid(path, theme, linux=False):
    data = json.loads((path / "focus.json").read_text())
    scale = data["scale"]
    if linux:
        assert path.name == f"{data['backend']}-{scale}"
    else:
        assert scale == 2 and data["dark"] == (theme == "dark")
        assert not any(data[k] for k in ("keyboardNavigation", "reduceTransparency",
                                          "increaseContrast", "reduceMotion"))
    names = TONES["NAMES"] + (list(EVENTS) if linux else [])
    assert [p["name"] for p in data["phases"]] == names
    patches, colors = {}, {}
    for step in data["phases"]:
        name = step["name"]
        assert step["actions"] == EVENTS.get(name, 0), step
        if linux:
            assert step["focused"] == ([0] if name in ("focused", "space", "accessible") else [])
            assert step["clickable"] == ([] if "disabled" in name else list(range(10)))
        else:
            assert step["focus"] == -1
        frame = image(path, name, scale)
        if name == "teal-enabled" or name in EVENTS:
            colors["rest" if name == "teal-enabled" else name] = face(frame, 270, 232, 37, scale)
        if name in EVENTS:
            continue
        backdrop = {"teal": [56, 143, 163], "graphite": [37, 40, 48],
                    "ivory": [238, 231, 214], "plum": [163, 97, 122]}[name.split("-")[0]]
        assert abs(frame[60*scale, 180*scale]-backdrop).max() <= 4, (path, name)
        samples = []
        for i, width in enumerate(TONES["WIDTHS"]):
            x, y = 90+180*(i % 2), 46+62*(i//2)
            inset = (4, 5, 6, 8, 9)[i//2]
            rgb = face(frame, x, y, width/2-inset, scale)
            if name.endswith("enabled"):
                text = frame[(y-4)*scale:(y+4)*scale, (x-14)*scale:(x+14)*scale]
                assert text.min(2).max() > 165 and rgb[2]-rgb[0] > 160, (path, name, i, rgb)
            samples.append(rgb)
        patches[name] = np.array(samples)
    return patches, press(colors, theme) if linux else None


def compare(reference, path, theme, linux=False):
    samples, delta = grid(path, theme, linux)
    result = {}
    for name, native in reference.items():
        error = abs(samples[name]-native).mean(1)
        result[name] = dict(mean=round(float(error.mean()), 2), worst=round(float(error.max()), 2))
        assert error.max() <= 20, (path, name, error)
    if linux:
        return dict(faceMAE=result, pressDeltaRGB=delta, actions=EVENTS)
    return dict(faceMAE=result)


def grade(args):
    root = args.root
    if args.linux:
        ref = grid(ARCHIVE / "tones" / args.linux / "swiftui", args.linux)[0]
        return {f"{backend}-{s}": compare(ref, root / f"{backend}-{s}", args.linux, True)
                for backend in ("x11", "wayland") for s in (1, 2)}
    result = {}
    for theme in ("light", "dark"):
        if args.sizes:
            result[theme] = sizes(root, theme)
        elif args.tones:
            ref = grid(root / theme / "swiftui", theme)[0]
            result[theme] = compare(ref, root / theme / "gpui", theme)
        else:
            result[theme] = actions(root, theme, args.require_navigation)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--linux", choices=("light", "dark"))
    modes.add_argument("--tones", action="store_true")
    modes.add_argument("--sizes", action="store_true")
    modes.add_argument("--require-navigation", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    options = parser.parse_args()
    result = grade(options)
    output = options.root / "results.json"
    if options.check_recorded:
        assert json.loads(output.read_text()) == result, output
    else:
        output.write_text(json.dumps(result, indent=2)+"\n")
    print("Prominent button checks passed", options.root)
