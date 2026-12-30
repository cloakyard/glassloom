"""Recheck the Ubuntu ARM menu tree and compare both ancestor levels with SwiftUI."""
import argparse
import json
import lzma
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASELINE = ROOT / "evidence/interaction/menu/tree/previews/linux"
TREE = runpy.run_path(str(ROOT / "scripts/verify-menu-tree.py"))
REFERENCE = runpy.run_path(str(HERE.parent / "retina/verify.py"))
IMAGES = TREE["PREVIEW_IMAGES"]


def frames(path):
    atlas = TREE["read"](path)
    return dict(zip(IMAGES, np.vsplit(atlas, len(IMAGES)), strict=True))


def sample(images, row, theme, scale, label):
    before, after = {"Style": ("past", "child"), "Weight": ("child", "grandchild")}[label]
    x, y, width, height = map(round, row["steps"][after]["items"][label]["rect"])
    assert height == 24
    start = x + round(width * .6)

    def face(frame):
        patch = images[frame][(y+5)*scale:(y+19)*scale, start*scale:(start+8)*scale]
        return np.median(patch, axis=(0, 1))

    right = x + width
    tip = images[after][(y+4)*scale:(y+20)*scale, (right-27)*scale:(right-3)*scale]
    # Opaque dark menus composite the antialiased arrow over a solid
    # 75-gray row. Threshold halfway between that fill and white.
    white = 165 if row.get("host", {}).get("mode") == "solid" else 205
    mask = tip.min(axis=2) > white if theme == "dark" else tip.max(axis=2) < 115
    iy, ix = np.nonzero(mask)
    assert 8 <= len(ix) / scale**2 <= 25, ("chevron area", label)
    assert 3 <= (np.ptp(ix)+1)/scale <= 6 and 7 <= (np.ptp(iy)+1)/scale <= 10
    inset = 27 - (ix.min()+ix.max()+1)/(2*scale)
    return face(after)-face(before), inset


def reference(theme):
    # Measure from First's highlighted right edge. The LTR root origin and
    # width stay fixed through Child, unlike the currently active rectangle.
    report = json.loads((HERE.parent / "retina/after.json").read_text())[theme]
    assert report["scale"] == 2 and report["typing"] == "quartz"
    first, = report["stages"]["first"]["swiftui_boxes_pt"]
    delta, center = REFERENCE["read"](theme, "swiftui")
    return delta, first[0]+first[2]-center


def compare(atlas, row, theme, scale, opaque):
    expected, edge = reference(theme)
    current = frames(atlas)
    old_path = BASELINE / theme / atlas.name
    old = frames(old_path)
    baseline = json.loads(old_path.with_suffix(".json").read_text())
    for label in ("Style", "Weight"):
        previous, before = sample(old, baseline, theme, scale, label)
        delta, inset = sample(current, row, theme, scale, label)
        assert abs(before-edge) > 5 and abs(inset-edge) <= .5, (label, before, inset, edge)
        if not opaque:
            assert np.max(abs(previous-expected)) > 40
            assert np.max(abs(delta-expected)) <= 3, (theme, label, delta, expected)
        print(" ", label, "inset", before, "→", inset, "pt, RGB change", delta.tolist())


def check_host(row, mode, theme, scale):
    host = row["host"]
    assert host["system"].startswith("Ubuntu ") and host["arch"] == "aarch64"
    assert host["driver"]["driverName"] == "llvmpipe" and "llvmpipe" in host["driver"]["deviceName"]
    assert host["scale"] == scale and host["mode"] == mode and host["appearance"] == theme
    assert host["side"] == ("left" if scale == 2 else "right")
    assert host["input"] == "Xvfb, xdotool and AT-SPI"
    assert len(bytes.fromhex(host["binary"])) == 32


