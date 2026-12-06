#!/usr/bin/env python3
"""Compare vertically scrolling photos, type and independent overlapping toolbar pairs."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scroll_metrics import Recording, movie, registration
from toolbar_metrics import layer_masks, line_mask, recorded_frames

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT/"reference/groups"
BASE = ROOT/"evidence/interaction/content"


def mae(diff):
    return round(float(np.abs(diff).mean()), 3)


def scrolling(root, scene, theme, video):
    register = registration(scene, theme)
    native, current = [Recording(root/theme/app, theme, register) for app in ("swiftui", "gpui")]
    old = root/theme/"before"
    prior = Recording(old if old.exists() else BASE/scene/theme/"before", theme, register)
    runs = [native, prior, current]
    assert len({r.os for r in runs}) == 1
    steps = np.intersect1d(native.steps, np.intersect1d(current.steps, prior.steps))
    assert len(steps) >= 115, "Too few common scroll positions"
    a, b, c = [r.images[r.presented[np.searchsorted(r.steps, steps)]].astype(np.int16) for r in runs]
    y, x = np.ogrid[:128, :320]
    radius = np.hypot(abs(x+.5-160)-52, y+.5-64)
    face = (radius < 40) & (radius > 12)
    rim = (radius >= 40) & (radius < 46) & (abs(x+.5-160) > 52)
    consecutive = np.diff(steps) == 1
    rails = abs(np.arange(320)+.5-160) > 120

    def score(data):
        diff = data-a
        assert mae(diff[:, :, rails]) < 1, "Uncovered imagery changed"
        result = dict(face=mae(diff[:, face]), rim=mae(diff[:, rim]),
                      change=mae(np.diff(diff[:, face], axis=0)[consecutive]),
                      previous=mae((data[:-1, face]-a[1:, face])[consecutive]))
        assert result["face"] < result["previous"], result
        return result

    before, after = score(b), score(c)
    assert after["face"] < before["face"] and after["rim"] < before["rim"], (before, after)
    assert after["change"] < before["change"], (before, after)
    if video:
        movie(root/theme, native, current)
        movie(root/(theme+"-stack"), native, current, stacked=True)
    return dict(matched_steps=len(steps), swiftui=native.summary(), before=prior.summary(),
                gpui=current.summary(), before_mae=before, after_mae=after)


def layer_frames(root, theme, scene):
    names = [row["name"] for row in csv.DictReader((FIXTURES/(scene+".csv")).read_text().splitlines())]
    old = root/theme/"before"
    baseline = BASE/"layers" if scene == "layers" else BASE.parent/scene
    prior = old if old.exists() else baseline/theme/"before"
    frames = []
    profile = None
    for folder in (root/theme/"swiftui", prior, root/theme/"gpui"):
        conditions = json.loads((folder/"conditions.json").read_text())
        if not frames:
            native = conditions
            assert native["key"] and native["scale"] == 2 and native["dark"] == (theme == "dark")
            assert not any(native[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
        else:
            assert set(conditions) == {name+".png" for name in names}
            for info in conditions.values():
                assert info["applicationActive"] and info["keyWindow"]
                assert info["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
                assert all(info[k] == native[k] for k in ("scale", "os", "increaseContrast", "reduceMotion", "reduceTransparency"))
        archive = folder/"frames.webp"
        if (folder/(names[0]+".png")).exists():
            sheet = Image.new("RGB", (400, 168*len(names)))
            for i, name in enumerate(names):
                with Image.open(folder/(name+".png")) as image:
                    profile = profile or image.info["icc_profile"]
                    assert image.info["icc_profile"] == profile and image.width == 640
                    sheet.paste(image.crop((120, 316, 520, 484)), (0, 168*i))
            sheet.save(archive, lossless=True, icc_profile=profile)
        with Image.open(archive) as image:
            profile = profile or image.info["icc_profile"]
            assert profile == image.info["icc_profile"], "Display profiles differ"
            row = dict(zip(names, np.asarray(image, dtype=np.int16).reshape(len(names), 168, 400, 3)))
        assert np.array_equal(row[names[0]], row[names[-1]])
        for frame in row.values():
            assert np.max(abs(frame[80:88, 196:204]-row[names[0]][84, 200])) <= 1, "Later sibling changed"
        frames.append(row)
    return frames, profile


def layers(root, theme):
    frames, profile = layer_frames(root, theme, "layers")
    crossing, overlap = layer_masks()
    a, b, c = frames
    results = {}
    for suffix in ("", "-shift"):
        l, r = "left-right"+suffix, "right-left"+suffix
        for data in frames:
            for name in (l, r):
                assert mae(data[name][:, :16]-a[name][:, :16]) < 1
                assert data[name][[68, 100], [76, 324]].min() >= 245
        # Subtract the opposite order to isolate the visible rim from local color bias.
        edge = [(data[l]-data[r])[crossing].astype(float).ravel() for data in frames]
        assert all(mae(delta) > 5 for delta in edge)
        correlation = float(np.corrcoef(edge[0], edge[2])[0, 1])
        assert correlation > .65 and mae(edge[0]-edge[2]) < mae(edge[0]+edge[2]), correlation
        results["shifted" if suffix else "initial"] = dict(
            rim_correlation=round(correlation, 3), rim_change_mae=mae(edge[0]-edge[2]),
            reversed_rim_mae=mae(edge[0]+edge[2]))
        for name, reversed_name in ((l, r), (r, l)):
            results[name] = dict(before=mae((a[name]-b[name])[overlap]), after=mae((a[name]-c[name])[overlap]),
                                 reversed=mae((a[name]-c[reversed_name])[overlap]))
    sheet = Image.new("RGB", (824, 400), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=21)
    for col, (name, data) in enumerate((("SwiftUI", a), ("GPUI", c))):
        x = 8+408*col
        pen.text((x+200, 22), name, font=font, anchor="mm", fill="#202321")
        for row, case in enumerate(("left-right-shift", "right-left-shift")):
            sheet.paste(Image.fromarray(data[case].astype(np.uint8)), (x, 46+178*row))
    sheet.save(root/(theme+".png"), icc_profile=profile)
    return results


def field(root, theme):
    frames, profile = layer_frames(root, theme, "field")
    native, before, current = frames
    crossing, overlap = layer_masks()
    # The four circular faces, excluding the icon centers, bridge and edge highlights.
    y, x = np.ogrid[:168, :400]
    faces = []
    for side in (-1, 1):
        radius = np.hypot(abs(x+.5-200-side*72)-52, y+.5-84-side*16)
        faces.append((radius > 12) & (radius < 40))
    results = {}
    for scene in ("coffee", "chelsea", "rocket", "live"):
        entries = []
        for offset in (0, 32, 64):
            key = f"{scene}-{offset:02}-"
            bare = key+"bare"
            left, right = key+"left-right", key+"right-left"
            # Check the uncovered photo before assigning any differences to material.
            background = mae(native[bare]-current[bare])
            assert np.array_equal(current[bare], before[bare])
            assert background < (8 if scene == "live" else .5), (bare, background)
            for data in frames:
                for name in (left, right):
                    assert np.array_equal(data[name][:, :16], data[bare][:, :16])
                    assert data[name][[68, 100], [76, 324]].min() >= 245
            edge = [(data[left]-data[right])[crossing].astype(float).ravel() for data in frames]
            correlation = float(np.corrcoef(edge[0], edge[2])[0, 1])
            assert correlation > .5 and mae(edge[0]-edge[2]) < mae(edge[0]+edge[2]), (key, correlation)
            def score(data):
                single = [(native[key+name]-data[key+name])[mask] for name, mask in zip(("left", "right"), faces)]
                stacked = [(native[name]-data[name])[overlap] for name in (left, right)]
                return dict(single=mae(np.concatenate(single)), overlap=mae(np.concatenate(stacked)),
                            left_front=mae(stacked[1]), right_front=mae(stacked[0]))
            entries.append(dict(offset_pt=offset, bare=background, rim_correlation=round(correlation, 3),
                                before=score(before), after=score(current)))
        results[scene] = entries
    # The coffee fit must transfer to the two independent photographs in aggregate.
    checks = results["chelsea"]+results["rocket"]
    for region in ("single", "overlap"):
        prior, current_score = [sum(row[version][region] for row in checks) / len(checks)
                                for version in ("before", "after")]
        assert current_score <= prior + .05, (theme, region, prior, current_score)
    # Compare the same pose before and after. Keep original pixels and the screen profile.
    sheet = Image.new("RGB", (1232, 764), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=21)
    for col, (name, data) in enumerate(zip(("SwiftUI", "GPUI before", "GPUI after"), frames)):
        x = 8+408*col
        pen.text((x+200, 22), name, font=font, anchor="mm", fill="#202321")
        for row, scene in enumerate(("coffee", "chelsea", "rocket", "live")):
            sheet.paste(Image.fromarray(data[scene+"-64-left-right"].astype(np.uint8)), (x, 46+180*row))
    sheet.save(root/(theme+".png"), icc_profile=profile)
    for stacked in (False, True):
        gallery = Image.new("RGB", (416, 808) if stacked else (824, 400), "#faf9f6")
        pen = ImageDraw.Draw(gallery)
        for i, scene in enumerate(("chelsea", "rocket")):
            for j, (label, data) in enumerate((("SwiftUI", native), ("GPUI", current))):
                x = 8 if stacked else 8+408*j
                y = 200*(2*i+j) if stacked else 178*i
                if stacked or i == 0:
                    pen.text((x+200, y+(16 if stacked else 22)), label, font=font, anchor="mm", fill="#202321")
                tile = data[scene+"-64-left-right"].astype(np.uint8)
                gallery.paste(Image.fromarray(tile), (x, y+(32 if stacked else 46)))
        suffix = "-stack" if stacked else "-row"
        gallery.save(root/(theme+suffix+".png"), icc_profile=profile)
    return results


def lines(root, theme):
    frames, profile = layer_frames(root, theme, "lines")
    overlap = line_mask()
    x = np.arange(400)[None, :]
    results = {}
    for scene in ("slate", "sand"):
        entries = []
        for width in (0, 1, 2, 4, 8):
            key = f"{scene}-{width:02}-"
            bare = frames[0][key+"bare"]
            assert np.array_equal(np.flatnonzero(bare[0, :, 0] != bare[0, 0, 0]), np.arange(200-width, 200+width))
            for data in frames:
                assert np.array_equal(data[key+"bare"], bare)
                for order in ("left", "right", "left-right", "right-left"):
                    assert np.array_equal(data[key+order][:8], bare[:8])
                for order in ("left-right", "right-left"):
                    assert data[key+order][[68, 100], [76, 324]].min() >= 245
            if width == 0:
                continue
            entry = dict(width_pt=width)
            for label, orders in (("single", ("left", "right")), ("overlap", ("left-right", "right-left"))):
                # Subtract the matching no-line control pixel by pixel. Retain the
                # sign and RGB of the response so a shifted line still incurs error.
                def response(data):
                    return np.stack([data[key+order]-data[scene+"-00-"+order] for order in orders])
                a, b, c = map(response, frames)
                core = overlap & (abs(x+.5-200) < width)
                sides = overlap & (abs(x+.5-200) >= width)
                def score(values, mask=overlap):
                    return dict(before=mae((values[0]-values[1])[:, mask]), after=mae((values[0]-values[2])[:, mask]))
                colors = [np.stack([data[key+order] for order in orders]) for data in frames]
                entry[label] = dict(response=score((a, b, c)), core=score((a, b, c), core),
                                    outside=score((a, b, c), sides), color=score(colors))
            entries.append(entry)
        results[scene] = entries
    for label in ("single", "overlap"):
        for measure in ("response", "color"):
            values = [row[label][measure] for rows in results.values() for row in rows]
            assert sum(v["after"] for v in values) < sum(v["before"] for v in values), (theme, label, measure)
    sheet = Image.new("RGB", (1232, 400), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=21)
    for i, (label, data) in enumerate(zip(("SwiftUI", "GPUI before", "GPUI after"), frames)):
        left = 8+408*i
        pen.text((left+200, 22), label, font=font, anchor="mm", fill="#202321")
        for j, scene in enumerate(("slate", "sand")):
            sheet.paste(Image.fromarray(data[scene+"-04-left-right"].astype(np.uint8)), (left, 46+178*j))
    sheet.save(root/(theme+".png"), icc_profile=profile)
    # Keep the intersection large enough to see in two narrow columns.
    for app, data in (("swiftui", frames[0]), ("gpui", frames[2])):
        atlas = Image.new("RGB", (280, 8*144))
        for i, width in enumerate((1, 2, 4, 8)):
            for j, scene in enumerate(("slate", "sand")):
                crop = data[f"{scene}-{width:02}-left-right"][12:156, 60:340]
                atlas.paste(Image.fromarray(crop.astype(np.uint8)), (0, (2*i+j)*144))
        atlas.save(root/f"{theme}-{app}.webp", lossless=True, icc_profile=profile)
    return results


def live_positions(images):
    # Follow glyphs between adjacent frames on two exposed strips. Each engine
    # supplies its own glyphs, so antialiasing cannot bias displacement.
    strips = images[:, :, np.r_[4:40, 280:316], 0].astype(np.int16)
    shifts = np.arange(-6, 7)
    errors = np.stack([abs(strips[1:, 12:116]-strips[:-1, 12+2*k:116+2*k]).mean(axis=(1, 2)) for k in shifts])
    assert errors.min(axis=0).max() < 1 and np.sort(errors, axis=0)[1].min() > 2
    # The exposed page must return exactly. SwiftUI can still change the material.
    assert np.array_equal(strips[0], strips[-1])
    return np.r_[0, np.cumsum(shifts[errors.argmin(axis=0)])]


def live_text(root, theme, video):
    a, b = [Recording(root/theme/app, theme, live_positions) for app in ("swiftui", "gpui")]
    assert a.os == b.os
    steps, i, j = np.intersect1d(a.steps, b.steps, return_indices=True)
    assert len(steps) >= 115
    native, current = [r.images[r.presented[k]].astype(np.int16) for r, k in ((a, i), (b, j))]
    y, x = np.ogrid[:128, :320]
    r = np.hypot(abs(x+.5-160)-52, y+.5-64)
    face = (r > 12) & (r < 40)
    diff = native-current
    outside = mae(diff[:, :, abs(np.arange(320)+.5-160) > 120])
    inside = mae(diff[:, face])
    consecutive = np.diff(steps) == 1
    previous = mae((native[1:, face]-current[:-1, face])[consecutive])
    assert outside < 9 and inside < previous, (outside, inside, previous)
    if video:
        movie(root/theme, a, b)
        movie(root/(theme+"-stack"), a, b, stacked=True)
    def summary(run):
        # Pair each outbound position with the same position after reversal.
        # Include the initial frame and exclude the shared turnaround.
        steps = np.r_[0, run.steps]
        present = np.r_[0, run.presented]
        pairs = np.intersect1d(steps[steps < 64], 128-steps[steps > 64])
        first = run.images[present[np.searchsorted(steps, pairs)]].astype(np.int16)
        last = run.images[present[np.searchsorted(steps, 128-pairs)]].astype(np.int16)
        diff = (first-last)[:, face]
        assert pairs[0] == 0
        return dict(**run.summary(), return_face_mae=mae(diff[0]), paired_positions=len(pairs),
                    round_trip_face_mae=mae(diff))
    return dict(swiftui=summary(a), gpui=summary(b), matched_steps=len(steps), exposed=outside, face=inside,
                previous_step=previous, change=mae(np.diff(diff[:, face], axis=0)[consecutive]))


def settle(root, theme):
    """Compare the last available stream frame and an independent still at each stop."""
    plan = list(csv.DictReader((FIXTURES/"settle.csv").read_text().splitlines()))
    y, x = np.ogrid[:128, :320]
    r = np.hypot(abs(x+.5-160)-52, y+.5-64)
    face = (r > 12) & (r < 40)
    rails = abs(np.arange(320)+.5-160) > 120
    results = {}
    systems = set()
    for app in ("swiftui", "gpui"):
        folder = root/theme/app
        info = json.loads((folder/"timeline.json").read_text())
        systems.add(info["os"])
        assert info["scale"] == 2 and info["key"] and info["dark"] == (theme == "dark")
        assert not any(info[k] for k in ("reduceMotion", "appReducedMotion", "reduceTransparency", "increaseContrast"))
        times = np.array(info["frames_ms"])
        assert np.all(np.diff(times) > 0)
        frames = recorded_frames(folder, len(times), compact=True)
        archive = folder/"stills.webp"
        if (folder/"initial.png").exists():
            sheet = Image.new("RGB", (320, len(plan)*128))
            for i, row in enumerate(plan):
                with Image.open(folder/(row["name"]+".png")) as image:
                    assert image.width == 640 and image.height >= 640
                    if i == 0:
                        profile = image.info["icc_profile"]
                    assert image.info["icc_profile"] == profile
                    sheet.paste(image.crop((160, 336, 480, 464)), (0, i*128))
            sheet.save(archive, lossless=True, icc_profile=profile)
        with Image.open(archive) as image:
            stills = np.asarray(image, dtype=np.int16).reshape(len(plan), 128, 320, 3)
        assert len(info["stops"]) == len(plan)
        indices, samples, baseline = {}, {}, {}
        position, last, commands = 0, 0, []
        for stop, row, still in zip(info["stops"], plan, stills):
            name, target = row["name"], int(row["offset_pt"])
            assert stop["name"] == name
            assert last <= stop["start_ms"] <= stop["stop_ms"] <= stop["request_ms"] <= stop["captured_ms"]
            assert stop["request_ms"]-stop["stop_ms"] >= int(row["hold_ms"])-1
            last = stop["captured_ms"]
            if position != target:
                if int(row["step_ms"]):
                    step = 1 if target > position else -1
                    commands.extend(range(position+step, target+step, step))
                else:
                    commands.append(target)
                position = target
            i = int(np.searchsorted(times, stop["request_ms"], side="right"))-1
            assert i >= 0
            indices[name] = i
            frame = frames[i].astype(np.int16)
            assert np.array_equal(frame[:, rails], still[:, rails]), (app, name, "exposed glyphs")
            assert min(frame[64, [108, 212]].min(), still[64, [108, 212]].min()) >= 245
            first, original = baseline.setdefault(target, (frame, still))
            assert np.array_equal(original[:, rails], still[:, rails])
            samples[name] = dict(frame=i, hold_ms=round(stop["request_ms"]-stop["stop_ms"], 1),
                                 stream_change=mae((frame-first)[face]), still_change=mae((still-original)[face]),
                                 stream_to_still=mae((frame-still)[face]))
        # An unchanged or stale frame must not pass as a successful jump.
        initial = baseline[0][1][:, rails]
        assert np.array_equal(initial[32:], baseline[16][1][:-32, rails])
        assert not np.array_equal(initial, baseline[64][1][:, rails])
        assert commands == [event["offset"] for event in info["events"]]
        assert np.all(np.diff([event["ms"] for event in info["events"]]) > 0)
        # Check both continuous trips independently of timestamps. Skip duplicate
        # presentations and match each position to its counterpart on the reverse leg.
        trips = []
        for start, end in (("far-held", "back"), ("back-idle", "second-back")):
            images = frames[indices[start]:indices[end]+1]
            # Compare only changes in the exposed page to keep idle runs inexpensive.
            exposed = images[..., 0][:, :, rails]
            moved = np.any(exposed[1:] != exposed[:-1], axis=(1, 2))
            images = images[np.r_[True, moved]]
            offsets = live_positions(images)
            turn = offsets.argmax()
            assert np.array_equal(images[turn][:, rails], baseline[64][1][:, rails])
            assert offsets[turn] == 64 and np.all(np.diff(offsets[:turn+1]) > 0) and np.all(np.diff(offsets[turn:]) < 0)
            pairs, a, b = np.intersect1d(offsets[:turn], offsets[turn+1:], return_indices=True)
            assert len(pairs) >= 50
            delta = images[a].astype(np.int16)-images[turn+1+b]
            trips.append(dict(paired_positions=len(pairs), paired_face=mae(delta[:, face])))
        results[app] = dict(stops=samples, trips=trips)
    assert len(systems) == 1
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    flags = parser.add_mutually_exclusive_group(required=True)
    for scene in ("photo", "text", "layers", "field", "live-text", "settle", "lines"):
        flags.add_argument("--"+scene, action="store_const", const=scene, dest="scene")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    results = {"scene": args.scene}
    for theme in ("light", "dark"):
        if args.scene == "settle":
            result = settle(args.root, theme)
        elif args.scene == "layers":
            result = layers(args.root, theme)
        elif args.scene == "lines":
            result = lines(args.root, theme)
        elif args.scene == "field":
            result = field(args.root, theme)
        elif args.scene == "live-text":
            result = live_text(args.root, theme, args.video)
        else:
            result = scrolling(args.root, args.scene, theme, args.video)
        print(theme, result)
        results[theme] = result
    (args.root/"results.json").write_text(json.dumps(results, indent=2)+"\n")


if __name__ == "__main__":
    main()
