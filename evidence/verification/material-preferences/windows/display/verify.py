"""Regrade Windows display settings from the material chart's own client pixels."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from PIL import Image

HERE = Path(__file__).resolve().parent
STEPS = ["light", "dark", "solid-dark", "solid-light", "live"] + [
    f"{mode}-{state}" for mode in ("disabled", "contrast")
    for state in ("light", "dark", "protected", "override", "reset", "return")
]


def charts():
    for name in STEPS:
        if name == "live" or name.endswith("-return"):
            ref = "light"
        elif name.startswith("contrast-"):
            ref = "contrast-light"
        elif name.startswith("disabled-") and name != "disabled-override":
            ref = "solid-dark" if name in ("disabled-dark", "disabled-protected") else "solid-light"
        else:
            ref = name
        yield name, ref
    yield "disabled-startup", "solid-light"
    yield "contrast-startup", "contrast-light"


def recording(source):
    data = json.loads((source / "session.json").read_text())
    for folder in (".", "disabled", "contrast"):
        states = json.loads((source / folder / "observations.json").read_text())["states"]
        data.setdefault("windowsObserved", {})[folder] = states
    return data


def check_chart(name, raw, colors):
    with Image.open(io.BytesIO(raw)) as image:
        assert image.mode == "RGB" and image.size == (640, 480)
        assert image.getpixel((8, 8)) == (24, 54, 80) and image.getpixel((634, 470)) == (255, 255, 255)
        for i in range(5):
            y = 8 + 96*i
            face = image.crop((250, y+10, 610, y+70))
            if name in ("light", "dark"):
                assert face.getcolors(10) is None, (name, i, "missing live backdrop")
                continue
            if name == "contrast-light":
                bg, ink = map(tuple, colors)
                assert bg != ink
                primary = secondary = ink
            elif name == "disabled-override":
                bg, primary, secondary = (10*i,)*3, (255,)*3, (178 + 3*i,)*3
            else:
                dark = name == "solid-dark"
                bg = ((32 if dark else 222) + i*6,)*3
                primary = (([232, 233, 233, 234, 235] if dark else [67, 69, 71, 72, 74])[i],)*3
                secondary = ((156 if dark else 95) + 6*i,)*3
            assert face.getcolors(1) == [(face.width * face.height, bg)], (name, i, "face")
            for top, ink in [(20, primary), (48, secondary)]:
                chip = image.crop((205, y+top+1, 227, y+top+11))
                assert chip.getcolors(1) == [(220, ink)], (name, i, top, "ink")
                # Each label must also contain fully covered ink, excluding the chip.
                label = image.crop((38, y+top-4, 180, y+top+14))
                assert sum(
                    count for count, rgb in label.getcolors(label.width*label.height) if rgb == ink
                ) >= 8, (name, i, top, "label")


def compare_history(data):
    # Same chart, same Windows test desktop. The earlier app ignored the
    # contrast theme. The first patch still missed a silent SPI edit.
    before, notice = [json.loads((HERE / name).read_text()) for name in ("before.json", "notification.json")]
    repeat = json.loads((HERE / "repeat.json").read_text())
    previous = json.loads((HERE.parent / "record.json").read_text())
    assert repeat["png"] == previous["png"] and repeat["binary"] == data["binary"]
    assert len({r["binary"] for r in (before, notice, data)}) == 3
    protected = sha256((HERE / "prior-protected.png").read_bytes()).hexdigest()
    for old in (before, notice):
        assert old["initial"] == old["restored"] == data["initial"]
        assert old["frames"].keys() == data["frames"].keys()
        for name, frame in old["frames"].items():
            current = data["frames"][name]
            assert all(frame[key] == current[key] for key in ("colors", "contrast", "disabled"))
            mode, _, step = name.partition("-")
            stale = mode == "disabled" or (mode == "contrast" and old is before)
            if stale and step in ("protected", "light", "dark", "reset", "startup"):
                ref = {"protected": "prior-protected", "dark": "dark"}.get(step, "light")
                if old is notice and step == "startup":
                    ref = "solid-light"
            elif stale and step == "override":
                ref = "disabled-override"
            else:
                ref = name
            expected = protected if ref == "prior-protected" else data["frames"][ref]["png"]
            assert frame["png"] == expected, name


def verify(source, pack):
    data = recording(source) if source else json.loads((HERE / "record.json").read_text())
    assert data["arch"] == "ARM64" and data["windows"].startswith("10.0.")
    assert re.fullmatch("[0-9a-f]{64}", data["binary"])
    assert data["initial"] == data["restored"]
    assert not data["initial"]["contrast"] and not data["initial"]["disabled"]
    assert data["frames"].keys() == dict(charts()).keys()
    for folder, expected in ((".", STEPS), ("disabled", ["disabled-startup"]), ("contrast", ["contrast-startup"])):
        states = data["windowsObserved"][folder]
        assert [s["state"] for s in states] == expected
        for s in states:
            assert s["window"] == states[0]["window"] and s["window"]
            assert (s["title"], s["windows"], s["dpi"], s["size"]) == ("Materials", 1, 96, [640, 480])
    palette = data["frames"]["contrast-light"]["colors"]
    frames = {}
    for name, ref in charts():
        obs = data["frames"][name]
        mode = name.partition("-")[0] if not name.endswith("-return") else ""
        assert obs["contrast"] == (mode == "contrast") and obs["disabled"] == (mode == "disabled")
        assert obs["colors"] == (palette if mode == "contrast" else data["initial"]["colors"])
        folder = mode if name.endswith("-startup") else "."
        raw = (source / folder / f"{name}.png" if source else HERE / f"{ref}.png").read_bytes()
        assert sha256(raw).hexdigest() == obs["png"] == data["frames"][ref]["png"], (name, ref)
        frames[ref] = raw
    assert len(set(frames.values())) == 6
    for name, raw in frames.items():
        check_chart(name, raw, palette)
    if not source:
        compare_history(data)
    if pack:
        for name, raw in frames.items():
            (HERE / f"{name}.png").write_bytes(raw)
        (HERE / "record.json").write_text(json.dumps(data, indent=1)+"\n")
    print("Windows ARM64 · 19 captures, 95 material plates, both settings restored")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    if not __debug__ or args.pack and not args.capture:
        parser.error("enable assertions and supply --capture when packing")
    verify(args.capture, args.pack)