def hover(archive, before):
    host = json.loads((archive / "host.json").read_text())
    check_host({"host": host}, "clear", "dark", 1)
    if archive.is_relative_to(HERE):
        series = "470" if before else "150"
        captured = json.loads((HERE / series / "clear/dark/x11-1.json").read_text())
        assert host["binary"] == captured["host"]["binary"]
    data = json.loads((archive / "tree.json").read_text())
    cases = [("fast", 75), ("edge", 150), ("settled", 470), ("leave", 75)]
    failures = []
    for (name, dwell), record in zip(cases, data["records"], strict=True):
        assert (record["name"], record["target_ms"]) == (name, dwell)
        target = data["sibling" if name == "leave" else "weight"]
        assert record["initial"] == record["final"] == target
        assert dwell <= record["measured_ms"] < dwell+40 and record["hold_ms"] >= 850
        state, closed = record["observed"], record["closed"]
        assert state["status"] == closed["status"] == "None / 0"
        assert closed["menus"] == [] and list(closed["rects"]) == ["Layers"]
        assert closed["focused"] == ["Layers"] and closed["selected"] == []
        assert state["focused"] == (["Soundings"] if name == "leave" else [])
        label = "Soundings" if name == "leave" else "Weight"
        x, y, width, height = state["rects"][label]
        assert target == [round(x+width/2), round(y+height/2)]
        if name == "leave":
            depth, selected = 1, ["Soundings"]
        elif before and name in ("fast", "edge") and "Medium" not in state["rects"]:
            failures.append(name)
            depth, selected = 2, ["Style"]
        else:
            depth, selected = 3, ["Style", "Weight"]
        assert state["menus"] == list(TREE["PANELS"][:depth]), (name, state)
        names = {item for rows in TREE["ROWS"][:depth] for item in rows}
        assert set(state["rects"]) == names | {"Layers"}
        assert state["selected"] == selected, (name, state)
        frame = TREE["read"](archive / (name + ".png"))
        assert frame.shape == (340, 640, 3)
        medium = data["records"][2]["observed"]["rects"]["Medium"]
        a, b, w, h = medium
        changed = np.any(frame[b:b+h, a:a+w] != [56, 143, 163], axis=-1)
        assert (changed.mean() > .85) == (depth == 3), (name, changed.mean())
        print(archive.name, name, record["measured_ms"], "ms", state["menus"])
    if before:
        assert failures == ["fast", "edge"], "lost the early entry reproduction"


def check(source, dest, dwell):
    binary = set()
    timings = []
    with TemporaryDirectory() as temp:
        work = Path(temp)
        for mode in ("clear", "solid"):
            opaque = mode == "solid"
            for theme in ("light", "dark"):
                for scale in ((1,) if opaque else (1, 2)):
                    desktop = f"x11-{scale}"
                    folder = Path(mode) / theme
                    filename = desktop + ".rgb.xz"
                    atlas = work / (desktop + ".png")
                    if source:
                        directory = source / folder
                        row = TREE["collect"](directory, work, desktop, IMAGES, opaque)
                        row["host"] = json.loads((directory / desktop / "host.json").read_text())
                    else:
                        directory = HERE / str(dwell) / folder
                        row = json.loads((directory / (desktop + ".json")).read_text())
                        data = lzma.decompress((directory / filename).read_bytes())
                        size = (640*scale, 340*scale*len(IMAGES))
                        assert len(data) == size[0]*size[1]*3
                        Image.frombytes("RGB", size, data).save(atlas)
                    check_host(row, mode, theme, scale)
                    assert row["host"]["dwell_ms"] == dwell
                    binary.add(row["host"]["binary"])
                    early = TREE["grade"](work, desktop, theme, row, previews=True,
                                          opaque=opaque, solid_trigger=opaque, tinted=not opaque)
                    print(mode, theme, desktop, len(row["steps"]), "stops, early reads", early)
                    compare(atlas, row, theme, scale, opaque)
                    if not opaque:
                        trace = row["trace"]
                        assert "glass-ready true" in trace
                        assert f"glass-target {640*scale}x{340*scale} direct=true" in trace
                        build, = [line for line in trace if line.startswith("glass-pipeline ")]
                        timings.append(int(build.split("build_us=")[1])/1000)
                    if dest:
                        directory = dest / folder
                        directory.mkdir(parents=True, exist_ok=True)
                        data = TREE["read"](atlas).tobytes()
                        (directory / filename).write_bytes(lzma.compress(data))
                        (directory / (desktop + ".json")).write_text(json.dumps(row) + "\n")
    assert len(binary) == 1
    print("Transparent pipeline build", min(timings), "to", max(timings), "ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="raw capture directory from run.sh")
    parser.add_argument("--save", type=Path, help="save newly verified evidence in this directory")
    parser.add_argument("--settled", action="store_true", help="grade 470 ms disabled-row dwell")
    parser.add_argument("--hover", type=Path, help="recheck a live fixed-pointer directory")
    args = parser.parse_args()
    if args.save and not args.capture:
        parser.error("--save requires --capture")
    if args.hover:
        hover(args.hover, False)
    elif args.capture or args.settled:
        check(args.capture, args.save, 470 if args.settled else 150)
    else:
        first = (HERE / "before-150.log").read_text().splitlines()
        assert first.count("invoked [] [] Heavy / 3") == 6
        assert first.count("RuntimeError: missing Medium") == 5
        assert first.count("outside [] [] Heavy / 3") == 1
        for dwell in (470, 150):
            check(None, None, dwell)
        hover(HERE / "before", True)
        hover(HERE / "after", False)
