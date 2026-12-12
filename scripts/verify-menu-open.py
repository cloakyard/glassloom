#!/usr/bin/env python3
"""Compare cold and prepared menu openings on fresh Linux desktops."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from statistics import median

import numpy as np
from PIL import Image

menu = runpy.run_path(str(Path(__file__).with_name("verify-menu.py")))
MODES = ("cold", "prepared")
BACKENDS = ("x11", "wayland")
STATES = ("rest", "opened", "selected")


def digest(image):
    return sha256(image.astype("uint8").tobytes()).hexdigest()


def collect(root, theme):
    """Grade both complete action sequences before retaining one copy of each frame."""
    runs = {}
    for trial in range(1, 4):
        for mode in MODES:
            folder = root/f"run{trial}"/theme/mode
            receipts = menu["linux"](folder, theme)["receipts"]
            for name, receipt in receipts.items():
                path = folder/name
                assert "llvmpipe" in (path/"vulkan.txt").read_text(), path
                scale = int(name[-1])
                frames = {}
                for state in STATES:
                    image = menu["frame"](path, state)
                    frames[state] = digest(image)
                    if trial == 1 and mode == "cold" and name.startswith("x11"):
                        Image.fromarray(image.astype("uint8")).save(root/f"{theme}-{scale}-{state}.png")
                if (path/"rest-light.png").exists():
                    first = menu["frame"](path, "rest-light")
                    assert theme == "dark" and not white_trigger(first, scale), path
                    receipt.setdefault("early", {})["trigger"] = "light"
                trace = (path/"window.log").read_text().splitlines()
                runs.setdefault(f"{trial}/{name}", {})[mode] = dict(
                    timing=receipt["opened"]["timing"], frames=frames, early=receipt.get("early", {}),
                    trace=[line for line in trace if line.startswith("glass-")])
    return runs


def white_trigger(image, scale):
    return image[78*scale:102*scale, 134*scale:226*scale].max() > 0.85 * 255


def check_run(row, mode, scale, reference):
    """Validate the observed pixels and the pipeline used, independent of elapsed time."""
    timing = row["timing"]
    assert row["frames"] == {state: digest(reference[state]) for state in STATES}, "settled pixels changed"
    area = np.s_[110*scale:216*scale, 136*scale:256*scale]
    for state in ("rest", "opened"):
        assert timing[state] == digest(reference[state][area]), f"wrong first {state} sample"
    assert timing["rest"] != timing["opened"]
    assert timing["samples"] >= 1 and timing["launch_to_action_ms"] > 0
    assert 0 <= timing["action_ms"] <= timing["first_changed_ms"]
    assert 0 <= timing["last_unchanged_ms"] < timing["first_changed_ms"]
    trace = row["trace"]
    target = f"glass-target {360*scale}x{340*scale} direct=true"
    assert trace.count(target) == 1, trace
    builds = [line for line in trace if re.fullmatch(r"glass-pipeline ordinary=true build_us=[0-9]+", line)]
    assert len(builds) == 1, ("expected one surface pipeline", trace)
    if mode == "cold":
        assert trace == [target, builds[0]], trace
        return None
    assert len(trace) == 5, trace
    for event in (r"glass-worker launch_us=[0-9]+", r"glass-prepared 16x16 submit_us=[0-9]+"):
        assert sum(bool(re.fullmatch(event, line)) for line in trace) == 1, trace
    ready = "glass-ready true" in trace
    handoff = "glass-ready true" if ready else "glass-ready false"
    assert handoff in trace and trace.index(handoff) < trace.index(target), trace
    submitted = next(i for i, line in enumerate(trace) if line.startswith("glass-prepared "))
    assert trace.index(builds[0]) < submitted, trace
    if ready:
        assert submitted < trace.index(handoff), trace
    return ready


def grade(root, theme, runs):
    expected = {f"{i}/{backend}-{s}" for i in range(1, 4) for backend in BACKENDS for s in (1, 2)}
    assert set(runs) == expected, "missing or unexpected desktop trial"
    references = {s: {state: menu["frame"](root, f"{theme}-{s}-{state}") for state in STATES} for s in (1, 2)}
    for scale, frames in references.items():
        assert all(frame.shape == (340*scale, 360*scale, 3) for frame in frames.values())
        assert white_trigger(frames["rest"], scale) == (theme == "dark"), "unsettled menu appearance"
    summary = {}
    for backend in BACKENDS:
        times = {mode: [] for mode in MODES}
        ready = 0
        for key, pair in runs.items():
            if key.split("/")[1].split("-")[0] != backend:
                continue
            scale = int(key[-1])
            assert set(pair) == set(MODES)
            for mode, row in pair.items():
                ready += bool(check_run(row, mode, scale, references[scale]))
                times[mode].append(row["timing"]["first_changed_ms"])
        summary[backend] = dict(
            pairs=len(times["cold"]), worker_ready=ready,
            median_ms={k: round(median(v), 2) for k, v in times.items()},
            faster=sum(warm < cold for cold, warm in zip(times["cold"], times["prepared"], strict=True)))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    output = args.root/f"{args.theme}.json"
    if args.check_recorded:
        saved = json.loads(output.read_text())
        summary = grade(args.root, args.theme, saved["runs"])
        assert summary == saved["summary"]
    else:
        runs = collect(args.root, args.theme)
        summary = grade(args.root, args.theme, runs)
        output.write_text(json.dumps(dict(summary=summary, runs=runs), indent=2)+"\n")
    print("First visible menu sample", args.theme, summary)
