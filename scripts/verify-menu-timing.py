"""Compare ordinary shader sources during an immediate menu opening."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from statistics import median

import numpy as np


PREPARATION = runpy.run_path(str(Path(__file__).with_name("verify-glass-preparation.py")))
DESKTOPS = PREPARATION["DESKTOPS"]
STATES = PREPARATION["states"]("immediate")
SOURCES = ("full", "ordinary")
TRIALS = (1, 2)


def capture(folder):
    frames = {name: PREPARATION["read"](folder/f"{name}.png") for name in STATES}
    row = PREPARATION["receipt"](folder, frames)
    row["release_idle_images"] = True
    row["timing"] = [line.removeprefix("preparation ")
                     for line in (folder/"window.log").read_text().splitlines()
                     if line.startswith("preparation ")]
    return row


def collect(root, variants=SOURCES):
    return {f"{trial}/{desktop}": {source: capture(root/str(trial)/desktop/source)
                                 for source in variants}
            for trial in TRIALS for desktop in DESKTOPS}


def intervals(row, source):
    """Keep worker intervals independent from the ordered live frame trace."""
    worker = {}
    live = []
    timing = row["timing"]
    shader = "ordinary" if source in ("adaptive", "probe") else source
    assert timing[0] == f"source={shader}", "wrong shader source"
    for line in timing[1:]:
        match = re.fullmatch(r"(build|probe|handoff|access|submit|frame)_us=(\d+)\.\.(\d+)", line)
        assert match, line
        key, start, end = match.groups()
        span = (int(start), int(end))
        assert 0 < span[0] <= span[1], line
        if key in ("build", "probe", "handoff"):
            assert key not in worker, ("duplicate worker event", key)
            worker[key] = span
        else:
            live.append((key, span))
    expected = "handoff" if source == "adaptive" and "handoff" in worker else "probe"
    assert list(worker) == ["build", expected], "missing or reordered worker event"
    assert live and len(live) % 3 == 0, "incomplete live frame"
    assert [key for key, _ in live] == ["access", "submit", "frame"] * (len(live)//3)
    previous = 0
    for i in range(0, len(live), 3):
        access, submit, frame = [span for _, span in live[i:i+3]]
        assert previous <= frame[0] <= access[0] <= access[1] <= submit[0] <= submit[1] <= frame[1]
        previous = frame[1]
    worker.update(live[:3])
    return worker


def overlaps(a, b):
    return max(a[0], b[0]) < min(a[1], b[1])


def measure(row, source, scale, hashes, panel):
    trace, events = row["trace"], row["events"]
    PREPARATION["check_trace"](trace, "immediate", scale,
                               release_idle_images=row.get("release_idle_images", False))
    PREPARATION["check_immediate"](events, False)
    assert row["hashes"] == hashes, "settled pixels changed"
    assert events["first_panel"] == panel, "first visible panel differs from settled crop"
    spans = intervals(row, source)
    build, probe = spans["build"], spans.get("probe")
    access, submit = spans["access"], spans["submit"]
    press, release, seen = events["press_us"], events["release_us"], events["visible_us"]
    assert 0 < press[0] <= press[1] < release[0] <= release[1] <= seen
    assert press[0] <= spans["frame"][0] <= spans["frame"][1] <= seen
    assert build[1] <= access[1], "pipeline used before creation"
    if probe is None:
        assert max(build[1], access[0]) <= spans["handoff"][0], "no live request at handoff"
    else:
        assert build[1] <= probe[0], "probe submitted before creation"
    # Detect discontinuities in the system clock against both monotonic timers.
    build_us = int(next(line.split("build_us=")[1] for line in trace
                        if line.startswith("glass-pipeline ordinary=true ")))
    assert abs(build_us - (build[1]-build[0])) < 5000, "pipeline clock mismatch"
    assert abs(events["menu_ms"]*1000 - (seen-press[0])) < 5000, "input clock mismatch"

    def during(span):
        return span[0] <= press[0] and press[1] <= span[1]

    result = dict(menu_ms=events["menu_ms"], build_ms=build_us/1000,
                access_ms=(access[1]-access[0])/1000, submit_ms=(submit[1]-submit[0])/1000,
                press_in_build=during(build), press_in_probe=probe is not None and during(probe),
                overlapping_submits=probe is not None and overlaps(submit, probe))
    if source == "adaptive":
        result["handed_off"] = probe is None
    return result


def compare(reference, theme, windows, variants=SOURCES):
    assert set(windows) == {f"{trial}/{d}" for trial in TRIALS for d in DESKTOPS}
    pairs = []
    for desktop in DESKTOPS:
        scale = int(desktop[-1])
        atlas = PREPARATION["read"](reference/f"{desktop}-immediate.png")
        assert atlas.shape == (len(STATES)*340*scale, 360*scale, 3)
        frames = dict(zip(STATES, np.vsplit(atlas, len(STATES)), strict=True))
        PREPARATION["check_pixels"](frames, "immediate", scale, theme)
        hashes = {key: sha256(frame.tobytes()).hexdigest() for key, frame in frames.items()}
        crop = frames["opened"][122*scale:176*scale, 136*scale:238*scale]
        panel = sha256(crop.tobytes()).hexdigest()
        for trial in TRIALS:
            pair = windows[f"{trial}/{desktop}"]
            assert set(pair) == set(variants), "missing shader comparison"
            order = variants[::-1] if trial == scale else variants
            assert pair[order[0]]["events"]["visible_us"] < pair[order[1]]["events"]["press_us"][0]
            pairs.append({s: measure(pair[s], s, scale, hashes, panel) for s in variants})
    return pairs


def summarize(pairs, variants=SOURCES):
    before, after = variants
    savings = [p[before]["menu_ms"] - p[after]["menu_ms"] for p in pairs]
    result = dict(pairs=len(pairs), faster=sum(ms > 0 for ms in savings),
                  median_saving_ms=round(median(savings), 2))
    for source in variants:
        result[source] = {k: round(median(p[source][k] for p in pairs), 2) if k.endswith("_ms")
                          else sum(p[source][k] for p in pairs) for k in pairs[0][source]}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", nargs="?", choices=("light", "dark"), help="omit to pool two recorded themes")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not args.check_recorded and args.theme is None:
        parser.error("choose light or dark when collecting new captures")
    reference = Path(__file__).resolve().parents[1]/"evidence/interaction/menu/late"
    pooled = []
    for theme in ([args.theme] if args.theme else ["light", "dark"]):
        root = args.root if args.theme else args.root/theme
        path = root/"results.json"
        if args.check_recorded:
            saved = json.loads(path.read_text())
            pairs = compare(reference/theme, theme, saved["windows"])
            assert summarize(pairs) == saved["summary"]
        else:
            windows = collect(root)
            pairs = compare(reference/theme, theme, windows)
            path.write_text(json.dumps(dict(summary=summarize(pairs), windows=windows), indent=2)+"\n")
        pooled.extend(pairs)
    print("Verified immediate menu timing", args.theme or "both appearances", summarize(pooled))
