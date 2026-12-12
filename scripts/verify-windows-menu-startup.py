#!/usr/bin/env python3
"""Regrade fresh-process Windows menu pairs from their command traces and cropped readbacks."""
import argparse
import json
from pathlib import Path
import re
from statistics import median

import numpy as np
from PIL import Image, ImageChops

PANEL = (91, 105, 213, 270)
FRAMES = ("rest", "cold-first", "cold", "closed", "warm-first", "warm", "resized")
TRACE = re.compile(r"glass-d3d11 embedded=(true|false) bytecode_us=(\d+) pass_us=(\d+) vs=(\d+) ps=(\d+)")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def schedule():
    for theme in ("light", "dark"):
        for pair in range(1, 5):
            order = ("runtime", "embedded") if pair % 2 else ("embedded", "runtime")
            for slot, mode in enumerate(order, 1):
                yield theme, pair, mode, f"{theme}/{pair}-{slot}-{mode}"


def collect(source, output):
    output.mkdir(parents=True, exist_ok=True)
    rows = {}
    for theme, _, _, name in schedule():
        folder = source/"startup"/name
        states = read(folder/"observations.json")["states"]
        strip = Image.new("RGB", (122*len(FRAMES), 165))
        for i, stage in enumerate(FRAMES):
            with Image.open(folder/f"{stage}.png") as image:
                assert image.size == ((672, 364) if stage == "resized" else (640, 340)), (name, stage)
                if stage == "rest":
                    label = np.asarray(image.convert("RGB"))[78:102, 96:180]
                    assert (label.max() > 230) == (theme == "dark"), name
                strip.paste(image.crop(PANEL), (122*i, 0))
        (output/theme).mkdir(exist_ok=True)
        strip.save(output/f"{name}.png")
        trace = [s for s in (folder/"app.log").read_text().splitlines() if s.startswith("glass-d3d11 ")]
        rows[name] = dict(trace=trace, timing=read(folder/"timing.json"), observations=states)
    return dict(environment=read(source/"environment.json"), windows=rows)


def first_visible(data):
    last = data["input_us"]
    assert last >= 0
    samples = data["samples"]
    assert samples
    for i, (start, end, changed) in enumerate(samples):
        assert last <= start <= end, "input or readback out of order"
        if changed is not None:
            assert 0 <= changed <= 122*165
        assert (changed is not None and changed > 250) == (i == len(samples)-1), "wrong first panel"
        last = end
    return last


def passes(lines, mode):
    result = []
    for line in lines:
        match = TRACE.fullmatch(line)
        assert match and (match[1] == "true") == (mode == "embedded"), ("wrong bytecode path", line)
        result.append(tuple(int(v) for v in match.groups()[1:]))
    assert len(result) == 2, "expected one initial and one resize pass"
    assert len({t[2:] for t in result}) == 1
    return result


def grade_frames(folder, name, row):
    with Image.open(folder/f"{name}.png") as im:
        assert im.size == (122*len(FRAMES), 165)
        images = {k: im.crop((122*i, 0, 122*(i+1), 165)).convert("RGB") for i, k in enumerate(FRAMES)}
    rest = images["rest"]
    assert not ImageChops.difference(rest, images["closed"]).getbbox(), name
    for visit in ("cold", "warm"):
        first = images[visit+"-first"]
        changed = sum(ImageChops.difference(first, rest).convert("L").histogram()[12:])
        assert changed == row["timing"][visit]["samples"][-1][2], ("readback", name, visit)
        assert first.tobytes() == images[visit].tobytes(), ("settled", name, visit)
    assert images["cold"].tobytes() == images["warm"].tobytes(), ("repeated panel", name)
    assert sum(ImageChops.difference(images["resized"], rest).convert("L").histogram()[12:]) > 250
    return {k: v.tobytes() for k, v in images.items()}


def check_window(states):
    assert [s["state"] for s in states] == ["rest", "cold", "closed", "warm", "resized"]
    assert len({s["window"] for s in states}) == 1
    for s in states:
        assert s["title"] == "Glass menu" and s["windows"] == 1 and s["dpi"] == 96
        assert s["size"] == ([672, 364] if s["state"] == "resized" else [640, 340]), "window size"


def grade(folder, rows):
    assert set(rows) == {name for *_, name in schedule()}
    pairs = {}
    for theme, pair, mode, name in schedule():
        row = rows[name]
        check_window(row["observations"])
        trace = passes(row["trace"], mode)
        frames = grade_frames(folder, name, row)
        metrics = {stage: first_visible(row["timing"][stage]) for stage in ("cold", "warm")}
        metrics.update(bytecode=trace[0][0], resources=trace[0][1], resize_bytecode=trace[-1][0])
        entry = pairs.setdefault((theme, pair), {})
        if entry:
            assert frames == entry["frames"], ("different pixels", name)
            assert trace[0][2:] == entry["lengths"], ("shader sizes", name)
        entry.update(frames=frames, lengths=trace[0][2:])
        entry[mode] = metrics
    summary = {}
    for metric in ("cold", "warm", "bytecode", "resources", "resize_bytecode"):
        control = [p["runtime"][metric] for p in pairs.values()]
        build = [p["embedded"][metric] for p in pairs.values()]
        savings = [a-b for a, b in zip(control, build)]
        summary[metric] = dict(runtime_us=median(control), embedded_us=median(build),
                               paired_saving_us=median(savings), faster=sum(s > 0 for s in savings))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture", type=Path, help="unpacked windows-menu-startup artifact")
    group.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    path = args.folder/"results.json"
    run = read(path) if args.check_recorded else collect(args.capture, args.folder)
    summary = grade(args.folder, run["windows"])
    if args.check_recorded:
        assert summary == run["summary"]
    else:
        path.write_text(json.dumps(dict(**run, summary=summary), indent=2)+"\n")
    print("Verified 8 first-open pairs at 96 DPI", summary)
