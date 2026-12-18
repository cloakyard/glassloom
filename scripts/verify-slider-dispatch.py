#!/usr/bin/env python3
"""Join captured window pixels to GPUI drag delivery, value publication and CPU paint."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import runpy
import shutil
import tempfile

from PIL import Image

load = runpy.run_path(str(Path(__file__).with_name("verify-slider-load.py")))


# Keep exact RGB windows together. The same raw-window grader reads live and archived runs.
WINDOWS = [*(f"{leg}-{i}" for leg in range(8) for i in range(5)),
           "press", "return", "escape", "late-up", "release", "idle-move", "settled"]
RECEIPTS = ("window.log", "pointer.json", "motion.json", "vulkan.txt")


def box(i):
    x, y = i % 8 * 720, i // 8 * 400
    return (x, y, x + 720, y + 400)


def pack_run(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    atlas = Image.new("RGB", (5760, 2400))
    for i, name in enumerate(WINDOWS):
        with Image.open(source/f"{name}.png") as frame:
            assert frame.size == (720, 400)
            atlas.paste(frame.convert("RGB"), box(i))
    atlas.save(dest/"windows.webp", lossless=True, method=3)
    with Image.open(dest/"windows.webp") as packed:
        assert packed.convert("RGB").tobytes() == atlas.tobytes(), "lossy window archive"
    for name in RECEIPTS:
        if name in ("window.log", "vulkan.txt"):
            lines = (source/name).read_text().splitlines()
            if name == "window.log":
                keep = [line for line in lines if line.startswith(("slider-trace ", "glass-target ", "glass-presentation "))]
            else:
                keep = [line for line in lines if "deviceName" in line]
            (dest/name).write_text("\n".join(keep) + "\n")
        else:
            shutil.copyfile(source/name, dest/name)


@contextmanager
def windows(folder):
    if not (folder/"windows.webp").exists():
        yield folder
        return
    with tempfile.TemporaryDirectory() as temp, Image.open(folder/"windows.webp") as atlas:
        assert atlas.size == (5760, 2400)
        path = Path(temp)
        for name in RECEIPTS:
            (path/name).symlink_to((folder/name).resolve())
        for i, name in enumerate(WINDOWS):
            atlas.crop(box(i)).save(path/f"{name}.png", compress_level=1)
        yield path


def paint_tag(path):
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        cells = [rgb.getpixel((8 + i*8, 8)) for i in range(18)]
    assert cells[0] == (0, 0, 0) and cells[-1] == (255, 255, 255), (path, "missing paint tag")
    assert all(cell in ((0, 0, 0), (255, 255, 255)) for cell in cells), (path, "damaged paint tag")
    return sum((cell[0] == 255) << i for i, cell in enumerate(cells[1:-1]))


def miss_stage(start, end, move, value, paint):
    # Capture commands bound the readback. Its exact sample time is unknown.
    if paint <= start:
        return "older image after target paint"
    if move >= end:
        return "input pending throughout readback"
    if value >= end and move <= start:
        return "publication pending throughout readback"
    if paint >= end and value <= start:
        return "paint pending throughout readback"
    return "readback overlaps input or paint"


def grade(path, backend, theme, schedule):
    first = 32 if schedule == "standard" else 0
    checked = load["grade"](path, backend, "direct", first_sample_ms=first)
    trace = json.loads((path/"motion.json").read_text())
    assert checked["appearance"] == theme and trace["schedule"] == schedule
    events = []
    paints = {}
    for line in (path/"window.log").read_text().splitlines():
        if not line.startswith("slider-trace "):
            continue
        _, ns, kind, tag, value = line.split()
        ns, tag, value = int(ns), int(tag), float(value)
        assert not events or ns >= events[-1][0]
        assert kind in ("move", "paint", "value")
        if kind == "paint":
            assert tag == len(paints) + 1, "missing paint record"
            paints[tag] = ns, value
        events.append((ns, kind, tag, value))

    previous_tag = 0
    drags = []
    for leg, (sample, motion) in enumerate(zip(trace["samples"], checked["drags"], strict=True)):
        last = sample["last_command_ns"]
        expected = sample["value"]
        endpoint = 55 + 2.5 * expected
        leg_events = [(ns, kind, tag, v) for ns, kind, tag, v in events
                      if last <= ns <= last + sample["shots"][-1][1]*1e6]
        move = next(ns for ns, kind, _, v in leg_events if kind == "move" and abs(v-endpoint) < .1)
        publish = next(ns for ns, kind, _, v in leg_events if kind == "value" and v == expected)
        paint, _, target_tag, _ = next(event for event in leg_events if event[1] == "paint" and event[3] == expected)
        assert move <= publish <= paint, (path, leg, "target order")
        shots = []
        for i, (start, end) in enumerate(sample["shots"]):
            name = f"{leg}-{i}"
            tag = paint_tag(path/f"{name}.png")
            timestamp, painted_value = paints[tag]
            assert previous_tag <= tag and timestamp <= last + (end + .01)*1e6, (name, "impossible paint tag")
            previous_tag = tag
            center, width, _ = load["slider"]["silhouette"](path, name, 2)
            assert abs(center - (55 + 2.5*painted_value)) <= 1, (name, "tag disagrees with thumb pixels")
            hit = abs(center - endpoint) <= 1
            assert hit == (tag >= target_tag), (name, "tag disagrees with target paint order")
            # Shot offsets are rounded to 0.01 ms. Use their outer bounds for attribution.
            earliest = last + (start - .005) * 1e6
            latest = last + (end + .005) * 1e6
            stage = "at target" if hit else miss_stage(earliest, latest, move, publish, paint)
            if schedule == "painted" and i == 0:
                assert paint <= earliest, "readback started before target paint"
            shots.append(dict(tag=tag, center_pt=center, width_pt=width, interval_ms=[start, end], result=stage))
        assert shots[-1]["result"] == "at target"
        drags.append(dict(direction=sample["direction"], value=expected, target_tag=target_tag,
                          move_ms=round((move-last)/1e6, 3), publish_ms=round((publish-last)/1e6, 3),
                          paint_ms=round((paint-last)/1e6, 3), shots=shots,
                          stretch=motion["stretch"], recoil=motion["recoil"]))
    return dict(adapter=checked["adapter"], drags=drags, released_width_pt=checked["released_width_pt"])


def verify(root):
    runs, totals = {}, {}
    for schedule in ("standard", "early", "painted"):
        for backend in ("x11", "wayland"):
            rows = []
            for theme in ("light", "dark"):
                key = f"{schedule}/{theme}/{backend}"
                with windows(root/key) as folder:
                    runs[key] = grade(folder, backend, theme, schedule)
                rows.extend(runs[key]["drags"])
            totals[f"{schedule}/{backend}"] = dict(
                drags=len(rows), first_sample=dict(Counter(r["shots"][0]["result"] for r in rows)),
                misses_by_sample=[sum(r["shots"][i]["result"] != "at target" for r in rows) for i in range(5)],
                max_move_to_publish_ms=round(max(r["publish_ms"]-r["move_ms"] for r in rows), 3),
                max_command_to_paint_ms=max(r["paint_ms"] for r in rows),
                stretch=sum(r["stretch"] for r in rows), recoil=sum(r["recoil"] for r in rows))
    assert len({r["adapter"] for r in runs.values()}) == 1
    return dict(totals=totals, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--pack", type=Path, help="Archive exact RGB windows and fixture-only event records")
    args = parser.parse_args()
    result = verify(args.root)
    if args.pack:
        for key in result["runs"]:
            pack_run(args.root/key, args.pack/key)
        assert verify(args.pack) == result
    path = (args.pack or args.root)/"summary.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == result
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["totals"], indent=2))
