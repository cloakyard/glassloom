#!/usr/bin/env python3
"""Compare 1× Windows and Linux Almanac replays with the SwiftUI date picker."""
import argparse
from io import BytesIO
from pathlib import Path
import runpy
import tarfile
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

picker = runpy.run_path(str(Path(__file__).with_name("verify-date-picker.py")))
almanac = picker["a"]
FILES = ["observations.json", *(step + ".png" for step in almanac["STEPS"])]
HOSTS = ("windows", "linux")


def pack(source, path):
    # Compress across successive frames. Uncompressed PNGs let xz reuse
    # identical regions even when a small control changes on every frame.
    with tarfile.open(path, "w:xz", preset=3) as archive:
        for name in FILES:
            file = source / name
            if name.endswith(".png"):
                data = BytesIO()
                image = Image.fromarray(picker["rgb"](file))
                assert image.size == (688, 484)
                image.save(data, format="PNG", compress_level=0)
            else:
                data = BytesIO(file.read_bytes())
            entry = tarfile.TarInfo(name)
            entry.size = len(data.getbuffer())
            data.seek(0)
            archive.addfile(entry, data)


def replay(path, host, points):
    with TemporaryDirectory() as tmp, tarfile.open(path, "r|xz") as archive:
        folder = Path(tmp)
        for name, member in zip(FILES, archive, strict=True):
            assert member.isfile() and member.name == name and member.size < 4 * 1024**2
            (folder / name).write_bytes(archive.extractfile(member).read())
        result = almanac["replay"](folder, host, 1)
        offsets = picker["board"](folder, 1, points)
        markers = {}
        for name, step in picker["PAIRS"].items():
            slot = picker["rgb"](folder / (step + ".png"))[88:416, 24:332]
            x = picker["marker_x"](slot, 1)
            assert abs(x - points[name][0]) < 1 and max(map(abs, offsets[name])) < 1, (host, step)
            markers[name] = dict(centerX=x, offsetPt=offsets[name])
        result["markers"] = markers
        return result


def check_wayland(folder, markers):
    """Match native Wayland display geometry to window-relative AT-SPI bounds."""
    controls = picker["load"](folder / "controls.json")
    assert set(controls) == set(picker["PAIRS"].values())
    for name, step in picker["PAIRS"].items():
        # UTM exports a different accent from the X11 client readback. Use
        # solid pixels only to locate the marker, never to grade its color.
        image = picker["rgb"](folder / (step + ".png"))
        assert image.shape == (328, 308, 3)
        y, x = np.where((image[128:235, 88:221] == [0, 184, 255]).all(axis=2))
        assert x.size > 100 and np.ptp(x) == 15 and np.ptp(y) == 13, step
        center = int(x.min()) + 88 + 8
        assert center == markers[name]["centerX"], step
        day = almanac["display_date"](picker["DATES"][name])
        label = f"{day:%B} {day.day}, {day.year}"
        node, = [row for row in controls[step] if row["name"] == label]
        assert node["role"] == "toggle button" and node["focused"] == (step != "desktop")
        # The slot starts at (24, 88) in the client. The 16×14 solid
        # interior sits one pixel below the top of the 16×16 target.
        assert node["box"] == [24 + center - 8, 88 + 128 + int(y.min()) - 1, 16, 16], step
    print("Wayland matched six painted markers to the AT-SPI names, focus and bounds")


def grade(folder, captures=None):
    points = picker["reference"]()
    if captures:
        folder.mkdir(parents=True, exist_ok=True)
        for host, source in zip(HOSTS, captures, strict=True):
            pack(source, folder / (host + ".tar.xz"))
    results = {host: replay(folder / (host + ".tar.xz"), host, points) for host in HOSTS}
    win, linux = results["windows"], results["linux"]
    assert win["frames"] == linux["frames"] == len(linux["focus"]) == 60
    assert win["visibleDates"] == linux["visibleDates"]
    pitch = picker["load"](picker["PITCH"] / "measurements.json")["x11-1"]
    assert pitch.keys() == picker["PAIRS"].keys()
    for name, expected in pitch.items():
        assert win["markers"][name]["centerX"] == linux["markers"][name]["centerX"] == expected["afterX"], name
    check_wayland(folder / "wayland", linux["markers"])
    if captures:
        picker["write"](folder, "results.json", results)
    assert results == picker["load"](folder / "results.json")
    for host, result in results.items():
        maximum = max(abs(v) for item in result["markers"].values() for v in item["offsetPt"])
        print(f"{host} matched 60 states and six compact markers, largest SwiftUI axis difference {maximum} pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="directory with both captures and results.json")
    parser.add_argument("--capture", nargs=2, type=Path, metavar=("WINDOWS", "LINUX"),
                        help="replace both archives with observed RGB frames and control traces")
    args = parser.parse_args()
    grade(args.archive, args.capture)
