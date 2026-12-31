#!/usr/bin/env python3
"""Check tab search geometry and measure iPhone expansion from native video samples."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence/interaction/convergence/search-apple"


def sample(movie, first):
    # Retain the original 3x horizontal resolution across the center of the tab row.
    # Tied simulator timestamps can make the decoder substitute decode
    # times later in the movie. Keep the presentation clock for the morph.
    command = ["ffmpeg", "-hide_banner", "-fflags", "+igndts", "-i", movie, "-vf",
               rf"select=between(n\,{first}\,{first+55}),crop=1206:240:0:2346,format=gray,showinfo",
               "-fps_mode", "passthrough", "-frames:v", "56", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(command, capture_output=True, check=True)
    times = [float(v) for v in re.findall(rb"pts_time:([0-9.]+)", raw.stderr)][:56]
    pixels = np.frombuffer(raw.stdout, dtype=np.uint8).reshape(56, 240, 1206)[:, 83:157:4]
    Image.fromarray(pixels.reshape(-1, 1206)).save(OUT / "phone-strips.png")
    (OUT / "times.json").write_text(json.dumps(times) + "\n")


def measure():
    times = json.loads((OUT / "times.json").read_text())
    pixels = np.array(Image.open(OUT / "phone-strips.png")).reshape(-1, 19, 1206)
    assert len(pixels) == len(times) == 56 and sorted(times) == times
    trace = []
    for i, raw in enumerate(pixels):
        row = np.percentile(raw, 80, axis=0)
        v = np.diff(np.r_[0, (row > 118).astype(int), 0])
        spans = [(round(float(x)/3, 2), round(float(y)/3, 2))
                 for x, y in zip(np.nonzero(v > 0)[0], np.nonzero(v < 0)[0]) if y-x >= 7]
        assert len(spans) in (1, 2), (i, spans)
        trace.append([spans[0][0], spans[0][1] if len(spans) == 2 else None,
                      spans[1][0] if len(spans) == 2 else None, spans[-1][1]])
    start = next(i for i, row in enumerate(trace) if row[1] and row[1] < 300) - 1
    assert 17 <= start <= 19
    assert np.allclose(trace[0], [21, 311, 319, 381], atol=.6)
    assert np.allclose(trace[-1], [28, 76, 88, 374], atol=.6)
    assert 389 <= max(row[3] for row in trace[:start]) < 390
    assert min(row[3] for row in trace[start:]) == 328
    result = io.StringIO()
    table = csv.writer(result, lineterminator="\n")
    table.writerow(["ms", "leadingLeft", "leadingRight", "searchLeft", "searchRight"])
    for t, row in zip(times, trace):
        table.writerow([round(1000*(t-times[start]), 1), *row])
    return result.getvalue()


def record_layout(folder, device):
    log = (folder / "run.log").read_text()
    if "** TEST EXECUTE SUCCEEDED **" not in log:
        raise ValueError(f"XCTest did not pass in {folder}")
    artifacts = folder / "attachments"
    manifest = json.loads((artifacts / "manifest.json").read_text())[0]["attachments"]
    shots = {item["suggestedHumanReadableName"].split("_")[0]: artifacts / item["exportedFileName"]
             for item in manifest if item["exportedFileName"].endswith(".png")}
    regions = {}
    captures = []
    phone = device == "phone"
    scale, width, height = (3, 402, 874) if phone else (2, 820, 1180)
    for section in log.split("Captured ")[1:]:
        stage = section.split(" ")[0]
        image = Image.open(shots[stage])
        assert image.size == (width * scale, height * scale)
        top = (462 if stage in ("focused", "typed") else 770) if phone else 22
        captures.append(image.crop((0, top * scale, image.width, (top+96) * scale)).convert("RGB"))
        rects = {}
        for line in section.splitlines():
            match = re.match(r"\s*(Button|SearchField|Keyboard), [^,]+, \{\{([\d.]+), ([\d.]+)\}, \{([\d.]+), ([\d.]+)\}\}", line)
            if not match:
                continue
            kind, *box = match.groups()
            name = re.search(r"label: '([^']+)'", line)
            if kind == "Keyboard":
                key = "keyboard"
            elif not name or name[1] not in ("Listen", "Saved", "Places", "Close", "Find places", "Search", "Clear text"):
                continue
            else:
                key = name[1]
                if key == "Search" and "identifier: 'magnifyingglass'" in line and not phone:
                    key = "Search tab"
            rects[key] = dict(rect=[float(x) for x in box])
            if ", Selected" in line:
                rects[key]["selected"] = True
            if "Keyboard Focused" in line:
                rects[key]["focused"] = True
        regions[stage] = rects
    if not regions["start"]["Listen"]["selected"] or not regions["returned"]["Listen"]["selected"]:
        raise ValueError(regions)
    if phone:
        assert regions["focused"]["Find places"]["focused"]
        assert regions["focused"]["Close"]["rect"] == [346, 490, 48, 48]
        assert regions["selected"]["Find places"]["rect"] == [88, 798, 286, 48]
    else:
        assert regions["selected"]["Search"]["rect"] == [770, 36, 36, 36]
        assert regions["focused"]["Find places"]["focused"]
        assert regions["focused"]["Find places"]["rect"] == [530, 32, 280, 44]
    sheet = Image.new("RGB", (width * scale, len(captures) * 96 * scale))
    for i, crop in enumerate(captures):
        sheet.paste(crop, (0, i * 96 * scale))
    sheet.save(OUT / f"{device}.webp", lossless=True)
    (OUT / f"{device}.json").write_text(json.dumps(regions, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movie", type=Path, help="record the phone sweep starting at --first")
    parser.add_argument("--first", type=int)
    parser.add_argument("--phone", type=Path, help="record a fresh iPhone XCTest run")
    parser.add_argument("--pad", type=Path, help="record a fresh iPad XCTest run")
    args = parser.parse_args()
    for device in ("phone", "pad"):
        if folder := getattr(args, device):
            record_layout(folder, device)
    if args.movie:
        if args.first is None:
            parser.error("--first required with --movie")
        sample(args.movie, args.first)
        (OUT / "expansion.csv").write_text(measure())
    assert (OUT / "expansion.csv").read_text() == measure()
    for name, width, scale in (("phone", 402, 3), ("pad", 820, 2)):
        stages = json.loads((OUT / f"{name}.json").read_text())
        assert stages["start"]["Listen"]["selected"] and stages["returned"]["Listen"]["selected"]
        assert "keyboard" in stages["focused"] and stages["focused"]["Find places"]["focused"]
        assert "Find places" not in stages["returned"] and "keyboard" not in stages["returned"]
        if name == "phone":
            assert stages["selected"]["Find places"]["rect"] == [88, 798, 286, 48]
            assert stages["focused"]["Find places"]["rect"] == [8, 490, 330, 48]
        else:
            assert stages["dismissed"]["Search tab"]["selected"]
            assert stages["focused"]["Find places"]["rect"] == [530, 32, 280, 44]
        with Image.open(OUT / f"{name}.webp") as image:
            assert image.size == (width * scale, len(stages) * 96 * scale)
            image.load()
            if name == "pad":
                # The accessibility frame describes the 36 pt symbol button.
                # Measure the glass independently, excluding the status area
                # and centered destinations on this 2x portrait fixture.
                crops = np.asarray(image.convert("L")).reshape(len(stages), 192, 1640)
                for stage in ("selected", "focused", "dismissed"):
                    focused = stage == "focused"
                    start = 500 if focused else 745
                    y, x = np.where(crops[list(stages).index(stage), 12:, 2 * start:] > 118)
                    edges = (start + x.min()/2, 28 + y.min()/2,
                             start + (x.max()+1)/2, 28 + (y.max()+1)/2)
                    assert np.allclose(edges, [530 if focused else 766, 32, 810, 76], atol=.5), (stage, edges)
    print("Verified 56 iPhone frames and both tab layouts")
