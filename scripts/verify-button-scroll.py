#!/usr/bin/env python3
"""Register real presentations against exposed photography, then compare both legs."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from button_scroll_metrics import SIDE, X, Y, mae, masks, positions_for, reference, still
from toolbar_metrics import recorded_frames

PHOTOS = ("coffee", "rocket", "chelsea")
OFFSETS = np.r_[1:49, 47:-1:-1]


class Run:
    def __init__(self, path, theme, expected, gesture=None, *, display=False):
        info = json.loads((path/"timeline.json").read_text())
        assert info["key"] and info["scale"] == 2 and info["dark"] == (theme == "dark")
        assert info["actions"] == 0 and info["focus"] == -1
        assert not any(info[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"))
        self.os = info["os"]
        self.schedule = info.get("schedule")
        self.rate_order = info.get("rate_order")
        self.times = np.array(info["display_ms" if display else "frames_ms"])
        self.events = np.array([e["ms"] for e in info["events"]])
        stripes = path.name in ("60", "120")
        offsets = np.arange(1, 385) if stripes else OFFSETS
        all_steps = np.arange(1, len(offsets)+1)
        assert np.array_equal([e["offset"] for e in info["events"]], offsets)
        assert np.all(np.diff(self.times) > 0) and np.all(np.diff(self.events) > 0)
        assert self.times[0] < 0 and (stripes or self.events[48]-self.events[47] >= 95)
        folder = path/"display" if display else path
        self.images = recorded_frames(folder, len(self.times), compact=True, dimensions=(224, 80))
        self.final = still(path/"return.png")
        positions, correlation = positions_for(np.concatenate((self.images, self.final[None])), expected, path)
        assert positions[0] == 0, (path, "initial offset", positions[0])
        if positions[-2] != offsets[-1] or positions[-1] != offsets[-1]:
            last_view = info["views"][-1]["offset"] if info.get("views") else None
            raise AssertionError(
                f"{path}: expected final offset {offsets[-1]}, last view {last_view}, "
                f"last stream frame {positions[-2]}, independent still {positions[-1]}, "
                f"{self.times[-1]-self.events[-1]:.1f} ms after last input")
        assert positions.max() == offsets.max()
        travel = positions[:-1]
        shown = np.flatnonzero(np.diff(travel))+1
        steps = travel[shown] if stripes else np.where(shown <= travel.argmax(), travel[shown], 96-travel[shown])
        assert np.all(np.diff(steps) > 0) and len(steps) >= (192 if stripes else 86), (path, steps)
        self.index = dict(zip(steps, shown, strict=True))
        delays = self.times[shown]-self.events[steps-1]
        assert np.all((delays >= 0) & (delays < 140)), (path, delays)
        self.stats = dict(frames=len(self.times), presented=len(shown),
                          missing=np.setdiff1d(all_steps, steps).tolist(),
                          median_ms=round(float(np.median(delays)), 2),
                          p95_ms=round(float(np.percentile(delays, 95)), 2),
                          min_correlation=round(correlation, 5))

        if gesture:
            assert "views" in info and "receipts" in info, (path, "missing input trace")
        if "views" in info:
            received = np.asarray(info["display_received_ms" if display else "received_ms"])
            assert received.shape == self.times.shape and np.all(np.diff(received) > 0)
            # A filtered display sample can arrive before its presentation timestamp.
            if not display:
                assert np.all(received >= self.times)
            views = info["views"]
            ids = np.array([v["step"] for v in views])
            assert np.all(np.diff(ids) > 0) and np.isin(ids, all_steps).all()
            assert np.array_equal(offsets[ids-1], [v["offset"] for v in views])
            assert np.isin(steps, ids).all()
            evaluated = np.array([v["ms"] for v in views])
            assert np.all(np.diff(evaluated) > 0) and np.all(evaluated >= self.events[ids-1])
            view = evaluated[np.searchsorted(ids, steps)]
            assert np.all(self.times[shown] >= view), (path, "frame before view")
            assert np.all(received[shown] >= view), (path, "delivery before view")
            def timing(values):
                return dict(median=round(float(np.median(values)), 3),
                            p95=round(float(np.percentile(values, 95)), 3))
            self.stats["timing_ms"] = dict(
                evaluated=len(views), request_to_view=timing(view-self.events[steps-1]),
                view_to_pts=timing(self.times[shown]-view),
                pts_to_callback=timing(received[shown]-self.times[shown]),
                request_to_callback=timing(received[shown]-self.events[steps-1]))

        if gesture:
            assert info["input"] == gesture and info["photo"] == ("stripes" if stripes else "brick" if path.name == "brick" else "camera")
            receipts = info["receipts"]
            if self.schedule == "layer":
                costs = np.array([r["layer_us"] for r in receipts])
                assert np.isfinite(costs).all() and (costs >= 0).all(), (path, "rejected layer request")
                self.stats["layer_call_us"] = timing(costs)
            else:
                assert all("layer_us" not in r for r in receipts)
            assert [r["step"] for r in receipts] == all_steps.tolist()
            assert np.array_equal([r["offset"] for r in receipts], offsets)
            assert all(r["kind"] == (1 if gesture == "drag" else 2) for r in receipts)
            handlers = np.asarray([r["ms"] for r in receipts])
            assert np.all(handlers >= self.events) and np.all(handlers[:-1] < self.events[1:])
            assert np.all(evaluated >= handlers[ids-1])
            self.stats["timing_ms"].update(
                handled=len(receipts), request_to_handler=timing(handlers-self.events),
                handler_to_view=timing(view-handlers[steps-1]),
                handler_to_pts=timing(self.times[shown]-handlers[steps-1]))

            if stripes:
                hz = info["requested_hz"]
                assert str(hz) == path.name and info["maximum_fps"] > 0
                callbacks, targets, intervals = (np.array([e[key] for e in info["events"]])
                    for key in ("callback_ms", "target_ms", "interval_ms"))
                assert np.all(np.diff(callbacks) > 0) and np.all(callbacks <= self.events)
                assert np.all(np.diff(targets) > 0) and np.all(intervals > 0)
                self.stats["display_link"] = dict(
                    requested_hz=hz, maximum_fps=info["maximum_fps"],
                    interval_ms=timing(intervals), callback_ms=timing(np.diff(callbacks)),
                    event_ms=timing(np.diff(self.events)),
                    delivered_hz=round(float(1000 / np.mean(np.diff(self.events))), 2),
                    duration_ms=round(float(self.events[-1]-self.events[0]), 2),
                    long_intervals=int((np.diff(self.events) > 1.5*1000/hz).sum()))

    def at(self, ms):
        return self.images[max(0, np.searchsorted(self.times, ms, side="right")-1)]


def compare(runs, masks_by_app, validation=False, stripes=False):
    steps = np.array(sorted(set.intersection(*(set(r.index) for r in runs.values()))))
    assert len(steps) >= 80 and len({r.os for r in runs.values()}) == 1
    consecutive = np.diff(steps) == 1
    face = (abs(X) < 72) & (abs(Y) < 21)
    for _, blank, _ in masks_by_app.values():
        face &= blank
    assert face.sum() > 2500
    frames, strokes = {}, {}
    for app, run in runs.items():
        ink, _, offset = masks_by_app[app]
        frames[app] = run.images[[run.index[i] for i in steps]].astype(np.int16)
        strokes[app] = frames[app][:, ink].mean(1)
        run.stats.update(stroke_offset=offset,
                         stream_vs_still=mae((run.final-run.images[-1])[face]))
        if not stripes:
            assert run.stats["stream_vs_still"] < 3, (app, run.stats)
            run.stats["return_face"] = mae((run.images[-1].astype(int)-run.images[0])[face])
            assert run.stats["return_face"] < 1, (app, run.stats)
    if "layer" in frames:
        # Compare every shared position of the two schedules, even if
        # SwiftUI or the previous build missed a request.
        default, layer = runs["gpui"], runs["layer"]
        paired = default.index.keys() & layer.index.keys()
        for i in paired:
            assert np.array_equal(default.images[default.index[i]], layer.images[layer.index[i]]), i
    errors = {}
    for app in runs.keys()-{"swiftui"}:
        delta = frames[app]-frames["swiftui"]
        ink = strokes[app]-strokes["swiftui"]
        assert consecutive.any(), "No consecutive positions to measure motion"
        errors[app] = dict(ink=mae(ink),
                           face=mae(delta[:, face]), side=mae(delta[:, SIDE]),
                           face_change=mae(np.diff(delta[:, face], axis=0)[consecutive]),
                           side_change=mae(np.diff(delta[:, SIDE], axis=0)[consecutive]))
        if stripes:
            # Separate shadow outside the geometric side from the first
            # two reflected pixels. Count only adjacent registered offsets.
            for name, mask in (("outer", SIDE & (abs(X) > 92)), ("inner", SIDE & (abs(X) < 92))):
                errors[app][name] = dict(mae=mae(delta[:, mask]),
                    change=mae(np.diff(delta[:, mask], axis=0)[consecutive]))
        else:
            errors[app].update(outward_ink=mae(ink[steps <= 48]), return_ink=mae(ink[steps > 48]))
        if "layer" in frames or stripes:
            outside = (abs(Y) >= 34) | (abs(X) > 105)
            errors[app]["exposed"] = mae(delta[:, outside])
            assert errors[app]["exposed"] < 1, (app, "misaligned or mismatched backdrop")
        if validation:
            # Bin by the reference only. Preserve the sign of GPUI minus
            # SwiftUI to distinguish a dark bias from extra contrast.
            tone = frames["swiftui"][:, face].mean(-1)
            residual = delta[:, face]
            bands = {}
            for lo in range(0, 256, 64):
                selected = (tone >= lo) & (tone < lo+64)
                if selected.any():
                    bands[str(lo)] = dict(fraction=round(float(selected.mean()), 4),
                                          bias=round(float(residual[selected].mean()), 3),
                                          mae=mae(residual[selected]))
            errors[app]["face_by_native_rgb"] = bands
            errors[app]["face_bias"] = round(float(residual.mean()), 3)
    result = dict(matched=len(steps), consecutive=int(consecutive.sum()),
                  runs={app: r.stats for app, r in runs.items()}, errors=errors)
    if "layer" in frames:
        result["identical_schedule_steps"] = len(paired)
    return result


def movie(path, records):
    # Replay by presentation time relative to the first command, including
    # holds and misses. The measurement above instead pairs equal positions.
    single = len(records) == 1
    stripes = "60" in records
    # Layer and default renders agree pixel for pixel at shared positions.
    # Show default timing here. Compare scheduling in the separate report.
    columns = [app for app in next(iter(records.values())) if app != "layer"]
    width = 520 if len(columns) == 2 else 744
    height = 356 if stripes else {1: 324, 2: 484, 3: 560}[len(records)]
    background, ink, secondary = "#faf9f6", "#202321", "#444842"
    if "drag" in records or stripes:
        # Use the showcase canvas around the original unmodified capture tiles.
        background, ink, secondary = (("#101216", "#f1f3f7", "#b6becb") if path.name == "dark"
                                      else ("#fafbfc", "#202329", "#525b68"))
    font = ImageFont.load_default(size=24)
    # Replay the 120 Hz request at quarter speed and 60 Hz at half.
    # Start each clock at the first event after the display link warmup.
    def duration(name, run):
        if not stripes:
            return run.events[-1]
        return (run.events[-1]-run.events[0]) * int(name)/60
    stop = max(duration(name, r) for name, group in records.items() for r in group.values())+240
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{height}", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "13",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for frame, ms in enumerate(np.arange(-100, stop, 1000/60)):
            page = Image.new("RGB", (width, height), background)
            pen = ImageDraw.Draw(page)
            for i, (photo, group) in enumerate(records.items()):
                y = 46+128*i
                title = {"coffee": "Coffee", "rocket": "Launch", "chelsea": "Chelsea",
                         "astronaut": "Astronaut", "camera": "Camera", "drag": "Camera · drag",
                         "wheel": "Camera · wheel", "brick": "Brick · wheel",
                         "60": "60 Hz request · half speed", "120": "120 Hz request · quarter speed"}[photo]
                pen.text((width//2, y+20), title, font=font, fill=ink, anchor="mm")
                for j, app in enumerate(columns):
                    run = group[app]
                    x = (2*j+1)*width//(2*len(columns))
                    if not i:
                        label = dict(swiftui="SwiftUI", previous="GPUI before", gpui="GPUI now" if "previous" in columns else "GPUI")[app]
                        pen.text((x, 24), label, font=font, fill=ink, anchor="mm")
                    elapsed = run.events[0]+ms*60/int(photo) if stripes else ms
                    page.paste(Image.fromarray(run.at(elapsed)), (x-112, y+42))
            pen.text((width//2, 194 if single else 327 if len(records) == 2 else 455), "Local wheel events" if stripes else "Half speed", font=font, fill=secondary, anchor="mm")
            if frame == 24:
                page.save(path.with_suffix(".png"))
            writer.stdin.write(page.tobytes())
        writer.stdin.close()
        if writer.wait():
            raise RuntimeError("Scroll movie encoding failed")


def default_comparison(runs, controls, limits, stripes):
    # A position missed by the optional schedule can hide a difficult
    # transition. Grade the default on all positions it shares with SwiftUI.
    pair = {app: runs[app] for app in ("swiftui", "gpui")}
    report = compare(pair, {app: controls[app] for app in pair}, stripes=stripes)
    values = report["errors"]["gpui"]
    return dict(matched=report["matched"], consecutive=report["consecutive"], errors=values,
                outside=[key for key, limit in limits.items() if values[key] >= limit])


def paired_sides(window, display, controls, limits):
    # Compare exactly the same adjacent positions on both capture paths.
    # A skipped transition in either stream must not change the denominator.
    steps = sorted(set.intersection(*(set(run.index) for run in [*window.values(), *display.values()])))
    adjacent = np.diff(steps) == 1
    assert len(steps) >= 80 and adjacent.any(), "insufficient paired stripe motion"
    result = dict(matched=len(steps), consecutive=int(adjacent.sum()), outside=[])
    paired = {}
    for label, runs in (("window", window), ("display", display)):
        pixels = {app: run.images[:, SIDE][[run.index[i] for i in steps]].astype(np.int16)
                  for app, run in runs.items()}
        paired[label] = pixels
        delta = np.diff(pixels["gpui"] - pixels["swiftui"], axis=0)[adjacent]
        result[label] = dict(side_change=mae(delta), change_by_inset_px={
            str(92 - x): mae(delta[:, abs(X[SIDE]) == x]) for x in (93.5, 92.5, 91.5, 90.5)})
        if result[label]["side_change"] >= limits["side_change"]:
            result["outside"].append(label+" matched side_change")
    result["side_pixels_differing"] = {
        app: int(np.any(paired["window"][app] != paired["display"][app], axis=-1).sum())
        for app in window}
    result["display_comparison"] = compare(display, controls, stripes=True)
    comparison = result["display_comparison"]
    result["outside"].extend("display "+key for key, limit in limits.items()
                             if comparison["errors"]["gpui"][key] >= limit)
    result["outside"].extend(app+" display vs still" for app, stats in comparison["runs"].items()
                             if stats["stream_vs_still"] >= 3)
    result["display_default"] = default_comparison(display, controls, limits, stripes=True)
    result["outside"].extend("display default "+key for key in result["display_default"]["outside"])
    return result


def verify(root, theme, video, validation=False, contrast=False, input_mode=False, stripes=False, baseline=None, display=False):
    apps = ["swiftui", "gpui"]
    if baseline is not None or (root/theme/"previous").is_dir():
        apps.insert(1, "previous")
    if contrast:
        apps.append("layer")
    # Reuse the actual earlier run without duplicating its lossless atlases.
    folders = {app: root/theme/app for app in apps}
    if baseline is not None:
        folders["previous"] = baseline/theme/"gpui"
    controls = {app: masks(folder, theme) for app, folder in folders.items()}
    records, results = {}, {}
    photos = ("astronaut", "camera") if contrast else (("astronaut",) if validation else PHOTOS)
    if input_mode:
        photos = ("60", "120") if stripes else ("drag", "wheel", "brick")
    for photo in photos:
        expected = reference("stripes" if stripes else "camera" if photo in ("drag", "wheel") else photo)
        gesture = ("drag" if photo == "drag" else "wheel") if input_mode else None
        runs = {app: Run(folder/photo, theme, expected, gesture) for app, folder in folders.items()}
        if contrast:
            for app, run in runs.items():
                expected_mode = "default" if app in ("gpui", "previous") else app
                assert run.schedule == expected_mode, (photo, app, run.schedule)
        records[photo] = runs
        results[photo] = compare(runs, controls, validation, stripes)
        errors = results[photo]["errors"]
        current = errors["gpui"]
        limits = dict(ink=4 if theme == "light" else 3, face=7, side=8, face_change=2.7, side_change=1.5)
        if display:
            streams = {app: Run(folder/photo, theme, expected, gesture, display=True)
                       for app, folder in folders.items()}
            results[photo]["paired"] = paired_sides(runs, streams, controls, limits)
        outside = [key for key, limit in limits.items() if current[key] >= limit]
        if stripes:
            # The SwiftUI light face can differ from its independent still.
            # Preserve the same limit and fail after writing the full report.
            results[photo]["capture_limit"] = 3
            results[photo]["capture_outside"] = [
                app for app, run in runs.items() if run.stats["stream_vs_still"] >= 3]
        if input_mode:
            results[photo]["default_vs_swiftui"] = default_comparison(runs, controls, limits, stripes)
        if validation:
            assert all("timing_ms" in run.stats for run in runs.values())
            results[photo].update(limits=limits, outside=outside)
            if contrast and not stripes and "previous" in errors:
                assert all(current[k] < errors["previous"][k] for k in ("ink", "face")), (photo, errors)
        else:
            assert not outside, (theme, photo, outside, current)
        if not contrast and theme == "light" and "previous" in errors:
            for key in ("ink", "face", "side_change"):
                assert current[key] < errors["previous"][key], (theme, photo, key, errors)
    if video:
        movie(root/theme, records)
    report = dict(os=runs["swiftui"].os, photos=results)
    if contrast:
        reversed_order = (root/"reversed.txt").read_text().strip()
        assert reversed_order in ("yes", "no")
        report["schedule_order"] = ["layer", "default"] if reversed_order == "yes" else ["default", "layer"]
        if stripes:
            order = [120, 60] if reversed_order == "yes" else [60, 120]
            for group in records.values():
                for app, run in group.items():
                    if app != "previous":
                        assert run.rate_order == order, (app, run.rate_order)
            report["rate_order"] = order
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--display", action="store_true", help="Compare simultaneous window and display stripe recordings")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--stripes", action="store_true", help="Measure 384 wheel events at each requested display cadence")
    group.add_argument("--input", action="store_true", help="Check local drag and precise wheel delivery through both views")
    group.add_argument("--contrast", action="store_true", help="Compare scheduling on astronaut and the unseen camera photo")
    group.add_argument("--validation", action="store_true", help="Grade the independent astronaut recording")
    parser.add_argument("--check-recorded", action="store_true",
                        help="Recompute an archived report exactly, including any failed limits")
    parser.add_argument("--baseline", type=Path, help="Include the default GPUI captures from an earlier stripe sweep")
    args = parser.parse_args()
    if args.display and (not args.stripes or args.baseline):
        parser.error("--display requires --stripes without --baseline")
    if args.baseline is not None and (not args.stripes or args.baseline.resolve() == args.root.resolve()):
        parser.error("--baseline needs --stripes and a separate recording directory")
    input_mode = args.input or args.stripes
    paired = args.contrast or input_mode
    result = {theme: verify(args.root, theme, args.video, args.validation or paired, paired, input_mode, args.stripes, args.baseline, args.display)
              for theme in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        if json.loads(path.read_text()) != result:
            raise SystemExit(f"Recomputed measurements differ from {path}")
        print("Reproduced recorded measurements", path)
    else:
        path.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    if args.validation or paired:
        failed = {f"{t}/{name}": data["outside"] for t, r in result.items() for name, data in r["photos"].items()}
        if input_mode:
            failed.update({f"{t}/{name}/default": data["default_vs_swiftui"]["outside"]
                           for t, r in result.items() for name, data in r["photos"].items()})
        if args.stripes:
            if args.display:
                failed.update({f"{t}/{name}/paired": data["paired"]["outside"]
                               for t, r in result.items() for name, data in r["photos"].items()})
            failed.update({f"{t}/{name}/stream_vs_still": data["capture_outside"]
                           for t, r in result.items() for name, data in r["photos"].items()})
        if any(failed.values()):
            if args.check_recorded:
                print("Recorded misses confirmed", failed)
            else:
                raise SystemExit(f"Outside calibration limits {failed}. Measurements saved in {args.root}")
    if not args.check_recorded:
        print("Button scroll checks passed", args.root)
