"""Replay sampled WebGPU chart rows, ink swatches and a full bar phase cycle."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
probe = runpy.run_path(str(HERE.with_name("material-footprint") / "verify.py"))
study, atlas = probe["STUDY"], probe["atlas"]
ratios = runpy.run_path(str(probe["SCRIPTS"] / "verify-material-text.py"))["ratios"]
VARIANTS = ("base", "split", "extended", "vivid")


def chart_rows(folder, source, stem, group, scale, files):
    # The unprotected chart needs the full color strips and stripe patch.
    # Keep just face and ink swatches on the protected chart. Both include
    # a bare strip at the top so the layout can be checked independently.
    path = folder / f"{stem}-chart.png"
    names = files + ["protected-" + f for f in files]
    if source:
        frames = []
        for i, key in enumerate(names):
            frame = study["rgb"](source / group / (key + ".png"))
            assert frame.shape == (480 * scale, 640 * scale, 3)
            out = np.zeros_like(frame)

            def keep(left, top, right, bottom):
                box = np.s_[top*scale:bottom*scale, left*scale:right*scale]
                out[box] = frame[box]

            keep(0, 2, 640, 6)
            for y in study["ROWS"]:
                for x in (133, 216, 254, 344, 451):
                    keep(x-2, y-2, x+2, y+2)
                for dy in (-16, 12):
                    keep(214, y+dy, 218, y+dy+4)
                if i < len(files):
                    keep(535, y-8, 606, y+8)
                    for dy in (-32, 28):
                        keep(40, y+dy, 600, y+dy+4)
            frames.append(out)
        Image.fromarray(np.concatenate(frames)).save(path, optimize=True)
    data = study["rgb"](path)
    assert data.shape == (len(names) * 480 * scale, 640 * scale, 3)
    return np.split(data, len(names))


def replay(folder, source, name, scale, native, before):
    stem, group = f"{name}-{scale}", Path("hardware") / name
    cases = probe["CHARTS"]
    files = [f"{t}-{s}-{scale}" for t, s in cases]
    charts = chart_rows(folder, source, stem, group, scale, files)
    scores, ink, failures = [], [], []
    for (theme, state), frame, protected in zip(cases, charts[:4], charts[4:], strict=True):
        for image in (frame, protected):
            study["CHART"]["check_backdrop"](image, state == "shift")
        ink.append([ratios(frame), ratios(protected)])
        assert not np.array_equal(study["faces"](frame), study["faces"](protected))
        target = native[theme][state]
        score = study["live_errors"](frame, target)
        scores.append(score)
        assert np.all(np.diff(score["edgeWidthsPt"]) > 0)
        assert np.all(np.diff(score["barSignal"]) < 0)
        if score["stripChromaMAE"] >= 17:
            assert (name, theme, state) == ("extended", "dark", "normal")
            failures.append(f"{theme}-{state}-{scale}")
        else:
            study["compare_live"](frame, target, before[theme][state])
        if (theme, state) == ("dark", "normal"):
            original = probe["stripe_pixels"](frame, scale)
    ink = np.asarray(ink)
    assert (ink[:, 1] >= 4.5).all() and (ink[:, 1, :, 0] > ink[:, 1, :, 1]).all()

    phases = [f"phase-{scale}-{i}" for i in range(17)]
    stripes = []
    for i, frame in enumerate(atlas(folder, source, stem, group, scale, phases, True)):
        x = np.arange(128 * scale) // scale
        expected = np.where(((x + i) // 8) % 2, 255, 16)
        assert np.all(frame[0, 512 * scale:] == expected[:, None]), (stem, i)
        stripes.append(probe["stripe_pixels"](frame, scale))
    assert np.array_equal(stripes[0], original)
    assert np.array_equal(stripes[0], stripes[-1])
    delta = abs(np.diff(np.asarray(stripes, dtype=float), axis=0)).mean()
    assert delta > 0
    return scores, ink.min(axis=(0, 2)), delta, failures


def verify(folder, source=None):
    if source:
        folder.mkdir(exist_ok=True, parents=True)
        (folder / "capture.json").write_bytes((source / "capture.json").read_bytes())
    runs = json.loads((folder / "capture.json").read_text())["observations"]
    assert len(runs) == 8 and len({r["browser"] for r in runs}) == 1
    areas = {}
    for run in runs:
        assert run["adapter"] == "hardware" and run["device"]["vendor"] == "apple"
        assert run["device"]["isFallbackAdapter"] is False and "ANGLE Metal Renderer: Apple M" in run["gpu"]
        bounds = run["bounds"]
        areas[run["name"], run["scale"]] = bounds["width"] * bounds["height"]

    native = study["references"]()
    before = study["before"](native)
    results = {}
    for name in VARIANTS:
        pair = [replay(folder, source, name, scale, native, before) for scale in (1, 2)]
        scores, minima, deltas, failures = zip(*pair)
        rows = scores[0] + scores[1]
        summary = {}
        for i, layout in enumerate(("normal", "shift")):
            summary[layout] = {
                key: round(float(np.mean([row[key] for row in rows[i::2]])), 3)
                for key in probe["METRICS"]
            }
        summary["maxStripChromaMAE"] = max(r["stripChromaMAE"] for r in rows)
        summary["failedChroma"] = failures[0] + failures[1]
        summary["minInkRatio"] = np.min(minima, axis=0).round(3).tolist()
        summary["meanFrameDelta"] = round(float(np.mean(deltas)), 4)
        summary["readAreaPx"] = [areas[name, s] for s in (1, 2)]
        results[name] = summary
    base, split, extended, vivid = results.values()
    assert extended["failedChroma"] == ["dark-normal-1", "dark-normal-2"]
    assert extended["readAreaPx"] == vivid["readAreaPx"]
    for a, b, c in zip(base["readAreaPx"], split["readAreaPx"], vivid["readAreaPx"], strict=True):
        assert a < b < c
    for state in ("normal", "shift"):
        for key in ("edgeWidthMAEPt", "barSignalMAE", "stripMAE"):
            assert vivid[state][key] < split[state][key] < base[state][key]
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    args = parser.parse_args()
    results = verify(args.folder, args.pack)
    output = args.folder / "results.json"
    if args.pack:
        output.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(output.read_text())
    print("Replayed 32 charts, 32 protected charts and 136 bar positions. Extended exceeds the chroma limit twice.")
