#!/usr/bin/env python3
"""Compare SwiftUI's second press with the first growth in the source movie."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/apple-27/buttons/retaps"
STUDIES = {"initial": "initial", "repeat": "", "validation": "validation"}
COLUMNS = ["firstAction", "firstHoldUs", "gapUs", "generatedPressStamps",
           "blueFramesBetween", "secondRedUs", "secondStampUs", "onsetUs",
           "secondPeakPt", "thirdRepeatedStampJump"]


def decode(folder, archive):
    import numpy as np

    reader = runpy.run_path(str(Path(__file__).with_name("measure-button-press.py")))
    movie = folder.with_suffix(".mp4")
    settings = json.loads((folder / "conditions.json").read_text())
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height:frame=best_effort_timestamp_time", "-of", "json", movie]))
    stream = info["streams"][0]
    scale, y = reader["touch"]["recording_geometry"](settings, stream["width"], stream["height"])
    pts = np.array([float(f["best_effort_timestamp_time"]) for f in info["frames"]])
    rgb, stamps, lines = reader["touch"]["probe_rows"](
        ["ffmpeg", "-v", "fatal", "-threads", "3", "-i", movie], scale, y, reader["OFFSETS"])
    colors = np.where(np.ptp(rgb, axis=1) > 150, np.argmax(rgb, axis=1), -1)
    ids = reader["sequence_ids"](movie, scale, y)
    if len(pts) != len(ids) or (np.diff(pts) <= 0).any():
        raise ValueError(f"Invalid presentation clock in {movie}")
    if reader["retaps"](folder, settings, colors, stamps, lines, ids) != archive:
        raise ValueError(f"Movie and contacts do not reproduce archived measurements for {movie}")

    strips = np.split(lines, len(reader["OFFSETS"]), axis=1)
    rows = []
    for group in archive["groups"]:
        taps = group["taps"]
        if len(taps) == 1:
            continue
        recordings, frames, growth = [], [], []
        for tap in taps:
            action = tap["actions"]
            down, up = json.loads((folder / f"gesture-{action}.json").read_text())
            recordings.append((down, up))
            red = np.flatnonzero((ids == action-1) & (colors == 0))
            if not len(red):
                raise ValueError(f"No red presentation for tap {action} in {movie}")
            frames.append(red)
            strip = strips[(action-1)//6]
            growth.append(np.array([reader["width"](strip[i], scale) - group["rest"] for i in red]))
        first, second = frames[:2]
        # Include presentations before the first magenta stamp and repeated
        # presentations of the same stamp. Use only the movie clock here.
        onset = np.concatenate([f[g > 1] for f, g in zip(frames[:2], growth[:2])])
        marked = second[stamps[second] >= 0]
        between = colors[first[0]+1:second[0]]
        down, up = recordings[0]
        gap = recordings[1][0]["origin"] - down["origin"] - up["seconds"]
        jump = None
        if len(taps) == 3:
            k = stamps[frames[2]]
            jump = bool(np.any((k[1:] >= 0) & (np.diff(k) == 0) & (abs(np.diff(growth[2])) > 1)))

        def elapsed(indices):
            return round(float(pts[indices[0]] - pts[first[0]]) * 1e6) if len(indices) else None

        rows.append([taps[0]["actions"], round(up["seconds"]*1e6), round(gap*1e6),
                     [len(d["pressMotion"]) for d, _ in recordings], int(np.count_nonzero(between == 2)),
                     elapsed(second), elapsed(marked), elapsed(onset),
                     round(float(max(growth[1])), 3), jump])
    return rows


def describe(groups):
    singles, pairs = [], []
    for archive, rows in groups:
        groups_in_movie = archive["groups"]
        if [len(g["taps"]) for g in groups_in_movie] != [1, 2, 3]*3:
            raise ValueError("Expected three button widths with one, two and three taps")
        singles.extend((g["rest"], g["taps"][0]) for g in groups_in_movie[::3])
        bursts = [g for g in groups_in_movie if len(g["taps"]) > 1]
        for g, row in zip(bursts, rows, strict=True):
            obs = dict(zip(COLUMNS, row, strict=True))
            taps = g["taps"]
            stamps = [len(t["press"]) for t in taps]
            generated = obs["generatedPressStamps"]
            peak = max((round(w-g["rest"], 3) for _, w in taps[1]["press"]), default=None)
            onset, red, stamp = obs["onsetUs"], obs["secondRedUs"], obs["secondStampUs"]
            if (taps[0]["actions"] != obs["firstAction"]
                    or any(n < m for n, m in zip(generated, stamps, strict=True))
                    or (stamp is None) != (peak is None)
                    or (stamp is not None and (stamp < red or obs["secondPeakPt"] < peak))
                    or (onset is None and obs["secondPeakPt"] > 1)
                    or (onset is not None and onset < 0)
                    or red <= 0 or obs["firstHoldUs"] <= 0
                    or (obs["thirdRepeatedStampJump"] is None) != (len(taps) < 3)):
                raise ValueError(f"Inconsistent observations at action {obs['firstAction']}")
            period = 1000 / archive["conditions"]["maximumFramesPerSecond"]
            pairs.append(dict(obs, stamps=stamps, quarter=taps[0]["up"] % period < period/4,
                              marked=peak is not None and peak > 1))
    isolated = sum(any(w > rest+1 for _, w in tap["press"]+tap["release"]) for rest, tap in singles)
    print(f"Isolated growth {isolated}/{len(singles)}. Blue between presses "
          f"{sum(p['blueFramesBetween'] > 0 for p in pairs)}/{len(pairs)}.")
    for j in range(3):
        taps = [p for p in pairs if len(p["stamps"]) > j]
        print(f"Press {j+1} stamps seen {sum(p['stamps'][j] for p in taps)}/"
              f"{sum(p['generatedPressStamps'][j] for p in taps)}.")
    triples = [p for p in pairs if len(p["stamps"]) == 3]
    jumps = sum(p["thirdRepeatedStampJump"] for p in triples)
    print(f"Third press changed >1 pt within a stamp {jumps}/{len(triples)}.")
    visible = [p for p in pairs if p["secondPeakPt"] > 1]
    changed = sum(p["marked"] != (p["secondPeakPt"] > 1) for p in pairs)
    print(f"Second press growth {len(visible)}/{len(pairs)}, {changed} differ from stamped-only.")
    before = [p for p in visible if p["onsetUs"] < p["secondRedUs"]]
    early = sum(p["secondStampUs"] is not None and p["onsetUs"] < p["secondStampUs"] for p in visible)
    print(f"Onset before second red {len(before)}, before its first stamp {early}.")
    if before:
        ages = [p["onsetUs"] / 1000 for p in before]
        print(f"Early onset after first red {min(ages):.1f} to {max(ages):.1f} ms.")
    for label, subset in [("visible", visible), ("quiet", [p for p in pairs if p["secondPeakPt"] <= 1])]:
        print(f"First hold ends in nominal first quarter, {label} {sum(p['quarter'] for p in subset)}/{len(subset)}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    for name in STUDIES:
        parser.add_argument("--"+name, nargs=2, metavar=("PHONE", "TABLET"), type=Path)
    parser.add_argument("--output", type=Path, help="Decode raw recordings and save movie observations")
    args = parser.parse_args()
    inputs = [getattr(args, k) for k in STUDIES]
    if any(inputs) != bool(args.output) or (any(inputs) and not all(inputs)):
        parser.error("For raw decoding, pass all three pairs of recordings and --output")
    if args.output:
        source = dict(columns=COLUMNS, movies={})
    else:
        source = json.loads((args.archive/"onset/measurements.json").read_text())
        if source["columns"] != COLUMNS:
            raise ValueError("Unexpected observation format")
    groups = []
    for name, study in STUDIES.items():
        for n, device in enumerate(["phone", "tablet"]):
            for mode in ("light", "dark"):
                key = f"{name}/{device}-{mode}"
                archive = json.loads((args.archive/study/f"{device}-{mode}.json").read_text())
                if args.output:
                    source["movies"][key] = decode(getattr(args, name)[n]/mode, archive)
                groups.append((archive, source["movies"][key]))
    describe(groups)
    if args.output:
        args.output.write_text(json.dumps(source, separators=(",", ":"))+"\n")


if __name__ == "__main__":
    main()
