#!/usr/bin/env python3
"""Separate motion direction, backdrop, grid resolution and visible Windows readback."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

BASE = runpy.run_path(str(Path(__file__).with_name("verify-default-fractional.py")))
HERE = BASE["ROOT"] / "sweeps"
ORIGINAL = BASE["HERE"]
AXES = list(BASE["AXES"])
THEMES = BASE["THEMES"]


def rotate(first):
    i = AXES.index(first)
    return AXES[i:] + AXES[:i]


def compositor(run, number, stamp):
    """Count reads bracketed by one DWM frame. These clocks cover the whole desktop."""
    by_frame, eligible, lags = {}, set(), []
    unavailable = 0
    for read, (before, after) in zip(run["reads"], run["clocks"], strict=True):
        assert len(before) == len(after) == 7
        if any(not t[number] or t[stamp] is None for t in (before, after)):
            unavailable += 1
            continue
        if before[number] != after[number] or before[stamp] != after[stamp]:
            continue
        tag = (read[2][1] - 16) // 6
        frame, time = before[number], before[stamp]
        assert np.isfinite(time)
        by_frame.setdefault(frame, set()).add((tag, time))
        if tag and run["commands"][tag-1][0] <= time <= read[1]:
            eligible.add(frame)
        lags.append(read[1] - time)
    # Reject ambiguous frames and stamps predating a command. Even a consistent
    # pair is only a candidate association, never an app-specific presentation.
    candidates = {tag for frame in eligible if len(by_frame[frame]) == 1
                  for tag, _ in by_frame[frame]}
    return dict(reads=len(lags), frames=len(by_frame), unavailable=unavailable,
                conflicts=sum(len(pairs) != 1 for pairs in by_frame.values()),
                observed_tags=len({t for pairs in by_frame.values() for t, _ in pairs if t}),
                candidate_tags=len(candidates),
                median_age_ms=round(float(np.median(lags)), 3) if lags else None)


def confirmations(run):
    """Count global compositions later confirmed across the same read.

    A composition may be confirmed by the second query even when its displayed
    time is unavailable. Keep this separate from stable displayed frames.
    """
    tags, confirmed = set(), 0
    for read, (before, after) in zip(run["reads"], run["clocks"], strict=True):
        if not before[0] or before[0] != after[2] or before[1] is None:
            continue
        confirmed += 1
        tag = (read[2][1] - 16) // 6
        if tag and run["commands"][tag-1][0] <= before[1] <= read[1]:
            tags.add(tag)
    return dict(reads=confirmed, tags=len(tags))


def observations(trace):
    """Grade captured pixels by tag. A missing observation is not proof of a dropped draw."""
    steps = trace["steps"]
    assert [s["hz"] for s in trace["sweeps"]] == [30, 60, 60, 30]
    results = []
    for run in trace["sweeps"]:
        commands, reads = run["commands"], run["reads"]
        assert len(commands) == len(steps) - 1 == 32
        previous = 0
        for start, end in commands:
            assert previous <= start <= end
            previous = end
        previous = last_tag = 0
        seen, delays, intervals = [], [], []
        for start, end, rgb, digest in reads:
            assert previous <= start <= end <= run["settled"]
            tag = (rgb[1] - 16) // 6
            assert last_tag <= tag <= 32 and rgb == BASE["tag"](tag)
            assert digest == steps[tag]["digest"], ("pixels differ", tag)
            if previous:
                intervals.append(end - previous)
            if tag > last_tag:
                delay = end - commands[tag-1][0]
                assert delay >= 0
                seen.append(tag)
                delays.append(delay)
            previous, last_tag = end, tag
        assert last_tag == 32 and run["digest"] == steps[32]["digest"]
        assert np.isfinite(run["settled"]) and run["settled"] - previous >= 80
        results.append(dict(hz=run["hz"], seen=len(seen), reads=len(reads),
                            unseen=sorted(set(range(1, 33)) - set(seen)),
                            p95_input_ms=round(float(np.percentile(np.diff([s for s, _ in commands]), 95)), 3),
                            p95_poll_ms=round(float(np.percentile(intervals, 95)), 3),
                            p95_observed_ms=round(float(np.percentile(delays, 95)), 3)))
        if "clocks" in run:
            results[-1].update(composed=compositor(run, 0, 1), displayed=compositor(run, 3, 4),
                               confirmed=confirmations(run))
    return results


def pack(raw, folder, *, horizontal=False):
    folder.mkdir(parents=True)
    archived = None if horizontal else json.loads((ORIGINAL / "capture.json").read_text())
    records = {}
    for first in AXES:
        dest = folder / first
        if horizontal or first != "x":
            dest.mkdir()
        records[first] = {}
        for theme in THEMES:
            entry = records[first][theme] = {}
            for source in ("apple", "windows"):
                if not horizontal and first == "x" and source == "apple":
                    continue
                source_dir = raw / source / first / theme
                meta, frames = BASE["capture"](source_dir, source, theme, horizontal=horizontal)
                order = [BASE["digest"](frame) for frame in frames]
                entry[source] = dict(metadata=meta, order=order)
                if not horizontal and first == "x":
                    assert order == archived[theme][source]["order"]
                    continue
                unique = dict(zip(order, frames, strict=True))
                Image.fromarray(np.concatenate(list(unique.values()))).save(dest / f"{theme}-{source}.png")
    (folder / "capture.json").write_text(json.dumps(records, separators=(",", ":")) + "\n")


def box(frame):
    """Average the four 2× samples in each 1× pixel, preserving fractional values."""
    n, h, w, c = frame.shape
    return frame.reshape(n, h//2, 2, w//2, 2, c).mean((2, 4))


def check(folder, *, horizontal=False, rim=False):
    records = json.loads((folder / "capture.json").read_text())
    archived = None if horizontal else json.loads((ORIGINAL / "capture.json").read_text())
    assert set(records) == set(AXES)
    first_win = records["x"]["light"]["windows"]["metadata"]
    masks = {theme: rim_masks(theme) for theme in THEMES} if rim else {}
    centers = {}
    results = {}
    for first in AXES:
        axes = rotate(first)
        for theme in THEMES:
            item = records[first][theme]
            reuse = not horizontal and first == "x"
            if reuse:
                item["apple"] = archived[theme]["apple"]
                assert item["windows"]["order"] == archived[theme]["windows"]["order"]
            win = item["windows"]["metadata"]
            native = item["apple"]["metadata"]
            baseline = records["x"][theme] if horizontal else archived[theme]
            assert native["os"] == baseline["apple"]["metadata"]["os"]
            assert win.get("horizontalSplit", False) is native.get("horizontalSplit", False) is horizontal
            if horizontal:
                assert all("clocks" in run for run in win["sweeps"])
                for key in ("windows", "apple"):
                    assert item[key]["order"][0] == baseline[key]["order"][0]
            BASE["conditions"](native, theme, True, axes=axes)
            assert win["first"] == first and win["binary"] == first_win["binary"]
            assert win["windows"] == first_win["windows"]
            result = dict(settled=BASE["timing"](win, theme, False), continuous=observations(win))
            images = {k: BASE["read"](ORIGINAL if reuse else folder / first, k, theme,
                                     item[k]["order"], horizontal=horizontal) for k in ("apple", "windows")}
            for col, axis, color in zip(AXES, axes, BASE["MOTION"]["COLORS"], strict=True):
                a, b = images["windows"][col], images["apple"][col]
                if horizontal and first == "x":
                    # Check the glass actually changed with the requested appearance.
                    centers[theme, color] = np.array([x[0, 100:108, 116:124].mean() for x in (a, b)])
                BASE["trajectory"](a, axis, False, horizontal=horizontal)
                BASE["trajectory"](b, axis, True, horizontal=horizontal)
                if rim and axis == "x":
                    report_rim(theme, color, *horizontal_rim(a, b, masks[theme][color]))
                result[color] = dict(axis=axis)
                for grid, actual, reference in (("original", a, b), ("pixel", box(a), box(b))):
                    result[color][grid] = {str(s): BASE["response"](actual, reference, s) for s in (1, 2, 4)}
                if horizontal:
                    # Preserve the original target. Measure the nearest 1× change
                    # separately to expose losses due solely to sampling at 96 DPI.
                    ideal = box(b).repeat(2, axis=1).repeat(2, axis=2)
                    result[color]["ideal_half_point"] = BASE["response"](ideal, b, 2)
            results[f"{theme}-{first}"] = result
    if horizontal:
        for color in BASE["MOTION"]["COLORS"]:
            assert centers["light", color].min() > centers["dark", color].max(), color
    return results


def dxgi_receipts(rows):
    """Keep submitted IDs, DXGI acknowledgments and refresh counters distinct."""
    last_id = matches = last_refresh = refreshes = rereads = 0
    for row in rows:
        sent, stats = row["submitted"], row["dxgi"]
        assert sent > 0 and (not last_id or sent == last_id + 1)
        last_id = sent
        earlier = row["earlier"]
        assert len(earlier) <= 2
        assert all(s.get("present") != sent or not s["refresh"] for s in earlier)
        rereads += len(earlier)
        if "error" in stats or stats["present"] != sent:
            continue
        matches += 1
        # SyncQPCTime describes a reference refresh, not when this window appeared.
        if stats["refresh"] > last_refresh:
            last_refresh = stats["refresh"]
            refreshes += 1
    return dict(acknowledged=matches, distinct_refreshes=refreshes, rereads=rereads)


def first_after_pause(rows):
    """Require the first desktop observation and DXGI query to see each resumed pose."""
    delays = []
    for i, row in enumerate(rows):
        pause = row["pause"]
        if row["step"] not in (1, 9, 25):
            assert pause is None
            continue
        previous = rows[i-1]
        assert pause["idleUs"] >= 400_000
        assert pause["id"] == previous["submitted"] == row["submitted"] - 1
        assert not row["earlier"] and row["dxgi"].get("present") == row["submitted"], row
        assert row["dxgi"]["refresh"] > previous["dxgi"]["refresh"], row
        desktop = row["desktop"]
        assert desktop["retries"] == 0 and len(desktop["attempts"]) == 1, row
        first = desktop["attempts"][0]
        assert first["verified"] and first["maxError"] <= 2 and first["withinTwo"] == 45
        delays.append(row["observedUs"])
    return delays


def horizontal_rim(actual, native, mask):
    """Measure residual motion against a box-filtered reference at 96 DPI."""
    erode = BASE["MOTION"]["SHAPES"]["erode"]
    near = ~(erode(mask) | erode(~mask))
    steps = [step // 2 for step in BASE["STEPS"][::2]]
    projected = box(native).repeat(2, axis=1).repeat(2, axis=2)
    totals = np.zeros((3, 3))
    error = 0.
    y, x = np.ogrid[:mask.shape[0], :mask.shape[1]]
    half = abs(y + 0.5 - mask.shape[0] / 2)
    for i, (a, b) in enumerate(zip(np.diff(actual[::2], axis=0), np.diff(projected[::2], axis=0), strict=True)):
        residual = (a-b)**2
        error += residual.sum()
        p, q = steps[i:i+2]
        rim = np.roll(near, p, axis=1) | np.roll(near, q, axis=1)
        # Split the union of the two ±2 pt rim bands about the midpoint of travel.
        dx = x + 0.5 - (mask.shape[1] + p + q) / 2
        for row, region in zip(totals, (rim & (dx < -half), rim & (dx > half), rim), strict=True):
            row += [residual[region].sum(), (a[region]*b[region]).sum(), (b[region]**2).sum()]
    return totals, error


def rim_masks(theme):
    motion = BASE["MOTION"]
    image = motion["SHAPES"]["read"](motion["ROOT"] / theme / "swiftui/mask.png", 2)
    masks = np.split(BASE["tiles"](image, 2)[:, :, 0] > 127, 3, axis=1)
    return dict(zip(motion["COLORS"], masks, strict=True))


def report_rim(theme, color, measured, error):
    # A pooled gain can conceal an overshoot confined to one backdrop.
    share = measured[:, 0] / error if error else np.zeros(3)
    assert np.all(measured[:, 2] > 0), (theme, color, "missing reference motion")
    print(theme, color, "1× left, right, whole rim · error share", np.round(share, 4),
          "gain", np.round(measured[:, 1] / measured[:, 2], 4))


def window_probe(folder):
    """Grade live_window --fractional against the archived horizontal paths."""
    report = json.loads((folder / "report.json").read_text())
    assert report["mode"] == "fractional" and report["windowDpi"] == 96 and report["desktopVerified"]
    rows = report["poses"]
    assert len(rows) == 66
    receipts = dxgi_receipts(rows)
    print(report["adapter"], "66 poses", receipts)
    assert report["schema"] in (1, 2)
    if report["schema"] == 2:
        delays = first_after_pause(rows)
        assert len(delays) == 6
        print("First observation after pause (µs)", delays)
    else:
        print("Schema 1 did not test recovery after a pause.")
    motion = BASE["MOTION"]
    origin = json.loads((ORIGINAL / "capture.json").read_text())
    sweeps = json.loads((HERE / "capture.json").read_text())
    for t, theme in enumerate(THEMES):
        frames = []
        for step, row in enumerate(rows[t*33:(t+1)*33]):
            assert (row["theme"], row["step"]) == (theme, step)
            desktop = row["desktop"]
            assert desktop["verified"] and desktop["maxError"] <= 2 and desktop["withinTwo"] == 45
            image = motion["SHAPES"]["read"](folder / f"{theme}-{step}.png", 1)
            assert list(image[2*(352*5//6), 520]) == [64*(1+t), 16+6*step, 192]
            frames.append(BASE["tiles"](image, 2))
        masks = rim_masks(theme)
        measured = np.zeros((3, 3))
        error = 0.
        for i, actual in enumerate(np.split(np.stack(frames), 3, axis=2)):
            # In the original study, rotate the paths until column i moved along x.
            first, col = AXES[-i], AXES[i]
            item = (sweeps[first] if i else origin)[theme]["apple"]
            BASE["conditions"](item["metadata"], theme, True, axes=rotate(first))
            native = BASE["read"](HERE / first if i else ORIGINAL, "apple", theme, item["order"])[col]
            BASE["trajectory"](actual, "x", False)
            BASE["trajectory"](native, "x", True)
            original = BASE["response"](actual, native, 2)["closer_count"]
            pixel = BASE["response"](box(actual), box(native), 2)["closer_count"]
            color = motion["COLORS"][i]
            print(theme, color, "½ pt out of 16, original", original, "matched 1×", pixel)
            values, total = horizontal_rim(actual, native, masks[color])
            report_rim(theme, color, values, total)
            measured += values
            error += total
        report_rim(theme, "pooled", measured, error)
    assert receipts["distinct_refreshes"] == len(rows), "Missing per-window DXGI confirmation"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--horizontal-split", action="store_true",
                        help="Use all six fresh paired runs over a horizontal color boundary")
    parser.add_argument("--rim", action="store_true",
                        help="Compare horizontal rim travel by backdrop using the original SwiftUI masks")
    parser.add_argument("--window", type=Path, help="Grade a live_window --fractional directory")
    args = parser.parse_args()
    if args.window:
        if not __debug__ or args.folder or args.pack or args.horizontal_split or args.rim:
            parser.error("Use --window alone with assertions enabled")
        window_probe(args.window)
        raise SystemExit
    if args.folder is None:
        args.folder = (Path("target") / "horizontal-sweeps") if args.horizontal_split else HERE
    if not __debug__ or (args.pack and args.folder.exists()):
        parser.error("Enable assertions and use a fresh --folder when packing")
    if args.pack:
        pack(args.pack, args.folder, horizontal=args.horizontal_split)
    results = check(args.folder, horizontal=args.horizontal_split, rim=args.rim)
    output = args.folder / "results.json"
    if args.pack:
        output.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(output.read_text())
    for name, trial in results.items():
        print(name, "observed changes", [s["seen"] for s in trial["continuous"]])
    if args.horizontal_split:
        for hz in (30, 60):
            runs = [r for t in results.values() for r in t["continuous"] if r["hz"] == hz]
            print(hz, "Hz", sum(r["reads"] for r in runs), "reads",
                  sum(r["seen"] for r in runs), "of", 32*len(runs), "changes seen",
                  sum(r["confirmed"]["tags"] for r in runs), "with global composition confirmation",
                  sum(r["displayed"]["candidate_tags"] for r in runs), "with stable display timestamps")
        for axis in AXES:
            rows = [t[color] for t in results.values() for color in BASE["MOTION"]["COLORS"]
                    if t[color]["axis"] == axis]
            print(axis, "½ pt closer to SwiftUI out of", sum(r["original"]["2"]["transitions"] for r in rows),
                  "original", sum(r["original"]["2"]["closer_count"] for r in rows),
                  "pixel", sum(r["pixel"]["2"]["closer_count"] for r in rows),
                  "ideal 1×", sum(r["ideal_half_point"]["closer_count"] for r in rows))
